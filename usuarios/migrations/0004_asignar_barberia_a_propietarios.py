from django.db import migrations


def asignar(apps, schema_editor):
    Barberia = apps.get_model("barberias", "Barberia")
    Usuario = apps.get_model("usuarios", "Usuario")
    barberia = Barberia.objects.filter(slug="jean-barber-atelier").first()
    if barberia is None:
        return
    Usuario.objects.filter(rol="propietario", barberia__isnull=True).update(barberia=barberia)


class Migration(migrations.Migration):

    dependencies = [
        ("usuarios", "0003_usuario_barberia"),
        ("citas", "0007_asignar_barberia_existente"),
    ]

    operations = [
        migrations.RunPython(asignar, migrations.RunPython.noop),
    ]
