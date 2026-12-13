"""Varios barberos por barbería y el panel del dueño / barbero."""
from datetime import date, time, timedelta
from decimal import Decimal

from django.core import mail
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from barberias.models import Barbero, Bloqueo, HorarioDia, RegistroAuditoria
from barberias.testing import crear_barberia
from citas.models import Cita, Servicio
from usuarios.models import CodigoRecuperacion, Usuario


def _proximo_lunes():
    hoy = date.today()
    return hoy + timedelta(days=((0 - hoy.weekday()) % 7) or 7)


@override_settings(PAGOS_REALES_HABILITADOS=False)
class BaseEquipo(APITestCase):
    def setUp(self):
        self.barberia = crear_barberia(slug="equipo", barberos=0)
        self.servicio = Servicio.objects.create(
            barberia=self.barberia, nombre="Corte", precio=Decimal("5.00"), duracion_minutos=30
        )
        self.barba = Servicio.objects.create(
            barberia=self.barberia, nombre="Barba", precio=Decimal("3.00"), duracion_minutos=30
        )
        self.dueno = Usuario.objects.create_user(
            email="dueno@example.com", password="claveSegura123", nombre="Jean",
            rol=Usuario.ROL_PROPIETARIO, barberia=self.barberia,
        )
        self.cuenta_carlos = Usuario.objects.create_user(
            email="carlos@example.com", password="claveSegura123", nombre="Carlos",
            rol=Usuario.ROL_BARBERO, barberia=self.barberia,
        )
        self.jean = Barbero.objects.create(barberia=self.barberia, nombre="Jean", usuario=self.dueno, orden=0)
        self.carlos = Barbero.objects.create(
            barberia=self.barberia, nombre="Carlos", usuario=self.cuenta_carlos, orden=1
        )
        self.cliente = Usuario.objects.create_user(email="cliente@example.com", password="claveSegura123")
        self.otro_cliente = Usuario.objects.create_user(email="otro@example.com", password="claveSegura123")
        self.lunes = _proximo_lunes()

    def reservar(self, cliente=None, barbero="jean", hora="10:00:00", servicio=None):
        """Por defecto reserva con Jean; barbero=None no manda barbero."""
        if barbero == "jean":
            barbero = self.jean
        self.client.force_authenticate(cliente or self.cliente)
        datos = {
            "servicio": (servicio or self.servicio).id, "fecha": str(self.lunes), "hora_inicio": hora,
        }
        if barbero is not None:
            datos["barbero"] = barbero.id
        return self.client.post(reverse("cita-list"), datos)


