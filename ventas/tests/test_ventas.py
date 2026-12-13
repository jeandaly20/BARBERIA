"""Productos, caja, reportes y marca (logo/portada/color) del panel."""
from datetime import timedelta
from decimal import Decimal

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from barberias.models import Barbero, Imagen, RegistroAuditoria
from barberias.testing import crear_barberia
from citas.models import Cita, Servicio
from usuarios.models import Usuario
from ventas.models import Producto, Venta

# PNG válido de 1×1 píxel.
PNG_1x1 = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89"
    b"\x00\x00\x00\rIDATx\x9cc\xf8\x0f\x00\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82"
)


class BaseNegocio(APITestCase):
    def setUp(self):
        self.barberia = crear_barberia(slug="negocio", barberos=0)
        self.dueno = Usuario.objects.create_user(
            email="dueno@example.com", password="claveSegura123", nombre="Jean",
            rol=Usuario.ROL_PROPIETARIO, barberia=self.barberia,
        )
        self.cuenta_carlos = Usuario.objects.create_user(
            email="carlos@example.com", password="claveSegura123", nombre="Carlos",
            rol=Usuario.ROL_BARBERO, barberia=self.barberia,
        )
        self.jean = Barbero.objects.create(barberia=self.barberia, nombre="Jean", usuario=self.dueno)
        self.carlos = Barbero.objects.create(barberia=self.barberia, nombre="Carlos", usuario=self.cuenta_carlos, orden=1)
        self.servicio = Servicio.objects.create(
            barberia=self.barberia, nombre="Corte", precio=Decimal("5.00"), duracion_minutos=30
        )
        self.cera = Producto.objects.create(
            barberia=self.barberia, nombre="Cera", precio=Decimal("8.00"), costo=Decimal("4.50"), stock=3
        )

    def vender(self, usuario, items, **extra):
        self.client.force_authenticate(usuario)
        return self.client.post(reverse("panel-venta-list"), {"items": items, **extra}, format="json")


class ProductosTests(BaseNegocio):
    def test_el_dueno_crea_productos_y_el_barbero_solo_los_ve_sin_costo(self):
        self.client.force_authenticate(self.dueno)
        r = self.client.post(reverse("panel-producto-list"), {"nombre": "Pomada", "precio": "9.00", "costo": "5", "stock": 4})
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)

        self.client.force_authenticate(self.cuenta_carlos)
        lista = self.client.get(reverse("panel-producto-list"))
        self.assertEqual(lista.status_code, status.HTTP_200_OK)
        self.assertEqual(len(lista.data), 2)
        self.assertNotIn("costo", lista.data[0])
        r = self.client.post(reverse("panel-producto-list"), {"nombre": "X", "precio": "1", "stock": 1})
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)

    def test_no_se_ven_productos_de_otra_barberia(self):
        otra = crear_barberia(slug="otra")
        Producto.objects.create(barberia=otra, nombre="Ajeno", precio=Decimal("1"), stock=1)
        self.client.force_authenticate(self.dueno)
        nombres = [p["nombre"] for p in self.client.get(reverse("panel-producto-list")).data]
        self.assertEqual(nombres, ["Cera"])

    def test_subir_foto_de_producto(self):
        self.client.force_authenticate(self.dueno)
        r = self.client.post(
            reverse("panel-producto-imagen", args=[self.cera.id]),
            {"imagen": SimpleUploadedFile("c.png", PNG_1x1, content_type="image/png")}, format="multipart",
        )
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertTrue(r.data["imagen_url"].startswith("/media/i/"))


