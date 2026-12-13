from django.contrib.auth.password_validation import validate_password
from django.utils import timezone
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from .models import Usuario


class SolicitarCodigoSerializer(serializers.Serializer):
    email = serializers.EmailField()


class ConfirmarRecuperacionSerializer(serializers.Serializer):
    email = serializers.EmailField()
    codigo = serializers.CharField(max_length=6, min_length=6)
    nueva_password = serializers.CharField(write_only=True, validators=[validate_password])


class GoogleLoginSerializer(serializers.Serializer):
    credential = serializers.CharField()


class RegistroSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, validators=[validate_password])
    acepta_terminos = serializers.BooleanField(write_only=True)

    class Meta:
        model = Usuario
        fields = ["id", "email", "nombre", "telefono", "password", "acepta_terminos"]

    def validate_email(self, valor):
        # Sin distinguir mayúsculas: "Ana@x.com" y "ana@x.com" son la misma persona.
        valor = valor.strip().lower()
        if Usuario.objects.filter(email__iexact=valor).exists():
            raise serializers.ValidationError("Ya existe una cuenta con este correo.")
        return valor

    def validate_acepta_terminos(self, valor):
        if not valor:
            raise serializers.ValidationError(
                "Debes aceptar los términos y la política de privacidad para crear tu cuenta."
            )
        return valor

    def create(self, validated_data):
        validated_data.pop("acepta_terminos")
        return Usuario.objects.create_user(
            rol=Usuario.ROL_CLIENTE, terminos_aceptados_en=timezone.now(), **validated_data
        )


class UsuarioSerializer(serializers.ModelSerializer):
    class Meta:
        model = Usuario
        fields = ["id", "email", "nombre", "telefono", "rol"]
        read_only_fields = ["email", "rol"]

    def validate_nombre(self, valor):
        return valor.strip()[:150]


class LoginSerializer(TokenObtainPairSerializer):
    """Login que no distingue mayúsculas ni espacios en el correo: el teclado del celular suele
    poner la primera letra en mayúscula ("Ana@...") y eso no debe impedir entrar."""

    def validate(self, attrs):
        email = (attrs.get(self.username_field) or "").strip()
        usuario = Usuario.objects.filter(email__iexact=email).only("email").first()
        attrs[self.username_field] = usuario.email if usuario is not None else email
        return super().validate(attrs)


class LogoutSerializer(serializers.Serializer):
    refresh = serializers.CharField()
