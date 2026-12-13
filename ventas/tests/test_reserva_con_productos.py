"""El cliente agrega productos al reservar; portafolio de trabajos y redes sociales."""
from decimal import Decimal

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse
from rest_framework import status

from barberias.models import TrabajoFoto
from barberias.tests.test_barberos_y_panel import BaseEquipo
from citas.models import Cita
from ventas.models import Producto, Venta
from ventas.tests.test_ventas import PNG_1x1

ESTATICOS_SIMPLES = override_settings(STORAGES={
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
})


class ReservaConProductosTests(BaseEquipo):
    def setUp(self):
        super().setUp()
        self.cera = Producto.objects.create(
            barberia=self.barberia, nombre="Cera", precio=Decimal("8.00"), costo=Decimal("4.00"), stock=3
        )

    def reservar_con(self, productos, **extra):
        self.client.force_authenticate(extra.pop("cliente", self.cliente))
        datos = {
            "servicio": self.servicio.id, "barbero": self.jean.id, "fecha": str(self.lunes),
            "hora_inicio": extra.pop("hora", "10:00:00"), "productos": productos,
        }
        return self.client.post(reverse("cita-list"), datos, format="json")

    def test_los_productos_se_suman_al_total_y_al_confirmar_bajan_del_stock(self):
        r = self.reservar_con([{"producto": self.cera.id, "cantidad": 2}])
        self.assertEqual(r.status_code, status.HTTP_201_CREATED, r.data)
        # Corte $5 + reserva $1 + 2 ceras $16
        self.assertEqual(r.data["precio_total"], "22.00")
        self.assertEqual(r.data["total_productos"], "16.00")
        self.assertEqual(r.data["productos_detalle"][0]["cantidad"], 2)

        # En modo de prueba la cita se confirma al instante: la venta le llega al dueño.
        venta = Venta.objects.get()
        self.assertEqual((venta.metodo_pago, venta.total, venta.barbero), (Venta.METODO_APP, Decimal("16.00"), self.jean))
        self.cera.refresh_from_db()
        self.assertEqual(self.cera.stock, 1)

    def test_los_reportes_no_cuentan_dos_veces_los_productos(self):
        cita_id = self.reservar_con([{"producto": self.cera.id, "cantidad": 1}]).data["id"]
        Cita.objects.filter(pk=cita_id).update(estado=Cita.ESTADO_COMPLETADA, fecha=self.lunes)
        self.client.force_authenticate(self.dueno)
        t = self.client.get(reverse("panel-reportes"), {"desde": str(self.lunes), "hasta": str(self.lunes)}).data["totales"]
        self.assertEqual(t["ingresos_citas"], "6.00")  # corte + reserva, sin la cera

    def test_cancelar_la_cita_anula_la_venta_y_devuelve_el_stock(self):
        cita_id = self.reservar_con([{"producto": self.cera.id, "cantidad": 2}]).data["id"]
        r = self.client.post(reverse("cita-cancelar", kwargs={"pk": cita_id}))
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertTrue(Venta.objects.get().anulada)
        self.cera.refresh_from_db()
        self.assertEqual(self.cera.stock, 3)

    def test_no_se_reserva_mas_de_lo_que_hay(self):
        r = self.reservar_con([{"producto": self.cera.id, "cantidad": 4}])
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("solo quedan 3", str(r.data))
        self.assertFalse(Cita.objects.exists())

    def test_productos_ocultos_o_de_otra_barberia_no_se_pueden_comprar(self):
        oculto = Producto.objects.create(
            barberia=self.barberia, nombre="Interno", precio=Decimal("1"), stock=5, visible_para_clientes=False
        )
        self.assertEqual(self.reservar_con([{"producto": oculto.id}]).status_code, status.HTTP_400_BAD_REQUEST)
        from barberias.testing import crear_barberia

        ajeno = Producto.objects.create(barberia=crear_barberia(slug="otra"), nombre="X", precio=Decimal("1"), stock=5)
        self.assertEqual(self.reservar_con([{"producto": ajeno.id}]).status_code, status.HTTP_400_BAD_REQUEST)

    def test_cantidad_invalida(self):
        r = self.reservar_con([{"producto": self.cera.id, "cantidad": 0}])
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)

    def test_el_aviso_al_equipo_menciona_los_productos(self):
        from django.core import mail

        mail.outbox.clear()
        self.reservar_con([{"producto": self.cera.id, "cantidad": 1}])
        self.assertTrue(any("También compró: 1 × Cera" in m.body for m in mail.outbox))


