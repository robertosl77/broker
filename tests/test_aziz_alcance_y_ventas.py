"""Regresión de las adaptaciones de Broker (no señales nuevas de Aziz).
Ejecutable sin BD con unittest; los casos de decisor usan dobles de borde.
"""
import json
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from backend.nivel2 import aziz, contrato
from backend.nivel3 import proponente_aziz
from backend.nivel4 import autorizador, controles, limites
from backend import seguimiento
from backend.simulation_inputs import hasta_el_cierre

AZIZ = json.loads((Path(__file__).resolve().parents[1] / "docs/estrategias/aziz.json").read_text())
DIA = "2026-12-30"
CONFIG = {"nivel3.comision_compra_pct": .6655, "nivel3.comision_venta_pct": .6655,
          "nivel3.comision_venta_intradia_pct": .0605, "nivel3.ganancia_minima_operacion": 5000,
          limites.CLAVE_PERDIDA: 0, "nivel3.cantidad_maxima_compra": 1000}

def hora(t="14:20"):
    return f"{DIA}T{t}:00-03:00"


def dato(px, t="14:20", historia=.001):
    corte = hora(t)
    return {"ultimo": {"precio": px, "hora": corte}, "alcance_historico": historia,
            "intradiaria": {"marco": "5min", "barras": [{"t": (datetime.fromisoformat(corte) - timedelta(minutes=5*(20-i))).isoformat(),
                                                        "c": px + (i % 2) * 150, "v": 100} for i in range(21)]}}


def tecnica(nombre, resultado, marco="5min"):
    return {"tecnica": nombre, "marco": marco, "resultado": resultado}


def entrada_n2(px=1945907, t="14:20", intencion="COMPRA", soporte=1682787, resistencia=1953757, historia=.001):
    ts = [tecnica("vwap", {"valor": resistencia, "posicion": "ABAJO"}),
          tecnica("soporte_resistencia", {"niveles": [{"valor": soporte, "toques": 3}]}, "1D"),
          tecnica("accion_en_juego", {"brecha_apertura_pct": 0.4, "volumen_relativo": .5, "en_juego": False})]
    d = dato(px, t, historia)
    return {"intencion": intencion, "horizonte": "INTRADIA", "corte": hora(t), "ultimo": d["ultimo"], "datos": d,
            "tecnicas": ts, "config": {}, "parametros": AZIZ["configuracion"]["parametros"], "estrategia": AZIZ}


def lote(meta=127557, cantidad=47, **extra):
    return {"id": 1, "cantidad": cantidad, "costo": cantidad * 119444, "comprada": cantidad, "restante": cantidad,
            "entrada": 118722, "meta": meta, "stop": 118000, "abierto": "2026-12-26", "jugada": "E7", **extra}


def entrada_n3(*, px=126901, t="11:40", lotes=None, revision=None, intencion="VENTA", proy=None, pendientes=(), config=None):
    lotes = [lote()] if lotes is None else lotes
    return {"intencion": intencion, "ultimo": px, "datos": dato(px, t), "corte": hora(t), "estrategia": AZIZ,
            "proyeccion": proy if proy is not None else {"estado": "INDETERMINADO", "motivo": "Sin nuevo nivel", "escenarios": []},
            "lotes": lotes, "revision": revision, "cartera": {"lotes": lotes, "saldo_disponible": 10_000_000,
            "ordenes_pendientes": list(pendientes), "mercado_abierto": True, "tope": (1000000, 1000000)},
            "config": CONFIG if config is None else config}


