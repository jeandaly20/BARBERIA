import io

import segno
from django.conf import settings
from django.contrib.staticfiles import finders
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django.views.generic import TemplateView

from django.utils.safestring import mark_safe

from barberias import cache_publica
from barberias.marca import TEMAS, css_tema, url_imagen
from barberias.models import Barberia
from barberias.serializers import BarberiaPublicaSerializer


class BarberiaPageMixin:
    """Todas las pantallas del cliente viven bajo /b/<slug>/: cada barbería tiene su propio
    link (con su nombre, horario y tarifa), aunque el código y la base de datos sean los
    mismos para todas."""

    @method_decorator(never_cache)
    def dispatch(self, *args, **kwargs):
        # Que el navegador no guarde la página: así siempre muestra la última versión (logo,
        # colores, horarios, diseño) y no una copia vieja.
        return super().dispatch(*args, **kwargs)

    def _cargar(self):
        """La barbería y sus datos públicos, desde la caché corta (ver barberias/cache_publica.py)."""
        if not hasattr(self, "_paquete"):
            slug = self.kwargs["slug"]

            def construir():
                from citas.serializers import ExtraSerializer, ServicioSerializer

                barberia = (
                    Barberia.objects.prefetch_related(
                        "horarios", "barberos__servicios", "barberos__horarios", "barberos__trabajos"
                    )
                    .filter(slug=slug, activa=True)
                    .first()
                )
                if barberia is None:
                    return None
                datos = dict(BarberiaPublicaSerializer(barberia).data)
                datos["app_base"] = f"/b/{barberia.slug}"
                # Servicios y extras van dentro de la página: así no hay que pedirlos aparte
                # después de cargar (cada pedido extra al servidor suma tiempo).
                datos["servicios"] = ServicioSerializer(barberia.servicios.filter(activo=True).order_by("id"), many=True).data
                datos["extras"] = ExtraSerializer(barberia.extras.filter(activo=True).order_by("id"), many=True).data
                return {"barberia": barberia, "datos": datos}

            self._paquete = cache_publica.obtener(slug, construir)
            if self._paquete is None:
                raise Http404("Barbería no encontrada.")
        return self._paquete

    def get_barberia(self):
        return self._cargar()["barberia"]

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        paquete = self._cargar()
        barberia = paquete["barberia"]
        datos = paquete["datos"]
        context["barberia"] = barberia
        context["barberia_data"] = datos
        context["horario_hoy"] = barberia.horario_del_dia(timezone.localdate())
        # css_tema sale de una lista fija de colores (nunca de texto del usuario).
        context["tema_css"] = mark_safe(css_tema(barberia.tema))
        context["logo_url"] = datos["logo_url"]
        context["portada_url"] = datos["portada_url"]
        context["fondo_pc_url"] = url_imagen(barberia.fondo_pc_id)
        context["fondo_movil_url"] = url_imagen(barberia.fondo_movil_id)
        context["foto_lateral_url"] = url_imagen(barberia.foto_lateral_id)
        return context


FONDO_ESCUDO = "frontend/img/fondo-login-escudo.webp"
FONDO_ESCUDO_PC = "frontend/img/fondo-login-escudo-pc.webp"


class LoginView(BarberiaPageMixin, TemplateView):
    template_name = "frontend/login.html"
    BENEFICIOS = [
        ("calendar_month", "Agenda tu cita"),
        ("sell", "Compra productos"),
        ("groups", "Conoce a tu barbero"),
        ("verified", "Turno garantizado"),
    ]

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["google_client_id"] = settings.GOOGLE_CLIENT_ID
        context["beneficios"] = self.BENEFICIOS
        # Fondo propio de la barbería para celular (opcional). Si no tiene, se usa el genérico.
        barberia = context["barberia"]
        context["fondo_login_url"] = url_imagen(barberia.fondo_login_id)
        # Fondo de la app con el escudo vacío (corona, arco, estrellas, laureles): encima se
        # coloca el logo y el nombre de cada barbería. Se usa si la barbería no subió uno propio.
        context["fondo_escudo"] = (
            not context["fondo_login_url"] and bool(finders.find(FONDO_ESCUDO))
        )
        context["fondo_escudo_ruta"] = FONDO_ESCUDO
        context["fondo_escudo_pc"] = bool(finders.find(FONDO_ESCUDO_PC))
        context["fondo_escudo_pc_ruta"] = FONDO_ESCUDO_PC
        nombre = barberia.nombre
        context["tamano_nombre"] = 46 if len(nombre) <= 12 else 34 if len(nombre) <= 18 else 26
        return context


