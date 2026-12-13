"""Alta y baja de personas del equipo de una barbería (dueño y barberos).

Cuando el dueño agrega un barbero con su correo, se le crea (o vincula) una cuenta con rol
"barbero" y se le manda un código para que ponga su propia contraseña: el dueño nunca conoce
ni elige la contraseña de otra persona (ISO/IEC 27001:2022 A.5.17 "Información de
autenticación"). Al dar de baja a un barbero se le quita el acceso al panel en el acto
(A.5.18 "Derechos de acceso")."""
import secrets

from django.conf import settings
from django.db import transaction
from rest_framework import serializers

from core.correo import enviar_correo
from usuarios.models import CodigoRecuperacion, Usuario

MINUTOS_VALIDEZ_INVITACION = 72 * 60


def generar_codigo():
    """Código de 6 dígitos con un generador criptográficamente seguro (no `random`)."""
    return f"{secrets.randbelow(1_000_000):06d}"


def crear_codigo(email, minutos_validez=10):
    # Un código nuevo invalida los anteriores del mismo correo.
    CodigoRecuperacion.objects.filter(email=email, usado=False).update(usado=True)
    codigo = generar_codigo()
    CodigoRecuperacion.objects.create(email=email, codigo=codigo, minutos_validez=minutos_validez)
    return codigo


def link_panel():
    return f"{settings.SITE_URL.rstrip('/')}/panel/"


def enviar_invitacion(usuario, barberia, nueva_cuenta):
    if nueva_cuenta or not usuario.has_usable_password():
        codigo = crear_codigo(usuario.email, MINUTOS_VALIDEZ_INVITACION)
        cuerpo = (
            f"Hola {usuario.nombre or ''},\n\n"
            f"{barberia.nombre} te agregó a su equipo en {settings.NOMBRE_PLATAFORMA}. Desde tu "
            "panel vas a ver tu agenda, tus clientes y manejar tu horario.\n\n"
            f"1. Entra a {link_panel()}\n"
            "2. Toca \"Activar cuenta / olvidé mi contraseña\"\n"
            f"3. Escribe tu correo ({usuario.email}) y este código: {codigo}\n"
            "4. Elige tu contraseña.\n\n"
            "El código vence en 3 días. Si no esperabas este correo, ignóralo."
        )
    else:
        cuerpo = (
            f"Hola {usuario.nombre or ''},\n\n"
            f"{barberia.nombre} te agregó a su equipo en {settings.NOMBRE_PLATAFORMA}. Entra a "
            f"{link_panel()} con tu correo y tu contraseña de siempre para ver tu agenda.\n\n"
            "Si no esperabas este correo, avísale a la barbería."
        )
    enviar_correo(f"Te invitaron al equipo de {barberia.nombre}", cuerpo, [usuario.email])


@transaction.atomic
def vincular_cuenta(barbero, email, nombre=""):
    """Le da a `barbero` una cuenta para entrar al panel. Devuelve el usuario."""
    email = Usuario.objects.normalize_email(email).strip().lower()
    barberia = barbero.barberia
    usuario = Usuario.objects.select_for_update().filter(email__iexact=email).first()
    nueva = usuario is None

    if nueva:
        usuario = Usuario.objects.create_user(
            email=email, password=None, nombre=nombre or barbero.nombre,
            rol=Usuario.ROL_BARBERO, barberia=barberia,
        )
        usuario.set_unusable_password()
        usuario.save(update_fields=["password"])
    else:
        if usuario.barberia_id not in (None, barberia.id):
            raise serializers.ValidationError(
                {"email": "Esa cuenta ya pertenece al equipo de otra barbería."}
            )
        if getattr(usuario, "perfil_barbero", None) is not None and usuario.perfil_barbero.pk != barbero.pk:
            raise serializers.ValidationError({"email": "Esa cuenta ya está vinculada a otro barbero."})
        if usuario.is_superuser:
            raise serializers.ValidationError({"email": "No se puede usar esa cuenta."})
        if not usuario.es_propietario:
            # Un cliente existente pasa a ser barbero (puede seguir reservando como cliente).
            usuario.rol = Usuario.ROL_BARBERO
        usuario.barberia = barberia
        usuario.save(update_fields=["rol", "barberia"])

    barbero.usuario = usuario
    barbero.save(update_fields=["usuario"])
    if not usuario.administra(barberia.id):
        enviar_invitacion(usuario, barberia, nueva)
    return usuario


@transaction.atomic
def quitar_acceso(barbero):
    """Desvincula la cuenta del barbero y le quita el acceso al panel (no borra la cuenta: puede
    seguir reservando como cliente en cualquier barbería)."""
    usuario = barbero.usuario
    if usuario is None:
        return
    barbero.usuario = None
    barbero.save(update_fields=["usuario"])
    if usuario.es_barbero:
        usuario.rol = Usuario.ROL_CLIENTE
        usuario.barberia = None
        usuario.save(update_fields=["rol", "barberia"])
        # Cierra sus sesiones abiertas: los refresh tokens emitidos dejan de servir.
        from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken

        for token in OutstandingToken.objects.filter(user=usuario):
            BlacklistedToken.objects.get_or_create(token=token)
