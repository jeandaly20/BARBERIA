from datetime import datetime, timedelta

from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework import serializers

from barberias.models import Barbero
from core.utils import MINUTOS_EXPIRACION_PAGO
from ventas.reservas import guardar_en_cita, total_de, validar_productos
from .agenda import barberos_para_servicio, bloqueos_del_dia, esta_libre
from .models import Cita, Extra, Servicio
from .pricing import calcular_totales

MENSAJE_HORARIO_NO_DISPONIBLE = "Ese horario ya no está disponible para el servicio elegido."

# Un cliente no puede tener más de estas reservas esperando pago a la vez: evita que alguien
# (o un bot) "acapare" todos los turnos sin pagar.
MAX_PENDIENTES_POR_CLIENTE = 3


class ServicioSerializer(serializers.ModelSerializer):
    imagen_url = serializers.SerializerMethodField()

    class Meta:
        model = Servicio
        fields = ["id", "nombre", "descripcion", "imagen_url", "precio", "duracion_minutos", "precio_desde"]

    def get_imagen_url(self, servicio):
        return f"/media/i/{servicio.imagen_id}/" if servicio.imagen_id else None


class ExtraSerializer(serializers.ModelSerializer):
    class Meta:
        model = Extra
        fields = ["id", "nombre", "precio", "duracion_minutos"]


