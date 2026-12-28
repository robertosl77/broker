"""Control común del resultado diario por empresa; cifras ficticias, en centavos."""
import unittest

from backend.nivel3 import controles


class DeltaDiario(unittest.TestCase):
    def config(self, limite):
        return {"nivel3.comision_compra_pct": 1, "nivel3.comision_venta_pct": 1,
                "nivel3.comision_venta_intradia_pct": 1,
                "nivel3.ganancia_minima_operacion": 50, "nivel3.cantidad_maxima_compra": 1, controles.CLAVE_PERDIDA: limite}

    def venta(self, balance, precio, limite=0, obligada="STOP"):
        return controles.controlar(
            {"accion": "VENDER", "precio": precio, "cantidad": 1, "lote": "A", "salida_obligada": obligada},
            {"lotes": [{"id": "A", "cantidad": 1, "costo": 1010, "abierto": "2026-12-14 11:00"}],
             "dia": "2026-12-14", "balance_empresa_dia": balance}, self.config(limite))

    def test_cero_permite_perdida_si_ganancias_la_cubren(self):
        self.assertEqual(self.venta(30, 990)["validacion"], "APROBADA")
        r = self.venta(29, 990)
        self.assertEqual(r["vetos"][0]["codigo"], "DELTA_PERDIDA_DIARIA")
        self.assertEqual(r["calculos"]["balance_si_vende"], -1)

    def test_limite_exacto_y_sin_saldo(self):
        self.assertEqual(self.venta(0, 990, 30)["validacion"], "APROBADA")
        self.assertEqual(self.venta(0, 990, 29)["validacion"], "VETADA")
        self.assertEqual(self.venta(None, 990, 1000)["validacion"], "VETADA")

    def test_venta_con_ganancia_y_delta_ordinario(self):
        self.assertEqual(self.venta(-100, 1100)["validacion"], "APROBADA")
        self.assertEqual(self.venta(-100, 1030, obligada=None)["vetos"][0]["codigo"], "DELTA_INSUFICIENTE")
        self.assertEqual(self.venta(-100, 1030)["validacion"], "APROBADA")

    def test_una_venta_comun_tambien_puede_usar_lo_ganado_hoy(self):  # decisión 216: la regla es la misma para toda venta
        self.assertEqual(self.venta(5000, 990, obligada=None)["validacion"], "APROBADA")
        self.assertEqual(self.venta(0, 990, obligada=None)["vetos"][0]["codigo"], "DELTA_PERDIDA_DIARIA")

    def test_compra_no_depende_del_balance(self):
        r = controles.controlar({"accion": "COMPRAR", "precio": 1000, "cantidad": 1},
                                {"saldo": 5000, "balance_empresa_dia": -5000, "lotes": []}, self.config(0))
        self.assertEqual(r["validacion"], "APROBADA")

    def test_legado_y_ilimitado(self):
        self.assertEqual(controles.limite_perdida({"nivel3.permitir_perdida": False}), 0)
        self.assertIsNone(controles.limite_perdida({"nivel3.permitir_perdida": True}))
        self.assertEqual(self.venta(None, 990, None)["validacion"], "APROBADA")


if __name__ == "__main__":
    unittest.main()
