"""Ayudas para tests: crear una barbería lista para reservar (con horario por defecto y, salvo
que se pida lo contrario, un barbero)."""
from .models import Barberia, Barbero


def crear_barberia(slug="barberia-test", barberos=1, **extra):
    datos = {"nombre": f"Barbería {slug}", "email_notificaciones": f"{slug}@example.com"}
    datos.update(extra)
    barberia = Barberia.objects.create(slug=slug, **datos)
    for i in range(barberos):
        Barbero.objects.create(barberia=barberia, nombre=f"Barbero {i + 1}", orden=i)
    return barberia


def primer_barbero(barberia):
    return barberia.barberos.order_by("orden", "id").first()
