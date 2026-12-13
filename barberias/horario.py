"""Horario con el que arranca toda barbería nueva (el dueño lo cambia después)."""


from core.utils import ALMUERZO_FIN, ALMUERZO_INICIO, DIA_CERRADO, HORA_APERTURA, HORA_CIERRE


def valores_horario_por_defecto():
    return [
        {
            "dia_semana": dia,
            "abierto": dia != DIA_CERRADO,
            "apertura": HORA_APERTURA,
            "cierre": HORA_CIERRE,
            "almuerzo_inicio": ALMUERZO_INICIO,
            "almuerzo_fin": ALMUERZO_FIN,
        }
        for dia in range(7)
    ]


def crear_horario_por_defecto(barberia, modelo_horario=None):
    """`modelo_horario` permite usarlo desde migraciones (con el modelo histórico)."""
    if modelo_horario is None:
        from .models import HorarioDia as modelo_horario
    modelo_horario.objects.bulk_create(
        [modelo_horario(barberia=barberia, **valores) for valores in valores_horario_por_defecto()],
        ignore_conflicts=True,
    )



