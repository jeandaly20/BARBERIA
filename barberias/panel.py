"""API del panel: el espacio propio de cada barbería.

- El DUEÑO gestiona todo lo de su barbería: agenda de todos, servicios, extras, equipo,
  horarios, bloqueos, ajustes, clientes y la bitácora de auditoría.
- Cada BARBERO ve y gestiona solo lo suyo: su agenda, sus clientes, su horario y sus bloqueos.

Todo se filtra por `request.user.barberia`: es imposible ver o tocar datos de otra barbería
aunque se adivine un id (cada consulta parte de la barbería del usuario)."""
from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.db.models import Count, F, Max, Q, Sum
from django.utils import timezone
from rest_framework import mixins, permissions, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from citas.models import Cita, Extra, Servicio
from core.auditoria import registrar
from core.permissions import EsEquipo, EsPropietario, EsPropietarioParaEscribir
from usuarios.models import Usuario
from .equipo import quitar_acceso, vincular_cuenta
from .marca import (
    TEMAS, RedesMixin, campo_red, guardar_imagen, reemplazar_imagen, temas_para_elegir, url_imagen, variables_tema,
)
from .models import Barberia, Barbero, Bloqueo, HorarioDia, RegistroAuditoria, TrabajoFoto, validar_horario

# --------------------------------------------------------------------------- utilidades


class PanelMixin:
    permission_classes = [permissions.IsAuthenticated, EsEquipo]

    @property
    def barberia(self):
        return self.request.user.barberia

    @property
    def soy_dueno(self):
        return self.request.user.es_propietario

    def mi_barbero(self):
        return Barbero.objects.filter(usuario=self.request.user, barberia=self.barberia).first()


def _validar_rango(valor, minimo, maximo, nombre):
    if valor < minimo or valor > maximo:
        raise serializers.ValidationError(f"{nombre} debe estar entre {minimo} y {maximo}.")
    return valor


# --------------------------------------------------------------------------- resumen


class ResumenView(PanelMixin, APIView):
    """Datos de inicio del panel: quién soy, mi barbería y números rápidos."""

    def get(self, request):
        user = request.user
        barberia = self.barberia
        hoy = timezone.localdate()
        inicio_mes = hoy.replace(day=1)
        inicio_semana = hoy - timedelta(days=hoy.weekday())

        citas = Cita.objects.filter(barberia=barberia)
        mi_barbero = self.mi_barbero()
        if not self.soy_dueno:
            citas = citas.filter(barbero=mi_barbero)

        activas = citas.exclude(estado__in=[Cita.ESTADO_CANCELADA, Cita.ESTADO_EXPIRADA])
        del_mes = activas.filter(fecha__gte=inicio_mes, fecha__lte=hoy)
        completadas_mes = del_mes.filter(estado=Cita.ESTADO_COMPLETADA)

        datos = {
            "yo": {
                "nombre": user.nombre or user.email,
                "email": user.email,
                "rol": user.rol,
                "barbero_id": mi_barbero.id if mi_barbero else None,
            },
            "barberia": {
                "nombre": barberia.nombre,
                "slug": barberia.slug,
                "link_reservas": f"/b/{barberia.slug}/",
                "activa": barberia.activa,
                "eslogan": barberia.eslogan,
                "tema": barberia.tema,
                "colores": variables_tema(barberia.tema),
                "logo_url": url_imagen(barberia.logo_id),
                "portada_url": url_imagen(barberia.portada_id),
            },
            "numeros": {
                "citas_hoy": activas.filter(fecha=hoy).count(),
                "pendientes_hoy": activas.filter(fecha=hoy, estado=Cita.ESTADO_CONFIRMADA).count(),
                "citas_semana": activas.filter(fecha__gte=inicio_semana, fecha__lt=inicio_semana + timedelta(days=7)).count(),
                "completadas_mes": completadas_mes.count(),
                "no_shows_mes": del_mes.filter(estado=Cita.ESTADO_NO_SHOW).count(),
                "ingresos_mes": str(completadas_mes.aggregate(t=Sum(F("precio_total") - F("total_productos")))["t"] or Decimal("0.00")),
            },
        }
        if self.soy_dueno:
            datos["por_barbero"] = [
                {
                    "id": b["barbero"],
                    "nombre": b["barbero__nombre"],
                    "completadas": b["n"],
                    "ingresos": str(b["total"] or Decimal("0.00")),
                }
                for b in completadas_mes.values("barbero", "barbero__nombre")
                .annotate(n=Count("id"), total=Sum(F("precio_total") - F("total_productos")))
                .order_by("-total")
            ]
        return Response(datos)