class VentasTests(BaseNegocio):
    def test_vender_descuenta_stock_y_calcula_el_total(self):
        r = self.vender(self.dueno, [
            {"tipo": "producto", "producto": self.cera.id, "cantidad": 2},
            {"tipo": "servicio", "servicio": self.servicio.id, "precio_unitario": "7.00"},
            {"tipo": "otro", "descripcion": "Propina", "precio_unitario": "1.50"},
        ], metodo_pago="transferencia")
        self.assertEqual(r.status_code, status.HTTP_201_CREATED, r.data)
        self.assertEqual(r.data["total"], "24.50")
        self.cera.refresh_from_db()
        self.assertEqual(self.cera.stock, 1)
        venta = Venta.objects.get()
        self.assertEqual(venta.costo_total, Decimal("9.00"))
        self.assertEqual(venta.barbero, self.jean)

    def test_no_se_puede_vender_mas_de_lo_que_hay(self):
        r = self.vender(self.dueno, [{"tipo": "producto", "producto": self.cera.id, "cantidad": 4}])
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("solo quedan 3", str(r.data))
        # Repartido en dos líneas tampoco.
        r = self.vender(self.dueno, [
            {"tipo": "producto", "producto": self.cera.id, "cantidad": 2},
            {"tipo": "producto", "producto": self.cera.id, "cantidad": 2},
        ])
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.cera.refresh_from_db()
        self.assertEqual(self.cera.stock, 3)
        self.assertFalse(Venta.objects.exists())

    def test_no_se_pueden_vender_productos_de_otra_barberia(self):
        otra = crear_barberia(slug="otra")
        ajeno = Producto.objects.create(barberia=otra, nombre="Ajeno", precio=Decimal("1"), stock=5)
        r = self.vender(self.dueno, [{"tipo": "producto", "producto": ajeno.id}])
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)

    def test_el_barbero_vende_siempre_a_su_nombre_y_solo_ve_lo_suyo(self):
        self.vender(self.dueno, [{"tipo": "producto", "producto": self.cera.id}])
        r = self.vender(self.cuenta_carlos, [{"tipo": "producto", "producto": self.cera.id}], barbero=self.jean.id)
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        self.assertEqual(r.data["barbero"], self.carlos.id)
        lista = self.client.get(reverse("panel-venta-list"))
        self.assertEqual(len(lista.data), 1)

    def test_solo_el_dueno_anula_y_el_stock_vuelve(self):
        venta_id = self.vender(self.cuenta_carlos, [{"tipo": "producto", "producto": self.cera.id, "cantidad": 2}]).data["id"]
        r = self.client.post(reverse("panel-venta-anular", args=[venta_id]), {"motivo": "x"})
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)

        self.client.force_authenticate(self.dueno)
        r = self.client.post(reverse("panel-venta-anular", args=[venta_id]), {"motivo": "Se equivocó"})
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertTrue(r.data["anulada"])
        self.cera.refresh_from_db()
        self.assertEqual(self.cera.stock, 3)
        r = self.client.post(reverse("panel-venta-anular", args=[venta_id]), {"motivo": "otra vez"})
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertTrue(RegistroAuditoria.objects.filter(accion="venta.anulada").exists())

    def test_un_cliente_no_entra_a_la_caja(self):
        cliente = Usuario.objects.create_user(email="c@example.com", password="claveSegura123")
        r = self.vender(cliente, [{"tipo": "producto", "producto": self.cera.id}])
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)


class ReportesTests(BaseNegocio):
    def test_suma_citas_atendidas_y_ventas_sin_las_anuladas(self):
        hoy = timezone.localdate()
        cliente = Usuario.objects.create_user(email="c@example.com", password="claveSegura123")
        Cita.objects.create(
            barberia=self.barberia, barbero=self.carlos, cliente=cliente, servicio=self.servicio,
            fecha=hoy, hora_inicio="10:00", hora_fin="10:30", duracion_total_minutos=30,
            subtotal=Decimal("5"), tarifa_reserva=Decimal("1"), precio_total=Decimal("6"),
            monto_a_pagar_online=Decimal("3"), estado=Cita.ESTADO_COMPLETADA,
        )
        self.vender(self.dueno, [{"tipo": "producto", "producto": self.cera.id}])
        anulada = self.vender(self.dueno, [{"tipo": "producto", "producto": self.cera.id}]).data["id"]
        self.client.post(reverse("panel-venta-anular", args=[anulada]), {})

        r = self.client.get(reverse("panel-reportes"), {"desde": hoy - timedelta(days=6), "hasta": hoy})
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        t = r.data["totales"]
        self.assertEqual((t["ingresos_citas"], t["ventas_productos"], t["total"]), ("6.00", "8.00", "14.00"))
        self.assertEqual(t["ganancia_productos"], "3.50")
        self.assertEqual(len(r.data["serie"]), 7)
        self.assertEqual(r.data["top_productos"][0]["cantidad"], 1)

        # Carlos solo ve lo suyo: su cita, no la venta de Jean.
        self.client.force_authenticate(self.cuenta_carlos)
        t = self.client.get(reverse("panel-reportes")).data["totales"]
        self.assertEqual((t["ingresos_citas"], t["ventas_productos"]), ("6.00", "0.00"))

    def test_rango_invalido(self):
        self.client.force_authenticate(self.dueno)
        r = self.client.get(reverse("panel-reportes"), {"desde": "2026-02-01", "hasta": "2026-01-01"})
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)