class ReservaPorBarberoTests(BaseEquipo):
    def test_dos_clientes_a_la_misma_hora_con_barberos_distintos(self):
        self.assertEqual(self.reservar(barbero=self.jean).status_code, status.HTTP_201_CREATED)
        r = self.reservar(cliente=self.otro_cliente, barbero=self.carlos)
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        self.assertEqual(r.data["barbero_nombre"], "Carlos")

    def test_el_mismo_barbero_no_puede_tener_dos_citas_a_la_vez(self):
        self.reservar(barbero=self.jean)
        r = self.reservar(cliente=self.otro_cliente, barbero=self.jean)
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)

    def test_con_varios_barberos_el_cliente_debe_elegir_uno(self):
        r = self.reservar(barbero=None)
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("Elige con qué barbero", str(r.data))
        self.assertFalse(Cita.objects.exists())

    def test_si_solo_un_barbero_hace_el_servicio_se_asigna_solo(self):
        self.carlos.servicios.set([self.barba])  # Carlos solo hace barba
        r = self.reservar(barbero=None)
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        self.assertEqual(r.data["barbero"], self.jean.id)

    def test_el_mismo_barbero_y_hora_no_se_reserva_dos_veces(self):
        self.reservar(barbero=self.jean)
        r = self.reservar(cliente=self.otro_cliente, barbero=self.jean)
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)

    def test_disponibilidad_por_barbero_y_de_cualquiera(self):
        self.reservar(barbero=self.jean)
        self.client.force_authenticate(self.otro_cliente)
        url = reverse("disponibilidad", kwargs={"slug": "equipo"})
        de_jean = self.client.get(url, {"fecha": str(self.lunes), "servicio": self.servicio.id, "barbero": self.jean.id})
        de_todos = self.client.get(url, {"fecha": str(self.lunes), "servicio": self.servicio.id})
        diez = time(10, 0)
        self.assertNotIn(diez, de_jean.data["horarios_disponibles"])
        self.assertIn(diez, de_todos.data["horarios_disponibles"])
        # La respuesta trae todos los turnos marcados, para dibujar los ocupados tachados.
        self.assertIn({"hora": diez, "disponible": False}, de_jean.data["turnos"])

    def test_barbero_que_no_hace_el_servicio(self):
        self.carlos.servicios.set([self.barba])
        r = self.reservar(barbero=self.carlos)
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        # Con "cualquiera", el corte solo puede caer con Jean.
        self.assertEqual(self.reservar().data["barbero"], self.jean.id)

    def test_horario_propio_del_barbero(self):
        # Carlos no trabaja los lunes; el local sí abre.
        for dia in range(7):
            HorarioDia.objects.create(
                barberia=self.barberia, barbero=self.carlos, dia_semana=dia, abierto=dia != 0,
                apertura=time(9, 30), cierre=time(19, 0),
            )
        self.assertEqual(self.reservar(barbero=self.carlos).status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(self.reservar(barbero=self.jean).status_code, status.HTTP_201_CREATED)

    def test_bloqueo_de_horas_y_de_dia_completo(self):
        Bloqueo.objects.create(
            barberia=self.barberia, barbero=self.jean, fecha=self.lunes,
            hora_inicio=time(10, 0), hora_fin=time(11, 0), motivo="Médico",
        )
        self.assertEqual(self.reservar(barbero=self.jean).status_code, status.HTTP_400_BAD_REQUEST)
        Bloqueo.objects.create(barberia=self.barberia, fecha=self.lunes, motivo="Feriado")  # todo el local
        self.assertEqual(self.reservar(barbero=self.carlos).status_code, status.HTTP_400_BAD_REQUEST)

    def test_barbero_dado_de_baja_no_aparece_para_reservar(self):
        self.carlos.activo = False
        self.carlos.save()
        self.assertEqual(self.reservar(barbero=self.carlos).status_code, status.HTTP_400_BAD_REQUEST)
        publico = self.client.get(reverse("barberia-detalle", kwargs={"slug": "equipo"}))
        self.assertEqual([b["nombre"] for b in publico.data["barberos"]], ["Jean"])

    def test_limite_de_reservas_sin_pagar(self):
        with self.settings(PAGOS_REALES_HABILITADOS=True):
            from unittest.mock import patch

            orden = {"id": "X", "links": [{"rel": "approve", "href": "http://pay"}]}
            with patch("citas.views.crear_orden", side_effect=lambda m, i: {**orden, "id": f"O{i}"}):
                for hora in ["09:30:00", "10:00:00", "10:30:00"]:
                    self.assertEqual(self.reservar(hora=hora).status_code, 201)
                self.assertEqual(self.reservar(hora="11:00:00").status_code, status.HTTP_400_BAD_REQUEST)

    def test_el_barbero_asignado_recibe_el_aviso(self):
        mail.outbox.clear()
        self.reservar(barbero=self.carlos)
        destinatarios = [d for m in mail.outbox for d in m.to]
        self.assertIn("carlos@example.com", destinatarios)
        self.assertIn(self.barberia.email_notificaciones, destinatarios)


class CancelacionTests(BaseEquipo):
    def test_cliente_no_puede_cancelar_muy_cerca_de_la_hora(self):
        cita_id = self.reservar().data["id"]
        # La cita pasa a ser dentro de 1 hora (la barbería exige 2 horas de anticipación).
        ahora = timezone.localtime() + timedelta(hours=1)
        Cita.objects.filter(pk=cita_id).update(fecha=ahora.date(), hora_inicio=ahora.time())
        r = self.client.post(reverse("cita-cancelar", kwargs={"pk": cita_id}))
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)

        # El equipo sí puede cancelarla (y se le avisa al cliente).
        mail.outbox.clear()
        self.client.force_authenticate(self.dueno)
        r = self.client.post(reverse("cita-cancelar", kwargs={"pk": cita_id}))
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertIn(["cliente@example.com"], [m.to for m in mail.outbox])

    def test_cliente_cancela_con_tiempo(self):
        cita_id = self.reservar().data["id"]
        r = self.client.post(reverse("cita-cancelar", kwargs={"pk": cita_id}))
        self.assertEqual(r.status_code, status.HTTP_200_OK)