# --------------------------------------------------------------------------- servicios / extras


class ServicioPanelSerializer(serializers.ModelSerializer):
    imagen_url = serializers.SerializerMethodField()

    class Meta:
        model = Servicio
        fields = ["id", "nombre", "descripcion", "imagen_url", "precio", "duracion_minutos", "precio_desde", "activo"]

    def get_imagen_url(self, servicio):
        return url_imagen(getattr(servicio, "imagen_id", None))

    def validate_descripcion(self, valor):
        return valor.strip()

    def validate_nombre(self, valor):
        valor = valor.strip()
        if not valor:
            raise serializers.ValidationError("El nombre es obligatorio.")
        return valor

    def validate_precio(self, valor):
        return _validar_rango(valor, Decimal("0"), Decimal("1000"), "El precio")

    def validate_duracion_minutos(self, valor):
        return _validar_rango(valor, 5, 480, "La duración (minutos)")


class ExtraPanelSerializer(ServicioPanelSerializer):
    class Meta:
        model = Extra
        fields = ["id", "nombre", "precio", "duracion_minutos", "activo"]


class _CatalogoViewSet(PanelMixin, viewsets.ModelViewSet):
    """Todo el equipo puede ver el catálogo; solo el dueño lo cambia. "Borrar" en realidad
    desactiva (las citas pasadas siguen apuntando al servicio)."""

    permission_classes = [permissions.IsAuthenticated, EsEquipo, EsPropietarioParaEscribir]
    pagination_class = None
    modelo = None
    nombre_auditoria = ""

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return self.modelo.objects.none()
        return self.modelo.objects.filter(barberia=self.barberia).order_by("-activo", "id")

    def perform_create(self, serializer):
        objeto = serializer.save(barberia=self.barberia)
        registrar(self.request, f"{self.nombre_auditoria}.creado", objeto, nombre=objeto.nombre)

    def perform_update(self, serializer):
        objeto = serializer.save()
        registrar(self.request, f"{self.nombre_auditoria}.editado", objeto, cambios=serializer.validated_data)

    def destroy(self, request, *args, **kwargs):
        objeto = self.get_object()
        objeto.activo = False
        objeto.save(update_fields=["activo"])
        registrar(request, f"{self.nombre_auditoria}.desactivado", objeto, nombre=objeto.nombre)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ServicioPanelViewSet(_CatalogoViewSet):
    serializer_class = ServicioPanelSerializer
    modelo = Servicio
    nombre_auditoria = "servicio"

    @action(detail=True, methods=["post", "delete"], parser_classes=[MultiPartParser, FormParser])
    def imagen(self, request, pk=None):
        """Foto de referencia del servicio (solo el dueño)."""
        servicio = self.get_object()
        nueva = guardar_imagen(self.barberia, request.FILES.get("imagen")) if request.method == "POST" else None
        reemplazar_imagen(servicio, "imagen", nueva)
        registrar(request, "servicio.foto_cambiada", servicio, nombre=servicio.nombre)
        return Response(self.get_serializer(servicio).data)


class ExtraPanelViewSet(_CatalogoViewSet):
    serializer_class = ExtraPanelSerializer
    modelo = Extra
    nombre_auditoria = "extra"


# --------------------------------------------------------------------------- equipo