class Alcance(unittest.TestCase):
    def test_appl_soporte_lejano_no_es_pronostico(self):
        e = entrada_n2()
        original = aziz._interpretar_operativo(e)
        nueva = aziz.interpretar(e)
        r = nueva["rango_informativo"]
        self.assertEqual(nueva["escenarios"], original["escenarios"])
        self.assertEqual(nueva["escenarios"][0]["objetivo_precio"], 1682787)
        self.assertEqual(r["soporte_referencia"], 1682787)
        self.assertGreater(r["minimo"], 1682787)
        self.assertEqual(r["minimo"], r["piso_alcance"])
        self.assertIsNone(contrato.validar_salida(nueva, e))

    def test_referencias_cercanas_limitan(self):
        e = entrada_n2(100000, soporte=99500, resistencia=100500, historia=.004)
        r = aziz.rango_informativo(e)
        self.assertEqual((r["minimo"], r["maximo"]), (99500, 100500))

    def test_ausencia_resistencia_no_inventa_meta(self):
        e = entrada_n2(126901, "11:40", "VENTA", 126736, 127104)
        salida = aziz.interpretar(e)
        r = salida["rango_informativo"]
        self.assertEqual(salida["estado"], "INDETERMINADO")
        self.assertEqual(salida["escenarios"], [])
        self.assertIsNone(r["resistencia_referencia"])
        self.assertEqual(r["maximo"], r["techo_alcance"])
        self.assertIsNone(contrato.validar_salida(salida, e))

    def test_sin_ambos_niveles_rango_solo_estadistico(self):
        e = entrada_n2()
        e["tecnicas"] = []
        salida = aziz.interpretar(e)
        self.assertEqual(salida["estado"], "INDETERMINADO")
        r = salida["rango_informativo"]
        self.assertEqual((r["minimo"], r["maximo"]), (r["piso_alcance"], r["techo_alcance"]))
        self.assertIsNone(r["soporte_referencia"])

    def test_fallback_y_cierre_real(self):
        e = entrada_n2(historia=None)
        r = aziz.rango_informativo(e)
        self.assertEqual(r["fuente"], "volatilidad (sin historia suficiente)")
        with hasta_el_cierre({"closes_at": 15 * 60}):
            corto = aziz.rango_informativo(e)
        self.assertLess(corto["barras_restantes"], r["barras_restantes"])
        self.assertGreaterEqual(corto["minimo"], r["minimo"])

    def test_sin_datos_no_hay_rango(self):
        e = entrada_n2(historia=None)
        e["datos"] = {"ultimo": e["ultimo"]}
        r = aziz.interpretar(e)["rango_informativo"]
        self.assertEqual(r["estado"], "NO_DISPONIBLE")
        self.assertNotIn("minimo", r)

    def test_contrato_rechaza_rango_manipulado(self):
        e = entrada_n2()
        s = aziz.interpretar(e)
        r = s["rango_informativo"]
        r["minimo"] = 1
        self.assertIsNotNone(contrato.validar_salida(s, e))

    def test_calibracion_conserva_comparador_y_no_inventa_trayectoria(self):
        e = entrada_n2()
        s = aziz.interpretar(e)
        esc = s["escenarios"][0]
        p = seguimiento.proyeccion("FICT", "aziz", e["corte"], f"{DIA} 14:20",
                                 {"recorrido": esc["recorrido_temporal"], "motivos": esc["fundamentos"]}, None)
        nuevo = seguimiento.rango_aziz(p, s["rango_informativo"], e["corte"], e["ultimo"]["precio"])
        self.assertEqual(nuevo["anterior"]["minimo"]["precio"], 1682787)
        self.assertEqual(nuevo["minimo"]["precio"], s["rango_informativo"]["minimo"])
        self.assertEqual(nuevo["puntos"], [])
        self.assertEqual(len(nuevo["linea"]), 1)
        self.assertTrue(nuevo["rango"])

    def test_no_reutiliza_rango_si_falta_dato(self):
        e = entrada_n2()
        s = aziz.interpretar(e)
        p = {"minimo": {"precio": 1682787}, "maximo": None, "motivos": [], "puntos": [], "linea": []}
        nuevo = seguimiento.rango_aziz(p, {"estado": "NO_DISPONIBLE", "motivo": "Faltan datos"}, e["corte"], e["ultimo"]["precio"])
        self.assertIsNone(nuevo["minimo"])
        self.assertEqual(nuevo["falta"], "Faltan datos")


