"""Calibración de Roberto IA 0.3: datos ficticios, sin DB ni dependencias externas."""

import json
import unittest
from datetime import date, timedelta
from pathlib import Path

from backend.nivel1.ejecutor import ejecutar_estrategia
from backend.nivel2 import contrato, python as motor
from backend.simulation_inputs import CIERRE_DEL_DIA

CORTE = "2026-12-18T13:00:00-03:00"
ESTRATEGIAS = Path(__file__).resolve().parents[1] / "docs" / "estrategias"
ROBERTO = json.loads((ESTRATEGIAS / "roberto_ia.json").read_text(encoding="utf-8"))
PARAMETROS = ROBERTO["configuracion"]["parametros"]
# Los zigzags de los días anteriores producen volatilidad histórica distinta de la del día.
DIARIOS = [100000 + (1500 if i % 2 else -1500) for i in range(61)]


def datos(precios, diarios=DIARIOS, futuro=False):
    barras = []
    for i, p in enumerate(precios):
        minuto = 10 * 60 + 30 + 5 * i
        barras.append({"t": f"2026-12-18T{minuto // 60:02d}:{minuto % 60:02d}:00-03:00", "c": p, "v": 1000})
    if futuro:
        barras.append({"t": "2026-12-18T16:00:00-03:00", "c": 9999999, "v": 9000})
    anual = [{"t": f"{date(2026, 12, 17) - timedelta(days=len(diarios) - 1 - i)}T17:00:00-03:00", "c": p}
             for i, p in enumerate(diarios)]
    if futuro:
        anual.append({"t": "2026-12-18T17:00:00-03:00", "c": 9999999})
    return {"ultimo": {"precio": precios[-1], "hora": CORTE}, "intradiaria": {"marco": "5min", "barras": barras},
            "anual": {"marco": "1D", "barras": anual}}


def tendencia(s, marco):
    return {"tecnica": "tendencia", "marco": marco, "resultado": {"tendencia": s}}


def entrada(precios, sentido, intencion="COMPRA", parametros=PARAMETROS, extra=(), futuro=False):
    d = datos(precios, futuro=futuro)
    tecnicas = [tendencia(sentido, "1D"), tendencia(sentido, "5min"), *extra]
    return {"intencion": intencion, "horizonte": "INTRADIA", "corte": CORTE, "instrumento": {"simbolo": "X"},
            "ultimo": d["ultimo"], "datos": d, "tecnicas": tecnicas, "config": {}, "parametros": parametros}


def escenario(e):
    salida = motor.interpretar(e)
    assert contrato.validar_salida(salida, e) is None
    return salida["escenarios"][0]


def trayectoria(signo):
    # Misma volatilidad y magnitud de retornos, dirección opuesta en escala logarítmica.
    import math
    return [round(100000 * math.exp(signo * (0.0015 * i + 0.003 * (i % 2)))) for i in range(31)]


