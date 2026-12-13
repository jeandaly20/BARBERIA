from datetime import datetime, timedelta

from django.conf import settings
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, permissions, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from barberias.models import Barberia
from barberias.serializers import BarberiaPublicaSerializer
from core.auditoria import registrar
from core.permissions import EsClienteDuenoOEquipo, EsEquipo, PuedeGestionarCita
from pagos.paypal import PayPalError, crear_orden, link_aprobacion
from ventas.reservas import anular_ventas_de_cita
from .agenda import barberos_para_servicio, bloqueos_del_dia, turnos_del_dia
from .models import Cita, Extra, Servicio
from .notificaciones import confirmar_pago_y_notificar, enviar_email_cancelacion
from .pricing import calcular_totales
from .serializers import CitaSerializer, ExtraSerializer, ServicioSerializer


def barberias_con_detalle():
    return Barberia.objects.prefetch_related(
        "horarios", "barberos__servicios", "barberos__horarios"
    )


class BarberiaDesdeUrlMixin:
    """Resuelve la barbería del link público (/api/barberias/<slug>/...). Solo barberías
    activas: una que dejó de pagar la suscripción desaparece de la vista pública."""

    def get_barberia(self):
        if not hasattr(self, "_barberia"):
            self._barberia = get_object_or_404(
                barberias_con_detalle(), slug=self.kwargs["slug"], activa=True
            )
        return self._barberia


class BarberiaPublicaView(BarberiaDesdeUrlMixin, generics.RetrieveAPIView):
    serializer_class = BarberiaPublicaSerializer
    permission_classes = [permissions.AllowAny]

    def get_object(self):
        return self.get_barberia()


class ServicioListView(BarberiaDesdeUrlMixin, generics.ListAPIView):
    serializer_class = ServicioSerializer
    permission_classes = [permissions.AllowAny]
    pagination_class = None

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Servicio.objects.none()
        return Servicio.objects.filter(barberia=self.get_barberia(), activo=True).order_by("id")


class ExtraListView(BarberiaDesdeUrlMixin, generics.ListAPIView):
    serializer_class = ExtraSerializer
    permission_classes = [permissions.AllowAny]
    pagination_class = None

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Extra.objects.none()
        return Extra.objects.filter(barberia=self.get_barberia(), activo=True).order_by("id")


