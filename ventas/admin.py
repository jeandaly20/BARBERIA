from django.contrib import admin

from .models import Pedido, PedidoItem, Producto, Venta, VentaItem


@admin.register(Producto)
class ProductoAdmin(admin.ModelAdmin):
    list_display = ["nombre", "barberia", "precio", "stock", "activo"]
    list_filter = ["barberia", "activo"]
    search_fields = ["nombre"]
    raw_id_fields = ["imagen"]


class VentaItemInline(admin.TabularInline):
    model = VentaItem
    extra = 0
    can_delete = False
    readonly_fields = ["tipo", "producto", "servicio", "descripcion", "cantidad", "precio_unitario", "costo_unitario", "subtotal"]


@admin.register(Venta)
class VentaAdmin(admin.ModelAdmin):
    """Solo lectura: una venta se anula desde el panel (queda registro), nunca se edita."""

    list_display = ["id", "barberia", "fecha", "total", "metodo_pago", "barbero", "anulada"]
    list_filter = ["barberia", "metodo_pago", "anulada"]
    inlines = [VentaItemInline]

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def has_add_permission(self, request):
        return False


class PedidoItemInline(admin.TabularInline):
    model = PedidoItem
    extra = 0
    can_delete = False
    readonly_fields = ["producto", "cantidad", "precio_unitario", "costo_unitario"]


@admin.register(Pedido)
class PedidoAdmin(admin.ModelAdmin):
    list_display = ["id", "barberia", "cliente", "estado", "total", "creado_en"]
    list_filter = ["barberia", "estado"]
    inlines = [PedidoItemInline]
    readonly_fields = ["barberia", "cliente", "total", "venta", "creado_en", "cerrado_en"]
