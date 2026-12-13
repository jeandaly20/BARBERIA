"""Pruebas de la versión multi-barbería: cada barbería tiene sus propios servicios, horario,
tarifa y citas, y un dueño nunca puede ver ni tocar lo de otra barbería."""
import threading
from datetime import date, time, timedelta
from decimal import Decimal

from django.db import IntegrityError, connection, transaction
from django.test import TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient, APITestCase

from barberias.models import HorarioDia
from barberias.testing import crear_barberia
from citas.models import Cita, Extra, Servicio
from usuarios.models import Usuario


def _proximo_dia_semana(weekday: int) -> date:
    hoy = date.today()
    return hoy + timedelta(days=((weekday - hoy.weekday()) % 7) or 7)


def _datos_cita(barberia, servicio, cliente, fecha, inicio=time(10, 0), estado=Cita.ESTADO_CONFIRMADA):
    return dict(
        barberia=barberia, barbero=barberia.barberos.first(), cliente=cliente,
        servicio=servicio, fecha=fecha,
        hora_inicio=inicio, hora_fin=time(inicio.hour, inicio.minute + 30),
        duracion_total_minutos=30, subtotal=Decimal("4"), tarifa_reserva=Decimal("1"),
        precio_total=Decimal("5"), monto_a_pagar_online=Decimal("2.5"), estado=estado,
    )


@override_settings(PAGOS_REALES_HABILITADOS=False)
class MultiBarberiaTestsBase(APITestCase):
    def setUp(self):
        self.barberia_a = crear_barberia(slug="barberia-a")
        self.barberia_b = crear_barberia(slug="barberia-b")
        self.servicio_a = Servicio.objects.create(
            barberia=self.barberia_a, nombre="Corte A", precio=Decimal("4.00"), duracion_minutos=30
        )
        self.servicio_b = Servicio.objects.create(
            barberia=self.barberia_b, nombre="Corte B", precio=Decimal("6.00"), duracion_minutos=30
        )
        self.cliente = Usuario.objects.create_user(email="cliente@example.com", password="claveSegura123")
        self.dueno_a = Usuario.objects.create_user(
            email="dueno-a@example.com", password="claveSegura123",
            rol=Usuario.ROL_PROPIETARIO, barberia=self.barberia_a,
        )
        self.lunes = _proximo_dia_semana(0)
        self.client.force_authenticate(self.cliente)

    def _reservar(self, servicio, **extra):
        datos = {"servicio": servicio.id, "fecha": str(self.lunes), "hora_inicio": "10:00:00"}
        datos.update(extra)
        return self.client.post(reverse("cita-list"), datos)


class CatalogoPublicoTests(MultiBarberiaTestsBase):
    def test_cada_barberia_muestra_solo_sus_servicios(self):
        respuesta = self.client.get(reverse("servicio-list", kwargs={"slug": "barberia-a"}))
        self.assertEqual([s["nombre"] for s in respuesta.data], ["Corte A"])

    def test_detalle_publico_trae_horario_y_tarifa_pero_no_el_correo_del_dueno(self):
        self.client.force_authenticate(None)
        respuesta = self.client.get(reverse("barberia-detalle", kwargs={"slug": "barberia-a"}))

        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)
        self.assertEqual(len(respuesta.data["horario"]), 7)
        self.assertEqual(respuesta.data["tarifa_reserva"], "1.00")
        self.assertNotIn("email_notificaciones", respuesta.data)

    def test_barberia_inactiva_no_aparece(self):
        self.barberia_a.activa = False
        self.barberia_a.save()
        respuesta = self.client.get(reverse("servicio-list", kwargs={"slug": "barberia-a"}))
        self.assertEqual(respuesta.status_code, status.HTTP_404_NOT_FOUND)


