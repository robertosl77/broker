"""Control común del resultado diario por empresa; cifras ficticias, en centavos."""
import unittest

from backend.nivel4 import controles, limites


class DeltaDiario(unittest.TestCase):
    def config(self, limite):
        return {"nivel3.comision_compra_pct": 1, "nivel3.comision_venta_pct": 1,
                "nivel3.comision_venta_intradia_pct": 1,
                "nivel3.ganancia_minima_operacion": 50, "nivel3.cantidad_maxima_compra": 1, limites.CLAVE_PERDIDA: limite}

    def venta(self, balance, precio, limite=0, obligada="STOP"):
        return controles.controlar(
            {"accion": "VENDER", "precio": precio, "cantidad": 1, "lote": "A", "salida_obligada": obligada},
            {"lotes": [{"id": "A", "cantidad": 1, "costo": 1010, "abierto": "2026-12-14 11:00"}],
             "dia": "2026-12-14", "balance_empresa_dia": balance}, self.config(limite))

    def test_cero_no_vende_perdiendo_aunque_lo_ganado_hoy_lo_cubra(self):  # decisión 229
        for balance in (None, 0, 30, 5000):
            for obligada in ("STOP", None):
                r = self.venta(balance, 990, obligada=obligada)
                self.assertEqual(r["vetos"][0]["codigo"], "DELTA_PERDIDA_DIARIA")
                self.assertIn("límite de pérdida es $ 0", r["vetos"][0]["motivo"])

    def test_con_margen_lo_ganado_hoy_sigue_sumando(self):
        self.assertEqual(self.venta(20, 990, 10)["validacion"], "APROBADA")
        r = self.venta(19, 990, 10)
        self.assertEqual(r["vetos"][0]["codigo"], "DELTA_PERDIDA_DIARIA")
        self.assertEqual(r["calculos"]["balance_si_vende"], -11)

    def test_caso_csco_del_18_12(self):
        """Compra a $ 45.780 y venta a $ 45.900: sube $ 120 y las comisiones son $ 332. Había ganado $ 710 a la mañana."""
        config = self.config(0) | {"nivel3.comision_compra_pct": 0.6655, "nivel3.comision_venta_pct": 0.6655,
                                   "nivel3.comision_venta_intradia_pct": 0.0605, "nivel3.ganancia_minima_operacion": 5000}
        contexto = {"lotes": [{"id": "A", "cantidad": 1, "costo": 4608467, "abierto": "2026-12-18 15:35"}],
                    "dia": "2026-12-18", "balance_empresa_dia": 71000}
        venta = {"accion": "VENDER", "precio": 4590000, "cantidad": 1, "lote": "A"}
        r = controles.controlar(venta, contexto, config)
        self.assertEqual((r["validacion"], r["calculos"]["neto_esperado"]), ("VETADA", -21244))
        self.assertEqual(controles.controlar({**venta, "precio": 4614000}, contexto, config)["vetos"][0]["codigo"], "DELTA_INSUFICIENTE")
        self.assertEqual(controles.controlar({**venta, "precio": 4617000}, contexto, config)["validacion"], "APROBADA")

    def test_limite_exacto_y_sin_saldo(self):
        self.assertEqual(self.venta(0, 990, 30)["validacion"], "APROBADA")
        self.assertEqual(self.venta(0, 990, 29)["validacion"], "VETADA")
        self.assertEqual(self.venta(None, 990, 1000)["validacion"], "VETADA")

    def test_venta_con_ganancia_y_delta_ordinario(self):
        self.assertEqual(self.venta(-100, 1100)["validacion"], "APROBADA")
        self.assertEqual(self.venta(-100, 1030, obligada=None)["vetos"][0]["codigo"], "DELTA_INSUFICIENTE")
        # decisión 229: con límite 0 el stop también espera la ganancia mínima; con margen, puede dejar menos
        self.assertEqual(self.venta(-100, 1030)["vetos"][0]["codigo"], "DELTA_INSUFICIENTE")
        self.assertEqual(self.venta(0, 1030, 10)["validacion"], "APROBADA")

    def test_caso_gev_del_17_12(self):
        """8 acciones de $ 7.745,01 a $ 7.815 dejaban $ 109,76: con $ 300 por acción hacen falta $ 2.400, aunque lo pida el stop."""
        config = self.config(0) | {"nivel3.comision_compra_pct": 0.6655, "nivel3.comision_venta_pct": 0.6655,
                                   "nivel3.comision_venta_intradia_pct": 0.0605, "nivel3.ganancia_minima_operacion": 30000}
        contexto = {"lotes": [{"id": "A", "cantidad": 8, "costo": 6237242, "abierto": "2026-12-17 15:15"}],
                    "dia": "2026-12-17", "balance_empresa_dia": 0}
        venta = {"accion": "VENDER", "precio": 781500, "cantidad": 8, "lote": "A", "salida_obligada": "STOP"}
        r = controles.controlar(venta, contexto, config)
        self.assertEqual((r["vetos"][0]["codigo"], r["calculos"]["neto_esperado"], r["calculos"]["delta_minimo"]), ("DELTA_INSUFICIENTE", 10976, 240000))
        r = controles.controlar({**venta, "precio": 810200}, contexto, config)
        self.assertEqual(r["validacion"], "APROBADA")
        self.assertGreater(r["calculos"]["precio_minimo"], 810000)  # la orden no se ejecuta por menos

    def test_una_venta_comun_espera_la_ganancia_minima_aunque_haya_margen(self):  # decisión 229
        self.assertEqual(self.venta(5000, 990, 1000, obligada=None)["vetos"][0]["codigo"], "DELTA_INSUFICIENTE")
        self.assertEqual(self.venta(5000, 990, 1000)["validacion"], "APROBADA")

    def test_compra_no_depende_del_balance(self):
        r = controles.controlar({"accion": "COMPRAR", "precio": 1000, "cantidad": 1},
                                {"saldo": 5000, "balance_empresa_dia": -5000, "lotes": []}, self.config(0))
        self.assertEqual(r["validacion"], "APROBADA")

    def test_legado_y_ilimitado(self):
        self.assertEqual(limites.limite_perdida({"nivel3.permitir_perdida": False}), 0)
        self.assertIsNone(limites.limite_perdida({"nivel3.permitir_perdida": True}))
        self.assertEqual(self.venta(None, 990, None)["validacion"], "APROBADA")


if __name__ == "__main__":
    unittest.main()