class BarberoPanelSerializer(RedesMixin, serializers.ModelSerializer):
    servicios = serializers.PrimaryKeyRelatedField(
        queryset=Servicio.objects.all(), many=True, required=False
    )
    email = serializers.EmailField(write_only=True, required=False, allow_blank=True)
    cuenta_email = serializers.SerializerMethodField()
    tiene_horario_propio = serializers.SerializerMethodField()
    foto_url = serializers.SerializerMethodField()
    instagram = campo_red()
    tiktok = campo_red()
    facebook = campo_red()

    class Meta:
        model = Barbero
        fields = [
            "id", "nombre", "activo", "orden", "servicios", "email", "cuenta_email",
            "tiene_horario_propio", "foto_url", "especialidad", "instagram", "tiktok", "facebook",
        ]
        read_only_fields = ["activo"]

    def get_foto_url(self, barbero):
        return url_imagen(barbero.foto_id)

    def validate_especialidad(self, valor):
        return valor.strip()

    def get_cuenta_email(self, barbero):
        return barbero.usuario.email if barbero.usuario_id else None

    def get_tiene_horario_propio(self, barbero):
        return barbero.horarios.exists()

    def validate_nombre(self, valor):
        valor = valor.strip()
        if not valor:
            raise serializers.ValidationError("El nombre es obligatorio.")
        return valor

    def validate_servicios(self, servicios):
        barberia = self.context["request"].user.barberia
        if any(s.barberia_id != barberia.id for s in servicios):
            raise serializers.ValidationError("Hay servicios que no son de tu barbería.")
        return servicios


class BarberoPanelViewSet(PanelMixin, viewsets.ModelViewSet):
    serializer_class = BarberoPanelSerializer
    permission_classes = [permissions.IsAuthenticated, EsEquipo, EsPropietarioParaEscribir]
    pagination_class = None

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Barbero.objects.none()
        return (
            Barbero.objects.filter(barberia=self.barberia)
            .select_related("usuario")
            .prefetch_related("servicios")
            .order_by("-activo", "orden", "id")
        )

    def perform_create(self, serializer):
        email = serializer.validated_data.pop("email", "")
        with transaction.atomic():
            barbero = serializer.save(barberia=self.barberia)
            if email:
                vincular_cuenta(barbero, email)
        registrar(self.request, "barbero.creado", barbero, nombre=barbero.nombre, con_cuenta=bool(email))

    def perform_update(self, serializer):
        email = serializer.validated_data.pop("email", "")
        with transaction.atomic():
            barbero = serializer.save()
            if email and (barbero.usuario is None or barbero.usuario.email.lower() != email.lower()):
                if barbero.usuario is not None:
                    quitar_acceso(barbero)
                vincular_cuenta(barbero, email)
        registrar(self.request, "barbero.editado", barbero, nombre=barbero.nombre)

    def destroy(self, request, *args, **kwargs):
        """Da de baja al barbero: deja de aparecer para reservar y pierde el acceso al panel.
        Si tiene citas futuras, primero hay que cancelarlas o atenderlas."""
        barbero = self.get_object()
        futuras = Cita.objects.filter(
            barbero=barbero, fecha__gte=timezone.localdate(),
            estado__in=[Cita.ESTADO_PENDIENTE_PAGO, Cita.ESTADO_CONFIRMADA],
        ).count()
        if futuras:
            raise serializers.ValidationError(
                f"{barbero.nombre} tiene {futuras} cita(s) pendiente(s). Cancélalas antes de darlo de baja."
            )
        if barbero.usuario_id == request.user.id:
            raise serializers.ValidationError("No puedes darte de baja a ti mismo.")
        with transaction.atomic():
            barbero.activo = False
            barbero.save(update_fields=["activo"])
            quitar_acceso(barbero)
        registrar(request, "barbero.dado_de_baja", barbero, nombre=barbero.nombre)
        return Response(status=status.HTTP_204_NO_CONTENT)

    def get_permissions(self):
        if self.action == "foto":
            # La foto de perfil la cambia el dueño o el propio barbero (se revisa abajo).
            return [permissions.IsAuthenticated(), EsEquipo()]
        return super().get_permissions()

    @action(detail=True, methods=["post", "delete"], parser_classes=[MultiPartParser, FormParser])
    def foto(self, request, pk=None):
        barbero = self.get_object()
        if not self.soy_dueno and barbero.usuario_id != request.user.id:
            raise serializers.ValidationError("Solo puedes cambiar tu propia foto.")
        nueva = guardar_imagen(self.barberia, request.FILES.get("imagen")) if request.method == "POST" else None
        reemplazar_imagen(barbero, "foto", nueva)
        registrar(request, "barbero.foto_cambiada", barbero, nombre=barbero.nombre)
        return Response(self.get_serializer(barbero).data)

    @action(detail=True, methods=["post"])
    def reactivar(self, request, pk=None):
        barbero = self.get_object()
        barbero.activo = True
        barbero.save(update_fields=["activo"])
        registrar(request, "barbero.reactivado", barbero, nombre=barbero.nombre)
        return Response(self.get_serializer(barbero).data)