class CitaSerializer(serializers.ModelSerializer):
    servicio = serializers.PrimaryKeyRelatedField(
        queryset=Servicio.objects.filter(activo=True).select_related("barberia")
    )
    barbero = serializers.PrimaryKeyRelatedField(
        queryset=Barbero.objects.filter(activo=True).select_related("barberia"),
        required=False, allow_null=True,
        help_text="Con quién se atiende. Obligatorio si la barbería tiene más de un barbero para ese servicio.",
    )
    productos = serializers.ListField(
        child=serializers.DictField(), write_only=True, required=False,
        help_text='Productos a llevar: [{"producto": id, "cantidad": n}]. Se suman al total.',
    )
    productos_detalle = serializers.SerializerMethodField()
    extras = serializers.PrimaryKeyRelatedField(
        queryset=Extra.objects.filter(activo=True), many=True, required=False
    )
    barberia = serializers.SlugRelatedField(slug_field="slug", read_only=True)
    barberia_nombre = serializers.CharField(source="barberia.nombre", read_only=True)
    servicio_nombre = serializers.CharField(source="servicio.nombre", read_only=True)
    barbero_nombre = serializers.CharField(source="barbero.nombre", read_only=True)
    cliente_nombre = serializers.SerializerMethodField()
    cliente_telefono = serializers.CharField(source="cliente.telefono", read_only=True)

    class Meta:
        model = Cita
        fields = [
            "id", "barberia", "barberia_nombre", "barbero", "barbero_nombre",
            "servicio", "servicio_nombre", "extras", "fecha", "hora_inicio", "tipo_pago",
            "hora_fin", "precio_total", "total_productos", "monto_a_pagar_online", "estado",
            "saldo_pagado_en_persona", "cliente_nombre", "cliente_telefono", "creado_en",
            "productos", "productos_detalle",
        ]
        read_only_fields = [
            "id", "hora_fin", "precio_total", "total_productos", "monto_a_pagar_online", "estado",
            "saldo_pagado_en_persona", "creado_en",
        ]
        # DRF agregaría solo un validador por la restricción única (barbero, fecha, hora) que
        # obliga a mandar el barbero. La unicidad ya la garantizan el bloqueo de create() y la
        # base de datos.
        validators = []

    def get_productos_detalle(self, cita):
        return [
            {"nombre": r.producto.nombre, "cantidad": r.cantidad, "subtotal": str(r.subtotal)}
            for r in cita.productos_reservados.all()
        ]

    def get_cliente_nombre(self, cita):
        return cita.cliente.nombre or cita.cliente.email.split("@")[0]

    def validate_servicio(self, servicio):
        if not servicio.activo:
            raise serializers.ValidationError("Este servicio ya no está disponible.")
        if not servicio.barberia.activa:
            raise serializers.ValidationError("Esta barbería no está recibiendo reservas por ahora.")
        return servicio

    def validate(self, data):
        servicio = data["servicio"]
        barberia = servicio.barberia
        extras = data.get("extras", [])
        barbero = data.get("barbero")

        if any(e.barberia_id != barberia.id for e in extras):
            raise serializers.ValidationError("Los extras elegidos no pertenecen a esta barbería.")
        if barbero is not None:
            if barbero.barberia_id != barberia.id:
                raise serializers.ValidationError("Ese barbero no trabaja en esta barbería.")
            if not barbero.hace_servicio(servicio):
                raise serializers.ValidationError(f"{barbero.nombre} no hace este servicio.")
        else:
            # El cliente elige siempre con quién se atiende. Solo si hay un único barbero que
            # hace ese servicio se le asigna directamente.
            posibles = barberos_para_servicio(barberia, servicio)
            if len(posibles) != 1:
                raise serializers.ValidationError(
                    "Elige con qué barbero quieres tu cita." if posibles else "Nadie hace este servicio por ahora."
                )
            data["barbero"] = posibles[0]

        cliente = self.context["request"].user
        pendientes = Cita.objects.filter(
            cliente=cliente, estado=Cita.ESTADO_PENDIENTE_PAGO, expira_en__gte=timezone.now()
        ).count()
        if pendientes >= MAX_PENDIENTES_POR_CLIENTE:
            raise serializers.ValidationError(
                "Tienes reservas esperando pago. Completa o cancela esas antes de hacer otra."
            )

        data["_productos"] = validar_productos(barberia, data.get("productos"))
        data["_totales"] = calcular_totales(
            servicio, extras, barberia.tarifa_reserva, total_de(data["_productos"])
        )
        # Chequeo rápido (sin bloqueo) para responder de una si el horario ya está tomado; el
        # chequeo definitivo se repite dentro del bloqueo en create().
        if not self._candidatos_libres(data):
            raise serializers.ValidationError(MENSAJE_HORARIO_NO_DISPONIBLE)
        return data

    def _candidatos(self, data):
        return [data["barbero"]]

    def _candidatos_libres(self, data):
        bloqueos = bloqueos_del_dia(data["servicio"].barberia, data["fecha"])
        duracion = data["_totales"]["duracion_minutos"]
        return [
            b for b in self._candidatos(data)
            if esta_libre(b, data["fecha"], data["hora_inicio"], duracion, bloqueos)
        ]

    def create(self, validated_data):
        extras = validated_data.pop("extras", [])
        entradas_productos = validated_data.pop("productos", None)
        validated_data.pop("_productos", None)
        totales = validated_data["_totales"]
        servicio = validated_data["servicio"]
        fecha = validated_data["fecha"]
        tipo_pago = validated_data.get("tipo_pago", Cita.TIPO_PAGO_DEPOSITO)
        monto_online = totales["total"] if tipo_pago == Cita.TIPO_PAGO_COMPLETO else totales["deposito"]
        hora_fin = (
            datetime.combine(fecha, validated_data["hora_inicio"])
            + timedelta(minutes=totales["duracion_minutos"])
        ).time()

        try:
            with transaction.atomic():
                bloqueos = bloqueos_del_dia(servicio.barberia, fecha)
                elegido = None
                for candidato in self._candidatos(validated_data):
                    # Bloquea la fila del barbero: dos reservas simultáneas con el MISMO barbero
                    # se atienden una detrás de otra (la segunda ve la cita de la primera); con
                    # barberos distintos no se esperan entre sí.
                    barbero = Barbero.objects.select_for_update().get(pk=candidato.pk)
                    # Las pendientes de pago vencidas ya no ocupan horario: se marcan como
                    # expiradas acá mismo (sin esperar al cron) para que no choquen con la
                    # restricción única de la base de datos.
                    Cita.objects.filter(
                        barbero=barbero, fecha=fecha,
                        estado=Cita.ESTADO_PENDIENTE_PAGO, expira_en__lt=timezone.now(),
                    ).update(estado=Cita.ESTADO_EXPIRADA)
                    if esta_libre(
                        candidato, fecha, validated_data["hora_inicio"],
                        totales["duracion_minutos"], bloqueos,
                    ):
                        elegido = candidato
                        break

                if elegido is None:
                    raise serializers.ValidationError(MENSAJE_HORARIO_NO_DISPONIBLE)

                # Se vuelve a revisar el stock con los productos bloqueados (otro cliente pudo
                # llevarse el último mientras este elegía la hora).
                productos = validar_productos(servicio.barberia, entradas_productos, bloquear=True)

                datos = {k: v for k, v in validated_data.items() if k not in ("_totales", "barbero")}
                cita = Cita.objects.create(
                    barberia=servicio.barberia,
                    barbero=elegido,
                    cliente=self.context["request"].user,
                    hora_fin=hora_fin,
                    duracion_total_minutos=totales["duracion_minutos"],
                    subtotal=totales["subtotal"],
                    tarifa_reserva=totales["tarifa_reserva"],
                    precio_total=totales["total"],
                    total_productos=totales["total_productos"],
                    monto_a_pagar_online=monto_online,
                    expira_en=timezone.now() + timedelta(minutes=MINUTOS_EXPIRACION_PAGO),
                    **datos,
                )
                cita.extras.set(extras)
                guardar_en_cita(cita, productos)
        except IntegrityError:
            raise serializers.ValidationError(MENSAJE_HORARIO_NO_DISPONIBLE)
        return cita