class ProyeccionRobertoTest(unittest.TestCase):
    def test_habilita_tendencia_intradiaria_solo_en_roberto(self):
        t = next(t for t in ROBERTO["nivel_1"]["tecnicas"] if t["id"] == "tendencia")
        self.assertIn("5min", t["marcos"])
        config = {"tecnica.tendencia.ventana": 2, "tecnica.tendencia.cantidad": 2}
        d = datos([100000 + 100 * i + (1000 if i % 5 == 2 else -1000 if i % 5 == 0 else 0)
                   for i in range(31)])
        r = ejecutar_estrategia(ROBERTO, CORTE, {"simbolo": "X"}, d, config)
        tendencia_5 = next(x for x in r if x["tecnica"] == "tendencia" and x["marco"] == "5min")
        self.assertEqual(tendencia_5["estado"], "VALIDO")
        self.assertEqual(tendencia_5["resultado"]["tendencia"], "ALCISTA")
        murphy = json.loads((ESTRATEGIAS / "murphy.json").read_text())
        self.assertFalse(murphy["configuracion"]["parametros"].get("proyeccion_direccional"))

    def test_mezcla_varianzas_sin_umbral_de_12(self):
        precios = [100000 + (700 if i % 2 else -700) for i in range(31)]
        for retornos in (10, 11, 12, 13, 18, 24):
            d = datos(precios[:retornos + 1])
            sigma, fuente = motor.volatilidad_roberto(d, CORTE)
            hist = motor.pstdev(motor._retornos(d, "1D", CORTE)) / motor.sqrt(motor.BARRAS_POR_RUEDA)
            hoy = motor.pstdev(motor._retornos(d, "5min", CORTE))
            w = min(motor.PESO_INTRADIA_MAXIMO_ROBERTO, retornos / 24)
            self.assertAlmostEqual(sigma, motor.sqrt((1 - w) * hist ** 2 + w * hoy ** 2))
            self.assertIn(f"{w:.0%} intradiaria", fuente)
        a = motor.volatilidad_roberto(datos(precios[:12]), CORTE)[0]
        b = motor.volatilidad_roberto(datos(precios[:13]), CORTE)[0]
        self.assertLess(abs(b / a - 1), 0.15)

    def test_mercado_quieto_con_historia_no_colapsa_ni_salta(self):
        a = motor.volatilidad_roberto(datos([100000] * 24), CORTE)[0]
        b = motor.volatilidad_roberto(datos([100000] * 25), CORTE)[0]
        self.assertGreater(b, 0)
        self.assertAlmostEqual(a, b)  # el peso ya alcanzó su máximo

    def test_sin_historico_espera_cobertura_y_sin_barras_usa_historia(self):
        self.assertEqual(motor.volatilidad_roberto(datos([100000], []), CORTE), (None, None))
        self.assertIsNotNone(motor.volatilidad_roberto(datos([100000]), CORTE)[0])
        self.assertIsNone(motor.volatilidad_roberto(datos(trayectoria(1)[:12], []), CORTE)[0])
        self.assertIsNotNone(motor.volatilidad_roberto(datos(trayectoria(1)[:13], []), CORTE)[0])

    def test_alcista_acerca_piso_y_amplia_techo_bajista_invierte(self):
        for signo, sentido in ((1, "ALCISTA"), (-1, "BAJISTA")):
            precios = trayectoria(signo)
            for intencion in ("COMPRA", "VENTA"):
                e = entrada(precios, sentido, intencion)
                neutra = entrada(precios, "LATERAL", intencion)
                sesgada, normal = escenario(e), escenario(neutra)
                self.assertEqual(sesgada["direccion"], sentido)
                diferencia = sesgada["objetivo_precio"] - normal["objetivo_precio"]
                self.assertGreater(signo * diferencia, 0)
                self.assertEqual(sesgada["objetivo_precio"] <= precios[-1], intencion == "COMPRA")
                self.assertTrue(all(x["hora"] <= "2026-12-18T18:00:00-03:00" for x in sesgada["recorrido_temporal"]))

    def test_consenso_y_trayectoria_contraria_modulan_fuerza(self):
        precios = trayectoria(1)
        d = datos(precios)
        fuerte = motor.sesgo_roberto(d, CORTE, "ALCISTA", 3, [(1, "")] * 3)
        debil = motor.sesgo_roberto(d, CORTE, "ALCISTA", 2, [(1, "")] * 3 + [(-1, "")])
        contrario = motor.sesgo_roberto(datos(trayectoria(-1)), CORTE, "ALCISTA", 3, [(1, "")] * 3)
        self.assertGreater(fuerte, debil)
        self.assertGreater(fuerte, contrario)
        self.assertLessEqual(fuerte, motor.SESGO_MAXIMO_ROBERTO)
        self.assertEqual(motor.sesgo_roberto(d, CORTE, "NEUTRA", 0, []), 0)

    def test_no_usa_barras_futuras(self):
        for intencion in ("COMPRA", "VENTA"):
            a = entrada(trayectoria(1), "ALCISTA", intencion)
            b = entrada(trayectoria(1), "ALCISTA", intencion, futuro=True)
            self.assertEqual(motor.interpretar(a), motor.interpretar(b))

    def test_respetar_niveles_al_alcance(self):
        precios = trayectoria(1)
        precio = precios[-1]
        soporte = precio - 100
        resistencia = precio + 100
        sr = {"tecnica": "soporte_resistencia", "marco": "5min",
              "resultado": {"niveles": [{"valor": soporte, "toques": 2}, {"valor": resistencia, "toques": 2}]}}
        compra = escenario(entrada(precios, "ALCISTA", extra=[sr]))
        venta = escenario(entrada(precios, "ALCISTA", "VENTA", extra=[sr]))
        self.assertEqual(compra["objetivo_precio"], soporte)
        self.assertEqual(venta["objetivo_precio"], resistencia)

    def test_no_cambia_semantica_sin_bandera(self):
        precios = trayectoria(1)
        p = {**PARAMETROS, "proyeccion_direccional": False}
        a = escenario(entrada(precios, "ALCISTA", parametros=p))
        b = escenario(entrada(precios, "BAJISTA", parametros=p))
        self.assertEqual(a["objetivo_precio"], b["objetivo_precio"])
        self.assertEqual(a["recorrido_temporal"], b["recorrido_temporal"])

    def test_cierre_real_y_contrato_parcial(self):
        ficha = CIERRE_DEL_DIA.set(13 * 60 + 5)
        try:
            for intencion in ("COMPRA", "VENTA"):
                e = entrada(trayectoria(1), "ALCISTA", intencion)
                r = escenario(e)
                self.assertTrue(all(x["hora"] <= "2026-12-18T13:05:00-03:00" for x in r["recorrido_temporal"]))
        finally:
            CIERRE_DEL_DIA.reset(ficha)
        ficha = CIERRE_DEL_DIA.set(13 * 60)
        try:
            self.assertEqual(motor.interpretar(entrada(trayectoria(1), "ALCISTA"))["estado"], "INDETERMINADO")
        finally:
            CIERRE_DEL_DIA.reset(ficha)


if __name__ == "__main__":
    unittest.main()
