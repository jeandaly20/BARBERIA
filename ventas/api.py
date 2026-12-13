"""API de productos, caja (ventas) y reportes del panel.

- Productos: todo el equipo los ve (para poder venderlos); solo el dueño los crea o cambia.
- Ventas: cualquiera del equipo registra una venta. El barbero la registra siempre a su nombre
  y solo ve las suyas; el dueño ve todas, elige a quién se le cuenta y es el único que anula.
- Reportes: el dueño ve los de toda la barbería; un barbero, solo lo suyo.

Como en el resto del panel, todo parte de request.user.barberia: no hay forma de leer o tocar
productos o ventas de otra barbería."""
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from django.db import transaction
from django.db.models import Count, F, Sum
from django.utils import timezone
from rest_framework import mixins, permissions, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from barberias.marca import guardar_imagen, reemplazar_imagen, url_imagen
from barberias.models import Barbero
from barberias.panel import PanelMixin
from citas.models import Cita, Servicio
from core.auditoria import registrar
from core.permissions import EsEquipo, EsPropietario, EsPropietarioParaEscribir
from .models import Producto, Venta, VentaItem

CERO = Decimal("0.00")
MAX_DIAS_REPORTE = 366


def _rango(valor, minimo, maximo, nombre):
    if valor < minimo or valor > maximo:
        raise serializers.ValidationError(f"{nombre} debe estar entre {minimo} y {maximo}.")
    return valor


# --------------------------------------------------------------------------- productos


class ProductoSerializer(serializers.ModelSerializer):
    imagen_url = serializers.SerializerMethodField()
    stock_bajo = serializers.BooleanField(read_only=True)

    class Meta:
        model = Producto
        fields = [
            "id", "nombre", "descripcion", "precio", "costo", "stock", "stock_minimo",
            "stock_bajo", "imagen_url", "visible_para_clientes", "activo",
        ]

    def get_imagen_url(self, producto):
        return url_imagen(producto.imagen_id)

    def validate_nombre(self, valor):
        valor = valor.strip()
        if not valor:
            raise serializers.ValidationError("El nombre es obligatorio.")
        return valor

    def validate_precio(self, valor):
        return _rango(valor, Decimal("0"), Decimal("10000"), "El precio")

    def validate_costo(self, valor):
        return _rango(valor, Decimal("0"), Decimal("10000"), "El costo")

    def validate_stock(self, valor):
        return _rango(valor, 0, 100000, "El stock")

    def validate_stock_minimo(self, valor):
        return _rango(valor, 0, 10000, "El aviso de stock")


class ProductoViewSet(PanelMixin, viewsets.ModelViewSet):
    serializer_class = ProductoSerializer
    permission_classes = [permissions.IsAuthenticated, EsEquipo, EsPropietarioParaEscribir]
    pagination_class = None
    parser_classes = [JSONParser, MultiPartParser, FormParser]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Producto.objects.none()
        return Producto.objects.filter(barberia=self.barberia)

    def get_serializer(self, *args, **kwargs):
        serializer = super().get_serializer(*args, **kwargs)
        # Los barberos no necesitan ver cuánto le cuesta el producto al dueño.
        if not self.soy_dueno and hasattr(serializer, "child"):
            serializer.child.fields.pop("costo", None)
        elif not self.soy_dueno:
            serializer.fields.pop("costo", None)
        return serializer

    def perform_create(self, serializer):
        producto = serializer.save(barberia=self.barberia)
        registrar(self.request, "producto.creado", producto, nombre=producto.nombre)

    def perform_update(self, serializer):
        anterior = serializer.instance.stock
        producto = serializer.save()
        detalle = {"nombre": producto.nombre}
        if anterior != producto.stock:
            detalle["stock"] = f"{anterior} → {producto.stock}"
        registrar(self.request, "producto.editado", producto, **detalle)

    def destroy(self, request, *args, **kwargs):
        producto = self.get_object()
        producto.activo = False
        producto.save(update_fields=["activo"])
        registrar(request, "producto.desactivado", producto, nombre=producto.nombre)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=["post", "delete"])
    def imagen(self, request, pk=None):
        producto = self.get_object()
        nueva = guardar_imagen(self.barberia, request.FILES.get("imagen")) if request.method == "POST" else None
        reemplazar_imagen(producto, "imagen", nueva)
        return Response(self.get_serializer(producto).data)


# --------------------------------------------------------------------------- ventas