@override_settings(STORAGES={
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
})
class MarcaTests(BaseNegocio):
    def subir(self, usuario, contenido, campo="logo", nombre="logo.png"):
        self.client.force_authenticate(usuario)
        return self.client.post(
            reverse("panel-marca-imagen", args=[campo]),
            {"imagen": SimpleUploadedFile(nombre, contenido, content_type="image/png")}, format="multipart",
        )

    def test_subir_logo_y_verlo_con_cabeceras_seguras(self):
        r = self.subir(self.dueno, PNG_1x1)
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        foto = self.client.get(r.data["url"])
        self.assertEqual(foto.status_code, 200)
        self.assertEqual(foto["Content-Type"], "image/png")
        self.assertEqual(foto["X-Content-Type-Options"], "nosniff")
        self.assertIn("sandbox", foto["Content-Security-Policy"])

    def test_cambiar_el_logo_borra_el_anterior(self):
        self.subir(self.dueno, PNG_1x1)
        self.subir(self.dueno, PNG_1x1)
        self.assertEqual(Imagen.objects.count(), 1)

    def test_rechaza_archivos_que_no_son_fotos_aunque_digan_png(self):
        r = self.subir(self.dueno, b"<html><script>alert(1)</script></html>", nombre="truco.png")
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(Imagen.objects.exists())

    def test_solo_el_dueno_cambia_la_marca(self):
        self.assertEqual(self.subir(self.cuenta_carlos, PNG_1x1).status_code, status.HTTP_403_FORBIDDEN)
        self.client.force_authenticate(self.cuenta_carlos)
        r = self.client.patch(reverse("panel-ajustes"), {"tema": "azul"}, format="json")
        self.assertEqual(r.status_code, status.HTTP_403_FORBIDDEN)

    def test_tema_y_nombre_se_reflejan_en_la_pagina_publica(self):
        self.client.force_authenticate(self.dueno)
        r = self.client.patch(reverse("panel-ajustes"), {"tema": "inventado"}, format="json")
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        r = self.client.patch(
            reverse("panel-ajustes"), {"tema": "azul", "nombre": "Barbería Azul", "eslogan": "Cortes con flow"}, format="json"
        )
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        pagina = self.client.get(f"/b/{self.barberia.slug}/servicios/").content.decode()
        self.assertIn("--c-primary-container:37 99 235", pagina)
        self.assertIn("Barbería Azul", pagina)
        self.assertIn("Cortes con flow", pagina)

    def test_la_pagina_publica_muestra_productos_sin_costo(self):
        datos = self.client.get(f"/b/{self.barberia.slug}/servicios/").context["barberia_data"]
        self.assertEqual(datos["productos"][0]["nombre"], "Cera")
        self.assertNotIn("costo", datos["productos"][0])

    def test_el_barbero_cambia_el_nombre_que_ven_los_clientes(self):
        self.client.force_authenticate(self.cuenta_carlos)
        r = self.client.patch(reverse("panel-mi-cuenta"), {"nombre_barbero": "Carlitos Fade", "telefono": "0991"}, format="json")
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.carlos.refresh_from_db()
        self.assertEqual(self.carlos.nombre, "Carlitos Fade")
        r = self.client.patch(reverse("panel-mi-cuenta"), {"nombre_barbero": "  "}, format="json")
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
