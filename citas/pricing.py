"""Cálculo de precios/depósito. Función pura: no toca la base de datos, solo usa los objetos
Servicio/Extra ya cargados (o cualquier objeto con los atributos `precio`/`duracion_minutos`)."""
from decimal import ROUND_HALF_UP, Decimal

from core.utils import TARIFA_RESERVA


def calcular_totales(servicio, extras=(), tarifa_reserva=None, total_productos=Decimal("0")):
    """`tarifa_reserva`: la de la barbería; si no se pasa se usa la tarifa global por defecto.
    `total_productos`: productos que el cliente agregó a la reserva (se suman al total)."""
    duracion_minutos = servicio.duracion_minutos + sum(e.duracion_minutos for e in extras)
    subtotal = servicio.precio + sum((e.precio for e in extras), Decimal("0"))
    tarifa_reserva = Decimal(TARIFA_RESERVA) if tarifa_reserva is None else Decimal(tarifa_reserva)
    total_productos = Decimal(total_productos)
    total = subtotal + tarifa_reserva + total_productos
    deposito = (total / 2).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    return {
        "duracion_minutos": duracion_minutos,
        "subtotal": subtotal,
        "tarifa_reserva": tarifa_reserva,
        "total_productos": total_productos,
        "total": total,
        "deposito": deposito,
    }


def monto_a_pagar_online(servicio, extras, tipo_pago):
    totales = calcular_totales(servicio, extras)
    if tipo_pago == "completo":
        return totales["total"]
    return totales["deposito"]
