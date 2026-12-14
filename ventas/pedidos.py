"""Mini tienda: pedidos que el cliente hace desde la app y retira (y paga) en el local.

- Cliente: crea el pedido (el stock queda apartado), ve sus pedidos y puede cancelar mientras
  esté "por retirar".
- Equipo (panel): ve los pedidos de su barbería, los marca como entregados (se registra la
  venta con la forma de pago) o los cancela (el stock vuelve).
Todo se filtra por barbería y por cliente: nadie ve ni toca pedidos ajenos."""
from decimal import Decimal

from django.db import transaction
from django.db.models import F
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import mixins, permissions, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from barberias.models import Barberia
from barberias.panel import PanelMixin
from core.auditoria import registrar
from core.correo import enviar_correo
from .models import Pedido, PedidoItem, Producto, Venta, VentaItem
from .reservas import total_de, validar_productos


class PedidoItemSerializer(serializers.ModelSerializer):
    nombre = serializers.CharField(source="producto.nombre", read_only=True)
    imagen_url = serializers.SerializerMethodField()
    subtotal = serializers.DecimalField(max_digits=10, decimal_places=2, read_only=True)

    class Meta:
        model = PedidoItem
        fields = ["producto", "nombre", "imagen_url", "cantidad", "precio_unitario", "subtotal"]

    def get_imagen_url(self, item):
        return f"/media/i/{item.producto.imagen_id}/" if item.producto.imagen_id else None


class PedidoSerializer(serializers.ModelSerializer):
    items = PedidoItemSerializer(many=True, read_only=True)
    estado_texto = serializers.CharField(source="get_estado_display", read_only=True)
    cliente_nombre = serializers.SerializerMethodField()
    cliente_telefono = serializers.CharField(source="cliente.telefono", read_only=True)
    barberia_nombre = serializers.CharField(source="barberia.nombre", read_only=True)

    class Meta:
        model = Pedido
        fields = [
            "id", "estado", "estado_texto", "total", "notas", "creado_en", "cerrado_en",
            "cancelado_por_cliente", "items", "cliente_nombre", "cliente_telefono", "barberia_nombre",
        ]

    def get_cliente_nombre(self, pedido):
        return pedido.cliente.nombre or pedido.cliente.email.split("@")[0]


def _con_relaciones(qs):
    return qs.select_related("cliente", "barberia").prefetch_related("items__producto")


def _devolver_stock(pedido):
    for item in pedido.items.all():
        Producto.objects.filter(pk=item.producto_id).update(stock=F("stock") + item.cantidad)


# --------------------------------------------------------------------------- cliente


class CrearPedidoView(APIView):
    """POST /api/barberias/<slug>/pedidos/  {"items": [{"producto": id, "cantidad": n}], "notas": ""}"""

    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "reservas"

    def post(self, request, slug):
        barberia = get_object_or_404(Barberia, slug=slug, activa=True)
        entradas = request.data.get("items")
        if not isinstance(entradas, list) or not entradas:
            raise serializers.ValidationError("Tu carrito está vacío.")
        pendientes = Pedido.objects.filter(
            cliente=request.user, barberia=barberia, estado=Pedido.ESTADO_PENDIENTE
        ).count()
        if pendientes >= Pedido.MAX_PENDIENTES_POR_CLIENTE:
            raise serializers.ValidationError(
                "Ya tienes pedidos por retirar. Retíralos o cancélalos antes de hacer otro."
            )
        notas = str(request.data.get("notas", "")).strip()[:200]

        with transaction.atomic():
            # Bloquea los productos: si dos clientes piden el último a la vez, el segundo ve que
            # se agotó.
            productos = validar_productos(barberia, entradas, bloquear=True)
            pedido = Pedido.objects.create(
                barberia=barberia, cliente=request.user, total=total_de(productos), notas=notas
            )
            PedidoItem.objects.bulk_create([
                PedidoItem(pedido=pedido, producto=p, cantidad=c, precio_unitario=p.precio, costo_unitario=p.costo)
                for p, c in productos
            ])
            for p, c in productos:
                Producto.objects.filter(pk=p.pk).update(stock=F("stock") - c)

        pedido = _con_relaciones(Pedido.objects.filter(pk=pedido.pk)).get()
        _avisar_al_equipo(pedido)
        registrar(request, "pedido.creado", pedido, barberia=barberia, total=str(pedido.total))
        return Response(PedidoSerializer(pedido).data, status=status.HTTP_201_CREATED)


def _avisar_al_equipo(pedido):
    lineas = "\n".join(f"- {i.cantidad} × {i.producto.nombre} (${i.subtotal})" for i in pedido.items.all())
    cliente = pedido.cliente.nombre or pedido.cliente.email
    telefono = f" · {pedido.cliente.telefono}" if pedido.cliente.telefono else ""
    enviar_correo(
        f"Nuevo pedido de la tienda (${pedido.total})",
        f"{cliente}{telefono} apartó estos productos para retirar en {pedido.barberia.nombre}:\n\n"
        f"{lineas}\n\nTotal: ${pedido.total} (paga al retirar)."
        + (f"\nNota: {pedido.notas}" if pedido.notas else "")
        + "\n\nYa se apartaron del stock. Márcalo como entregado en tu panel (Caja) cuando lo retire.",
        [pedido.barberia.email_notificaciones],
    )


class MisPedidosViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    """GET /api/pedidos/  (los del cliente)  ·  POST /api/pedidos/<id>/cancelar/"""

    serializer_class = PedidoSerializer
    permission_classes = [permissions.IsAuthenticated]
    pagination_class = None

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Pedido.objects.none()
        return _con_relaciones(Pedido.objects.filter(cliente=self.request.user))[:50]

    @action(detail=True, methods=["post"])
    def cancelar(self, request, pk=None):
        with transaction.atomic():
            pedido = get_object_or_404(
                Pedido.objects.select_for_update(), pk=pk, cliente=request.user
            )
            if pedido.estado != Pedido.ESTADO_PENDIENTE:
                raise serializers.ValidationError("Este pedido ya no se puede cancelar.")
            _devolver_stock(pedido)
            pedido.estado = Pedido.ESTADO_CANCELADO
            pedido.cancelado_por_cliente = True
            pedido.cerrado_en = timezone.now()
            pedido.save(update_fields=["estado", "cancelado_por_cliente", "cerrado_en"])
        registrar(request, "pedido.cancelado", pedido, barberia=pedido.barberia, por="cliente")
        return Response(PedidoSerializer(_con_relaciones(Pedido.objects.filter(pk=pedido.pk)).get()).data)


# --------------------------------------------------------------------------- panel


class PedidoPanelViewSet(PanelMixin, mixins.ListModelMixin, viewsets.GenericViewSet):
    """Pedidos de la tienda de mi barbería. ?estado=pendiente|entregado|cancelado"""

    serializer_class = PedidoSerializer
    pagination_class = None

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Pedido.objects.none()
        qs = _con_relaciones(Pedido.objects.filter(barberia=self.barberia))
        estado = self.request.query_params.get("estado")
        if estado in dict(Pedido.ESTADOS):
            qs = qs.filter(estado=estado)
        return qs[:200]

    def _pedido_pendiente(self, pk):
        pedido = get_object_or_404(Pedido.objects.select_for_update(), pk=pk, barberia=self.barberia)
        if pedido.estado != Pedido.ESTADO_PENDIENTE:
            raise serializers.ValidationError("Este pedido ya fue entregado o cancelado.")
        return pedido

    @action(detail=True, methods=["post"])
    def entregar(self, request, pk=None):
        """El cliente retiró y pagó: se registra la venta (el stock ya estaba apartado)."""
        metodo = request.data.get("metodo_pago", Venta.METODO_EFECTIVO)
        if metodo not in dict(Venta.METODOS_CAJA):
            raise serializers.ValidationError("Forma de pago no válida.")
        with transaction.atomic():
            pedido = self._pedido_pendiente(pk)
            items = list(pedido.items.select_related("producto"))
            venta = Venta.objects.create(
                barberia=self.barberia, barbero=self.mi_barbero(), registrada_por=request.user,
                cliente_nombre=(pedido.cliente.nombre or pedido.cliente.email.split("@")[0])[:100],
                metodo_pago=metodo, total=pedido.total,
                costo_total=sum((i.costo_unitario * i.cantidad for i in items), Decimal("0.00")),
                notas=f"Pedido de la tienda #{pedido.pk}", fecha=timezone.localdate(),
            )
            VentaItem.objects.bulk_create([
                VentaItem(
                    venta=venta, tipo=VentaItem.TIPO_PRODUCTO, producto_id=i.producto_id,
                    descripcion=i.producto.nombre[:100], cantidad=i.cantidad,
                    precio_unitario=i.precio_unitario, costo_unitario=i.costo_unitario, subtotal=i.subtotal,
                )
                for i in items
            ])
            pedido.estado = Pedido.ESTADO_ENTREGADO
            pedido.venta = venta
            pedido.cerrado_en = timezone.now()
            pedido.save(update_fields=["estado", "venta", "cerrado_en"])
        registrar(request, "pedido.entregado", pedido, total=str(pedido.total), metodo=metodo)
        return Response(PedidoSerializer(_con_relaciones(Pedido.objects.filter(pk=pedido.pk)).get()).data)

    @action(detail=True, methods=["post"])
    def cancelar(self, request, pk=None):
        with transaction.atomic():
            pedido = self._pedido_pendiente(pk)
            _devolver_stock(pedido)
            pedido.estado = Pedido.ESTADO_CANCELADO
            pedido.cerrado_en = timezone.now()
            pedido.save(update_fields=["estado", "cerrado_en"])
        registrar(request, "pedido.cancelado", pedido, por="equipo")
        return Response(PedidoSerializer(_con_relaciones(Pedido.objects.filter(pk=pedido.pk)).get()).data)
