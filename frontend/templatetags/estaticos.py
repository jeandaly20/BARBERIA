"""{% static_v 'ruta' %}: como {% static %}, pero agrega ?v=<fecha del archivo>. Así, cuando se
cambia un CSS o JS, el navegador del cliente baja la versión nueva en vez de usar la vieja que
tenía guardada (en producción el nombre con hash de WhiteNoise ya lo garantiza; esto cubre
también el modo local)."""
import os

from django import template
from django.contrib.staticfiles import finders
from django.templatetags.static import static

register = template.Library()


@register.simple_tag
def static_v(ruta):
    url = static(ruta)
    archivo = finders.find(ruta)
    if archivo:
        url += f"?v={int(os.path.getmtime(archivo))}"
    return url