class PermisosDelBarberoTests(BaseEquipo):
    def setUp(self):
        super().setUp()
        self.cita_jean = self.reservar(barbero=self.jean).data["id"]
        self.cita_carlos = self.reservar(cliente=self.otro_cliente, barbero=self.carlos).data["id"]
        self.client.force_authenticate(self.cuenta_carlos)

    def test_barbero_ve_solo_su_agenda(self):
        r = self.client.get(reverse("cita-semana"), {"desde": str(self.lunes), "hasta": str(self.lunes)})
        self.assertEqual([c["id"] for c in r.data], [self.cita_carlos])

    def test_barbero_gestiona_sus_citas_pero_no_las_de_otro(self):
        ok = self.client.post(reverse("cita-marcar-completada", kwargs={"pk": self.cita_carlos}))
        self.assertEqual(ok.status_code, status.HTTP_200_OK)
        ajena = self.client.post(reverse("cita-marcar-completada", kwargs={"pk": self.cita_jean}))
        self.assertEqual(ajena.status_code, status.HTTP_404_NOT_FOUND)

    def test_dueno_ve_la_agenda_de_todos_y_puede_filtrar(self):
        self.client.force_authenticate(self.dueno)
        url = reverse("cita-semana")
        todas = self.client.get(url, {"desde": str(self.lunes), "hasta": str(self.lunes)})
        self.assertEqual(len(todas.data), 2)
        solo = self.client.get(url, {"desde": str(self.lunes), "hasta": str(self.lunes), "barbero": self.carlos.id})
        self.assertEqual([c["id"] for c in solo.data], [self.cita_carlos])

    def test_barbero_no_puede_editar_servicios_ni_equipo_ni_ajustes(self):
        self.assertEqual(self.client.get(reverse("panel-servicio-list")).status_code, 200)
        r = self.client.post(reverse("panel-servicio-list"), {"nombre": "X", "precio": "1", "duracion_minutos": 10})
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)
        r = self.client.post(reverse("panel-barbero-list"), {"nombre": "Nuevo"})
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)
        r = self.client.patch(reverse("panel-ajustes"), {"tarifa_reserva": "0"})
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.get(reverse("panel-auditoria")).status_code, status.HTTP_403_FORBIDDEN)

    def test_barbero_cambia_solo_su_horario_y_sus_bloqueos(self):
        dias = [
            {"dia_semana": d, "abierto": d != 6, "apertura": "10:00", "cierre": "18:00"} for d in range(7)
        ]
        propio = self.client.put(reverse("panel-horario"), {"barbero": self.carlos.id, "dias": dias}, format="json")
        self.assertEqual(propio.status_code, status.HTTP_200_OK)
        ajeno = self.client.put(reverse("panel-horario"), {"barbero": self.jean.id, "dias": dias}, format="json")
        self.assertEqual(ajeno.status_code, status.HTTP_400_BAD_REQUEST)
        local = self.client.put(reverse("panel-horario"), {"dias": dias}, format="json")
        self.assertEqual(local.status_code, status.HTTP_400_BAD_REQUEST)

        # Un bloqueo que pide para Jean termina siendo suyo igual (no puede bloquear a otro).
        r = self.client.post(reverse("panel-bloqueo-list"), {
            "barbero": self.jean.id, "fecha": str(self.lunes + timedelta(days=7)),
        })
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        r = self.client.post(reverse("panel-bloqueo-list"), {"fecha": str(self.lunes + timedelta(days=7))})
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Bloqueo.objects.get(pk=r.data["id"]).barbero, self.carlos)

    def test_barbero_ve_solo_sus_clientes(self):
        r = self.client.get(reverse("panel-clientes"))
        self.assertEqual([c["email"] for c in r.data], ["otro@example.com"])

    def test_cliente_comun_no_entra_al_panel(self):
        self.client.force_authenticate(self.cliente)
        self.assertEqual(self.client.get(reverse("panel-resumen")).status_code, status.HTTP_403_FORBIDDEN)


