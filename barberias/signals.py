from django.db.models.signals import post_save
from django.dispatch import receiver

from .horario import crear_horario_por_defecto
from .models import Barberia


@receiver(post_save, sender=Barberia)
def crear_horario_al_crear_barberia(sender, instance, created, raw=False, **kwargs):
    if created and not raw:
        crear_horario_por_defecto(instance)
