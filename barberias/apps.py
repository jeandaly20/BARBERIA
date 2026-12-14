from django.apps import AppConfig


class BarberiasConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "barberias"

    def ready(self):
        from . import signals  # noqa: F401
        from .cache_publica import conectar

        conectar()
