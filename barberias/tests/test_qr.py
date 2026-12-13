"""Código QR y cartel imprimible con el link de reservas."""
import segno
from django.test import TestCase, override_settings

from barberias.testing import crear_barberia


@override_settings(STORAGES={
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
})
class QRTests(TestCase):
    def setUp(self):
        self.barberia = crear_barberia(slug="barber-city", nombre="Barber City", eslogan="Cortes con flow")

    def test_qr_png_con_el_link_de_reservas(self):
        r = self.client.get("/b/barber-city/qr/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r["Content-Type"], "image/png")
        self.assertTrue(r.content.startswith(b"\x89PNG"))
        # El QR contiene exactamente el link absoluto de la barbería.
        esperado = segno.make("http://testserver/b/barber-city/", error="m")
        self.assertEqual(r.content, _png(esperado))

    def test_qr_svg_y_descarga(self):
        r = self.client.get("/b/barber-city/qr/", {"formato": "svg", "descargar": "1"})
        self.assertEqual(r["Content-Type"], "image/svg+xml")
        self.assertIn('filename="qr-barber-city.svg"', r["Content-Disposition"])

    def test_barberia_inactiva_no_tiene_qr(self):
        self.barberia.activa = False
        self.barberia.save()
        self.assertEqual(self.client.get("/b/barber-city/qr/").status_code, 404)

    def test_cartel_para_imprimir(self):
        r = self.client.get("/b/barber-city/cartel/")
        self.assertEqual(r.status_code, 200)
        html = r.content.decode()
        self.assertIn("Barber City", html)
        self.assertIn("Cortes con flow", html)
        self.assertIn("<svg", html)
        self.assertIn("testserver/b/barber-city", html)


def _png(qr):
    import io

    buffer = io.BytesIO()
    qr.save(buffer, kind="png", scale=16, border=2, dark="#0b1326", light="#ffffff")
    return buffer.getvalue()
