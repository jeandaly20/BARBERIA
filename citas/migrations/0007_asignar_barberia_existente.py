"""Hasta ahora la app era de una sola barbería. Todo lo que ya existe (servicios, extras, citas)
pasa a pertenecer a "Jean Barber Atelier", con el mismo horario que estaba fijo en el código."""
from django.conf import settings
from django.db import migrations
from django.utils import timezone

SLUG = "jean-barber-atelier"


def asignar(apps, schema_editor):
    Barberia = apps.get_model("barberias", "Barberia")
    HorarioDia = apps.get_model("barberias", "HorarioDia")
    Servicio = apps.get_model("citas", "Servicio")
    Extra = apps.get_model("citas", "Extra")
    Cita = apps.get_model("citas", "Cita")

    hay_datos = Servicio.objects.exists() or Extra.objects.exists() or Cita.objects.exists()
    if not hay_datos:
        return

    from barberias.horario import crear_horario_por_defecto

    barberia, creada = Barberia.objects.get_or_create(
        slug=SLUG,
        defaults={
            "nombre": "Jean Barber Atelier",
            "email_notificaciones": getattr(settings, "OWNER_NOTIFICATION_EMAIL", "") or "dueno@example.com",
        },
    )
    if creada:
        crear_horario_por_defecto(barberia, modelo_horario=HorarioDia)

    Servicio.objects.filter(barberia__isnull=True).update(barberia=barberia)
    Extra.objects.filter(barberia__isnull=True).update(barberia=barberia)
    Cita.objects.filter(barberia__isnull=True).update(barberia=barberia)

    # Las pendientes de pago ya vencidas se marcan como expiradas antes de crear la
    # restricción única (si no, podrían chocar con una cita nueva en el mismo horario).
    Cita.objects.filter(estado="pendiente_pago", expira_en__lt=timezone.now()).update(estado="expirada")


class Migration(migrations.Migration):

    dependencies = [
        ("barberias", "0001_initial"),
        ("citas", "0006_barberia_nullable"),
    ]

    operations = [
        migrations.RunPython(asignar, migrations.RunPython.noop),
    ]
