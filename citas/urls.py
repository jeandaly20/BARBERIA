from django.urls import path
from rest_framework.routers import DefaultRouter

from ventas.pedidos import CrearPedidoView, MisPedidosViewSet
from .views import BarberiaPublicaView, CitaViewSet, DisponibilidadView, ExtraListView, ServicioListView

router = DefaultRouter()
router.register("citas", CitaViewSet, basename="cita")
router.register("pedidos", MisPedidosViewSet, basename="pedido")

urlpatterns = [
    path("barberias/<slug:slug>/", BarberiaPublicaView.as_view(), name="barberia-detalle"),
    path("barberias/<slug:slug>/servicios/", ServicioListView.as_view(), name="servicio-list"),
    path("barberias/<slug:slug>/extras/", ExtraListView.as_view(), name="extra-list"),
    path("barberias/<slug:slug>/disponibilidad/", DisponibilidadView.as_view(), name="disponibilidad"),
    path("barberias/<slug:slug>/pedidos/", CrearPedidoView.as_view(), name="pedido-crear"),
] + router.urls
