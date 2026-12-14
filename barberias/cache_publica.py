"""Caché corta de lo que muestran las páginas del cliente de cada barbería (nombre, logo,
colores, barberos, servicios, horario...).

La base de datos está lejos del servidor (otra región), así que cada consulta cuesta. Estos
datos cambian poco y son públicos: se guardan unos segundos en memoria y cada página del
cliente se arma sin tocar la base. Cuando el dueño cambia algo en el panel, se borra al
instante (señales de abajo); igual dura poco por si el cambio llegó a otro proceso del servidor."""
from django.core.cache import cache
from django.db.models.signals import m2m_changed, post_delete, post_save

SEGUNDOS = 30


def clave(slug):
    return f"pagina_barberia:{slug}"


def obtener(slug, construir):
    datos = cache.get(clave(slug))
    if datos is None:
        datos = construir()
        if datos is not None:
            cache.set(clave(slug), datos, SEGUNDOS)
    return datos


def invalidar_barberia_id(barberia_id):
    from .models import Barberia

    slug = Barberia.objects.filter(pk=barberia_id).values_list("slug", flat=True).first()
    if slug:
        cache.delete(clave(slug))


def _al_cambiar(sender, instance, **kwargs):
    from .models import Barberia

    if isinstance(instance, Barberia):
        cache.delete(clave(instance.slug))
    elif getattr(instance, "barberia_id", None):
        invalidar_barberia_id(instance.barberia_id)


def conectar():
    from citas.models import Extra, Servicio
    from ventas.models import Producto
    from .models import Barberia, Barbero, HorarioDia, TrabajoFoto

    for modelo in (Barberia, Barbero, HorarioDia, TrabajoFoto, Servicio, Extra, Producto):
        post_save.connect(_al_cambiar, sender=modelo, dispatch_uid=f"cache_publica_save_{modelo.__name__}")
        post_delete.connect(_al_cambiar, sender=modelo, dispatch_uid=f"cache_publica_del_{modelo.__name__}")
    m2m_changed.connect(
        lambda sender, instance, **kw: _al_cambiar(sender, instance),
        sender=Barbero.servicios.through, dispatch_uid="cache_publica_barbero_servicios", weak=False,
    )
