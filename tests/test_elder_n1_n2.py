"""Auditoría reproducible de Triple Pantalla, sin base de datos ni servicios externos."""
import json
import unittest
from pathlib import Path

from backend import scenario
from backend.nivel1.ejecutor import ejecutar, ejecutar_estrategia
from backend.nivel1.tecnicas._divergencias_elder import divergencias
from backend.nivel1.tecnicas.estocastico import lineas
from backend.nivel1.tecnicas.marea import histograma
from backend.nivel2 import elder, contrato
from backend.simulation_inputs import datos_nivel1

ELDER = json.loads((Path(__file__).resolve().parents[1] / "docs/estrategias/elder.json").read_text())
CORTE = "2026-12-21T14:00:00-03:00"


def datos():
    a = scenario.snapshot("2026-12-21 14:00", scripted=False, curva=7)["assets"][0]
    return datos_nivel1(a, "2026-12-21 14:00")


def tecnica(nombre, d, **ajustes):
    t = next(t for t in ELDER["nivel_1"]["tecnicas"] if t["id"] == nombre)
    return ejecutar({"tecnica": nombre, "parametros": t["parametros"] | ajustes,
                     "corte": CORTE, "datos": d}, t["marcos"][0])


def leer(d, elegido, resultados=None, intencion="COMPRA"):
    if resultados is None:
        resultados = ejecutar_estrategia(ELDER, CORTE, {"simbolo": "X"}, d)
    entrada = dict(intencion=intencion, horizonte="INTRADIA", corte=CORTE, ultimo=d["ultimo"],
                   tecnicas=[r for r in resultados if r["estado"] == "VALIDO"], datos=d,
                   parametros={"oscilador_principal": elegido}, modulo="elder")
    salida = elder.interpretar(entrada)
    assert contrato.validar_salida(salida, entrada) is None
    return salida


