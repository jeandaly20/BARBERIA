from django.contrib import admin

from .models import Barberia, Barbero, Bloqueo, HorarioDia, RegistroAuditoria


class HorarioDiaInline(admin.TabularInline):
    model = HorarioDia
    extra = 0
    fields = ("barbero", "dia_semana", "abierto", "apertura", "cierre", "almuerzo_inicio", "almuerzo_fin")


class BarberoInline(admin.TabularInline):
    model = Barbero
    extra = 0
    fields = ("nombre", "usuario", "activo", "orden")
    raw_id_fields = ("usuario",)


@admin.register(Barberia)
class BarberiaAdmin(admin.ModelAdmin):
    list_display = ("nombre", "slug", "email_notificaciones", "activa", "creada_en")
    list_filter = ("activa",)
    search_fields = ("nombre", "slug", "email_notificaciones")
    prepopulated_fields = {"slug": ("nombre",)}
    inlines = [BarberoInline, HorarioDiaInline]


@admin.register(Barbero)
class BarberoAdmin(admin.ModelAdmin):
    list_display = ("nombre", "barberia", "usuario", "activo")
    list_filter = ("barberia", "activo")
    search_fields = ("nombre", "usuario__email")
    raw_id_fields = ("usuario",)
    filter_horizontal = ("servicios",)


@admin.register(Bloqueo)
class BloqueoAdmin(admin.ModelAdmin):
    list_display = ("fecha", "barberia", "barbero", "hora_inicio", "hora_fin", "motivo")
    list_filter = ("barberia",)


@admin.register(RegistroAuditoria)
class RegistroAuditoriaAdmin(admin.ModelAdmin):
    """Solo lectura: una bitácora que se puede editar no sirve como evidencia."""

    list_display = ("fecha", "usuario", "barberia", "accion", "objeto_tipo", "objeto_id", "ip")
    list_filter = ("accion", "barberia")
    search_fields = ("usuario__email", "accion", "objeto_id")
    date_hierarchy = "fecha"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
