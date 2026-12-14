"""La caché corta de las páginas del cliente se borra apenas el dueño cambia algo."""
from decimal import Decimal

from django.core.cache import cache
from django.test import TestCase, override_settings

from barberias.testing import crear_barberia
from citas.models import Servicio


@override_settings(STORAGES={
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
})
class CachePublicaTests(TestCase):
    def setUp(self):
        cache.clear()
        self.barberia = crear_barberia(slug="rapida", nombre="Barbería Vieja")

    def datos(self):
        return self.client.get("/b/rapida/servicios/").context["barberia_data"]

    def test_los_servicios_vienen_dentro_de_la_pagina(self):
        Servicio.objects.create(barberia=self.barberia, nombre="Corte", precio=Decimal("5"), duracion_minutos=30)
        self.assertEqual([s["nombre"] for s in self.datos()["servicios"]], ["Corte"])

    def test_cambiar_el_nombre_se_ve_al_instante(self):
        self.assertEqual(self.datos()["nombre"], "Barbería Vieja")
        self.barberia.nombre = "Barbería Nueva"
        self.barberia.save()
        self.assertEqual(self.datos()["nombre"], "Barbería Nueva")

    def test_un_servicio_nuevo_se_ve_al_instante(self):
        self.assertEqual(self.datos()["servicios"], [])
        Servicio.objects.create(barberia=self.barberia, nombre="Fade", precio=Decimal("4"), duracion_minutos=40)
        self.assertEqual(len(self.datos()["servicios"]), 1)

    def test_la_segunda_visita_no_consulta_la_base(self):
        self.datos()
        with self.assertNumQueries(0):
            self.client.get("/b/rapida/servicios/")