class ItemEntradaSerializer(serializers.Serializer):
    tipo = serializers.ChoiceField(choices=VentaItem.TIPOS)
    producto = serializers.IntegerField(required=False, allow_null=True)
    servicio = serializers.IntegerField(required=False, allow_null=True)
    descripcion = serializers.CharField(max_length=100, required=False, allow_blank=True)
    cantidad = serializers.IntegerField(min_value=1, max_value=999, default=1)
    precio_unitario = serializers.DecimalField(
        max_digits=8, decimal_places=2, required=False, min_value=Decimal("0"), max_value=Decimal("10000")
    )


class VentaEntradaSerializer(serializers.Serializer):
    items = ItemEntradaSerializer(many=True)
    metodo_pago = serializers.ChoiceField(choices=Venta.METODOS_CAJA, default=Venta.METODO_EFECTIVO)
    barbero = serializers.IntegerField(required=False, allow_null=True)
    cliente_nombre = serializers.CharField(max_length=100, required=False, allow_blank=True)
    notas = serializers.CharField(max_length=200, required=False, allow_blank=True)

    def validate_items(self, items):
        if not items:
            raise serializers.ValidationError("Agrega al menos un producto o servicio.")
        if len(items) > 50:
            raise serializers.ValidationError("Demasiados ítems en una sola venta.")
        return items


class VentaItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = VentaItem
        fields = ["tipo", "producto", "servicio", "descripcion", "cantidad", "precio_unitario", "subtotal"]


class VentaSerializer(serializers.ModelSerializer):
    items = VentaItemSerializer(many=True, read_only=True)
    barbero_nombre = serializers.CharField(source="barbero.nombre", read_only=True, default=None)
    registrada_por_email = serializers.CharField(source="registrada_por.email", read_only=True, default=None)

    class Meta:
        model = Venta
        fields = [
            "id", "fecha", "creada_en", "barbero", "barbero_nombre", "registrada_por_email",
            "cliente_nombre", "metodo_pago", "total", "notas", "items", "anulada",
            "anulada_en", "motivo_anulacion",
        ]