class Ventas(unittest.TestCase):
    def test_edn_orden_previa_en_ambos_cortes(self):
        l = lote()
        orden = {"id": 7, "lado": "VENTA", "tipo": "PROGRAMADA", "limite": 127557, "cantidad": 47, "lote": l}
        for t, px, vwap in (("11:40", 126901, 127104), ("12:00", 126606, 126990)):
            with self.subTest(t=t):
                p2 = aziz.interpretar(entrada_n2(px, t, "VENTA", 123668, vwap))
                self.assertEqual(p2["estado"], "INDETERMINADO")
                p = proponente_aziz.proponer(entrada_n3(t=t, px=px, lotes=[], revision=orden, proy=p2))
                self.assertTrue(p["evaluable"])
                self.assertEqual(p["accion"], "MANTENER")
                self.assertIsNone(p["precio"])
                self.assertEqual(orden["limite"], 127557)

    def test_orden_legacy_no_se_modifica_sin_evidencia(self):
        orden = {"id": 7, "lado": "VENTA", "tipo": "PROGRAMADA", "limite": 127557, "cantidad": 47, "lote": lote(meta=None)}
        self.assertEqual(proponente_aziz.proponer(entrada_n3(revision=orden))["accion"], "MANTENER")

    def test_meta_guardada_no_alcanzada(self):
        p = proponente_aziz.proponer(entrada_n3())
        self.assertEqual((p["accion"], p["modalidad"], p["precio"], p["cantidad"]), ("VENDER", "PROGRAMADA", 127557, 24))

    def test_meta_guardada_alcanzada(self):
        p = proponente_aziz.proponer(entrada_n3(px=127800))
        self.assertEqual((p["accion"], p["modalidad"], p["precio"]), ("VENDER", "INMEDIATA", 127800))

    def test_sin_meta_no_inventa_venta(self):
        p = proponente_aziz.proponer(entrada_n3(lotes=[lote(meta=None)]))
        self.assertEqual(p["accion"], "ESPERAR")

    def test_segundo_nivel_ausente_no_vende_en_primera_meta(self):
        l = lote(cantidad=23)
        l.update(comprada=47, restante=23)
        p = proponente_aziz.proponer(entrada_n3(lotes=[l]))
        self.assertEqual(p["accion"], "ESPERAR")
        self.assertIn("siguiente nivel", p["motivo"])

    def test_remanente_de_primera_mitad(self):
        l = lote(cantidad=40)
        l.update(comprada=47, restante=40)
        p = proponente_aziz.proponer(entrada_n3(lotes=[l]))
        self.assertEqual(p["cantidad"], 17)

    def test_orden_primera_mitad_no_duplicada(self):
        l = lote(cantidad=23)
        l.update(comprada=47, restante=47)
        orden = {"id": 7, "lado": "VENTA", "limite": 127557, "cantidad": 24, "lote": l}
        p = proponente_aziz.proponer(entrada_n3(lotes=[l], pendientes=[orden]))
        self.assertEqual(p["accion"], "ESPERAR")

    def test_rojo_a_verde_total_y_media_sin_meta(self):
        l = lote()
        l["jugada"] = "E8"
        p = proponente_aziz.proponer(entrada_n3(lotes=[l]))
        self.assertEqual(p["cantidad"], 47)
        l["jugada"] = "E5"
        self.assertIn("pierda la media", proponente_aziz.proponer(entrada_n3(lotes=[l]))["motivo"])

    def test_no_tapa_otro_lote(self):
        a, b = lote(meta=None), lote()
        a["costo"] -= 10000
        b["id"] = 2
        self.assertEqual(proponente_aziz.proponer(entrada_n3(lotes=[a, b]))["lote"], 2)

    def test_precio_actual_ausente_no_evalua(self):
        e = entrada_n3()
        e["ultimo"] = None
        self.assertFalse(proponente_aziz.proponer(e)["evaluable"])

    def test_parcial_sin_objetivo_operativo(self):
        p = proponente_aziz.proponer(entrada_n3(proy={"estado": "PARCIAL", "escenarios": [
            {"principal": True, "objetivo_precio": None}]}))
        self.assertEqual(p["precio"], 127557)

    def test_compra_y_error_sin_meta_no_se_habilitan(self):
        self.assertFalse(proponente_aziz.proponer(entrada_n3(intencion="COMPRA"))["evaluable"])
        self.assertFalse(proponente_aziz.proponer(entrada_n3(proy={"estado": "ERROR", "escenarios": []}))["evaluable"])

    def test_comision_y_delta_controlan_venta(self):
        p = proponente_aziz.proponer(entrada_n3())
        ctx = {"objetivo": None, "lotes": [lote()], "dia": DIA, "mercado_abierto": True}
        self.assertEqual(controles.controlar(p, ctx, CONFIG)["validacion"], "APROBADA")
        self.assertEqual(controles.controlar(p, ctx, {**CONFIG, "nivel3.ganancia_minima_operacion": 47 * 10000})["validacion"], "VETADA")
        self.assertEqual(controles.controlar(p, {**ctx, "mercado_abierto": False}, CONFIG)["validacion"], "VETADA")

    def test_stop_y_fin_de_rueda_politica_prevalece(self):
        l = lote()
        for t, px in (("12:00", 117000), ("17:50", 120000)):
            with self.subTest(t=t):
                config = {**CONFIG, limites.CLAVE_PERDIDA: None}
                p = autorizador.salida_del_autor(AZIZ, [l], px, hora(t), None, config)[0]
                self.assertEqual(p["accion"], "VENDER")
                self.assertIsNone(autorizador.salida_del_autor(AZIZ, [l], px, hora(t), None, CONFIG)[0])
                self.assertIn("límite de pérdida diaria", autorizador.salida_del_autor(AZIZ, [l], px, hora(t), None, CONFIG, 0)[1]["motivo"])

