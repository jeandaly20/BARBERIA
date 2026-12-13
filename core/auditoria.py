"""Registro de auditoría (quién hizo qué, cuándo y desde dónde).

Se usa en toda acción que cambia datos del negocio desde el panel o la API: estados de citas,
servicios, equipo, horarios, bloqueos y ajustes. Nunca guarda contraseñas, tokens ni datos de
pago; solo lo necesario para reconstruir qué pasó (ISO/IEC 27001:2022, control A.8.15)."""
import logging

logger = logging.getLogger("auditoria")


def ip_de(request):
    if request is None:
        return None
    # Render (y la mayoría de PaaS) ponen la IP real del cliente como primer valor de
    # X-Forwarded-For. Solo se usa para la bitácora, nunca para decidir permisos.
    reenviada = request.META.get("HTTP_X_FORWARDED_FOR", "")
    ip = reenviada.split(",")[0].strip() if reenviada else request.META.get("REMOTE_ADDR")
    return ip or None


def registrar(request, accion, objeto=None, barberia=None, **detalle):
    from barberias.models import RegistroAuditoria

    usuario = getattr(request, "user", None)
    if usuario is not None and not usuario.is_authenticated:
        usuario = None
    if barberia is None and objeto is not None:
        barberia = getattr(objeto, "barberia", None)
    if barberia is None and usuario is not None:
        barberia = getattr(usuario, "barberia", None)

    registro = RegistroAuditoria.objects.create(
        usuario=usuario,
        barberia=barberia,
        accion=accion,
        objeto_tipo=type(objeto).__name__ if objeto is not None else "",
        objeto_id=str(getattr(objeto, "pk", "") or ""),
        detalle={k: _serializable(v) for k, v in detalle.items()},
        ip=ip_de(request),
    )
    logger.info(
        "accion=%s usuario=%s barberia=%s objeto=%s:%s",
        accion, getattr(usuario, "pk", None), getattr(barberia, "pk", None),
        registro.objeto_tipo, registro.objeto_id,
    )
    return registro


def _serializable(valor):
    if isinstance(valor, (str, int, float, bool)) or valor is None:
        return valor
    if isinstance(valor, (list, tuple)):
        return [_serializable(v) for v in valor]
    if isinstance(valor, dict):
        return {str(k): _serializable(v) for k, v in valor.items()}
    return str(valor)
