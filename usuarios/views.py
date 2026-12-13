import secrets

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token as google_id_token
from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView

from barberias.equipo import crear_codigo
from core.auditoria import registrar
from .models import CodigoRecuperacion, Usuario
from .notificaciones import enviar_email_codigo_recuperacion
from .serializers import (
    ConfirmarRecuperacionSerializer,
    GoogleLoginSerializer,
    LoginSerializer,
    LogoutSerializer,
    RegistroSerializer,
    SolicitarCodigoSerializer,
    UsuarioSerializer,
)


def cerrar_todas_las_sesiones(usuario):
    """Invalida todos los refresh tokens emitidos para el usuario."""
    for token in OutstandingToken.objects.filter(user=usuario):
        BlacklistedToken.objects.get_or_create(token=token)


class RegistroView(generics.CreateAPIView):
    queryset = Usuario.objects.all()
    serializer_class = RegistroSerializer
    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"


class LoginView(TokenObtainPairView):
    """Igual que TokenObtainPairView, pero con límite de intentos para frenar fuerza bruta y
    sin distinguir mayúsculas en el correo."""

    serializer_class = LoginSerializer
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"


class LogoutView(APIView):
    """Cierra la sesión de verdad: el refresh token queda en la lista negra y ya no sirve para
    pedir tokens nuevos (aunque alguien lo haya copiado)."""

    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        serializer = LogoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            token = RefreshToken(serializer.validated_data["refresh"])
            if str(token.get("user_id")) != str(request.user.pk):
                raise TokenError("El token no es de este usuario.")
            token.blacklist()
        except TokenError:
            return Response({"detail": "Sesión inválida o ya cerrada."}, status=status.HTTP_400_BAD_REQUEST)
        return Response(status=status.HTTP_204_NO_CONTENT)


class MiPerfilView(generics.RetrieveUpdateDestroyAPIView):
    """Ver y editar mis datos, o eliminar mi cuenta (derecho de supresión de la Ley Orgánica de
    Protección de Datos Personales del Ecuador)."""

    serializer_class = UsuarioSerializer
    permission_classes = [permissions.IsAuthenticated]
    http_method_names = ["get", "patch", "delete", "head", "options"]

    def get_object(self):
        return self.request.user

    def destroy(self, request, *args, **kwargs):
        usuario = request.user
        if usuario.es_equipo or usuario.is_staff:
            return Response(
                {"detail": "Esta cuenta administra una barbería. Escríbenos a soporte para cerrarla."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        from citas.models import Cita

        with transaction.atomic():
            # Las citas futuras se cancelan; las pasadas quedan para la contabilidad de la
            # barbería, pero ya sin datos que identifiquen a la persona.
            Cita.objects.filter(
                cliente=usuario, fecha__gte=timezone.localdate(),
                estado__in=[Cita.ESTADO_PENDIENTE_PAGO, Cita.ESTADO_CONFIRMADA],
            ).update(estado=Cita.ESTADO_CANCELADA)
            registrar(request, "usuario.cuenta_eliminada", usuario)
            usuario.email = f"eliminado-{usuario.pk}@cuenta-eliminada.invalid"
            usuario.nombre = "Cliente eliminado"
            usuario.telefono = ""
            usuario.is_active = False
            usuario.set_unusable_password()
            usuario.save()
            cerrar_todas_las_sesiones(usuario)
        return Response(status=status.HTTP_204_NO_CONTENT)


class SolicitarCodigoRecuperacionView(APIView):
    """Envía un código de 6 dígitos al correo si existe una cuenta con ese email.

    Siempre responde 200 con el mismo mensaje genérico, exista o no la cuenta, para no revelar
    qué correos están registrados (solo cambia si efectivamente se envía el email).
    """

    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"

    def post(self, request):
        serializer = SolicitarCodigoSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"]

        usuario = Usuario.objects.filter(email__iexact=email, is_active=True).first()
        if usuario is not None:
            codigo = crear_codigo(usuario.email)
            enviar_email_codigo_recuperacion(usuario.email, codigo)

        return Response({"detail": "Si el correo está registrado, te enviamos un código."})


class ConfirmarRecuperacionView(APIView):
    """Pone una contraseña nueva con el código recibido por correo. También sirve para que un
    barbero invitado active su cuenta por primera vez."""

    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"

    def post(self, request):
        serializer = ConfirmarRecuperacionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"]
        codigo = serializer.validated_data["codigo"]
        nueva_password = serializer.validated_data["nueva_password"]

        invalido = Response({"detail": "Código inválido o expirado."}, status=status.HTTP_400_BAD_REQUEST)
        usuario = Usuario.objects.filter(email__iexact=email, is_active=True).first()
        if usuario is None:
            return invalido

        with transaction.atomic():
            # Solo vale el último código emitido y tiene un número máximo de intentos: así no
            # se puede adivinar probando los 6 dígitos aunque se cambie de IP.
            registro = (
                CodigoRecuperacion.objects.select_for_update()
                .filter(email__iexact=usuario.email, usado=False)
                .order_by("-creado_en")
                .first()
            )
            if registro is None or registro.expirado():
                return invalido
            if not secrets.compare_digest(registro.codigo, codigo):
                registro.intentos += 1
                if registro.intentos >= CodigoRecuperacion.MAX_INTENTOS:
                    registro.usado = True
                registro.save(update_fields=["intentos", "usado"])
                return invalido

            usuario.set_password(nueva_password)
            usuario.save(update_fields=["password"])
            registro.usado = True
            registro.save(update_fields=["usado"])
            # Cambiar la contraseña cierra las sesiones abiertas en otros dispositivos.
            cerrar_todas_las_sesiones(usuario)

        registrar(request, "usuario.contrasena_restablecida", usuario)
        return Response({"detail": "Contraseña actualizada."})


class GoogleLoginView(APIView):
    """Verifica el ID token que entrega Google Identity Services en el navegador y devuelve
    los mismos tokens JWT que el login normal (crea la cuenta si es la primera vez)."""

    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"

    def post(self, request):
        serializer = GoogleLoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        credential = serializer.validated_data["credential"]

        try:
            idinfo = google_id_token.verify_oauth2_token(
                credential, google_requests.Request(), settings.GOOGLE_CLIENT_ID
            )
        except ValueError:
            return Response({"detail": "Token de Google inválido."}, status=status.HTTP_400_BAD_REQUEST)

        if not idinfo.get("email_verified"):
            return Response({"detail": "El email de Google no está verificado."}, status=status.HTTP_400_BAD_REQUEST)

        email = idinfo["email"].lower()
        usuario = Usuario.objects.filter(email__iexact=email).first()
        if usuario is None:
            # Junto al botón de Google se muestra el aviso de términos y privacidad, así que
            # crear la cuenta al continuar equivale a aceptarlos.
            usuario = Usuario.objects.create_user(
                email=email, password=None, nombre=idinfo.get("name", ""),
                rol=Usuario.ROL_CLIENTE, terminos_aceptados_en=timezone.now(),
            )
            usuario.set_unusable_password()
            usuario.save(update_fields=["password"])
        elif not usuario.is_active:
            return Response({"detail": "Esta cuenta está desactivada."}, status=status.HTTP_400_BAD_REQUEST)

        refresh = RefreshToken.for_user(usuario)
        return Response({"access": str(refresh.access_token), "refresh": str(refresh)})