class TestElderPantallas(unittest.TestCase):
    def test_estocastico_lento_a_mano(self):
        # Período 2, suavizado 2: K lento de las barras 3,4,5 = 50, 25, 25.
        barras = [[10, 8, 12], [12, 8, 12], [10, 8, 12], [8, 8, 12], [10, 8, 12]]
        k, d = lineas(barras, 2, 2)
        self.assertEqual(k, [None, None, 75, 25, 25])
        self.assertEqual(d, [None, None, None, 50, 25])

    def test_divergencia_sin_anticipar_pivote(self):
        bajos = [12, 10, 8, 10, 12, 10, 7, 10, 12]
        osc = [50, 35, 20, 35, 50, 40, 30, 40, 50]
        barras = [[b + 1, b, b + 2] for b in bajos]
        self.assertFalse(divergencias(barras[:-1], osc[:-1], osc[:-1], 2, 25, 75))
        d = divergencias(barras, osc, osc, 2, 25, 75)[0]
        self.assertEqual((d["direccion"], d["antiguedad_barras"], d["fuerte"]), ("ALCISTA", 0, True))
        d = divergencias(barras + [[13, 12, 14]], osc + [51], osc + [51], 2)[0]
        self.assertEqual(d["antiguedad_barras"], 1)
        # Reflejar ambos ejes para comprobar también la divergencia bajista.
        inversas = [[30-b[0], 30-b[2], 30-b[1]] for b in barras]
        inverso = [100-x for x in osc]
        self.assertEqual(divergencias(inversas, inverso, inverso, 2, 25, 75)[0]["direccion"], "BAJISTA")

    def test_macd_histograma_y_marea_seleccionable(self):
        self.assertTrue(all(abs(x) < 1e-10 for x in histograma([100+i for i in range(50)], 12, 26, 9)))
        d = datos()
        r = tecnica("marea", d, indicador="macd")["resultado"]
        self.assertEqual(r["marea"], r["marea_macd"])
        self.assertEqual(tecnica("marea", d)["resultado"]["indicador"], "ema")
        self.assertEqual(tecnica("marea", d, indicador="macd", macd_rapida=30)["estado"], "OMITIDO")
        self.assertEqual(tecnica("marea", d, indicador="ema", macd_rapida=30)["estado"], "VALIDO")

    def test_elder_ray_y_williams_formula(self):
        d = datos()
        # 20 barras previas de cierre 100 y rango [90,110], sin barras de hoy.
        d["velas"] = {"previas": {"10min": [[100, 90, 110]]*20, "60min": []},
                      "precios": [100], "minimos": [100], "maximos": [100]}
        r = tecnica("elder_ray", d)["resultado"]
        self.assertEqual((r["bull_power"], r["bear_power"], r["retroceso"]), (10, -10, False))
        r = tecnica("williams_r", d)["resultado"]
        self.assertEqual((r["valor"], r["zona"]), (50, "MEDIA"))

    def test_fuerza_procedencia_y_cobertura(self):
        d = datos()
        r = tecnica("indice_fuerza", d)
        self.assertEqual(r["estado"], "VALIDO")
        self.assertEqual(r["resultado"]["fuente_volumen"], "SIMULADO")
        d["velas"]["fuente_volumen"] = None
        r = tecnica("indice_fuerza", d)
        self.assertEqual((r["estado"], r["codigo"]), ("OMITIDO", "VOLUMEN_NO_CONFIABLE"))
        d["velas"]["fuente_volumen"] = "VERIFICADO"
        d["velas"]["volumenes"] = [None]*len(d["velas"]["precios"])
        self.assertEqual(tecnica("indice_fuerza", d)["codigo"], "COBERTURA_INSUFICIENTE")

    def test_ningun_oscilador_alternativo_vota(self):
        d = datos()
        resultados = ejecutar_estrategia(ELDER, CORTE, {"simbolo": "X"}, d)
        por_id = {r["tecnica"]: r for r in resultados}
        por_id["marea"]["resultado"]["marea"] = "SUBE"
        por_id["estocastico"]["resultado"].update(zona="MEDIA", divergencias=[])
        por_id["elder_ray"]["resultado"].update(retroceso=True, divergencias=[])
        por_id["williams_r"]["resultado"].update(zona="SOBREVENTA", divergencias=[])
        por_id["indice_fuerza"]["resultado"].update(retroceso=True, nuevo_minimo=False, valor=-100, divergencias=[])
        for elegido, activa in (("estocastico", False), ("elder_ray", True),
                                ("williams_r", True), ("indice_fuerza", True)):
            with self.subTest(elegido=elegido):
                e = leer(d, elegido, resultados)["escenarios"][0]
                self.assertEqual(e["activa"], activa)
                self.assertEqual(e["oscilador_principal"], elegido)
                self.assertEqual(len(e["pantallas"]["alternativas"]), 3)
        por_id["indice_fuerza"]["resultado"]["nuevo_minimo"] = True
        self.assertFalse(leer(d, "indice_fuerza", resultados)["escenarios"][0]["activa"])

    def test_no_sustituye_un_oscilador_omitido(self):
        d = datos()
        d["velas"]["fuente_volumen"] = None
        salida = leer(d, "indice_fuerza")
        self.assertEqual(salida["estado"], "PARCIAL")
        self.assertFalse(salida["escenarios"][0]["activa"])

    def test_divergencia_fresca_y_conflicto(self):
        r = {"k": 50, "d": 50, "zona": "MEDIA",
             "divergencias": [{"direccion": "ALCISTA", "antiguedad_barras": 0}]}
        self.assertTrue(elder._senal("estocastico", r)[0])
        r["divergencias"][0]["antiguedad_barras"] = 1
        self.assertFalse(elder._senal("estocastico", r)[0])
        r["divergencias"][0]["antiguedad_barras"] = 0
        r["divergencias"].append({"direccion": "BAJISTA", "antiguedad_barras": 0})
        self.assertFalse(elder._senal("estocastico", r)[0])

    def test_venta_solo_oscilador_elegido(self):
        d = datos()
        resultados = ejecutar_estrategia(ELDER, CORTE, {"simbolo": "X"}, d)
        por_id = {r["tecnica"]: r for r in resultados}
        por_id["canal"]["resultado"]["arriba"] = d["ultimo"]["precio"] + 1000
        por_id["estocastico"]["resultado"].update(zona="SOBRECOMPRA", divergencias=[])
        por_id["williams_r"]["resultado"].update(zona="MEDIA", divergencias=[])
        self.assertIn("Estocástico", leer(d, "estocastico", resultados, "VENTA")["escenarios"][0]["tomar_ganancia"])
        self.assertIsNone(leer(d, "williams_r", resultados, "VENTA")["escenarios"][0]["tomar_ganancia"])

    def test_sin_barras_futuras(self):
        d = datos()
        previa = tecnica("estocastico", d)["resultado"]
        for k in ("precios", "minimos", "maximos"):
            d["velas"][k] += [10**9]*3
        self.assertEqual(tecnica("estocastico", d)["resultado"], previa)


if __name__ == "__main__":
    unittest.main()
