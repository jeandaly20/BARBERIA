from django.urls import path

from . import views

app_name = "frontend"

# Montadas en /b/<slug>/ (ver config/urls.py).
urlpatterns = [
    path("", views.inicio_barberia, name="inicio"),
    path("login/", views.LoginView.as_view(), name="login"),
    path("servicios/", views.ServiciosView.as_view(), name="servicios"),
    path("agenda/", views.AgendaView.as_view(), name="agenda"),
    path("pago/", views.PagoView.as_view(), name="pago"),
    path("citas/", views.MisCitasView.as_view(), name="mis_citas"),
    path("perfil/", views.PerfilView.as_view(), name="perfil"),
    path("tienda/", views.TiendaView.as_view(), name="tienda"),
    path("qr/", views.qr_barberia, name="qr"),
    path("cartel/", views.CartelView.as_view(), name="cartel"),
]

# Links viejos de una sola barbería (/app/...): redirigen a la barbería por defecto.
urlpatterns_legacy = [
    path("", views.redirigir_link_viejo),
    path("<slug:pagina>/", views.redirigir_link_viejo),
]
