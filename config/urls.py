from django.conf import settings
from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from barberias.views_media import ver_imagen
from frontend import views as frontend_views
from frontend.urls import urlpatterns_legacy as frontend_legacy_urls
from pagos.urls import urlpatterns_api as pagos_api_urls
from pagos.urls import urlpatterns_redirect as pagos_redirect_urls

urlpatterns = [
    path('', frontend_views.redirigir_link_viejo),
    path(settings.ADMIN_URL, admin.site.urls),
    path('api/auth/', include('usuarios.urls')),
    path('api/panel/', include('barberias.urls_panel')),
    path('api/', include('citas.urls')),
    path('api/pagos/', include(pagos_api_urls)),
    path('pagos/', include(pagos_redirect_urls)),
    path('api/schema/', SpectacularAPIView.as_view(), name='schema'),
    path('api/docs/', SpectacularSwaggerView.as_view(url_name='schema'), name='docs'),
    path('b/<slug:slug>/', include('frontend.urls')),
    path('panel/', frontend_views.PanelView.as_view(), name='panel'),
    path('legal/', frontend_views.LegalView.as_view(), name='legal'),
    path('media/i/<uuid:pk>/', ver_imagen, name='ver_imagen'),
    path('app/', include(frontend_legacy_urls)),
]
