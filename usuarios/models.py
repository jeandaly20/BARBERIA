import datetime

from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.models import PermissionsMixin
from django.db import models
from django.utils import timezone


class UsuarioManager(BaseUserManager):
    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError("El email es obligatorio")
        email = self.normalize_email(email)
        extra_fields.setdefault("rol", Usuario.ROL_CLIENTE)
        usuario = self.model(email=email, **extra_fields)
        usuario.set_password(password)
        usuario.save(using=self._db)
        return usuario

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("rol", Usuario.ROL_PROPIETARIO)
        return self.create_user(email, password, **extra_fields)


class Usuario(AbstractBaseUser, PermissionsMixin):
    ROL_CLIENTE = "cliente"
    ROL_PROPIETARIO = "propietario"
    ROL_BARBERO = "barbero"
    ROL_CHOICES = [
        (ROL_CLIENTE, "Cliente"),
        (ROL_PROPIETARIO, "Propietario"),
        (ROL_BARBERO, "Barbero"),
    ]

    email = models.EmailField(unique=True)
    nombre = models.CharField(max_length=150, blank=True)
    telefono = models.CharField(max_length=20, blank=True)
    rol = models.CharField(max_length=20, choices=ROL_CHOICES, default=ROL_CLIENTE)
    # Solo para el equipo de una barbería (rol=propietario o barbero). Los clientes son
    # globales: con la misma cuenta pueden reservar en cualquier barbería de la plataforma.
    barberia = models.ForeignKey(
        "barberias.Barberia", on_delete=models.SET_NULL, null=True, blank=True, related_name="equipo"
    )

    # Consentimiento para tratar sus datos personales (Ley Orgánica de Protección de Datos
    # Personales del Ecuador). Se guarda cuándo aceptó.
    terminos_aceptados_en = models.DateTimeField(null=True, blank=True)

    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    date_joined = models.DateTimeField(default=timezone.now)

    objects = UsuarioManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []

    def __str__(self):
        return self.email

    @property
    def es_propietario(self):
        return self.rol == self.ROL_PROPIETARIO

    @property
    def es_barbero(self):
        return self.rol == self.ROL_BARBERO

    @property
    def es_equipo(self):
        """Dueño o barbero de alguna barbería (puede entrar al panel)."""
        return (self.es_propietario or self.es_barbero) and self.barberia_id is not None

    def administra(self, barberia_id) -> bool:
        return self.es_propietario and self.barberia_id is not None and self.barberia_id == barberia_id

    def barbero_id_propio(self):
        perfil = getattr(self, "perfil_barbero", None)
        return perfil.id if perfil is not None else None


class CodigoRecuperacion(models.Model):
    MAX_INTENTOS = 5

    email = models.EmailField(db_index=True)
    codigo = models.CharField(max_length=6)
    creado_en = models.DateTimeField(auto_now_add=True)
    usado = models.BooleanField(default=False)
    # Intentos fallidos: al llegar a MAX_INTENTOS el código se invalida (evita adivinar los
    # 6 dígitos probando desde muchas IPs distintas).
    intentos = models.PositiveSmallIntegerField(default=0)
    # Las invitaciones a barberos duran más que un código de "olvidé mi contraseña".
    minutos_validez = models.PositiveIntegerField(default=10)

    def expirado(self):
        return timezone.now() > self.creado_en + datetime.timedelta(minutes=self.minutos_validez)
