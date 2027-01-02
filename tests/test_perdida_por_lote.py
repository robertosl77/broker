"""Límite común de pérdida por lote; cifras ficticias, en centavos."""
import unittest

from backend.nivel4 import controles, limites


class PerdidaPorLote(unittest.TestCase):
    def config(self, limite):
        return {"nivel3.comision_compra_pct": 1, "nivel3.comision_venta_pct": 1,
                "nivel3.comision_venta_intradia_pct": 1,
                "nivel3.ganancia_minima_operacion": 50, "nivel3.cantidad_maxima_compra": 1, limites.CLAVE_PERDIDA: limite}

    def venta(self, precio, limite=0, obligada="STOP"):
        return controles.controlar(
            {"accion": "VENDER", "precio": precio, "cantidad": 1, "lote": "A", "salida_obligada": obligada},
            {"lotes": [{"id": "A", "cantidad": 1, "costo": 1010, "abierto": "2026-12-14 11:00"}],
             "dia": "2026-12-14"}, self.config(limite))

    def test_cero_no_vende_perdiendo(self):  # decisión 229
        for obligada in ("STOP", None):
            r = self.venta(990, obligada=obligada)
            self.assertEqual(r["vetos"][0]["codigo"], "PERDIDA_MAXIMA_LOTE")
            self.assertIn("pérdida máxima es 0 %", r["vetos"][0]["motivo"])

    def test_el_limite_es_un_porcentaje_de_lo_que_costo_el_lote(self):  # decisión 300; costó 1010 y perdería 30
        self.assertEqual(self.venta(990, 30 / 1010 * 100)["validacion"], "APROBADA")
        r = self.venta(990, 2.9)
        self.assertEqual(r["validacion"], "VETADA")
        self.assertIn("más que el 2,9 % de lo que costó el lote", r["vetos"][0]["motivo"])
        self.assertEqual(r["calculos"]["perdida_maxima"], 29)

    def test_cada_lote_cuenta_solo(self):
        contexto = {"lotes": [{"id": i, "cantidad": 1, "costo": 1010, "abierto": "2026-12-14 11:00"} for i in "ABC"], "dia": "2026-12-14"}
        for i in "ABC":
            self.assertEqual(controles.controlar({"accion": "VENDER", "precio": 990, "cantidad": 1, "lote": i, "salida_obligada": "STOP"},
                                                 contexto, self.config(3))["validacion"], "APROBADA")

    def test_caso_csco_del_18_12(self):
        """Compra a $ 45.780 y venta a $ 45.900: sube $ 120 y las comisiones son $ 332."""
        config = self.config(0) | {"nivel3.comision_compra_pct": 0.6655, "nivel3.comision_venta_pct": 0.6655,
                                   "nivel3.comision_venta_intradia_pct": 0.0605, "nivel3.ganancia_minima_operacion": 5000}
        contexto = {"lotes": [{"id": "A", "cantidad": 1, "costo": 4608467, "abierto": "2026-12-18 15:35"}],
                    "dia": "2026-12-18"}
        venta = {"accion": "VENDER", "precio": 4590000, "cantidad": 1, "lote": "A"}
        r = controles.controlar(venta, contexto, config)
        self.assertEqual((r["validacion"], r["calculos"]["neto_esperado"]), ("VETADA", -21244))
        self.assertEqual(controles.controlar({**venta, "precio": 4614000}, contexto, config)["vetos"][0]["codigo"], "DELTA_INSUFICIENTE")
        self.assertEqual(controles.controlar({**venta, "precio": 4617000}, contexto, config)["validacion"], "APROBADA")

    def test_venta_con_ganancia_y_delta_ordinario(self):
        self.assertEqual(self.venta(1100)["validacion"], "APROBADA")
        self.assertEqual(self.venta(1030, obligada=None)["vetos"][0]["codigo"], "DELTA_INSUFICIENTE")
        # decisión 229: con límite 0 el stop también espera la ganancia mínima; con margen, puede dejar menos
        self.assertEqual(self.venta(1030)["vetos"][0]["codigo"], "DELTA_INSUFICIENTE")
        self.assertEqual(self.venta(1030, 10)["validacion"], "APROBADA")

    def test_caso_gev_del_17_12(self):
        """8 acciones de $ 7.745,01 a $ 7.815 dejaban $ 109,76: no llega a los $ 300 de la venta completa, aunque lo pida el stop (decisión 254)."""
        config = self.config(0) | {"nivel3.comision_compra_pct": 0.6655, "nivel3.comision_venta_pct": 0.6655,
                                   "nivel3.comision_venta_intradia_pct": 0.0605, "nivel3.ganancia_minima_operacion": 30000}
        contexto = {"lotes": [{"id": "A", "cantidad": 8, "costo": 6237242, "abierto": "2026-12-17 15:15"}],
                    "dia": "2026-12-17"}
        venta = {"accion": "VENDER", "precio": 781500, "cantidad": 8, "lote": "A", "salida_obligada": "STOP"}
        r = controles.controlar(venta, contexto, config)
        self.assertEqual((r["vetos"][0]["codigo"], r["calculos"]["neto_esperado"], r["calculos"]["delta_minimo"]), ("DELTA_INSUFICIENTE", 10976, 30000))
        r = controles.controlar({**venta, "precio": 783900}, contexto, config)
        self.assertEqual(r["validacion"], "APROBADA")
        minimo = r["calculos"]["precio_minimo"]  # la orden no se ejecuta por menos
        self.assertGreaterEqual(controles.controlar({**venta, "precio": minimo}, contexto, config)["calculos"]["neto_esperado"], 30000)
        self.assertEqual(controles.controlar({**venta, "precio": minimo - 1}, contexto, config)["validacion"], "VETADA")

    def test_la_ganancia_minima_es_por_venta_sea_una_accion_o_muchas(self):
        """Decisión 254, YPFD el 29/12: comprada a $ 6.565; con 10 acciones, $ 6.715 deja $ 616 y alcanza; con 1 deja $ 61 y no."""
        config = self.config(0) | {"nivel3.comision_compra_pct": 0.6655, "nivel3.comision_venta_pct": 0.6655, "nivel3.ganancia_minima_operacion": 30000}
        def vender(n, precio, de_mas=None, pide=None):
            lote = {"id": "A", "cantidad": n, "costo": round(656500 * n * 1.006655), "abierto": "2026-12-28 15:00"} | ({"de_mas": de_mas} if de_mas else {})
            return controles.controlar({"accion": "VENDER", "precio": precio, "cantidad": pide or n, "lote": "A"},
                                       {"lotes": [lote], "dia": "2026-12-29"}, config)
        self.assertEqual(vender(10, 671500)["calculos"]["precio_minimo"], 668317)
        self.assertEqual(vender(10, 668316)["vetos"][0]["codigo"], "DELTA_INSUFICIENTE")
        self.assertIn("$ 300,00", vender(1, 671500)["vetos"][0]["motivo"])
        self.assertEqual(vender(1, 695498)["validacion"], "APROBADA")
        # si vende la mitad, esa mitad es una venta y tiene que llegar sola
        self.assertEqual(vender(10, 668317, pide=5)["validacion"], "VETADA")
        # Broker propuso 1 y el titular compró 10: se mide sobre las 10, y no se ejecuta por menos
        r = vender(1, 668317, {"cantidad": 9, "costo": round(656500 * 9 * 1.006655)})
        self.assertEqual((r["validacion"], r["cantidad_validada"], r["calculos"]["precio_minimo"]), ("APROBADA", 1, 668317))
        self.assertIn("compraste en IOL", r["calculos"]["ajuste"])
        self.assertEqual(vender(1, 668316, {"cantidad": 9, "costo": round(656500 * 9 * 1.006655)})["validacion"], "VETADA")

    def test_una_venta_comun_espera_la_ganancia_minima_aunque_haya_margen(self):  # decisión 229
        self.assertEqual(self.venta(990, 10, obligada=None)["vetos"][0]["codigo"], "DELTA_INSUFICIENTE")
        self.assertEqual(self.venta(990, 10)["validacion"], "APROBADA")

    def test_sin_limite(self):
        self.assertIsNone(limites.limite_perdida({}))
        self.assertEqual(self.venta(990, None)["validacion"], "APROBADA")


if __name__ == "__main__":
    unittest.main()
