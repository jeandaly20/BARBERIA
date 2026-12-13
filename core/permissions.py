"""Permisos (control de acceso por rol y por barbería — ISO/IEC 27001:2022 A.5.15 / A.8.3).

Regla general: nadie ve ni toca datos de una barbería que no es la suya. Los querysets ya
filtran por barbería; estos permisos son una segunda barrera a nivel de objeto."""
from rest_framework import permissions


def _gestiona_cita(user, cita):
    if user.administra(cita.barberia_id):
        return True
    return bool(
        user.es_barbero
        and user.barberia_id == cita.barberia_id
        and cita.barbero_id is not None
        and cita.barbero.usuario_id == user.id
    )


class EsPropietario(permissions.BasePermission):
    """Solo el dueño de una barbería (rol=propietario con barbería asignada)."""

    message = "Solo el dueño de la barbería puede hacer esto."

    def has_permission(self, request, view):
        user = request.user
        return bool(
            user and user.is_authenticated and user.es_propietario and user.barberia_id is not None
        )


class EsEquipo(permissions.BasePermission):
    """Dueño o barbero de una barbería (puede entrar al panel)."""

    message = "Esta cuenta no pertenece al equipo de ninguna barbería."

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.es_equipo)


class EsPropietarioParaEscribir(permissions.BasePermission):
    """Todo el equipo puede leer; solo el dueño puede crear, cambiar o borrar."""

    message = "Solo el dueño de la barbería puede hacer cambios aquí."

    def has_permission(self, request, view):
        if request.method in permissions.SAFE_METHODS:
            return True
        return bool(request.user.es_propietario)


class PuedeGestionarCita(permissions.BasePermission):
    """A nivel de objeto: el dueño de la barbería de la cita, o el barbero asignado a ella."""

    def has_object_permission(self, request, view, obj):
        return _gestiona_cita(request.user, obj)


class EsClienteDuenoOEquipo(permissions.BasePermission):
    """A nivel de objeto: el cliente de la cita, su barbero o el dueño de la barbería."""

    def has_object_permission(self, request, view, obj):
        return obj.cliente_id == request.user.id or _gestiona_cita(request.user, obj)


# Nombres anteriores, por compatibilidad.
EsClienteDuenoOPropietario = EsClienteDuenoOEquipo
AdministraLaBarberiaDeLaCita = PuedeGestionarCita
