from django.contrib import admin

from .models import Extra, Servicio


@admin.register(Servicio)
class ServicioAdmin(admin.ModelAdmin):
    list_display = ("nombre", "barberia", "precio", "duracion_minutos", "precio_desde", "activo")
    list_filter = ("barberia", "activo")


@admin.register(Extra)
class ExtraAdmin(admin.ModelAdmin):
    list_display = ("nombre", "barberia", "precio", "duracion_minutos", "activo")
    list_filter = ("barberia", "activo")
