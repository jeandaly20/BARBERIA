from django.core.management.base import BaseCommand
from django.utils import timezone

from barberias.models import Barberia
from citas.models import Cita
from citas.notificaciones import enviar_email_resumen_diario


class Command(BaseCommand):
    help = (
        "Envía a cada barbería activa un resumen de sus citas del día. Pensado para correr "
        "una vez al día."
    )

    def handle(self, *args, **options):
        hoy = timezone.localdate()
        total = 0
        for barberia in Barberia.objects.filter(activa=True):
            citas_de_hoy = list(
                Cita.objects.filter(barberia=barberia, fecha=hoy)
                .exclude(estado__in=[Cita.ESTADO_CANCELADA, Cita.ESTADO_EXPIRADA])
                .select_related("cliente", "servicio", "barbero")
                .order_by("hora_inicio")
            )
            enviar_email_resumen_diario(barberia, citas_de_hoy)
            total += 1
        self.stdout.write(self.style.SUCCESS(f"Resumen enviado a {total} barbería(s)."))