# --------------------------------------------------------------------------- horarios


class DiaHorarioSerializer(serializers.Serializer):
    dia_semana = serializers.IntegerField(min_value=0, max_value=6)
    abierto = serializers.BooleanField()
    apertura = serializers.TimeField(format="%H:%M")
    cierre = serializers.TimeField(format="%H:%M")
    almuerzo_inicio = serializers.TimeField(format="%H:%M", allow_null=True, required=False)
    almuerzo_fin = serializers.TimeField(format="%H:%M", allow_null=True, required=False)

    def validate(self, data):
        from django.core.exceptions import ValidationError as DjangoValidationError

        try:
            validar_horario(
                data["apertura"], data["cierre"], data.get("almuerzo_inicio"), data.get("almuerzo_fin")
            )
        except DjangoValidationError as e:
            raise serializers.ValidationError(e.messages)
        return data


class HorarioPanelView(PanelMixin, APIView):
    """GET: horario del local y de cada barbero. PUT: guarda los 7 días del local
    (`barbero` vacío, solo el dueño) o de un barbero (el dueño, o ese mismo barbero).
    DELETE ?barbero=<id>: ese barbero vuelve a usar el horario del local."""

    def get(self, request):
        horarios = HorarioDia.objects.filter(barberia=self.barberia).select_related("barbero")
        local = [h for h in horarios if h.barbero_id is None]
        por_barbero = {}
        for h in horarios:
            if h.barbero_id is not None:
                por_barbero.setdefault(str(h.barbero_id), []).append(h)
        return Response({
            "local": DiaHorarioSerializer(sorted(local, key=lambda h: h.dia_semana), many=True).data,
            "barberos": {
                k: DiaHorarioSerializer(sorted(v, key=lambda h: h.dia_semana), many=True).data
                for k, v in por_barbero.items()
            },
        })

    def _barbero_objetivo(self, request, barbero_id):
        if not barbero_id:
            if not self.soy_dueno:
                raise serializers.ValidationError("Solo el dueño cambia el horario del local.")
            return None
        barbero = Barbero.objects.filter(pk=barbero_id, barberia=self.barberia).first()
        if barbero is None:
            raise serializers.ValidationError("Barbero no encontrado.")
        if not self.soy_dueno and barbero.usuario_id != request.user.id:
            raise serializers.ValidationError("Solo puedes cambiar tu propio horario.")
        return barbero

    def put(self, request):
        barbero = self._barbero_objetivo(request, request.data.get("barbero"))
        dias = DiaHorarioSerializer(data=request.data.get("dias", []), many=True)
        dias.is_valid(raise_exception=True)
        if sorted(d["dia_semana"] for d in dias.validated_data) != list(range(7)):
            raise serializers.ValidationError("Envía los 7 días de la semana (0=lunes ... 6=domingo).")

        with transaction.atomic():
            HorarioDia.objects.filter(barberia=self.barberia, barbero=barbero).delete()
            HorarioDia.objects.bulk_create([
                HorarioDia(barberia=self.barberia, barbero=barbero, **d) for d in dias.validated_data
            ])
        registrar(
            request, "horario.actualizado", barbero or self.barberia,
            de=barbero.nombre if barbero else "local",
        )
        return self.get(request)

    def delete(self, request):
        barbero = self._barbero_objetivo(request, request.query_params.get("barbero"))
        if barbero is None:
            raise serializers.ValidationError("Indica el barbero.")
        HorarioDia.objects.filter(barberia=self.barberia, barbero=barbero).delete()
        registrar(request, "horario.usa_el_del_local", barbero, de=barbero.nombre)
        return self.get(request)


