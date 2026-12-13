from django.conf import settings

from core.correo import enviar_correo


def enviar_email_codigo_recuperacion(email, codigo):
    enviar_correo(
        f"Código de recuperación — {settings.NOMBRE_PLATAFORMA}",
        (
            f"Tu código para restablecer tu contraseña es: {codigo}\n\n"
            "Vence en 10 minutos. Si no lo pediste vos, podés ignorar este correo."
        ),
        [email],
    )