try:
    from backend.nivel3 import decisor
except ModuleNotFoundError:
    decisor = None


@unittest.skipIf(decisor is None, "dependencias de backend no instaladas")
class Decisor(unittest.TestCase):
    def decidir(self, e, nombre="mecanico"):
        proy = {**e["proyeccion"], "interprete": {"nombre": "mecanico"}, "registro_id": 9}
        with patch.object(decisor.tendencia_noticias, "vigente", return_value={}), \
             patch.object(decisor.log, "record", return_value=10), \
             patch.object(decisor, "proyectar", return_value=proy):
            return autorizador.autorizar(None, "test", intencion=e["intencion"], instrumento={"simbolo": "FICT"},
                                   corte=e["corte"], datos=e["datos"], cartera=e["cartera"], estrategia=e["estrategia"],
                                   config=e["config"], day=DIA, mode="SIMULACION", proponente=nombre, revision=e["revision"])

    def test_revision_sin_pronostico_con_los_cuatro_proponentes(self):
        orden = {"id": 7, "lado": "VENTA", "tipo": "PROGRAMADA", "limite": 127557, "cantidad": 47, "lote": lote()}
        for nombre in ("mecanico", "ollama", "gemini", "ollama_express"):
            with self.subTest(nombre=nombre):
                p = self.decidir(entrada_n3(lotes=[], revision=orden), nombre)
                self.assertEqual((p["estado"], p["accion"]), ("DECIDIDA", "MANTENER"))
                self.assertEqual(p["proyeccion"]["estado"], "INDETERMINADO")

    def test_nueva_venta_con_meta_y_controles_comunes(self):
        p = self.decidir(entrada_n3(px=127800))
        self.assertEqual((p["estado"], p["accion"], p["precio_limite"]), ("DECIDIDA", "VENDER", 127800))
        q = self.decidir(entrada_n3(px=127800, config={**CONFIG, "nivel3.ganancia_minima_operacion": 47 * 10000}))
        self.assertEqual((q["accion"], q["validacion"]), ("ESPERAR", "VETADA"))

    def test_error_y_otros_autores_conservan_bloqueo(self):
        error = self.decidir(entrada_n3(proy={"estado": "ERROR", "motivo": "fallo", "escenarios": []}))
        self.assertEqual(error["estado"], "INTERRUMPIDA")
        otro = entrada_n3()
        otro["estrategia"] = {"identificacion": {"id": "otro", "version": "1"}, "nivel_3": {"modulo_mecanico": "otro"}}
        self.assertEqual(self.decidir(otro)["estado"], "NO_EVALUABLE")

    def test_politica_stop_y_cierre_prevalece_en_decisor(self):
        e = entrada_n3(px=117000, config={**CONFIG, limites.CLAVE_PERDIDA: None})
        p = self.decidir(e)
        self.assertEqual((p["estado"], p["accion"]), ("DECIDIDA", "VENDER"))
        self.assertEqual(p["propuesta_original"]["salida_obligada"], "STOP")

if __name__ == "__main__":
    unittest.main()