class VentaViewSet(PanelMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin,
                   mixins.CreateModelMixin, viewsets.GenericViewSet):
    serializer_class = VentaSerializer
    pagination_class = None

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Venta.objects.none()
        qs = (
            Venta.objects.filter(barberia=self.barberia)
            .select_related("barbero", "registrada_por")
            .prefetch_related("items")
        )
        if not self.soy_dueno:
            qs = qs.filter(barbero=self.mi_barbero())
        if self.action == "list":
            desde, hasta = _fechas(self.request, por_defecto_dias=0)
            qs = qs.filter(fecha__gte=desde, fecha__lte=hasta)[:500]
        return qs

    def create(self, request, *args, **kwargs):
        entrada = VentaEntradaSerializer(data=request.data)
        entrada.is_valid(raise_exception=True)
        datos = entrada.validated_data
        barbero = self._barbero_de_la_venta(datos.get("barbero"))

        with transaction.atomic():
            items, total, costo_total = self._armar_items(datos["items"])
            venta = Venta.objects.create(
                barberia=self.barberia, barbero=barbero, registrada_por=request.user,
                cliente_nombre=datos.get("cliente_nombre", "").strip(),
                metodo_pago=datos["metodo_pago"], notas=datos.get("notas", "").strip(),
                total=total, costo_total=costo_total, fecha=timezone.localdate(),
            )
            for item in items:
                item.venta = venta
            VentaItem.objects.bulk_create(items)
            for item in items:
                if item.producto_id:
                    Producto.objects.filter(pk=item.producto_id).update(stock=F("stock") - item.cantidad)

        registrar(request, "venta.registrada", venta, total=str(total), metodo=venta.metodo_pago)
        venta = Venta.objects.select_related("barbero", "registrada_por").prefetch_related("items").get(pk=venta.pk)
        return Response(VentaSerializer(venta).data, status=status.HTTP_201_CREATED)

    def _barbero_de_la_venta(self, barbero_id):
        if not self.soy_dueno:
            mio = self.mi_barbero()
            if mio is None:
                raise serializers.ValidationError("Tu cuenta no tiene perfil de barbero.")
            return mio
        if not barbero_id:
            return self.mi_barbero()
        barbero = Barbero.objects.filter(pk=barbero_id, barberia=self.barberia).first()
        if barbero is None:
            raise serializers.ValidationError("Ese barbero no es de tu barbería.")
        return barbero

    def _armar_items(self, entradas):
        ids_productos = {e["producto"] for e in entradas if e["tipo"] == VentaItem.TIPO_PRODUCTO and e.get("producto")}
        # Bloquea las filas de los productos: si dos barberos venden la última cera al mismo
        # tiempo, el segundo espera y ve que ya no hay stock.
        productos = {
            p.pk: p for p in Producto.objects.select_for_update().filter(
                pk__in=ids_productos, barberia=self.barberia, activo=True
            )
        }
        ids_servicios = {e["servicio"] for e in entradas if e["tipo"] == VentaItem.TIPO_SERVICIO and e.get("servicio")}
        servicios = {s.pk: s for s in Servicio.objects.filter(pk__in=ids_servicios, barberia=self.barberia)}

        pedidos = defaultdict(int)
        items, total, costo_total = [], CERO, CERO
        for e in entradas:
            cantidad = e["cantidad"]
            if e["tipo"] == VentaItem.TIPO_PRODUCTO:
                producto = productos.get(e.get("producto"))
                if producto is None:
                    raise serializers.ValidationError("Hay un producto que no existe o está oculto.")
                pedidos[producto.pk] += cantidad
                if pedidos[producto.pk] > producto.stock:
                    raise serializers.ValidationError(
                        f"De {producto.nombre} solo quedan {max(producto.stock, 0)}."
                    )
                precio, costo, descripcion = producto.precio, producto.costo, producto.nombre
                item = VentaItem(tipo=e["tipo"], producto=producto)
            elif e["tipo"] == VentaItem.TIPO_SERVICIO:
                servicio = servicios.get(e.get("servicio"))
                if servicio is None:
                    raise serializers.ValidationError("Hay un servicio que no es de tu barbería.")
                # El precio de un servicio se puede ajustar (ej. "desde $5" y salió en $7).
                precio = e.get("precio_unitario", servicio.precio)
                costo, descripcion = CERO, servicio.nombre
                item = VentaItem(tipo=e["tipo"], servicio=servicio)
            else:
                descripcion = (e.get("descripcion") or "").strip()
                if not descripcion or e.get("precio_unitario") is None:
                    raise serializers.ValidationError("Para \"otro\" escribe qué es y su precio.")
                precio, costo = e["precio_unitario"], CERO
                item = VentaItem(tipo=e["tipo"])

            item.descripcion = descripcion[:100]
            item.cantidad = cantidad
            item.precio_unitario = precio
            item.costo_unitario = costo
            item.subtotal = precio * cantidad
            total += item.subtotal
            costo_total += costo * cantidad
            items.append(item)
        return items, total, costo_total

    @action(detail=True, methods=["post"], permission_classes=[permissions.IsAuthenticated, EsPropietario])
    def anular(self, request, pk=None):
        """Anula una venta hecha por error: no se borra (queda en la bitácora y en la lista como
        anulada) y los productos vuelven al stock."""
        motivo = str(request.data.get("motivo", "")).strip()[:200]
        with transaction.atomic():
            venta = Venta.objects.select_for_update().get(pk=self.get_object().pk)
            if venta.anulada:
                raise serializers.ValidationError("Esta venta ya estaba anulada.")
            for item in venta.items.filter(producto__isnull=False):
                Producto.objects.filter(pk=item.producto_id).update(stock=F("stock") + item.cantidad)
            venta.anulada = True
            venta.anulada_en = timezone.now()
            venta.anulada_por = request.user
            venta.motivo_anulacion = motivo
            venta.save(update_fields=["anulada", "anulada_en", "anulada_por", "motivo_anulacion"])
        registrar(request, "venta.anulada", venta, total=str(venta.total), motivo=motivo)
        return Response(VentaSerializer(self.get_queryset().get(pk=venta.pk)).data)


# --------------------------------------------------------------------------- reportes


def _fechas(request, por_defecto_dias=29):
    hoy = timezone.localdate()
    try:
        hasta = date.fromisoformat(request.query_params.get("hasta", "")) if request.query_params.get("hasta") else hoy
        desde = (
            date.fromisoformat(request.query_params["desde"]) if request.query_params.get("desde")
            else hasta - timedelta(days=por_defecto_dias)
        )
    except ValueError:
        raise serializers.ValidationError("Fecha inválida (usa AAAA-MM-DD).")
    if desde > hasta:
        raise serializers.ValidationError("La fecha 'desde' debe ser antes de 'hasta'.")
    if (hasta - desde).days > MAX_DIAS_REPORTE:
        raise serializers.ValidationError(f"El rango máximo es de {MAX_DIAS_REPORTE} días.")
    return desde, hasta


