"""Da de alta una barbería nueva (un cliente que te paga la mensualidad) en un solo paso.

Ejemplo:
    python manage.py crear_barberia --nombre "La Navaja" --email-dueno dueno@correo.com \
        --nombre-dueno "Carlos"

Crea la barbería con el horario por defecto, la cuenta del dueño (que recibe un código por
correo para poner su contraseña) y, salvo --dueno-no-es-barbero, su perfil de barbero.
"""
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils.text import slugify

from barberias.equipo import MINUTOS_VALIDEZ_INVITACION, crear_codigo, link_panel
from barberias.models import Barberia, Barbero
from core.correo import enviar_correo
from usuarios.models import Usuario


class Command(BaseCommand):
    help = "Crea una barbería nueva con su dueño (y le envía la invitación al panel)."

    def add_arguments(self, parser):
        parser.add_argument("--nombre", required=True, help="Nombre de la barbería.")
        parser.add_argument("--email-dueno", required=True)
        parser.add_argument("--nombre-dueno", default="")
        parser.add_argument("--slug", default="", help="Link: /b/<slug>/ (por defecto, del nombre).")
        parser.add_argument("--telefono", default="")
        parser.add_argument("--dueno-no-es-barbero", action="store_true")

    @transaction.atomic
    def handle(self, *args, **opts):
        slug = slugify(opts["slug"] or opts["nombre"])[:60]
        if not slug:
            raise CommandError("No se pudo armar el link (slug) a partir del nombre.")
        if Barberia.objects.filter(slug=slug).exists():
            raise CommandError(f"Ya existe una barbería con el link /b/{slug}/. Usa --slug.")

        email = opts["email_dueno"].strip().lower()
        dueno = Usuario.objects.filter(email__iexact=email).first()
        if dueno is not None and dueno.barberia_id is not None:
            raise CommandError("Ese correo ya pertenece al equipo de otra barbería.")

        barberia = Barberia.objects.create(
            nombre=opts["nombre"], slug=slug, email_notificaciones=email, telefono=opts["telefono"]
        )

        if dueno is None:
            dueno = Usuario.objects.create_user(
                email=email, password=None, nombre=opts["nombre_dueno"],
                rol=Usuario.ROL_PROPIETARIO, barberia=barberia,
            )
            dueno.set_unusable_password()
            dueno.save(update_fields=["password"])
        else:
            dueno.rol = Usuario.ROL_PROPIETARIO
            dueno.barberia = barberia
            if opts["nombre_dueno"] and not dueno.nombre:
                dueno.nombre = opts["nombre_dueno"]
            dueno.save()

        if not opts["dueno_no_es_barbero"]:
            Barbero.objects.create(
                barberia=barberia, usuario=dueno, nombre=dueno.nombre or opts["nombre"]
            )

        if dueno.has_usable_password():
            instrucciones = f"Entra a {link_panel()} con tu correo y tu contraseña de siempre."
        else:
            codigo = crear_codigo(email, MINUTOS_VALIDEZ_INVITACION)
            instrucciones = (
                f"1. Entra a {link_panel()}\n"
                "2. Toca \"Activar cuenta / olvidé mi contraseña\"\n"
                f"3. Escribe tu correo ({email}) y este código: {codigo}\n"
                "4. Elige tu contraseña. (El código vence en 3 días.)"
            )
        enviar_correo(
            f"Bienvenido: tu barbería {barberia.nombre} ya está lista",
            (
                f"Hola {dueno.nombre or ''},\n\n"
                f"Tu barbería ya tiene su espacio. Así entras a tu panel:\n\n{instrucciones}\n\n"
                f"Tus clientes reservan en: {link_panel().replace('/panel/', '')}/b/{slug}/"
            ),
            [email],
        )

        self.stdout.write(self.style.SUCCESS(f"Barbería creada: /b/{slug}/  (dueño: {email})"))
        self.stdout.write("Se envió el correo de bienvenida con las instrucciones para entrar al panel.")
