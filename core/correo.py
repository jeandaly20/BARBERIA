"""Punto único de envío de correos.

Con EMAIL_ASYNC=True (producción) el envío se hace en un hilo aparte: la petición (ej. confirmar
el pago) responde al instante y no espera al servidor SMTP. Es una solución liviana; cuando el
volumen crezca conviene pasar a una cola de tareas (Celery / Django-Q) con reintentos, porque si
el proceso se reinicia justo mientras envía, ese correo se pierde.
"""
import logging
import threading

from django.conf import settings
from django.core.mail import send_mail

logger = logging.getLogger(__name__)


def _enviar_ahora(subject, message, recipient_list):
    try:
        send_mail(
            subject=subject,
            message=message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=recipient_list,
            fail_silently=False,
        )
    except Exception:  # noqa: BLE001 - un correo caído nunca debe tumbar la reserva
        logger.exception("No se pudo enviar el correo %r a %s", subject, recipient_list)


def enviar_correo(subject, message, destinatarios):
    destinatarios = [d for d in destinatarios if d]
    if not destinatarios:
        return
    if getattr(settings, "EMAIL_ASYNC", False):
        threading.Thread(
            target=_enviar_ahora, args=(subject, message, destinatarios), daemon=True
        ).start()
    else:
        _enviar_ahora(subject, message, destinatarios)