class ReportesView(PanelMixin, APIView):
    """Cuánto entró en un rango de fechas: citas atendidas + ventas de caja, por día, por forma
    de pago, por barbero y los productos más vendidos. GET ?desde=AAAA-MM-DD&hasta=AAAA-MM-DD
    (por defecto, los últimos 30 días)."""

    def get(self, request):
        desde, hasta = _fechas(request)
        citas = Cita.objects.filter(
            barberia=self.barberia, estado=Cita.ESTADO_COMPLETADA, fecha__gte=desde, fecha__lte=hasta
        )
        ventas = Venta.objects.filter(barberia=self.barberia, anulada=False, fecha__gte=desde, fecha__lte=hasta)
        if not self.soy_dueno:
            mio = self.mi_barbero()
            citas = citas.filter(barbero=mio)
            ventas = ventas.filter(barbero=mio)
        items = VentaItem.objects.filter(venta__in=ventas)

        total_citas = citas.aggregate(t=Sum(F("precio_total") - F("total_productos")))["t"] or CERO
        por_tipo = {r["tipo"]: r["t"] for r in items.values("tipo").annotate(t=Sum("subtotal"))}
        total_productos = por_tipo.get(VentaItem.TIPO_PRODUCTO) or CERO
        total_servicios_caja = (por_tipo.get(VentaItem.TIPO_SERVICIO) or CERO) + (por_tipo.get(VentaItem.TIPO_OTRO) or CERO)
        costo_productos = (
            items.filter(tipo=VentaItem.TIPO_PRODUCTO)
            .aggregate(c=Sum(F("costo_unitario") * F("cantidad")))["c"] or CERO
        )

        # Serie diaria para el gráfico.
        serie = {}
        d = desde
        while d <= hasta:
            serie[d] = {"fecha": d.isoformat(), "citas": CERO, "ventas": CERO}
            d += timedelta(days=1)
        for r in citas.values("fecha").annotate(t=Sum(F("precio_total") - F("total_productos"))):
            serie[r["fecha"]]["citas"] = r["t"]
        for r in ventas.values("fecha").annotate(t=Sum("total")):
            serie[r["fecha"]]["ventas"] = r["t"]

        por_barbero = defaultdict(lambda: {"nombre": "Sin asignar", "citas": 0, "ingresos_citas": CERO, "ventas": CERO})
        for r in citas.values("barbero", "barbero__nombre").annotate(n=Count("id"), t=Sum(F("precio_total") - F("total_productos"))):
            b = por_barbero[r["barbero"]]
            b.update(nombre=r["barbero__nombre"], citas=r["n"], ingresos_citas=r["t"] or CERO)
        for r in ventas.values("barbero", "barbero__nombre").annotate(t=Sum("total")):
            b = por_barbero[r["barbero"]]
            if r["barbero__nombre"]:
                b["nombre"] = r["barbero__nombre"]
            b["ventas"] = r["t"] or CERO

        datos = {
            "desde": desde, "hasta": hasta,
            "totales": {
                "citas_atendidas": citas.count(),
                "ingresos_citas": _s(total_citas),
                "ventas_productos": _s(total_productos),
                "ventas_servicios": _s(total_servicios_caja),
                "num_ventas": ventas.count(),
                "total": _s(total_citas + total_productos + total_servicios_caja),
                "ganancia_productos": _s(total_productos - costo_productos),
            },
            "por_metodo": [
                {"metodo": r["metodo_pago"], "total": _s(r["t"]), "num": r["n"]}
                for r in ventas.values("metodo_pago").annotate(t=Sum("total"), n=Count("id")).order_by("-t")
            ],
            "serie": [
                {"fecha": v["fecha"], "citas": _s(v["citas"]), "ventas": _s(v["ventas"])} for v in serie.values()
            ],
            "por_barbero": sorted(
                [
                    {
                        "id": k, "nombre": v["nombre"], "citas": v["citas"],
                        "ingresos_citas": _s(v["ingresos_citas"]), "ventas": _s(v["ventas"]),
                        "total": _s(v["ingresos_citas"] + v["ventas"]),
                    }
                    for k, v in por_barbero.items()
                ],
                key=lambda x: Decimal(x["total"]), reverse=True,
            ),
            "top_productos": [
                {"producto": r["producto"], "nombre": r["descripcion"], "cantidad": r["c"], "total": _s(r["t"])}
                for r in items.filter(tipo=VentaItem.TIPO_PRODUCTO)
                .values("producto", "descripcion").annotate(c=Sum("cantidad"), t=Sum("subtotal"))
                .order_by("-c")[:5]
            ],
        }
        if self.soy_dueno:
            datos["stock_bajo"] = [
                {"id": p.id, "nombre": p.nombre, "stock": p.stock}
                for p in Producto.objects.filter(barberia=self.barberia, activo=True, stock__lte=F("stock_minimo"))
                .order_by("stock")[:20]
            ]
        return Response(datos)


def _s(valor):
    return str((valor or CERO).quantize(Decimal("0.01")))
