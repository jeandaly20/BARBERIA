from rest_framework import serializers

from citas.agenda import horario_semanal
from .marca import url_imagen
from .models import Barberia, Barbero, HorarioDia, TrabajoFoto

MAX_TRABAJOS_POR_BARBERO = 12
MAX_GALERIA = 18


class HorarioDiaSerializer(serializers.ModelSerializer):
    apertura = serializers.TimeField(format="%H:%M")
    cierre = serializers.TimeField(format="%H:%M")
    almuerzo_inicio = serializers.TimeField(format="%H:%M", allow_null=True)
    almuerzo_fin = serializers.TimeField(format="%H:%M", allow_null=True)

    class Meta:
        model = HorarioDia
        fields = ["dia_semana", "abierto", "apertura", "cierre", "almuerzo_inicio", "almuerzo_fin"]


def _trabajo(t, con_barbero=False):
    datos = {"url": url_imagen(t.imagen_id), "descripcion": t.descripcion}
    if con_barbero:
        datos["barbero"] = t.barbero.nombre if t.barbero_id else None
    return datos


class BarberoPublicoSerializer(serializers.ModelSerializer):
    servicios = serializers.SerializerMethodField()
    horario = serializers.SerializerMethodField()
    foto_url = serializers.SerializerMethodField()
    trabajos = serializers.SerializerMethodField()

    class Meta:
        model = Barbero
        fields = [
            "id", "nombre", "servicios", "horario", "foto_url", "especialidad",
            "instagram", "tiktok", "facebook", "trabajos",
        ]

    def get_foto_url(self, barbero):
        return url_imagen(barbero.foto_id)

    def get_trabajos(self, barbero):
        return [_trabajo(t) for t in list(barbero.trabajos.all())[:MAX_TRABAJOS_POR_BARBERO]]

    def get_servicios(self, barbero):
        # Lista vacía = hace todos los servicios.
        return [s.id for s in barbero.servicios.all()]

    def get_horario(self, barbero):
        return horario_semanal(barbero)


class BarberiaPublicaSerializer(serializers.ModelSerializer):
    """Lo que cualquiera (sin login) puede ver de una barbería: nunca el correo del dueño ni
    datos de las cuentas del equipo."""

    horario = serializers.SerializerMethodField()
    barberos = serializers.SerializerMethodField()
    logo_url = serializers.SerializerMethodField()
    portada_url = serializers.SerializerMethodField()
    productos = serializers.SerializerMethodField()
    galeria = serializers.SerializerMethodField()

    class Meta:
        model = Barberia
        fields = [
            "nombre", "slug", "eslogan", "tema", "logo_url", "portada_url", "telefono", "direccion",
            "instagram", "tiktok", "facebook",
            "tarifa_reserva", "horas_minimas_cancelacion", "horario", "barberos", "productos", "galeria",
        ]

    def get_galeria(self, barberia):
        """Últimos trabajos del local y de sus barberos activos (para inspirar al cliente)."""
        trabajos = (
            TrabajoFoto.objects.filter(barberia=barberia)
            .exclude(barbero__activo=False)
            .select_related("barbero")[:MAX_GALERIA]
        )
        return [_trabajo(t, con_barbero=True) for t in trabajos]

    def get_logo_url(self, barberia):
        return url_imagen(barberia.logo_id)

    def get_portada_url(self, barberia):
        return url_imagen(barberia.portada_id)

    def get_productos(self, barberia):
        """Productos a la venta en el local (sin costo ni stock exacto: eso es del dueño)."""
        productos = barberia.productos.filter(activo=True, visible_para_clientes=True, stock__gt=0)[:30]
        return [
            {"id": p.id, "nombre": p.nombre, "descripcion": p.descripcion, "precio": str(p.precio),
             "imagen_url": url_imagen(p.imagen_id), "maximo": min(p.stock, 10)}
            for p in productos
        ]

    def get_horario(self, barberia):
        horarios = [h for h in barberia.horarios.all() if h.barbero_id is None]
        return HorarioDiaSerializer(sorted(horarios, key=lambda h: h.dia_semana), many=True).data

    def get_barberos(self, barberia):
        activos = [b for b in barberia.barberos.all() if b.activo]
        return BarberoPublicoSerializer(activos, many=True).data