class ReservasPorBarberiaTests(MultiBarberiaTestsBase):
    def test_la_misma_hora_se_puede_reservar_en_dos_barberias_distintas(self):
        self.assertEqual(self._reservar(self.servicio_a).status_code, status.HTTP_201_CREATED)
        self.assertEqual(self._reservar(self.servicio_b).status_code, status.HTTP_201_CREATED)
        self.assertEqual(
            set(Cita.objects.values_list("barberia__slug", flat=True)), {"barberia-a", "barberia-b"}
        )

    def test_rechaza_extras_de_otra_barberia(self):
        extra_b = Extra.objects.create(
            barberia=self.barberia_b, nombre="Barba B", precio=Decimal("1"), duracion_minutos=10
        )
        respuesta = self._reservar(self.servicio_a, extras=[extra_b.id])
        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)

    def test_barberia_inactiva_no_acepta_reservas(self):
        self.barberia_a.activa = False
        self.barberia_a.save()
        self.assertEqual(self._reservar(self.servicio_a).status_code, status.HTTP_400_BAD_REQUEST)

    def test_usa_la_tarifa_de_reserva_de_cada_barberia(self):
        self.barberia_b.tarifa_reserva = Decimal("2.00")
        self.barberia_b.save()
        respuesta = self._reservar(self.servicio_b)
        self.assertEqual(respuesta.data["precio_total"], "8.00")

    def test_respeta_el_horario_configurado(self):
        # La barbería A decide no abrir los lunes.
        HorarioDia.objects.filter(barberia=self.barberia_a, dia_semana=0).update(abierto=False)

        disponibilidad = self.client.get(
            reverse("disponibilidad", kwargs={"slug": "barberia-a"}),
            {"fecha": str(self.lunes), "servicio": self.servicio_a.id},
        )
        self.assertEqual(disponibilidad.data["horarios_disponibles"], [])
        self.assertEqual(self._reservar(self.servicio_a).status_code, status.HTTP_400_BAD_REQUEST)
        # La B sigue abierta los lunes.
        self.assertEqual(self._reservar(self.servicio_b).status_code, status.HTTP_201_CREATED)

    def test_sin_almuerzo_configurado_se_puede_reservar_al_mediodia(self):
        HorarioDia.objects.filter(barberia=self.barberia_a).update(almuerzo_inicio=None, almuerzo_fin=None)
        # Con turnos de 30 min desde las 9:30, 12:30 es un turno válido.
        respuesta = self._reservar(self.servicio_a, hora_inicio="12:30:00")
        self.assertEqual(respuesta.status_code, status.HTTP_201_CREATED)

    def test_disponibilidad_rechaza_servicio_de_otra_barberia(self):
        respuesta = self.client.get(
            reverse("disponibilidad", kwargs={"slug": "barberia-a"}),
            {"fecha": str(self.lunes), "servicio": self.servicio_b.id},
        )
        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)

    def test_no_se_puede_cancelar_una_cita_completada(self):
        cita_id = self._reservar(self.servicio_a).data["id"]
        Cita.objects.filter(pk=cita_id).update(estado=Cita.ESTADO_COMPLETADA)
        respuesta = self.client.post(reverse("cita-cancelar", kwargs={"pk": cita_id}))
        self.assertEqual(respuesta.status_code, status.HTTP_400_BAD_REQUEST)