# --------------------------------------------------------------------------- bloqueos


class BloqueoSerializer(serializers.ModelSerializer):
    hora_inicio = serializers.TimeField(format="%H:%M", allow_null=True, required=False)
    hora_fin = serializers.TimeField(format="%H:%M", allow_null=True, required=False)
    barbero_nombre = serializers.CharField(source="barbero.nombre", read_only=True, default=None)

    class Meta:
        model = Bloqueo
        fields = ["id", "barbero", "barbero_nombre", "fecha", "hora_inicio", "hora_fin", "motivo"]

    def validate(self, data):
        inicio, fin = data.get("hora_inicio"), data.get("hora_fin")
        if (inicio is None) != (fin is None):
            raise serializers.ValidationError("Indica hora de inicio y de fin, o ninguna (todo el día).")
        if inicio and fin and inicio >= fin:
            raise serializers.ValidationError("La hora de inicio debe ser antes de la de fin.")
        if data["fecha"] < timezone.localdate():
            raise serializers.ValidationError("No se puede bloquear una fecha pasada.")
        barbero = data.get("barbero")
        user = self.context["request"].user
        if barbero is not None and barbero.barberia_id != user.barberia_id:
            raise serializers.ValidationError("Ese barbero no es de tu barbería.")
        return data


class BloqueoViewSet(PanelMixin, mixins.ListModelMixin, mixins.CreateModelMixin,
                     mixins.DestroyModelMixin, viewsets.GenericViewSet):
    serializer_class = BloqueoSerializer
    pagination_class = None

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Bloqueo.objects.none()
        qs = Bloqueo.objects.filter(
            barberia=self.barberia, fecha__gte=timezone.localdate()
        ).select_related("barbero")
        if not self.soy_dueno:
            qs = qs.filter(Q(barbero=self.mi_barbero()) | Q(barbero__isnull=True))
        return qs

    def perform_create(self, serializer):
        barbero = serializer.validated_data.get("barbero")
        if not self.soy_dueno:
            mio = self.mi_barbero()
            if mio is None or (barbero is not None and barbero.pk != mio.pk):
                raise serializers.ValidationError("Solo puedes bloquear tus propias horas.")
            barbero = mio
        bloqueo = serializer.save(barberia=self.barberia, barbero=barbero)
        registrar(self.request, "bloqueo.creado", bloqueo, fecha=bloqueo.fecha, motivo=bloqueo.motivo)

    def create(self, request, *args, **kwargs):
        respuesta = super().create(request, *args, **kwargs)
        bloqueo = Bloqueo.objects.get(pk=respuesta.data["id"])
        respuesta.data["citas_en_conflicto"] = _citas_en_conflicto(bloqueo)
        return respuesta

    def perform_destroy(self, instance):
        if not self.soy_dueno and instance.barbero_id != getattr(self.mi_barbero(), "pk", None):
            raise serializers.ValidationError("Solo puedes quitar tus propios bloqueos.")
        registrar(self.request, "bloqueo.eliminado", instance, fecha=instance.fecha)
        instance.delete()


