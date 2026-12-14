from django.urls import path
from rest_framework.routers import DefaultRouter

from ventas import api as ventas_api
from ventas.pedidos import PedidoPanelViewSet
from . import panel

router = DefaultRouter()
router.register("servicios", panel.ServicioPanelViewSet, basename="panel-servicio")
router.register("extras", panel.ExtraPanelViewSet, basename="panel-extra")
router.register("barberos", panel.BarberoPanelViewSet, basename="panel-barbero")
router.register("bloqueos", panel.BloqueoViewSet, basename="panel-bloqueo")
router.register("productos", ventas_api.ProductoViewSet, basename="panel-producto")
router.register("trabajos", panel.TrabajoViewSet, basename="panel-trabajo")
router.register("pedidos", PedidoPanelViewSet, basename="panel-pedido")
router.register("ventas", ventas_api.VentaViewSet, basename="panel-venta")

urlpatterns = [
    path("resumen/", panel.ResumenView.as_view(), name="panel-resumen"),
    path("horario/", panel.HorarioPanelView.as_view(), name="panel-horario"),
    path("ajustes/", panel.AjustesView.as_view(), name="panel-ajustes"),
    path("marca/<str:campo>/", panel.MarcaImagenView.as_view(), name="panel-marca-imagen"),
    path("mi-cuenta/", panel.MiCuentaView.as_view(), name="panel-mi-cuenta"),
    path("reportes/", ventas_api.ReportesView.as_view(), name="panel-reportes"),
    path("clientes/", panel.ClientesView.as_view(), name="panel-clientes"),
    path("auditoria/", panel.AuditoriaView.as_view(), name="panel-auditoria"),
] + router.urls