class PanelDelDuenoTests(BaseEquipo):
    def setUp(self):
        super().setUp()
        self.client.force_authenticate(self.dueno)

    def test_resumen(self):
        cita_id = self.reservar(barbero=self.carlos).data["id"]
        Cita.objects.filter(pk=cita_id).update(estado=Cita.ESTADO_COMPLETADA, fecha=timezone.localdate())
        self.client.force_authenticate(self.dueno)
        r = self.client.get(reverse("panel-resumen"))
        self.assertEqual(r.data["yo"]["rol"], "propietario")
        self.assertEqual(r.data["numeros"]["completadas_mes"], 1)
        self.assertEqual(r.data["por_barbero"][0]["nombre"], "Carlos")

    def test_crud_de_servicios_queda_en_la_bitacora(self):
        url = reverse("panel-servicio-list")
        r = self.client.post(url, {"nombre": "Cejas", "precio": "2.00", "duracion_minutos": 15})
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        servicio = Servicio.objects.get(pk=r.data["id"])
        self.assertEqual(servicio.barberia, self.barberia)

        detalle = reverse("panel-servicio-detail", kwargs={"pk": servicio.pk})
        self.client.patch(detalle, {"precio": "2.50"})
        self.client.delete(detalle)
        servicio.refresh_from_db()
        self.assertFalse(servicio.activo)  # "borrar" desactiva, no pierde el historial
        acciones = list(RegistroAuditoria.objects.filter(barberia=self.barberia).values_list("accion", flat=True))
        for accion in ["servicio.creado", "servicio.editado", "servicio.desactivado"]:
            self.assertIn(accion, acciones)

    def test_validaciones_de_servicio(self):
        url = reverse("panel-servicio-list")
        self.assertEqual(self.client.post(url, {"nombre": "X", "precio": "-1", "duracion_minutos": 30}).status_code, 400)
        self.assertEqual(self.client.post(url, {"nombre": "X", "precio": "5", "duracion_minutos": 2}).status_code, 400)
        self.assertEqual(self.client.post(url, {"nombre": "   ", "precio": "5", "duracion_minutos": 30}).status_code, 400)

    def test_no_ve_ni_toca_servicios_de_otra_barberia(self):
        otra = crear_barberia(slug="otra")
        ajeno = Servicio.objects.create(barberia=otra, nombre="Ajeno", precio=Decimal("1"), duracion_minutos=30)
        lista = self.client.get(reverse("panel-servicio-list"))
        self.assertNotIn("Ajeno", [s["nombre"] for s in lista.data])
        r = self.client.patch(reverse("panel-servicio-detail", kwargs={"pk": ajeno.pk}), {"precio": "0"})
        self.assertEqual(r.status_code, status.HTTP_404_NOT_FOUND)
        r = self.client.post(reverse("panel-barbero-list"), {"nombre": "X", "servicios": [ajeno.pk]})
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)

    def test_invitar_barbero_nuevo_le_crea_cuenta_y_le_manda_codigo(self):
        mail.outbox.clear()
        r = self.client.post(reverse("panel-barbero-list"), {"nombre": "Luis", "email": "Luis@Example.com"})
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        cuenta = Usuario.objects.get(email="luis@example.com")
        self.assertEqual(cuenta.rol, Usuario.ROL_BARBERO)
        self.assertEqual(cuenta.barberia, self.barberia)
        self.assertFalse(cuenta.has_usable_password())  # el dueño nunca elige su contraseña
        self.assertTrue(CodigoRecuperacion.objects.filter(email="luis@example.com", usado=False).exists())
        self.assertIn(["luis@example.com"], [m.to for m in mail.outbox])

        # Con el código, Luis pone su contraseña y entra a su panel.
        codigo = CodigoRecuperacion.objects.get(email="luis@example.com", usado=False).codigo
        self.client.force_authenticate(None)
        r = self.client.post(reverse("recuperar_confirmar"), {
            "email": "luis@example.com", "codigo": codigo, "nueva_password": "MiClaveSegura-2026",
        })
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        login = self.client.post(reverse("token_obtain_pair"), {"email": "luis@example.com", "password": "MiClaveSegura-2026"})
        self.assertEqual(login.status_code, status.HTTP_200_OK)

    def test_no_se_puede_invitar_a_alguien_de_otra_barberia(self):
        otra = crear_barberia(slug="otra2")
        Usuario.objects.create_user(email="ajeno@example.com", password="x-Segura-123", rol=Usuario.ROL_BARBERO, barberia=otra)
        r = self.client.post(reverse("panel-barbero-list"), {"nombre": "Ajeno", "email": "ajeno@example.com"})
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(Barbero.objects.filter(barberia=self.barberia, nombre="Ajeno").exists())

    def test_dar_de_baja_quita_el_acceso_al_panel(self):
        r = self.client.delete(reverse("panel-barbero-detail", kwargs={"pk": self.carlos.pk}))
        self.assertEqual(r.status_code, status.HTTP_204_NO_CONTENT)
        self.cuenta_carlos.refresh_from_db()
        self.assertEqual(self.cuenta_carlos.rol, Usuario.ROL_CLIENTE)
        self.assertIsNone(self.cuenta_carlos.barberia)
        self.client.force_authenticate(self.cuenta_carlos)
        self.assertEqual(self.client.get(reverse("panel-resumen")).status_code, status.HTTP_403_FORBIDDEN)

    def test_no_se_da_de_baja_un_barbero_con_citas_pendientes(self):
        self.reservar(barbero=self.carlos)
        self.client.force_authenticate(self.dueno)
        r = self.client.delete(reverse("panel-barbero-detail", kwargs={"pk": self.carlos.pk}))
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)

    def test_horario_del_local_valida_datos(self):
        dias = [{"dia_semana": d, "abierto": True, "apertura": "18:00", "cierre": "09:00"} for d in range(7)]
        r = self.client.put(reverse("panel-horario"), {"dias": dias}, format="json")
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        dias = [{"dia_semana": d, "abierto": True, "apertura": "09:00", "cierre": "18:00"} for d in range(5)]
        r = self.client.put(reverse("panel-horario"), {"dias": dias}, format="json")
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)

    def test_bloqueo_avisa_citas_en_conflicto(self):
        self.reservar(barbero=self.jean)
        self.client.force_authenticate(self.dueno)
        r = self.client.post(reverse("panel-bloqueo-list"), {
            "barbero": self.jean.id, "fecha": str(self.lunes), "hora_inicio": "09:00", "hora_fin": "12:00",
        })
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        self.assertEqual(r.data["citas_en_conflicto"], 1)

    def test_ajustes_y_auditoria(self):
        r = self.client.patch(reverse("panel-ajustes"), {"horas_minimas_cancelacion": 4, "slug": "hackeado"})
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.barberia.refresh_from_db()
        self.assertEqual(self.barberia.horas_minimas_cancelacion, 4)
        self.assertEqual(self.barberia.slug, "equipo")  # el link no se puede cambiar desde aquí
        bitacora = self.client.get(reverse("panel-auditoria"))
        self.assertEqual(bitacora.data[0]["accion"], "barberia.ajustes")