class DisponibilidadView(BarberiaDesdeUrlMixin, APIView):
    """Turnos de un día para un servicio. Con `barbero=<id>` solo los de ese barbero; sin él,
    los de cualquier barbero que haga el servicio (un turno está libre si alguno lo está)."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, slug):
        barberia = self.get_barberia()
        fecha_str = request.query_params.get("fecha")
        servicio_id = request.query_params.get("servicio")
        if not fecha_str or not servicio_id:
            raise serializers.ValidationError("Se requieren los parámetros 'fecha' y 'servicio'.")

        try:
            fecha = datetime.strptime(fecha_str, "%Y-%m-%d").date()
        except ValueError:
            raise serializers.ValidationError("El parámetro 'fecha' debe tener el formato YYYY-MM-DD.")
        if fecha > timezone.localdate() + timedelta(days=365):
            raise serializers.ValidationError("Solo se puede reservar hasta un año adelante.")

        try:
            servicio = Servicio.objects.get(pk=servicio_id, barberia=barberia, activo=True)
        except (Servicio.DoesNotExist, ValueError):
            raise serializers.ValidationError("Servicio no encontrado.")

        extra_ids = [e for e in request.query_params.get("extras", "").split(",") if e.isdigit()]
        extras = list(Extra.objects.filter(pk__in=extra_ids, barberia=barberia, activo=True))

        barberos = barberos_para_servicio(barberia, servicio)
        barbero_id = request.query_params.get("barbero")
        if barbero_id:
            barberos = [b for b in barberos if str(b.id) == barbero_id]
            if not barberos:
                raise serializers.ValidationError("Ese barbero no está disponible para este servicio.")

        totales = calcular_totales(servicio, extras, barberia.tarifa_reserva)
        turnos = turnos_del_dia(
            barberos, fecha, totales["duracion_minutos"], bloqueos_del_dia(barberia, fecha)
        )

        return Response({
            "fecha": fecha,
            "duracion_minutos": totales["duracion_minutos"],
            "cerrado": not turnos,
            "turnos": [
                {"hora": t["hora"], "disponible": t["disponible"]} for t in turnos
            ],
            "horarios_disponibles": [t["hora"] for t in turnos if t["disponible"]],
        })


class CitaViewSet(viewsets.ModelViewSet):
    """Citas. El cliente crea y ve las suyas; el dueño gestiona todas las de su barbería; cada
    barbero gestiona solo las suyas."""

    serializer_class = CitaSerializer
    http_method_names = ["get", "post", "head", "options"]
    throttle_scope = "reservas"

    ACCIONES_DE_EQUIPO = ["semana", "marcar_completada", "marcar_no_show", "confirmar_saldo"]

    def get_throttles(self):
        # El límite especial de "reservas" solo aplica a crear citas (frena bots que intentan
        # acaparar turnos); el resto usa los límites generales.
        if self.action == "create":
            from rest_framework.throttling import ScopedRateThrottle

            return [ScopedRateThrottle()]
        return super().get_throttles()

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False) or not self.request.user.is_authenticated:
            return Cita.objects.none()
        user = self.request.user
        base = Cita.objects.select_related(
            "barberia", "servicio", "cliente", "barbero"
        ).prefetch_related("extras", "productos_reservados__producto")
        propias = Q(cliente=user)
        if user.es_propietario and user.barberia_id:
            # El dueño ve las citas de SU barbería (y las que él mismo reservó como cliente en
            # otra), nunca las de otras barberías.
            return base.filter(Q(barberia_id=user.barberia_id) | propias)
        if user.es_barbero and user.barberia_id:
            return base.filter(Q(barbero__usuario=user, barberia_id=user.barberia_id) | propias)
        return base.filter(propias)

    def get_permissions(self):
        if self.action in self.ACCIONES_DE_EQUIPO:
            return [permissions.IsAuthenticated(), EsEquipo(), PuedeGestionarCita()]
        if self.action in ["retrieve", "cancelar"]:
            return [permissions.IsAuthenticated(), EsClienteDuenoOEquipo()]
        return [permissions.IsAuthenticated()]

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        cita = serializer.save()

        if not settings.PAGOS_REALES_HABILITADOS:
            # El negocio todavía no está cobrando de verdad (PAGOS_REALES_HABILITADOS=False):
            # se confirma la cita al instante y se avisa por email, sin pasar por PayPal.
            cita.expira_en = None
            cita.save(update_fields=["expira_en"])
            confirmar_pago_y_notificar(cita)

            data = dict(self.get_serializer(cita).data)
            data["link_pago"] = None
            headers = self.get_success_headers(serializer.data)
            return Response(data, status=status.HTTP_201_CREATED, headers=headers)

        try:
            orden = crear_orden(cita.monto_a_pagar_online, cita.id)
        except PayPalError:
            cita.delete()
            raise serializers.ValidationError(
                "No se pudo iniciar el pago con PayPal. Intenta de nuevo en unos minutos."
            )

        cita.paypal_order_id = orden["id"]
        cita.save(update_fields=["paypal_order_id"])

        data = dict(self.get_serializer(cita).data)
        data["link_pago"] = link_aprobacion(orden)
        headers = self.get_success_headers(serializer.data)
        return Response(data, status=status.HTTP_201_CREATED, headers=headers)

    @action(detail=False, methods=["get"])
    def mias(self, request):
        citas = self.get_queryset().filter(cliente=request.user).order_by("-fecha", "-hora_inicio")
        return Response(self.get_serializer(citas, many=True).data)

    @action(detail=False, methods=["get"])
    def semana(self, request):
        """Agenda del equipo entre dos fechas. El dueño ve a todos sus barberos (o filtra uno
        con `barbero=<id>`); un barbero solo ve la suya."""
        try:
            desde = datetime.strptime(request.query_params.get("desde", ""), "%Y-%m-%d").date()
            hasta = datetime.strptime(request.query_params.get("hasta", ""), "%Y-%m-%d").date()
        except ValueError:
            raise serializers.ValidationError("Se requieren 'desde' y 'hasta' con formato YYYY-MM-DD.")
        if (hasta - desde).days > 62:
            raise serializers.ValidationError("El rango máximo es de 2 meses.")

        user = request.user
        citas = self.get_queryset().filter(
            barberia_id=user.barberia_id, fecha__gte=desde, fecha__lte=hasta
        ).exclude(estado__in=[Cita.ESTADO_CANCELADA, Cita.ESTADO_EXPIRADA])
        if user.es_barbero:
            citas = citas.filter(barbero__usuario=user)
        elif request.query_params.get("barbero"):
            citas = citas.filter(barbero_id=request.query_params["barbero"])
        return Response(self.get_serializer(citas.order_by("fecha", "hora_inicio"), many=True).data)

    @action(detail=True, methods=["post"])
    def cancelar(self, request, pk=None):
        cita = self.get_object()
        if cita.estado not in (Cita.ESTADO_PENDIENTE_PAGO, Cita.ESTADO_CONFIRMADA):
            raise serializers.ValidationError("Esta cita ya no se puede cancelar.")

        es_equipo = request.user.administra(cita.barberia_id) or (
            cita.barbero is not None and cita.barbero.usuario_id == request.user.id
        )
        if not es_equipo and cita.estado == Cita.ESTADO_CONFIRMADA:
            # El cliente solo puede cancelar con la anticipación mínima que fijó la barbería.
            inicio = timezone.make_aware(datetime.combine(cita.fecha, cita.hora_inicio))
            limite = inicio - timedelta(hours=cita.barberia.horas_minimas_cancelacion)
            if timezone.now() > limite:
                raise serializers.ValidationError(
                    f"Solo puedes cancelar hasta {cita.barberia.horas_minimas_cancelacion} hora(s) "
                    "antes de tu cita. Comunícate con la barbería."
                )

        cita.estado = Cita.ESTADO_CANCELADA
        cita.save(update_fields=["estado"])
        anular_ventas_de_cita(cita, request.user)
        registrar(request, "cita.cancelada", cita, por="equipo" if es_equipo else "cliente")
        enviar_email_cancelacion(cita, por_equipo=es_equipo)
        return Response(self.get_serializer(cita).data)

    def _cambiar_estado(self, request, desde, accion, **campos):
        cita = self.get_object()
        if cita.estado not in desde:
            raise serializers.ValidationError(
                f"No se puede hacer esto con una cita en estado '{cita.get_estado_display()}'."
            )
        for campo, valor in campos.items():
            setattr(cita, campo, valor)
        cita.save(update_fields=list(campos))
        registrar(request, accion, cita, **{k: str(v) for k, v in campos.items()})
        return Response(self.get_serializer(cita).data)

    @action(detail=True, methods=["post"], url_path="marcar-completada")
    def marcar_completada(self, request, pk=None):
        return self._cambiar_estado(
            request, [Cita.ESTADO_CONFIRMADA, Cita.ESTADO_NO_SHOW], "cita.completada",
            estado=Cita.ESTADO_COMPLETADA, deposito_perdido=False,
        )

    @action(detail=True, methods=["post"], url_path="marcar-no-show")
    def marcar_no_show(self, request, pk=None):
        return self._cambiar_estado(
            request, [Cita.ESTADO_CONFIRMADA], "cita.no_show",
            estado=Cita.ESTADO_NO_SHOW, deposito_perdido=True,
        )

    @action(detail=True, methods=["post"], url_path="confirmar-saldo")
    def confirmar_saldo(self, request, pk=None):
        return self._cambiar_estado(
            request, [Cita.ESTADO_CONFIRMADA, Cita.ESTADO_COMPLETADA], "cita.saldo_pagado",
            saldo_pagado_en_persona=True,
        )

