"""Cálculo de horarios disponibles.

`calcular_slots` es una función pura (sin acceso a la base de datos): recibe la lista de citas
ya existentes para la fecha y devuelve los horarios de inicio válidos. Esto permite testear toda
la lógica de negocio (martes cerrado, almuerzo, solapamientos, etc.) sin tocar el ORM.
"""
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from django.utils import timezone

from core.utils import ALMUERZO_FIN, ALMUERZO_INICIO, DIA_CERRADO, HORA_APERTURA, HORA_CIERRE


@dataclass(frozen=True)
class Horario:
    """Horario de UN día. Cualquier objeto con estos atributos sirve (ej. barberias.HorarioDia)."""

    apertura: time
    cierre: time
    almuerzo_inicio: time | None = None
    almuerzo_fin: time | None = None


def horario_por_defecto(fecha: date) -> Horario | None:
    """El horario original de Jean Barber Atelier (martes cerrado). Solo se usa cuando no se
    pasa un horario explícito (tests de la función pura); en la API siempre se usa el horario
    configurado de cada barbería."""
    if fecha.weekday() == DIA_CERRADO:
        return None
    return Horario(HORA_APERTURA, HORA_CIERRE, ALMUERZO_INICIO, ALMUERZO_FIN)


_POR_DEFECTO = object()


def _a_datetime(fecha: date, hora: time) -> datetime:
    return datetime.combine(fecha, hora)


def _se_solapan(inicio_a: datetime, fin_a: datetime, inicio_b: datetime, fin_b: datetime) -> bool:
    return inicio_a < fin_b and inicio_b < fin_a


def calcular_turnos(
    fecha: date,
    duracion_minutos: int,
    citas_existentes: list[tuple[time, time]],
    ahora: datetime | None = None,
    horario=_POR_DEFECTO,
) -> list[tuple[time, bool]]:
    """Todos los turnos que ofrece ese día (dentro del horario y fuera del almuerzo), cada uno
    marcado como disponible o no (ya pasó, o choca con una cita/bloqueo de `citas_existentes`).

    Así la pantalla puede mostrar también los ocupados (tachados) sin repetir esta lógica en
    JavaScript. `horario` es el horario de ese día, o None si no se atiende.
    """
    if horario is _POR_DEFECTO:
        horario = horario_por_defecto(fecha)
    if horario is None:
        return []

    if ahora is None:
        ahora = datetime.now()
    elif timezone.is_aware(ahora):
        # `timezone.now()` (lo que pasan las vistas) viene en UTC; acá todo lo demás es hora
        # local naive (America/Guayaquil), así que hay que convertir antes de comparar — si no,
        # en ciertos horarios del día "ahora.date()" cae en el día siguiente (UTC ya cambió de
        # fecha aunque localmente siga siendo hoy) y el filtro de "ya pasó" se salta entero.
        ahora = timezone.localtime(ahora).replace(tzinfo=None)

    if fecha < ahora.date():
        return []

    duracion = timedelta(minutes=duracion_minutos)
    hay_almuerzo = horario.almuerzo_inicio is not None and horario.almuerzo_fin is not None
    if hay_almuerzo:
        almuerzo_inicio_dt = _a_datetime(fecha, horario.almuerzo_inicio)
        almuerzo_fin_dt = _a_datetime(fecha, horario.almuerzo_fin)
    cierre_dt = _a_datetime(fecha, horario.cierre)

    ocupados = [
        (_a_datetime(fecha, inicio), _a_datetime(fecha, fin))
        for inicio, fin in citas_existentes
    ]

    turnos = []
    candidato = _a_datetime(fecha, horario.apertura)
    # El paso entre turnos ofrecidos es la propia duración del servicio (+extras): así se
    # ofrecen bloques consecutivos de verdad (ej. cada 40 min) en vez de cada 15 min fijos,
    # que hacía parecer que el corte dura 15 minutos cuando en realidad ocupa mucho más.
    paso = duracion

    while candidato + duracion <= cierre_dt:
        fin_candidato = candidato + duracion

        if hay_almuerzo and _se_solapan(candidato, fin_candidato, almuerzo_inicio_dt, almuerzo_fin_dt):
            candidato += paso
            continue

        ya_paso = fecha == ahora.date() and candidato <= ahora
        ocupado = any(
            _se_solapan(candidato, fin_candidato, oc_inicio, oc_fin) for oc_inicio, oc_fin in ocupados
        )
        turnos.append((candidato.time(), not ya_paso and not ocupado))
        candidato += paso

    return turnos


def calcular_slots(
    fecha: date,
    duracion_minutos: int,
    citas_existentes: list[tuple[time, time]],
    ahora: datetime | None = None,
    horario=_POR_DEFECTO,
) -> list[time]:
    """Solo los horarios de inicio disponibles (ver `calcular_turnos`)."""
    return [
        hora
        for hora, disponible in calcular_turnos(
            fecha, duracion_minutos, citas_existentes, ahora=ahora, horario=horario
        )
        if disponible
    ]
