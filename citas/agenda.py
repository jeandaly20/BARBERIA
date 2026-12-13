"""Agenda de cada barbero: qué turnos tiene libres un día, teniendo en cuenta su horario (o el
del local), sus citas y sus bloqueos (vacaciones, horas personales, feriados del local).

Las vistas y serializers solo llaman a estas funciones; la matemática de turnos en sí está en
`disponibilidad.py` (funciones puras, sin base de datos)."""
from django.utils import timezone

from barberias.models import Barbero, Bloqueo
from .disponibilidad import calcular_turnos
from .models import Cita


def barberos_para_servicio(barberia, servicio):
    """Barberos activos de la barbería que hacen ese servicio, en el orden configurado."""
    barberos = (
        Barbero.objects.filter(barberia=barberia, activo=True)
        .prefetch_related("servicios", "horarios")
        .select_related("barberia")
    )
    return [b for b in barberos if b.hace_servicio(servicio)]


def bloqueos_del_dia(barberia, fecha):
    return list(Bloqueo.objects.filter(barberia=barberia, fecha=fecha))


def _bloqueos_que_aplican(barbero, bloqueos):
    return [b for b in bloqueos if b.barbero_id in (None, barbero.id)]


def horario_efectivo(barbero, fecha, bloqueos):
    """Horario con el que atiende ese día, o None si no atiende (día libre, cerrado o bloqueado
    todo el día)."""
    horario = barbero.horario_del_dia(fecha)
    if horario is None:
        return None
    if any(b.todo_el_dia for b in _bloqueos_que_aplican(barbero, bloqueos)):
        return None
    return horario


def horas_ocupadas(barbero, fecha, bloqueos, excluir_pk=None):
    citas = Cita.objects.filter(
        barbero=barbero, fecha=fecha, estado__in=Cita.ESTADOS_QUE_BLOQUEAN_HORARIO
    ).exclude(estado=Cita.ESTADO_PENDIENTE_PAGO, expira_en__lt=timezone.now())
    if excluir_pk is not None:
        citas = citas.exclude(pk=excluir_pk)
    ocupadas = [(c.hora_inicio, c.hora_fin) for c in citas]
    ocupadas += [
        (b.hora_inicio, b.hora_fin)
        for b in _bloqueos_que_aplican(barbero, bloqueos)
        if not b.todo_el_dia
    ]
    return ocupadas


def turnos_de_barbero(barbero, fecha, duracion_minutos, bloqueos, ahora=None):
    return calcular_turnos(
        fecha,
        duracion_minutos,
        horas_ocupadas(barbero, fecha, bloqueos),
        ahora=ahora or timezone.now(),
        horario=horario_efectivo(barbero, fecha, bloqueos),
    )


def turnos_del_dia(barberos, fecha, duracion_minutos, bloqueos, ahora=None):
    """Une los turnos de varios barberos (para "cualquier barbero disponible").

    Devuelve [{"hora": time, "disponible": bool, "barberos": [ids libres a esa hora]}]
    ordenado por hora. Un turno está disponible si al menos un barbero lo tiene libre."""
    ahora = ahora or timezone.now()
    por_hora = {}
    for barbero in barberos:
        for hora, disponible in turnos_de_barbero(barbero, fecha, duracion_minutos, bloqueos, ahora):
            turno = por_hora.setdefault(hora, {"hora": hora, "disponible": False, "barberos": []})
            if disponible:
                turno["disponible"] = True
                turno["barberos"].append(barbero.id)
    return [por_hora[h] for h in sorted(por_hora)]


def esta_libre(barbero, fecha, hora_inicio, duracion_minutos, bloqueos=None, ahora=None):
    if bloqueos is None:
        bloqueos = bloqueos_del_dia(barbero.barberia, fecha)
    return any(
        hora == hora_inicio and disponible
        for hora, disponible in turnos_de_barbero(barbero, fecha, duracion_minutos, bloqueos, ahora)
    )


def horario_semanal(barbero):
    """Horario efectivo de lunes a domingo (propio o heredado del local), para el frontend."""
    propios = {h.dia_semana: h for h in barbero.horarios.all()}
    del_local = {h.dia_semana: h for h in barbero.barberia.horarios.all() if h.barbero_id is None}
    usa_propio = bool(propios)
    dias = []
    for dia in range(7):
        h = propios.get(dia) if usa_propio else del_local.get(dia)
        dias.append({
            "dia_semana": dia,
            "abierto": bool(h and h.abierto),
            "apertura": h.apertura.strftime("%H:%M") if h else None,
            "cierre": h.cierre.strftime("%H:%M") if h else None,
            "almuerzo_inicio": h.almuerzo_inicio.strftime("%H:%M") if h and h.almuerzo_inicio else None,
            "almuerzo_fin": h.almuerzo_fin.strftime("%H:%M") if h and h.almuerzo_fin else None,
        })
    return dias
