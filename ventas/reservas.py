"""Productos que el cliente compra al reservar su cita desde la app.

Ciclo de vida:
1. Al reservar se validan (que sean de esa barbería, estén a la venta y haya stock) y se guardan
   en la cita como ProductoReservado; su precio se suma al total que paga el cliente.
2. Cuando la cita se confirma (pago aprobado), se convierten en una Venta "Reserva en la app"
   a nombre del barbero de la cita y baja el stock. Al dueño le llega en su Caja y en los reportes.
3. Si la cita se cancela, esa venta se anula y el stock vuelve."""
from decimal import Decimal

from django.db import transaction
from django.db.models import F
from django.utils import timezone
from rest_framework import serializers

from .models import Producto, ProductoReservado, Venta, VentaItem

MAX_UNIDADES_POR_PRODUCTO = 10


def validar_productos(barberia, entradas, bloquear=False):
    """`entradas`: [{"producto": id, "cantidad": n}]. Devuelve [(producto, cantidad)] o lanza
    ValidationError con un mensaje para el cliente."""
    cantidades = {}
    for e in entradas or []:
        try:
            pid, cantidad = int(e["producto"]), int(e.get("cantidad", 1))
        except (KeyError, TypeError, ValueError):
            raise serializers.ValidationError("Producto inválido.")
        if cantidad < 1 or cantidad > MAX_UNIDADES_POR_PRODUCTO:
            raise serializers.ValidationError(f"Puedes llevar entre 1 y {MAX_UNIDADES_POR_PRODUCTO} unidades de cada producto.")
        cantidades[pid] = cantidades.get(pid, 0) + cantidad
    if not cantidades:
        return []
    if len(cantidades) > 20:
        raise serializers.ValidationError("Demasiados productos en una sola reserva.")

    qs = Producto.objects.filter(
        pk__in=cantidades, barberia=barberia, activo=True, visible_para_clientes=True
    )
    if bloquear:
        qs = qs.select_for_update()
    productos = {p.pk: p for p in qs}
    resultado = []
    for pid, cantidad in cantidades.items():
        producto = productos.get(pid)
        if producto is None:
            raise serializers.ValidationError("Uno de los productos ya no está disponible.")
        if cantidad > producto.stock:
            quedan = max(producto.stock, 0)
            raise serializers.ValidationError(
                f"De {producto.nombre} solo quedan {quedan}." if quedan else f"{producto.nombre} se agotó."
            )
        resultado.append((producto, cantidad))
    return resultado


def total_de(productos):
    return sum((p.precio * c for p, c in productos), Decimal("0.00"))


def guardar_en_cita(cita, productos):
    ProductoReservado.objects.bulk_create([
        ProductoReservado(cita=cita, producto=p, cantidad=c, precio_unitario=p.precio, costo_unitario=p.costo)
        for p, c in productos
    ])


def vender_productos_de_cita(cita):
    """Crea la venta y baja el stock. Seguro de llamar más de una vez (no duplica)."""
    reservados = list(cita.productos_reservados.select_related("producto"))
    if not reservados:
        return None
    with transaction.atomic():
        if Venta.objects.filter(cita=cita, anulada=False).exists():
            return None
        total = sum((r.subtotal for r in reservados), Decimal("0.00"))
        venta = Venta.objects.create(
            barberia_id=cita.barberia_id, barbero_id=cita.barbero_id, cita=cita,
            cliente_nombre=(cita.cliente.nombre or cita.cliente.email.split("@")[0])[:100],
            metodo_pago=Venta.METODO_APP, total=total,
            costo_total=sum((r.costo_unitario * r.cantidad for r in reservados), Decimal("0.00")),
            notas=f"Reserva del {cita.fecha:%d/%m} a las {cita.hora_inicio:%H:%M}",
            fecha=timezone.localdate(),
        )
        VentaItem.objects.bulk_create([
            VentaItem(
                venta=venta, tipo=VentaItem.TIPO_PRODUCTO, producto_id=r.producto_id,
                descripcion=r.producto.nombre[:100], cantidad=r.cantidad,
                precio_unitario=r.precio_unitario, costo_unitario=r.costo_unitario, subtotal=r.subtotal,
            )
            for r in reservados
        ])
        for r in reservados:
            Producto.objects.filter(pk=r.producto_id).update(stock=F("stock") - r.cantidad)
    return venta


def anular_ventas_de_cita(cita, usuario=None, motivo="La cita se canceló"):
    """Anula la(s) venta(s) de productos de una cita cancelada y devuelve el stock."""
    with transaction.atomic():
        for venta in Venta.objects.select_for_update().filter(cita=cita, anulada=False):
            for item in venta.items.filter(producto__isnull=False):
                Producto.objects.filter(pk=item.producto_id).update(stock=F("stock") + item.cantidad)
            venta.anulada = True
            venta.anulada_en = timezone.now()
            venta.anulada_por = usuario
            venta.motivo_anulacion = motivo
            venta.save(update_fields=["anulada", "anulada_en", "anulada_por", "motivo_anulacion"])
