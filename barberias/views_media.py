from django.http import Http404, HttpResponse
from django.views.decorators.http import require_GET

from .models import Imagen


@require_GET
def ver_imagen(request, pk):
    """Entrega una foto guardada en la base. Como el id no se reutiliza, se puede cachear un año.
    nosniff + sandbox: aunque alguien lograra subir algo raro, el navegador nunca lo ejecuta."""
    imagen = Imagen.objects.filter(pk=pk).only("datos", "tipo_contenido").first()
    if imagen is None or not imagen.tipo_contenido.startswith("image/"):
        raise Http404
    respuesta = HttpResponse(bytes(imagen.datos), content_type=imagen.tipo_contenido)
    respuesta["Cache-Control"] = "public, max-age=31536000, immutable"
    respuesta["X-Content-Type-Options"] = "nosniff"
    respuesta["Content-Security-Policy"] = "default-src 'none'; sandbox"
    return respuesta