def _citas_en_conflicto(bloqueo):
    """Citas ya agendadas que caen dentro de un bloqueo nuevo (para avisarle al equipo que
    tiene que reprogramarlas o cancelarlas)."""
    citas = Cita.objects.filter(
        barberia=bloqueo.barberia, fecha=bloqueo.fecha,
        estado__in=[Cita.ESTADO_PENDIENTE_PAGO, Cita.ESTADO_CONFIRMADA],
    )
    if bloqueo.barbero_id:
        citas = citas.filter(barbero=bloqueo.barbero)
    if not bloqueo.todo_el_dia:
        citas = citas.filter(hora_inicio__lt=bloqueo.hora_fin, hora_fin__gt=bloqueo.hora_inicio)
    return citas.count()


# --------------------------------------------------------------------------- ajustes


class BarberiaAjustesSerializer(RedesMixin, serializers.ModelSerializer):
    instagram = campo_red()
    tiktok = campo_red()
    facebook = campo_red()
    logo_url = serializers.SerializerMethodField()
    portada_url = serializers.SerializerMethodField()
    fondo_login_url = serializers.SerializerMethodField()
    fondo_pc_url = serializers.SerializerMethodField()
    fondo_movil_url = serializers.SerializerMethodField()
    foto_lateral_url = serializers.SerializerMethodField()

    class Meta:
        model = Barberia
        fields = [
            "nombre", "slug", "eslogan", "tema", "logo_url", "portada_url", "fondo_login_url",
            "fondo_pc_url", "fondo_movil_url", "foto_lateral_url", "telefono", "direccion",
            "instagram", "tiktok", "facebook",
            "email_notificaciones", "tarifa_reserva", "horas_minimas_cancelacion",
        ]
        read_only_fields = ["slug"]

    def get_logo_url(self, barberia):
        return url_imagen(barberia.logo_id)

    def get_portada_url(self, barberia):
        return url_imagen(barberia.portada_id)

    def get_fondo_login_url(self, barberia):
        return url_imagen(barberia.fondo_login_id)

    def get_fondo_pc_url(self, barberia):
        return url_imagen(barberia.fondo_pc_id)

    def get_fondo_movil_url(self, barberia):
        return url_imagen(barberia.fondo_movil_id)

    def get_foto_lateral_url(self, barberia):
        return url_imagen(barberia.foto_lateral_id)

    def validate_nombre(self, valor):
        valor = valor.strip()
        if not valor:
            raise serializers.ValidationError("El nombre es obligatorio.")
        return valor

    def validate_eslogan(self, valor):
        return valor.strip()

    def validate_tema(self, valor):
        if valor not in TEMAS:
            raise serializers.ValidationError("Color no válido.")
        return valor

    def validate_tarifa_reserva(self, valor):
        return _validar_rango(valor, Decimal("0"), Decimal("50"), "La tarifa de reserva")

    def validate_horas_minimas_cancelacion(self, valor):
        return _validar_rango(valor, 0, 72, "Las horas mínimas para cancelar")


