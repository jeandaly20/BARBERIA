"""Datos de prueba para ver el panel en tu computadora. SOLO funciona con DEBUG=True (nunca en
producción) y usa contraseñas de prueba que no sirven para nada real.

    python manage.py cargar_demo

Cuentas que deja listas (todas con la contraseña DEMO_PASSWORD de abajo):
- dueno-demo@example.test   → dueño de Jean Barber Atelier (y barbero "Jean")
- carlos-demo@example.test  → barbero "Carlos" de Jean Barber Atelier
"""
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

import random
from datetime import timedelta
from decimal import Decimal

from django.utils import timezone

from barberias.models import Barberia, Barbero
from usuarios.models import Usuario
from ventas.models import Producto, Venta, VentaItem

PRODUCTOS_DEMO = [
    ("Cera mate 100g", "Fijación fuerte, acabado natural", "8.00", "4.50", 12),
    ("Pomada brillante", "Look clásico con brillo", "9.00", "5.00", 7),
    ("Aceite para barba", "Hidrata y suaviza", "10.00", "5.50", 3),
    ("Shampoo anticaspa", "Uso diario", "7.50", "4.00", 9),
    ("Minoxidil 5%", "Para barba más poblada", "15.00", "9.00", 2),
]

DEMO_PASSWORD = "Demo-Barberia-2026"
SLUG = "jean-barber-atelier"


class Command(BaseCommand):
    help = "Crea cuentas de prueba (dueño y barbero) para ver el panel en local. Solo con DEBUG=True."

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("cargar_demo solo se puede usar en local (DEBUG=True).")

        barberia = Barberia.objects.filter(slug=SLUG).first()
        if barberia is None:
            raise CommandError(f"No existe la barbería {SLUG}. Corre las migraciones primero.")

        dueno = self._cuenta("dueno-demo@example.test", "Jean", Usuario.ROL_PROPIETARIO, barberia)
        carlos = self._cuenta("carlos-demo@example.test", "Carlos", Usuario.ROL_BARBERO, barberia)

        principal = barberia.barberos.order_by("orden", "id").first()
        if principal is not None and principal.usuario_id in (None, dueno.id):
            principal.nombre = "Jean"
            principal.usuario = dueno
            principal.save()
        else:
            Barbero.objects.get_or_create(barberia=barberia, usuario=dueno, defaults={"nombre": "Jean"})
        Barbero.objects.get_or_create(
            barberia=barberia, usuario=carlos, defaults={"nombre": "Carlos", "orden": 1}
        )

        self._productos_y_ventas(barberia)

        self.stdout.write(self.style.SUCCESS("Listo. Entra a /panel/ con:"))
        self.stdout.write(f"  Dueño:   dueno-demo@example.test  /  {DEMO_PASSWORD}")
        self.stdout.write(f"  Barbero: carlos-demo@example.test /  {DEMO_PASSWORD}")

    def _cuenta(self, email, nombre, rol, barberia):
        usuario = Usuario.objects.filter(email=email).first()
        if usuario is None:
            usuario = Usuario.objects.create_user(email=email, password=DEMO_PASSWORD)
        usuario.nombre = nombre
        usuario.rol = rol
        usuario.barberia = barberia
        usuario.is_active = True
        usuario.set_password(DEMO_PASSWORD)
        usuario.save()
        return usuario

    def _productos_y_ventas(self, barberia):
        """Algunos productos y ventas de los últimos 14 días, para que el inicio del panel tenga
        números y gráfico. Solo se crean la primera vez."""
        if not barberia.productos.exists():
            for nombre, desc, precio, costo, stock in PRODUCTOS_DEMO:
                Producto.objects.create(
                    barberia=barberia, nombre=nombre, descripcion=desc, precio=Decimal(precio),
                    costo=Decimal(costo), stock=stock,
                )
        if barberia.ventas.exists():
            return
        azar = random.Random(7)
        productos = list(barberia.productos.filter(activo=True))
        barberos = list(barberia.barberos.filter(activo=True))
        hoy = timezone.localdate()
        for dias_atras in range(13, -1, -1):
            for _ in range(azar.randint(0, 3)):
                producto = azar.choice(productos)
                cantidad = azar.choice([1, 1, 2])
                venta = Venta.objects.create(
                    barberia=barberia, barbero=azar.choice(barberos), fecha=hoy - timedelta(days=dias_atras),
                    metodo_pago=azar.choice(["efectivo", "efectivo", "transferencia", "tarjeta"]),
                    total=producto.precio * cantidad, costo_total=producto.costo * cantidad,
                )
                VentaItem.objects.create(
                    venta=venta, tipo=VentaItem.TIPO_PRODUCTO, producto=producto, descripcion=producto.nombre,
                    cantidad=cantidad, precio_unitario=producto.precio, costo_unitario=producto.costo,
                    subtotal=producto.precio * cantidad,
                )
