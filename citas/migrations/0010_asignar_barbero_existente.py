"""Cada barbería que ya existía pasa a tener un primer barbero (vinculado a la cuenta del dueño
si la hay) y sus citas se le asignan. El dueño puede renombrarlo y sumar más barberos desde su
panel."""
from django.db import migrations


def asignar(apps, schema_editor):
    Barberia = apps.get_model("barberias", "Barberia")
    Barbero = apps.get_model("barberias", "Barbero")
    Usuario = apps.get_model("usuarios", "Usuario")
    Cita = apps.get_model("citas", "Cita")

    for barberia in Barberia.objects.all():
        barbero = Barbero.objects.filter(barberia=barberia).order_by("orden", "id").first()
        if barbero is None:
            dueno = Usuario.objects.filter(barberia=barberia, rol="propietario").order_by("id").first()
            ya_tiene_perfil = dueno is not None and Barbero.objects.filter(usuario=dueno).exists()
            barbero = Barbero.objects.create(
                barberia=barberia,
                usuario=dueno if dueno is not None and not ya_tiene_perfil else None,
                nombre=(dueno.nombre if dueno is not None and dueno.nombre else "Barbero principal"),
            )
        Cita.objects.filter(barberia=barberia, barbero__isnull=True).update(barbero=barbero)


class Migration(migrations.Migration):

    dependencies = [
        ("barberias", "0002_barbero_bloqueo_registroauditoria_and_more"),
        ("citas", "0009_cita_barbero"),
        ("usuarios", "0005_codigorecuperacion_intentos_and_more"),
    ]

    operations = [
        migrations.RunPython(asignar, migrations.RunPython.noop),
    ]
