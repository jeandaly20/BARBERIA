from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import BarberiaPublicaView, CitaViewSet, DisponibilidadView, ExtraListView, ServicioListView

router = DefaultRouter()
router.register("citas", CitaViewSet, basename="cita")

urlpatterns = [
    path("barberias/<slug:slug>/", BarberiaPublicaView.as_view(), name="barberia-detalle"),
    path("barberias/<slug:slug>/servicios/", ServicioListView.as_view(), name="servicio-list"),
    path("barberias/<slug:slug>/extras/", ExtraListView.as_view(), name="extra-list"),
    path("barberias/<slug:slug>/disponibilidad/", DisponibilidadView.as_view(), name="disponibilidad"),
] + router.urls