class ServiciosView(BarberiaPageMixin, TemplateView):
    template_name = "frontend/servicios.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["ventajas"] = [
            ("event_available", "Reserva fácil"),
            ("diamond", "Barberos profesionales"),
            ("verified_user", "Calidad y confianza"),
        ]
        return context


class AgendaView(BarberiaPageMixin, TemplateView):
    template_name = "frontend/agenda.html"


class PagoView(BarberiaPageMixin, TemplateView):
    template_name = "frontend/pago.html"


class MisCitasView(BarberiaPageMixin, TemplateView):
    template_name = "frontend/mis_citas.html"


class TiendaView(BarberiaPageMixin, TemplateView):
    template_name = "frontend/tienda.html"


class PerfilView(BarberiaPageMixin, TemplateView):
    template_name = "frontend/perfil.html"


@method_decorator(never_cache, name="dispatch")
class PanelView(TemplateView):
    """Panel del dueño y de los barberos. Es una sola página: los datos los pide por la API
    (que es la que controla permisos), así que la página en sí no expone nada."""

    template_name = "frontend/panel.html"


class LegalView(TemplateView):
    template_name = "frontend/legal.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["plataforma"] = settings.NOMBRE_PLATAFORMA
        return context


def inicio_barberia(request, slug):
    return redirect("frontend:servicios", slug=slug)


def redirigir_link_viejo(request, pagina="login"):
    """Los links de antes de la versión multi-barbería (/app/servicios/, etc.) siguen
    funcionando: llevan a la barbería por defecto (BARBERIA_POR_DEFECTO)."""
    if not settings.BARBERIA_POR_DEFECTO:
        raise Http404("Abre el link de tu barbería: /b/<nombre-de-la-barberia>/")
    return redirect(f"/b/{settings.BARBERIA_POR_DEFECTO}/{pagina}/")


def _link_reservas(request, barberia):
    return request.build_absolute_uri(f"/b/{barberia.slug}/")


def qr_barberia(request, slug):
    """QR que lleva al link de reservas. ?formato=svg (por defecto png) y ?descargar=1 para
    bajarlo como archivo. Es público: solo contiene el link, que ya es público."""
    barberia = get_object_or_404(Barberia, slug=slug, activa=True)
    qr = segno.make(_link_reservas(request, barberia), error="m")
    buffer = io.BytesIO()
    if request.GET.get("formato") == "svg":
        qr.save(buffer, kind="svg", scale=10, border=2, dark="#0b1326", light="#ffffff")
        tipo, extension = "image/svg+xml", "svg"
    else:
        qr.save(buffer, kind="png", scale=16, border=2, dark="#0b1326", light="#ffffff")
        tipo, extension = "image/png", "png"
    respuesta = HttpResponse(buffer.getvalue(), content_type=tipo)
    respuesta["Cache-Control"] = "public, max-age=3600"
    if request.GET.get("descargar"):
        respuesta["Content-Disposition"] = f'attachment; filename="qr-{barberia.slug}.{extension}"'
    return respuesta


class CartelView(BarberiaPageMixin, TemplateView):
    """Cartel para imprimir y pegar en el local: logo, nombre, QR grande y el link."""

    template_name = "frontend/cartel.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        barberia = context["barberia"]
        link = _link_reservas(self.request, barberia)
        context["link"] = link
        context["link_corto"] = link.split("://", 1)[-1].rstrip("/")
        context["qr_svg"] = segno.make(link, error="m").svg_inline(scale=10, border=0, dark="#0b1326", omitsize=True)
        context["color_marca"] = (TEMAS.get(barberia.tema) or TEMAS["ambar"])["muestra"]
        return context
