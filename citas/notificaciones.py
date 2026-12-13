"""Envío de correos relacionados a citas. Todo pasa por aquí (nunca se arma el cuerpo de un
email directamente en una vista o management command) para que los tests puedan verificar
`django.core.mail.outbox` de forma consistente. Cada correo usa los datos de la barbería de
la cita (nombre y correo del dueño), así sirve igual para cualquier barbería de la plataforma."""
from core.correo import enviar_correo


def _nombre_cliente(cita):
    return cita.cliente.nombre or cita.cliente.email


def _texto_productos(cita):
    reservados = list(cita.productos_reservados.select_related("producto"))
    if not reservados:
        return ""
    lista = ", ".join(f"{r.cantidad} × {r.producto.nombre}" for r in reservados)
    return f"\n\nTambién compró: {lista} (${cita.total_productos}). Ya se descontó del stock; tenlos listos."


def _con_quien(cita):
    return f" con {cita.barbero.nombre}" if cita.barbero_id else ""


def _correos_del_equipo(cita):
    """Correo del local + el del barbero asignado (si tiene cuenta), sin repetir."""
    correos = [cita.barberia.email_notificaciones]
    usuario_barbero = cita.barbero.usuario if cita.barbero_id else None
    if usuario_barbero is not None and usuario_barbero.email not in correos:
        correos.append(usuario_barbero.email)
    return correos


def enviar_email_confirmacion_cliente(cita):
    enviar_correo(
        f"Tu cita en {cita.barberia.nombre} fue confirmada",
        (
            f"Hola {_nombre_cliente(cita)},\n\n"
            f"Tu cita en {cita.barberia.nombre}{_con_quien(cita)} para {cita.servicio.nombre} "
            f"el {cita.fecha} a las {cita.hora_inicio} quedó confirmada. Te esperamos 10 minutos antes; si no "
            "llegas dentro de los primeros 15 minutos, pierdes el turno y el depósito pagado.\n\n"
            "¡Nos vemos pronto!"
        ),
        [cita.cliente.email],
    )


def enviar_email_nueva_cita_propietario(cita):
    enviar_correo(
        "Nueva cita agendada",
        (
            f"{_nombre_cliente(cita)} agendó una cita en {cita.barberia.nombre}{_con_quien(cita)} "
            f"para {cita.servicio.nombre} el {cita.fecha} a las {cita.hora_inicio}."
            + _texto_productos(cita)
        ),
        _correos_del_equipo(cita),
    )


def enviar_email_cancelacion(cita, por_equipo):
    if por_equipo:
        # Canceló la barbería: se avisa al cliente.
        enviar_correo(
            f"Tu cita en {cita.barberia.nombre} fue cancelada",
            (
                f"Hola {_nombre_cliente(cita)}, tu cita de {cita.servicio.nombre}{_con_quien(cita)} "
                f"del {cita.fecha} a las {cita.hora_inicio} fue cancelada por la barbería. "
                "Puedes reservar otro horario cuando quieras."
            ),
            [cita.cliente.email],
        )
    else:
        # Canceló el cliente: se avisa al equipo para que sepa que ese turno quedó libre.
        enviar_correo(
            "Una cita fue cancelada",
            (
                f"{_nombre_cliente(cita)} canceló su cita de {cita.servicio.nombre}"
                f"{_con_quien(cita)} del {cita.fecha} a las {cita.hora_inicio}. El turno quedó libre."
            ),
            _correos_del_equipo(cita),
        )


def enviar_email_recordatorio(cita):
    enviar_correo(
        f"Recordatorio de tu cita hoy en {cita.barberia.nombre}",
        (
            f"Hola {_nombre_cliente(cita)}, tu cita de {cita.servicio.nombre} en "
            f"{cita.barberia.nombre}{_con_quien(cita)} es hoy a las {cita.hora_inicio}. "
            "Llega 10 minutos antes; "
            "la tolerancia máxima es de 15 minutos o se pierde el turno."
        ),
        [cita.cliente.email],
    )


def confirmar_pago_y_notificar(cita) -> bool:
    """Marca la cita como confirmada si todavía no lo estaba y envía los emails de
    confirmación/aviso. Devuelve True si la confirmó en esta llamada — se usa tanto para el
    pago real de PayPal (retorno del navegador y webhook pueden llegar los dos, en cualquier
    orden) como para el modo simulado, así nunca se duplican los emails.

    El cambio de estado es un UPDATE condicional (atómico en la base de datos): si el retorno
    del navegador y el webhook llegan al mismo tiempo, solo uno de los dos "gana" y envía."""
    from .models import Cita

    actualizadas = (
        Cita.objects.filter(pk=cita.pk)
        .exclude(estado=Cita.ESTADO_CONFIRMADA)
        .update(estado=Cita.ESTADO_CONFIRMADA)
    )
    cita.estado = Cita.ESTADO_CONFIRMADA
    if not actualizadas:
        return False

    from ventas.reservas import vender_productos_de_cita

    vender_productos_de_cita(cita)

    enviar_email_confirmacion_cliente(cita)
    enviar_email_nueva_cita_propietario(cita)
    return True


def enviar_email_resumen_diario(barberia, citas_de_hoy):
    if not citas_de_hoy:
        cuerpo = f"Hoy no tienes citas agendadas en {barberia.nombre}."
    else:
        lineas = [
            f"- {c.hora_inicio} · {c.barbero.nombre if c.barbero_id else ''} · "
            f"{_nombre_cliente(c)} · {c.servicio.nombre}"
            for c in citas_de_hoy
        ]
        cuerpo = f"Hoy tienes {len(citas_de_hoy)} cita(s) en {barberia.nombre}:\n\n" + "\n".join(lineas)

    enviar_correo(
        f"Resumen de citas de hoy — {barberia.nombre}", cuerpo, [barberia.email_notificaciones]
    )