class AjustesView(PanelMixin, APIView):
    def get_permissions(self):
        permisos = super().get_permissions()
        if self.request.method not in permissions.SAFE_METHODS:
            permisos.append(EsPropietario())
        return permisos

    def get(self, request):
        datos = dict(BarberiaAjustesSerializer(self.barberia).data)
        datos["temas"] = temas_para_elegir()
        return Response(datos)

    def patch(self, request):
        serializer = BarberiaAjustesSerializer(self.barberia, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        registrar(request, "barberia.ajustes", self.barberia, cambios=serializer.validated_data)
        return Response(serializer.data)


class MarcaImagenView(PanelMixin, APIView):
    """POST (archivo en el campo "imagen"): sube el logo o la portada. DELETE: la quita."""

    permission_classes = [permissions.IsAuthenticated, EsPropietario]
    parser_classes = [MultiPartParser, FormParser]
    CAMPOS = {"logo", "portada", "fondo_login", "fondo_pc", "fondo_movil", "foto_lateral"}

    def _campo(self, campo):
        if campo not in self.CAMPOS:
            raise serializers.ValidationError("Esa imagen no se puede subir aquí.")
        return campo

    def post(self, request, campo):
        campo = self._campo(campo)
        nueva = guardar_imagen(self.barberia, request.FILES.get("imagen"))
        reemplazar_imagen(self.barberia, campo, nueva)
        registrar(request, f"barberia.{campo}_cambiado", self.barberia)
        return Response({"url": url_imagen(nueva.pk)})

    def delete(self, request, campo):
        campo = self._campo(campo)
        reemplazar_imagen(self.barberia, campo, None)
        registrar(request, f"barberia.{campo}_quitado", self.barberia)
        return Response({"url": None})


# --------------------------------------------------------------------------- mi cuenta


class MiCuentaView(PanelMixin, APIView):
    """Mis datos dentro del panel: mi nombre, mi teléfono y el nombre con el que me ven los
    clientes al reservar (si atiendo como barbero)."""

    CAMPOS_PERFIL = ["especialidad", "instagram", "tiktok", "facebook"]

    def _datos(self, request):
        barbero = self.mi_barbero()
        datos = {
            "nombre": request.user.nombre, "email": request.user.email, "telefono": request.user.telefono,
            "nombre_barbero": barbero.nombre if barbero else None,
            "barbero_id": barbero.id if barbero else None,
        }
        if barbero:
            datos.update({c: getattr(barbero, c) for c in self.CAMPOS_PERFIL})
            datos["foto_url"] = url_imagen(barbero.foto_id)
        return datos

    def get(self, request):
        return Response(self._datos(request))

    def patch(self, request):
        user = request.user
        cambios = []
        if "nombre" in request.data:
            user.nombre = str(request.data["nombre"]).strip()[:150]
            cambios.append("nombre")
        if "telefono" in request.data:
            user.telefono = str(request.data["telefono"]).strip()[:20]
            cambios.append("telefono")
        barbero = self.mi_barbero()
        nombre_barbero = None
        if barbero is not None and "nombre_barbero" in request.data:
            nombre_barbero = str(request.data["nombre_barbero"]).strip()[:80]
            if not nombre_barbero:
                raise serializers.ValidationError("El nombre que ven los clientes no puede quedar vacío.")
        perfil = {}
        if barbero is not None:
            entrada = {c: request.data[c] for c in self.CAMPOS_PERFIL if c in request.data}
            if entrada:
                validador = BarberoPanelSerializer(barbero, data=entrada, partial=True, context={"request": request})
                validador.is_valid(raise_exception=True)
                perfil = validador.validated_data
        with transaction.atomic():
            if cambios:
                user.save(update_fields=cambios)
            if nombre_barbero:
                barbero.nombre = nombre_barbero
            for campo, valor in perfil.items():
                setattr(barbero, campo, valor)
            if nombre_barbero or perfil:
                barbero.save()
        registrar(request, "usuario.datos_editados", user)
        return Response(self._datos(request))


# --------------------------------------------------------------------------- trabajos (portafolio)


class TrabajoSerializer(serializers.ModelSerializer):
    url = serializers.SerializerMethodField()
    barbero_nombre = serializers.CharField(source="barbero.nombre", read_only=True, default=None)

    class Meta:
        model = TrabajoFoto
        fields = ["id", "url", "descripcion", "barbero", "barbero_nombre", "creado_en"]
        read_only_fields = ["barbero"]

    def get_url(self, trabajo):
        return url_imagen(trabajo.imagen_id)


class TrabajoViewSet(PanelMixin, mixins.ListModelMixin, mixins.DestroyModelMixin, viewsets.GenericViewSet):
    """Fotos de cortes. Cada barbero sube y borra las suyas; el dueño, las de todos y las del
    local (referencias / tendencias). POST multipart: imagen, descripcion y (solo el dueño)
    barbero vacío = del local."""

    serializer_class = TrabajoSerializer
    pagination_class = None
    parser_classes = [MultiPartParser, FormParser]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return TrabajoFoto.objects.none()
        qs = TrabajoFoto.objects.filter(barberia=self.barberia).select_related("barbero")
        if not self.soy_dueno:
            qs = qs.filter(barbero=self.mi_barbero())
        return qs

    def create(self, request, *args, **kwargs):
        if TrabajoFoto.objects.filter(barberia=self.barberia).count() >= TrabajoFoto.MAX_POR_BARBERIA:
            raise serializers.ValidationError("Llegaste al máximo de fotos. Borra algunas antiguas para subir nuevas.")
        if self.soy_dueno:
            barbero_id = request.data.get("barbero") or None
            barbero = None
            if barbero_id:
                barbero = Barbero.objects.filter(pk=barbero_id, barberia=self.barberia).first()
                if barbero is None:
                    raise serializers.ValidationError("Ese barbero no es de tu barbería.")
        else:
            barbero = self.mi_barbero()
            if barbero is None:
                raise serializers.ValidationError("Tu cuenta no tiene perfil de barbero.")
        descripcion = str(request.data.get("descripcion", "")).strip()[:80]
        imagen = guardar_imagen(self.barberia, request.FILES.get("imagen"))
        trabajo = TrabajoFoto.objects.create(
            barberia=self.barberia, barbero=barbero, imagen=imagen, descripcion=descripcion
        )
        registrar(request, "trabajo.subido", trabajo, de=barbero.nombre if barbero else "local")
        return Response(TrabajoSerializer(trabajo).data, status=status.HTTP_201_CREATED)

    def perform_destroy(self, instance):
        registrar(self.request, "trabajo.borrado", instance)
        imagen_id = instance.imagen_id
        instance.delete()
        from .models import Imagen

        Imagen.objects.filter(pk=imagen_id).delete()


# --------------------------------------------------------------------------- clientes


class ClientesView(PanelMixin, APIView):
    """Clientes que reservaron en esta barbería (solo ellos: nunca la base completa de la
    plataforma). Un barbero ve solo a los clientes que atendió él."""

    def get(self, request):
        filtro = Q(citas__barberia=self.barberia)
        if not self.soy_dueno:
            filtro &= Q(citas__barbero=self.mi_barbero())
        buscar = request.query_params.get("q", "").strip()[:60]

        clientes = Usuario.objects.filter(filtro, is_active=True)
        if buscar:
            clientes = clientes.filter(Q(nombre__icontains=buscar) | Q(email__icontains=buscar) | Q(telefono__icontains=buscar))
        clientes = (
            clientes.annotate(
                total=Count("citas", filter=filtro, distinct=True),
                completadas=Count("citas", filter=filtro & Q(citas__estado=Cita.ESTADO_COMPLETADA), distinct=True),
                no_shows=Count("citas", filter=filtro & Q(citas__estado=Cita.ESTADO_NO_SHOW), distinct=True),
                ultima=Max("citas__fecha", filter=filtro),
            )
            .order_by("-ultima")[:300]
        )
        return Response([
            {
                "id": c.id, "nombre": c.nombre or c.email.split("@")[0], "email": c.email,
                "telefono": c.telefono, "total": c.total, "completadas": c.completadas,
                "no_shows": c.no_shows, "ultima": c.ultima,
            }
            for c in clientes
        ])


# --------------------------------------------------------------------------- auditoría


class AuditoriaView(PanelMixin, APIView):
    permission_classes = [permissions.IsAuthenticated, EsPropietario]

    def get(self, request):
        registros = (
            RegistroAuditoria.objects.filter(barberia=request.user.barberia)
            .select_related("usuario")[:200]
        )
        return Response([
            {
                "fecha": r.fecha, "usuario": r.usuario.email if r.usuario else None,
                "accion": r.accion, "objeto": f"{r.objeto_tipo} {r.objeto_id}".strip(),
                "detalle": r.detalle,
            }
            for r in registros
        ])

