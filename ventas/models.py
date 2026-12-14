"""Productos que vende la barbería (ceras, shampoo, aceites...) y la caja: cada venta que se
cobra en el local, sea de productos o de un servicio sin cita previa.

Las citas reservadas por la app ya se cuentan en los ingresos por su cuenta (al marcarlas como
atendidas); aquí va todo lo demás, para que el dueño vea cuánto entra de verdad."""
from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models


class Producto(models.Model):
    barberia = models.ForeignKey("barberias.Barberia", on_delete=models.CASCADE, related_name="productos")
    nombre = models.CharField(max_length=100)
    descripcion = models.CharField(max_length=300, blank=True)
    precio = models.DecimalField(max_digits=8, decimal_places=2, validators=[MinValueValidator(Decimal("0"))])
    costo = models.DecimalField(
        max_digits=8, decimal_places=2, default=Decimal("0.00"),
        validators=[MinValueValidator(Decimal("0"))],
        help_text="Lo que te cuesta a ti (para calcular la ganancia). No lo ven los clientes.",
    )
    stock = models.IntegerField(default=0)
    stock_minimo = models.PositiveIntegerField(default=2, help_text="Avisar cuando queden esta cantidad o menos.")
    imagen = models.ForeignKey(
        "barberias.Imagen", on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    visible_para_clientes = models.BooleanField(default=True)
    activo = models.BooleanField(default=True)
    creado_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-activo", "nombre"]

    def __str__(self):
        return f"{self.nombre} ({self.barberia})"

    @property
    def stock_bajo(self):
        return self.stock <= self.stock_minimo


class Venta(models.Model):
    METODO_EFECTIVO = "efectivo"
    METODO_TRANSFERENCIA = "transferencia"
    METODO_TARJETA = "tarjeta"
    METODO_OTRO = "otro"
    METODO_APP = "app"
    METODOS = [
        (METODO_EFECTIVO, "Efectivo"),
        (METODO_TRANSFERENCIA, "Transferencia"),
        (METODO_TARJETA, "Tarjeta"),
        (METODO_OTRO, "Otro"),
        (METODO_APP, "Reserva en la app"),
    ]
    # En la caja se eligen estos; "app" lo pone el sistema cuando el cliente compra al reservar.
    METODOS_CAJA = METODOS[:4]

    barberia = models.ForeignKey("barberias.Barberia", on_delete=models.PROTECT, related_name="ventas")
    barbero = models.ForeignKey(
        "barberias.Barbero", on_delete=models.SET_NULL, null=True, blank=True, related_name="ventas",
        help_text="Quién hizo la venta o atendió (para comisiones).",
    )
    registrada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    cliente_nombre = models.CharField(max_length=100, blank=True)
    cita = models.ForeignKey(
        "citas.Cita", on_delete=models.SET_NULL, null=True, blank=True, related_name="ventas",
        help_text="Si se vendió junto con una reserva de la app.",
    )
    metodo_pago = models.CharField(max_length=20, choices=METODOS, default=METODO_EFECTIVO)
    total = models.DecimalField(max_digits=10, decimal_places=2)
    costo_total = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("0.00"))
    notas = models.CharField(max_length=200, blank=True)
    creada_en = models.DateTimeField(auto_now_add=True, db_index=True)
    fecha = models.DateField(db_index=True, help_text="Día de la venta (hora local).")

    anulada = models.BooleanField(default=False)
    anulada_en = models.DateTimeField(null=True, blank=True)
    anulada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    motivo_anulacion = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["-creada_en"]
        indexes = [models.Index(fields=["barberia", "fecha"])]

    def __str__(self):
        return f"Venta {self.pk} · {self.barberia} · ${self.total}"


