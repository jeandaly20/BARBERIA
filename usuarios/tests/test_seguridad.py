"""Controles de seguridad de cuentas y sesiones."""
from datetime import date, timedelta
from decimal import Decimal

from django.core.cache import cache
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from barberias.testing import crear_barberia
from citas.models import Cita, Servicio
from usuarios.models import CodigoRecuperacion, Usuario


class SesionesTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.usuario = Usuario.objects.create_user(email="ana@example.com", password="ClaveSegura-2026")

    def _login(self):
        r = self.client.post(reverse("token_obtain_pair"), {"email": "ana@example.com", "password": "ClaveSegura-2026"})
        return r.data

    def test_login_no_distingue_mayusculas_ni_espacios_en_el_correo(self):
        r = self.client.post(reverse("token_obtain_pair"), {"email": "  Ana@Example.com ", "password": "ClaveSegura-2026"})
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        r = self.client.post(reverse("token_obtain_pair"), {"email": "ANA@example.com", "password": "otra"})
        self.assertEqual(r.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_logout_anula_el_refresh_token(self):
        tokens = self._login()
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
        r = self.client.post(reverse("logout"), {"refresh": tokens["refresh"]})
        self.assertEqual(r.status_code, status.HTTP_204_NO_CONTENT)
        r = self.client.post(reverse("token_refresh"), {"refresh": tokens["refresh"]})
        self.assertEqual(r.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_no_se_puede_cerrar_la_sesion_de_otro(self):
        tokens_ana = self._login()
        otro = Usuario.objects.create_user(email="otro@example.com", password="ClaveSegura-2026")
        self.client.force_authenticate(otro)
        r = self.client.post(reverse("logout"), {"refresh": tokens_ana["refresh"]})
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)

    def test_el_refresh_token_se_rota_y_el_viejo_deja_de_servir(self):
        tokens = self._login()
        nuevo = self.client.post(reverse("token_refresh"), {"refresh": tokens["refresh"]})
        self.assertEqual(nuevo.status_code, status.HTTP_200_OK)
        self.assertIn("refresh", nuevo.data)
        repetido = self.client.post(reverse("token_refresh"), {"refresh": tokens["refresh"]})
        self.assertEqual(repetido.status_code, status.HTTP_401_UNAUTHORIZED)


class CodigoRecuperacionTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.usuario = Usuario.objects.create_user(email="ana@example.com", password="ClaveSegura-2026")

    def _pedir_codigo(self):
        self.client.post(reverse("recuperar_solicitar"), {"email": "ana@example.com"})
        return CodigoRecuperacion.objects.filter(email="ana@example.com", usado=False).latest("creado_en")

    def test_el_codigo_se_invalida_tras_5_intentos_fallidos(self):
        registro = self._pedir_codigo()
        incorrecto = "000000" if registro.codigo != "000000" else "111111"
        for _ in range(CodigoRecuperacion.MAX_INTENTOS):
            self.client.post(reverse("recuperar_confirmar"), {
                "email": "ana@example.com", "codigo": incorrecto, "nueva_password": "OtraClave-2026",
            })
        r = self.client.post(reverse("recuperar_confirmar"), {
            "email": "ana@example.com", "codigo": registro.codigo, "nueva_password": "OtraClave-2026",
        })
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.usuario.refresh_from_db()
        self.assertTrue(self.usuario.check_password("ClaveSegura-2026"))

    def test_un_codigo_nuevo_anula_el_anterior(self):
        viejo = self._pedir_codigo()
        nuevo = self._pedir_codigo()
        if viejo.codigo == nuevo.codigo:
            return  # coincidencia de 1 en un millón: nada que probar
        r = self.client.post(reverse("recuperar_confirmar"), {
            "email": "ana@example.com", "codigo": viejo.codigo, "nueva_password": "OtraClave-2026",
        })
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cambiar_la_contrasena_cierra_las_sesiones(self):
        tokens = self.client.post(reverse("token_obtain_pair"), {"email": "ana@example.com", "password": "ClaveSegura-2026"}).data
        registro = self._pedir_codigo()
        self.client.post(reverse("recuperar_confirmar"), {
            "email": "ana@example.com", "codigo": registro.codigo, "nueva_password": "OtraClave-2026",
        })
        r = self.client.post(reverse("token_refresh"), {"refresh": tokens["refresh"]})
        self.assertEqual(r.status_code, status.HTTP_401_UNAUTHORIZED)


class DatosPersonalesTests(APITestCase):
    def test_editar_perfil_no_permite_cambiar_rol_ni_email(self):
        u = Usuario.objects.create_user(email="ana@example.com", password="ClaveSegura-2026")
        self.client.force_authenticate(u)
        r = self.client.patch(reverse("mi_perfil"), {"nombre": "Ana", "rol": "propietario", "email": "x@x.com"})
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        u.refresh_from_db()
        self.assertEqual((u.nombre, u.rol, u.email), ("Ana", Usuario.ROL_CLIENTE, "ana@example.com"))

    def test_eliminar_cuenta_anonimiza_y_cancela_citas_futuras(self):
        barberia = crear_barberia()
        servicio = Servicio.objects.create(barberia=barberia, nombre="C", precio=Decimal("4"), duracion_minutos=30)
        u = Usuario.objects.create_user(email="ana@example.com", password="ClaveSegura-2026", nombre="Ana", telefono="099")
        manana = date.today() + timedelta(days=1)
        cita = Cita.objects.create(
            barberia=barberia, barbero=barberia.barberos.first(), cliente=u, servicio=servicio,
            fecha=manana, hora_inicio="10:00", hora_fin="10:30", duracion_total_minutos=30,
            subtotal=Decimal("4"), tarifa_reserva=Decimal("1"), precio_total=Decimal("5"),
            monto_a_pagar_online=Decimal("2.5"), estado=Cita.ESTADO_CONFIRMADA,
        )
        self.client.force_authenticate(u)
        r = self.client.delete(reverse("mi_perfil"))
        self.assertEqual(r.status_code, status.HTTP_204_NO_CONTENT)
        u.refresh_from_db()
        cita.refresh_from_db()
        self.assertFalse(u.is_active)
        self.assertNotIn("ana", u.email)
        self.assertEqual((u.nombre, u.telefono), ("Cliente eliminado", ""))
        self.assertEqual(cita.estado, Cita.ESTADO_CANCELADA)

    def test_el_dueno_no_puede_borrar_su_cuenta_por_la_api(self):
        barberia = crear_barberia()
        dueno = Usuario.objects.create_user(
            email="d@example.com", password="ClaveSegura-2026", rol=Usuario.ROL_PROPIETARIO, barberia=barberia
        )
        self.client.force_authenticate(dueno)
        self.assertEqual(self.client.delete(reverse("mi_perfil")).status_code, status.HTTP_400_BAD_REQUEST)

    def test_codigo_de_recuperacion_usa_generador_seguro(self):
        import inspect

        from barberias import equipo

        self.assertIn("secrets", inspect.getsource(equipo.generar_codigo))