@ESTATICOS_SIMPLES
class TrabajosYRedesTests(BaseEquipo):
    def subir_trabajo(self, usuario, **datos):
        self.client.force_authenticate(usuario)
        return self.client.post(
            reverse("panel-trabajo-list"),
            {"imagen": SimpleUploadedFile("t.png", PNG_1x1, content_type="image/png"), **datos},
            format="multipart",
        )

    def test_el_barbero_sube_sus_trabajos_y_salen_en_su_perfil_publico(self):
        r = self.subir_trabajo(self.cuenta_carlos, descripcion="Mid fade", barbero=self.jean.id)
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        self.assertEqual(r.data["barbero"], self.carlos.id)  # siempre a su nombre

        datos = self.client.get(f"/b/{self.barberia.slug}/servicios/").context["barberia_data"]
        carlos = next(b for b in datos["barberos"] if b["id"] == self.carlos.id)
        self.assertEqual(carlos["trabajos"][0]["descripcion"], "Mid fade")
        self.assertEqual(datos["galeria"][0]["barbero"], "Carlos")

    def test_el_dueno_sube_referencias_del_local(self):
        r = self.subir_trabajo(self.dueno, descripcion="Tendencia: burst fade", barbero="")
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        self.assertIsNone(TrabajoFoto.objects.get().barbero)

    def test_un_barbero_no_borra_fotos_de_otro(self):
        foto_id = self.subir_trabajo(self.dueno, barbero=self.jean.id).data["id"]
        self.client.force_authenticate(self.cuenta_carlos)
        r = self.client.delete(reverse("panel-trabajo-detail", args=[foto_id]))
        self.assertEqual(r.status_code, status.HTTP_404_NOT_FOUND)
        self.client.force_authenticate(self.dueno)
        self.assertEqual(self.client.delete(reverse("panel-trabajo-detail", args=[foto_id])).status_code, 204)

    def test_rechaza_archivos_que_no_son_fotos(self):
        self.client.force_authenticate(self.cuenta_carlos)
        r = self.client.post(
            reverse("panel-trabajo-list"),
            {"imagen": SimpleUploadedFile("x.png", b"<svg onload=alert(1)>", content_type="image/png")},
            format="multipart",
        )
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)

    def test_redes_se_guardan_como_usuario_aunque_peguen_el_link(self):
        self.client.force_authenticate(self.cuenta_carlos)
        r = self.client.patch(reverse("panel-mi-cuenta"), {
            "instagram": "https://www.instagram.com/carlos.fade/?hl=es", "tiktok": "@carlosfade",
            "especialidad": "Fades",
        }, format="json")
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)
        self.carlos.refresh_from_db()
        self.assertEqual((self.carlos.instagram, self.carlos.tiktok, self.carlos.especialidad), ("carlos.fade", "carlosfade", "Fades"))

    def test_redes_con_caracteres_raros_se_rechazan(self):
        self.client.force_authenticate(self.dueno)
        r = self.client.patch(reverse("panel-ajustes"), {"instagram": '"><script>alert(1)</script>'}, format="json")
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)

    def test_el_barbero_cambia_su_foto_pero_no_la_de_otro(self):
        self.client.force_authenticate(self.cuenta_carlos)
        foto = lambda: SimpleUploadedFile("f.png", PNG_1x1, content_type="image/png")  # noqa: E731
        r = self.client.post(reverse("panel-barbero-foto", args=[self.carlos.id]), {"imagen": foto()}, format="multipart")
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.assertTrue(r.data["foto_url"].startswith("/media/i/"))
        r = self.client.post(reverse("panel-barbero-foto", args=[self.jean.id]), {"imagen": foto()}, format="multipart")
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)

    def test_el_perfil_del_cliente_no_tiene_link_al_panel(self):
        with open("frontend/static/frontend/js/perfil.js", encoding="utf-8") as f:
            self.assertNotIn('href="/panel/"', f.read())
