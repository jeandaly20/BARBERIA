"""Mini tienda: el cliente aparta productos y los paga al retirar."""
from decimal import Decimal

from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from barberias.models import Barbero
from barberias.testing import crear_barberia
from usuarios.models import Usuario
from ventas.models import Pedido, Producto, Venta


class PedidosTests(APITestCase):
    def setUp(self):
        self.barberia = crear_barberia(slug="tienda", barberos=0)
        self.dueno = Usuario.objects.create_user(
            email="dueno@example.com", password="claveSegura123", rol=Usuario.ROL_PROPIETARIO, barberia=self.barberia,
        )
        Barbero.objects.create(barberia=self.barberia, nombre="Jean", usuario=self.dueno)
        self.cliente = Usuario.objects.create_user(email="cliente@example.com", password="claveSegura123", nombre="Ana")
        self.cera = Producto.objects.create(
            barberia=self.barberia, nombre="Cera", precio=Decimal("8.00"), costo=Decimal("4.00"), stock=3
        )

    def pedir(self, items, usuario=None):
        self.client.force_authenticate(usuario or self.cliente)
        return self.client.post(reverse("pedido-crear", args=["tienda"]), {"items": items}, format="json")

    def test_apartar_un_pedido_descuenta_el_stock(self):
        r = self.pedir([{"producto": self.cera.id, "cantidad": 2}])
        self.assertEqual(r.status_code, status.HTTP_201_CREATED, r.data)
        self.assertEqual(r.data["total"], "16.00")
        self.assertEqual(r.data["estado"], "pendiente")
        self.cera.refresh_from_db()
        self.assertEqual(self.cera.stock, 1)
        self.assertFalse(Venta.objects.exists())  # la venta se registra al entregarlo

    def test_no_se_aparta_mas_de_lo_que_hay(self):
        r = self.pedir([{"producto": self.cera.id, "cantidad": 4}])
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(Pedido.objects.exists())

    def test_hay_que_iniciar_sesion(self):
        r = self.client.post(reverse("pedido-crear", args=["tienda"]), {"items": [{"producto": self.cera.id}]}, format="json")
        self.assertEqual(r.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_el_cliente_cancela_y_el_stock_vuelve(self):
        pedido_id = self.pedir([{"producto": self.cera.id, "cantidad": 2}]).data["id"]
        r = self.client.post(reverse("pedido-cancelar", args=[pedido_id]))
        self.assertEqual(r.status_code, status.HTTP_200_OK)
        self.cera.refresh_from_db()
        self.assertEqual(self.cera.stock, 3)

    def test_nadie_ve_ni_cancela_pedidos_ajenos(self):
        pedido_id = self.pedir([{"producto": self.cera.id}]).data["id"]
        otro = Usuario.objects.create_user(email="otro@example.com", password="claveSegura123")
        self.client.force_authenticate(otro)
        self.assertEqual(self.client.get(reverse("pedido-list")).data, [])
        r = self.client.post(reverse("pedido-cancelar", args=[pedido_id]))
        self.assertEqual(r.status_code, status.HTTP_404_NOT_FOUND)

    def test_el_dueno_entrega_y_se_registra_la_venta(self):
        pedido_id = self.pedir([{"producto": self.cera.id, "cantidad": 2}]).data["id"]
        self.client.force_authenticate(self.dueno)
        pendientes = self.client.get(reverse("panel-pedido-list"), {"estado": "pendiente"}).data
        self.assertEqual(len(pendientes), 1)
        r = self.client.post(reverse("panel-pedido-entregar", args=[pedido_id]), {"metodo_pago": "transferencia"}, format="json")
        self.assertEqual(r.status_code, status.HTTP_200_OK, r.data)
        venta = Venta.objects.get()
        self.assertEqual((venta.total, venta.metodo_pago), (Decimal("16.00"), "transferencia"))
        self.cera.refresh_from_db()
        self.assertEqual(self.cera.stock, 1)  # no se descuenta dos veces
        r = self.client.post(reverse("panel-pedido-cancelar", args=[pedido_id]))
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)

    def test_el_dueno_cancela_y_el_stock_vuelve(self):
        pedido_id = self.pedir([{"producto": self.cera.id, "cantidad": 3}]).data["id"]
        self.client.force_authenticate(self.dueno)
        self.client.post(reverse("panel-pedido-cancelar", args=[pedido_id]))
        self.cera.refresh_from_db()
        self.assertEqual(self.cera.stock, 3)

    def test_otra_barberia_no_ve_mis_pedidos(self):
        self.pedir([{"producto": self.cera.id}])
        otra = crear_barberia(slug="otra")
        dueno_otra = Usuario.objects.create_user(
            email="d2@example.com", password="claveSegura123", rol=Usuario.ROL_PROPIETARIO, barberia=otra,
        )
        self.client.force_authenticate(dueno_otra)
        self.assertEqual(self.client.get(reverse("panel-pedido-list")).data, [])

    def test_limite_de_pedidos_por_retirar(self):
        for _ in range(Pedido.MAX_PENDIENTES_POR_CLIENTE):
            self.cera.stock = 10
            self.cera.save()
            self.assertEqual(self.pedir([{"producto": self.cera.id}]).status_code, 201)
        self.assertEqual(self.pedir([{"producto": self.cera.id}]).status_code, status.HTTP_400_BAD_REQUEST)
