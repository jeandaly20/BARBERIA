"""Cada barbería que paga la suscripción es un "inquilino" (tenant) de la plataforma: sus
barberos, servicios, extras, citas y equipo cuelgan de acá, y nunca se mezclan con los de otra.

Dentro de una barbería trabajan uno o varios barberos; cada uno tiene su propia agenda (dos
clientes pueden atenderse a la misma hora con barberos distintos), puede tener su propio horario
y bloquear horas o días libres."""
import uuid
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class Imagen(models.Model):
    """Foto subida desde el panel (logo, portada, producto). Se guarda en la base de datos y no
    en el disco del servidor porque en Render el disco se borra en cada despliegue. Va en su
    propia tabla para que cargar una barbería o un producto no arrastre los bytes de la foto.

    El id es un UUID que no se reutiliza: subir otra foto crea otro registro, así el navegador
    puede guardarla en caché "para siempre" sin mostrar una versión vieja."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    barberia = models.ForeignKey("Barberia", on_delete=models.CASCADE, related_name="imagenes")
    tipo_contenido = models.CharField(max_length=20)
    datos = models.BinaryField()
    tamano = models.PositiveIntegerField()
    creada_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "imagen"
        verbose_name_plural = "imágenes"

    def __str__(self):
        return f"{self.barberia} · {self.id}"

    @property
    def url(self):
        return f"/media/i/{self.id}/"


class Barberia(models.Model):
    TEMA_POR_DEFECTO = "ambar"

    nombre = models.CharField(max_length=120)
    slug = models.SlugField(
        max_length=60, unique=True,
        help_text="Identificador en el link público: /b/<slug>/ (ej. jean-barber-atelier).",
    )
    email_notificaciones = models.EmailField(
        help_text="Correo donde el dueño recibe los avisos de nuevas citas y el resumen diario."
    )
    telefono = models.CharField(max_length=20, blank=True)
    direccion = models.CharField(max_length=200, blank=True)
    tarifa_reserva = models.DecimalField(
        max_digits=6, decimal_places=2, default=Decimal("1.00"),
        help_text="Monto que se suma al total por reservar online.",
    )
    horas_minimas_cancelacion = models.PositiveSmallIntegerField(
        default=2,
        help_text="Con cuántas horas de anticipación como mínimo puede cancelar el cliente.",
    )
    activa = models.BooleanField(
        default=True,
        help_text="Si se desactiva (ej. no pagó la suscripción) deja de aceptar reservas nuevas.",
    )
    # Marca: cada barbería se ve con su logo, su foto y su color.
    eslogan = models.CharField(max_length=120, blank=True, help_text="Frase corta bajo el nombre.")
    tema = models.CharField(max_length=20, default=TEMA_POR_DEFECTO, help_text="Color de la marca.")
    logo = models.ForeignKey(Imagen, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    portada = models.ForeignKey(Imagen, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    fondo_pc = models.ForeignKey(
        Imagen, on_delete=models.SET_NULL, null=True, blank=True, related_name="+",
        help_text="Fondo de la app del cliente en computadora (horizontal).",
    )
    fondo_movil = models.ForeignKey(
        Imagen, on_delete=models.SET_NULL, null=True, blank=True, related_name="+",
        help_text="Fondo de la app del cliente en celular (vertical).",
    )
    foto_lateral = models.ForeignKey(
        Imagen, on_delete=models.SET_NULL, null=True, blank=True, related_name="+",
        help_text="Foto decorativa a la derecha de la Agenda en computadora (vertical).",
    )
    fondo_login = models.ForeignKey(
        Imagen, on_delete=models.SET_NULL, null=True, blank=True, related_name="+",
        help_text="Fondo vertical (sin logo) de la pantalla de inicio de sesión, para celular. "
                  "Encima se muestran el logo y el nombre de la barbería.",
    )
    instagram = models.CharField(max_length=40, blank=True, help_text="Usuario de Instagram, sin @.")
    tiktok = models.CharField(max_length=40, blank=True, help_text="Usuario de TikTok, sin @.")
    facebook = models.CharField(max_length=60, blank=True, help_text="Nombre de la página de Facebook.")
    creada_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["nombre"]
        verbose_name = "barbería"
        verbose_name_plural = "barberías"

    def __str__(self):
        return self.nombre

    def horario_del_dia(self, fecha):
        """Devuelve el HorarioDia general del local para esa fecha, o None si ese día cierra."""
        horario = next(
            (h for h in self.horarios.all() if h.barbero_id is None and h.dia_semana == fecha.weekday()),
            None,
        )
        if horario is None or not horario.abierto:
            return None
        return horario


class Barbero(models.Model):
    barberia = models.ForeignKey(Barberia, on_delete=models.CASCADE, related_name="barberos")
    usuario = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="perfil_barbero",
        help_text="Cuenta con la que este barbero entra a su panel (opcional).",
    )
    nombre = models.CharField(max_length=80)
    servicios = models.ManyToManyField(
        "citas.Servicio", blank=True, related_name="barberos",
        help_text="Servicios que hace. Vacío = hace todos los servicios de la barbería.",
    )
    activo = models.BooleanField(default=True)
    orden = models.PositiveSmallIntegerField(default=0)
    # Perfil público: lo que ve el cliente al elegir con quién atenderse.
    foto = models.ForeignKey(Imagen, on_delete=models.SET_NULL, null=True, blank=True, related_name="+")
    especialidad = models.CharField(max_length=80, blank=True, help_text="Ej. Especialista en fades.")
    instagram = models.CharField(max_length=40, blank=True, help_text="Usuario de Instagram, sin @.")
    tiktok = models.CharField(max_length=40, blank=True, help_text="Usuario de TikTok, sin @.")
    facebook = models.CharField(max_length=60, blank=True, help_text="Nombre de la página de Facebook.")
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["barberia", "orden", "id"]
        verbose_name_plural = "barberos"

    def __str__(self):
        return f"{self.nombre} ({self.barberia})"

    def hace_servicio(self, servicio) -> bool:
        ids = [s.id for s in self.servicios.all()]
        return not ids or servicio.id in ids

    def horario_del_dia(self, fecha):
        """Horario propio del barbero si lo configuró; si no, el del local. None = no atiende."""
        propios = [h for h in self.horarios.all() if h.dia_semana == fecha.weekday()]
        if propios:
            return propios[0] if propios[0].abierto else None
        if self.horarios.all():
            # Tiene horario propio pero no cargó ese día: no atiende.
            return None
        return self.barberia.horario_del_dia(fecha)


class HorarioDia(models.Model):
    """Horario de un día de la semana. Sin barbero = horario general del local; con barbero =
    horario propio de ese barbero (reemplaza al del local)."""

    DIAS = [
        (0, "Lunes"), (1, "Martes"), (2, "Miércoles"), (3, "Jueves"),
        (4, "Viernes"), (5, "Sábado"), (6, "Domingo"),
    ]

    barberia = models.ForeignKey(Barberia, on_delete=models.CASCADE, related_name="horarios")
    barbero = models.ForeignKey(
        Barbero, on_delete=models.CASCADE, null=True, blank=True, related_name="horarios"
    )
    dia_semana = models.PositiveSmallIntegerField(choices=DIAS)
    abierto = models.BooleanField(default=True)
    apertura = models.TimeField()
    cierre = models.TimeField()
    almuerzo_inicio = models.TimeField(null=True, blank=True)
    almuerzo_fin = models.TimeField(null=True, blank=True)

    class Meta:
        ordering = ["barberia", "barbero", "dia_semana"]
        constraints = [
            models.UniqueConstraint(
                fields=["barberia", "dia_semana"], condition=models.Q(barbero__isnull=True),
                name="horario_local_un_registro_por_dia",
            ),
            models.UniqueConstraint(
                fields=["barbero", "dia_semana"], condition=models.Q(barbero__isnull=False),
                name="horario_barbero_un_registro_por_dia",
            ),
        ]
        verbose_name = "horario del día"
        verbose_name_plural = "horarios"

    def __str__(self):
        quien = self.barbero.nombre if self.barbero_id else self.barberia.nombre
        return f"{quien} · {self.get_dia_semana_display()}"

    def clean(self):
        validar_horario(self.apertura, self.cierre, self.almuerzo_inicio, self.almuerzo_fin)


def validar_horario(apertura, cierre, almuerzo_inicio, almuerzo_fin):
    if apertura and cierre and apertura >= cierre:
        raise ValidationError("La hora de apertura debe ser antes del cierre.")
    if (almuerzo_inicio is None) != (almuerzo_fin is None):
        raise ValidationError("El almuerzo necesita hora de inicio y de fin (o ninguna de las dos).")
    if almuerzo_inicio and almuerzo_fin:
        if almuerzo_inicio >= almuerzo_fin:
            raise ValidationError("El inicio del almuerzo debe ser antes de su fin.")
        if almuerzo_inicio < apertura or almuerzo_fin > cierre:
            raise ValidationError("El almuerzo debe estar dentro del horario de atención.")


class Bloqueo(models.Model):
    """Horas o días en que un barbero (o todo el local, si barbero es None) no atiende:
    vacaciones, una cita médica, un feriado..."""

    barberia = models.ForeignKey(Barberia, on_delete=models.CASCADE, related_name="bloqueos")
    barbero = models.ForeignKey(
        Barbero, on_delete=models.CASCADE, null=True, blank=True, related_name="bloqueos",
        help_text="Vacío = bloquea a todo el local.",
    )
    fecha = models.DateField()
    hora_inicio = models.TimeField(null=True, blank=True, help_text="Vacío = todo el día.")
    hora_fin = models.TimeField(null=True, blank=True)
    motivo = models.CharField(max_length=120, blank=True)
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["fecha", "hora_inicio"]
        indexes = [models.Index(fields=["barberia", "fecha"])]

    def __str__(self):
        return f"{self.barbero or self.barberia} · {self.fecha}"

    @property
    def todo_el_dia(self):
        return self.hora_inicio is None


class RegistroAuditoria(models.Model):
    """Bitácora de quién hizo qué (ISO/IEC 27001 A.8.15 "Registro de eventos"). Se escribe al
    cambiar citas, servicios, equipo, horarios o ajustes, y no se puede editar desde el admin."""

    fecha = models.DateTimeField(auto_now_add=True, db_index=True)
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="+",
    )
    barberia = models.ForeignKey(
        Barberia, on_delete=models.SET_NULL, null=True, blank=True, related_name="auditoria"
    )
    accion = models.CharField(max_length=60)
    objeto_tipo = models.CharField(max_length=40, blank=True)
    objeto_id = models.CharField(max_length=40, blank=True)
    detalle = models.JSONField(default=dict, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        ordering = ["-fecha"]
        verbose_name = "registro de auditoría"
        verbose_name_plural = "registros de auditoría"

    def __str__(self):
        return f"{self.fecha:%Y-%m-%d %H:%M} · {self.usuario} · {self.accion}"


class TrabajoFoto(models.Model):
    """Foto de un corte hecho en la barbería (portafolio). Con barbero = trabajo de ese barbero;
    sin barbero = referencia del local (ej. "cortes en tendencia")."""

    barberia = models.ForeignKey(Barberia, on_delete=models.CASCADE, related_name="trabajos")
    barbero = models.ForeignKey(
        Barbero, on_delete=models.CASCADE, null=True, blank=True, related_name="trabajos"
    )
    imagen = models.ForeignKey(Imagen, on_delete=models.CASCADE, related_name="+")
    descripcion = models.CharField(max_length=80, blank=True, help_text="Ej. Mid fade con diseño.")
    creado_en = models.DateTimeField(auto_now_add=True)

    MAX_POR_BARBERIA = 120

    class Meta:
        ordering = ["-creado_en"]
        verbose_name = "foto de trabajo"
        verbose_name_plural = "fotos de trabajos"

    def __str__(self):
        return f"{self.barbero or self.barberia} · {self.descripcion or self.pk}"