class AislamientoEntreDuenosTests(MultiBarberiaTestsBase):
    def setUp(self):
        super().setUp()
        self.cita_a = self._reservar(self.servicio_a).data["id"]
        self.cita_b = self._reservar(self.servicio_b).data["id"]
        self.client.force_authenticate(self.dueno_a)

    def test_semana_solo_trae_las_citas_de_su_barberia(self):
        respuesta = self.client.get(
            reverse("cita-semana"), {"desde": str(self.lunes), "hasta": str(self.lunes)}
        )
        self.assertEqual([c["id"] for c in respuesta.data], [self.cita_a])

    def test_no_puede_ver_ni_gestionar_citas_de_otra_barberia(self):
        self.assertEqual(
            self.client.get(reverse("cita-detail", kwargs={"pk": self.cita_b})).status_code,
            status.HTTP_404_NOT_FOUND,
        )
        respuesta = self.client.post(reverse("cita-marcar-completada", kwargs={"pk": self.cita_b}))
        self.assertEqual(respuesta.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(Cita.objects.get(pk=self.cita_b).estado, Cita.ESTADO_CONFIRMADA)

    def test_si_gestiona_las_de_su_barberia(self):
        respuesta = self.client.post(reverse("cita-marcar-completada", kwargs={"pk": self.cita_a}))
        self.assertEqual(respuesta.status_code, status.HTTP_200_OK)

    def test_propietario_sin_barberia_no_tiene_acceso_de_dueno(self):
        huerfano = Usuario.objects.create_user(
            email="sin-barberia@example.com", password="claveSegura123", rol=Usuario.ROL_PROPIETARIO
        )
        self.client.force_authenticate(huerfano)
        respuesta = self.client.get(
            reverse("cita-semana"), {"desde": str(self.lunes), "hasta": str(self.lunes)}
        )
        self.assertEqual(respuesta.status_code, status.HTTP_403_FORBIDDEN)

    def test_el_aviso_de_nueva_cita_va_al_correo_de_esa_barberia(self):
        from django.core import mail

        mail.outbox.clear()
        self.client.force_authenticate(self.cliente)
        self._reservar(self.servicio_b, hora_inicio="11:00:00")
        destinatarios = [m.to for m in mail.outbox]
        self.assertIn([self.barberia_b.email_notificaciones], destinatarios)
        self.assertNotIn([self.barberia_a.email_notificaciones], destinatarios)


class RestriccionUnicaTests(TestCase):
    def test_la_base_de_datos_impide_dos_citas_activas_a_la_misma_hora(self):
        barberia = crear_barberia()
        servicio = Servicio.objects.create(
            barberia=barberia, nombre="Corte", precio=Decimal("4"), duracion_minutos=30
        )
        cliente = Usuario.objects.create_user(email="c@example.com", password="claveSegura123")
        lunes = _proximo_dia_semana(0)
        Cita.objects.create(**_datos_cita(barberia, servicio, cliente, lunes))

        with self.assertRaises(IntegrityError), transaction.atomic():
            Cita.objects.create(**_datos_cita(barberia, servicio, cliente, lunes))

        # Una cancelada no ocupa el horario: sí se puede volver a reservar.
        Cita.objects.update(estado=Cita.ESTADO_CANCELADA)
        Cita.objects.create(**_datos_cita(barberia, servicio, cliente, lunes))


@override_settings(PAGOS_REALES_HABILITADOS=False)
class ReservasSimultaneasTests(TransactionTestCase):
    """Dos clientes reservan horarios que se pisan EXACTAMENTE al mismo tiempo: solo una de las
    dos reservas puede quedar (antes de este cambio podían quedar las dos)."""

    def test_solo_una_reserva_gana(self):
        barberia = crear_barberia()
        # Horarios que se pisan con distinta hora de inicio (9:30–10:30 y 10:00–10:30): esto no
        # lo frena la restricción única, solo el bloqueo por barbería.
        largo = Servicio.objects.create(
            barberia=barberia, nombre="Corte + barba", precio=Decimal("8"), duracion_minutos=60
        )
        corto = Servicio.objects.create(
            barberia=barberia, nombre="Corte", precio=Decimal("4"), duracion_minutos=30
        )
        clientes = [
            Usuario.objects.create_user(email=f"c{i}@example.com", password="claveSegura123")
            for i in range(2)
        ]
        lunes = _proximo_dia_semana(0)
        barrera = threading.Barrier(2)
        codigos = []

        def reservar(cliente, servicio, hora):
            try:
                api = APIClient()
                api.force_authenticate(cliente)
                barrera.wait()
                respuesta = api.post(reverse("cita-list"), {
                    "servicio": servicio.id, "fecha": str(lunes), "hora_inicio": hora,
                })
                codigos.append(respuesta.status_code)
            finally:
                connection.close()

        hilos = [
            threading.Thread(target=reservar, args=(clientes[0], largo, "09:30:00")),
            threading.Thread(target=reservar, args=(clientes[1], corto, "10:00:00")),
        ]
        for h in hilos:
            h.start()
        for h in hilos:
            h.join()

        self.assertEqual(sorted(codigos), [201, 400])
        self.assertEqual(Cita.objects.filter(barberia=barberia).count(), 1)


@override_settings(STORAGES={
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
})
class FrontendPorBarberiaTests(TestCase):
    def setUp(self):
        self.barberia = crear_barberia(slug="la-navaja", nombre="La Navaja")

    def test_cada_barberia_tiene_su_link_con_su_nombre(self):
        respuesta = self.client.get("/b/la-navaja/servicios/")
        self.assertEqual(respuesta.status_code, 200)
        self.assertContains(respuesta, "La Navaja")
        self.assertContains(respuesta, 'id="barberia-data"')

    def test_panel_y_legal_cargan(self):
        self.assertEqual(self.client.get("/panel/").status_code, 200)
        self.assertContains(self.client.get("/legal/"), "política de privacidad")

    def test_paginas_con_cabeceras_de_seguridad(self):
        respuesta = self.client.get("/b/la-navaja/servicios/")
        self.assertEqual(respuesta["X-Frame-Options"], "DENY")
        self.assertEqual(respuesta["X-Content-Type-Options"], "nosniff")

    def test_slug_inexistente_da_404(self):
        self.assertEqual(self.client.get("/b/no-existe/servicios/").status_code, 404)

    @override_settings(BARBERIA_POR_DEFECTO="la-navaja")
    def test_links_viejos_redirigen_a_la_barberia_por_defecto(self):
        respuesta = self.client.get("/app/servicios/")
        self.assertRedirects(respuesta, "/b/la-navaja/servicios/")