class VentaItem(models.Model):
    TIPO_PRODUCTO = "producto"
    TIPO_SERVICIO = "servicio"
    TIPO_OTRO = "otro"
    TIPOS = [(TIPO_PRODUCTO, "Producto"), (TIPO_SERVICIO, "Servicio"), (TIPO_OTRO, "Otro")]

    venta = models.ForeignKey(Venta, on_delete=models.CASCADE, related_name="items")
    tipo = models.CharField(max_length=20, choices=TIPOS)
    producto = models.ForeignKey(Producto, on_delete=models.PROTECT, null=True, blank=True, related_name="items_vendidos")
    servicio = models.ForeignKey("citas.Servicio", on_delete=models.PROTECT, null=True, blank=True, related_name="+")
    descripcion = models.CharField(max_length=100)
    cantidad = models.PositiveIntegerField(default=1)
    precio_unitario = models.DecimalField(max_digits=8, decimal_places=2)
    costo_unitario = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal("0.00"))
    subtotal = models.DecimalField(max_digits=10, decimal_places=2)

    def __str__(self):
        return f"{self.cantidad} × {self.descripcion}"


class ProductoReservado(models.Model):
    """Producto que el cliente agregó al reservar. Se convierte en una Venta (y baja el stock)
    cuando la cita se confirma; si la cita se cancela, la venta se anula y el stock vuelve."""

    cita = models.ForeignKey("citas.Cita", on_delete=models.CASCADE, related_name="productos_reservados")
    producto = models.ForeignKey(Producto, on_delete=models.PROTECT, related_name="+")
    cantidad = models.PositiveIntegerField(default=1)
    precio_unitario = models.DecimalField(max_digits=8, decimal_places=2)
    costo_unitario = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal("0.00"))

    @property
    def subtotal(self):
        return self.precio_unitario * self.cantidad

    def __str__(self):
        return f"{self.cantidad} × {self.producto.nombre}"


class Pedido(models.Model):
    """Pedido de la tienda: el cliente aparta productos desde la app y los paga al retirarlos en
    el local. El stock se aparta al hacer el pedido; si se cancela, vuelve. Al entregarlo, el
    equipo registra el cobro y se convierte en una Venta."""

    ESTADO_PENDIENTE = "pendiente"
    ESTADO_ENTREGADO = "entregado"
    ESTADO_CANCELADO = "cancelado"
    ESTADOS = [
        (ESTADO_PENDIENTE, "Por retirar"),
        (ESTADO_ENTREGADO, "Entregado"),
        (ESTADO_CANCELADO, "Cancelado"),
    ]
    MAX_PENDIENTES_POR_CLIENTE = 3

    barberia = models.ForeignKey("barberias.Barberia", on_delete=models.PROTECT, related_name="pedidos")
    cliente = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="pedidos")
    estado = models.CharField(max_length=20, choices=ESTADOS, default=ESTADO_PENDIENTE, db_index=True)
    total = models.DecimalField(max_digits=10, decimal_places=2)
    notas = models.CharField(max_length=200, blank=True)
    creado_en = models.DateTimeField(auto_now_add=True)
    cerrado_en = models.DateTimeField(null=True, blank=True)
    cancelado_por_cliente = models.BooleanField(default=False)
    venta = models.OneToOneField(Venta, on_delete=models.SET_NULL, null=True, blank=True, related_name="pedido")

    class Meta:
        ordering = ["-creado_en"]
        indexes = [models.Index(fields=["barberia", "estado"])]

    def __str__(self):
        return f"Pedido {self.pk} · {self.barberia} · ${self.total}"


class PedidoItem(models.Model):
    pedido = models.ForeignKey(Pedido, on_delete=models.CASCADE, related_name="items")
    producto = models.ForeignKey(Producto, on_delete=models.PROTECT, related_name="+")
    cantidad = models.PositiveIntegerField()
    precio_unitario = models.DecimalField(max_digits=8, decimal_places=2)
    costo_unitario = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal("0.00"))

    @property
    def subtotal(self):
        return self.precio_unitario * self.cantidad
