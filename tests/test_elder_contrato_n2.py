"""Regresiones offline de los siete hallazgos de la primera fase N2 (B01–B04, B08–B09, B11)."""
import unittest
from copy import deepcopy

from backend.nivel2 import contrato, elder, express, interprete
from backend.nivel3 import proponente_elder
from scripts.auditar_elder_n2 import CORTE, ESTRATEGIA, caso, con, entrada_n2, fixture, sin


def json_pronostico(entrada, estado="COMPLETO"):
    p = entrada["ultimo"]["precio"]
    if estado == "INDETERMINADO":
        return {"estado": estado, "motivo": "Sin proyección defendible", "escenarios": []}
    return {"estado": estado, "motivo": None, "escenarios": [{
        "id": "principal", "principal": True, "direccion": "BAJISTA",
        "recorrido_temporal": [{"hora": CORTE, "precio": p/100, "tipo": "CORTE"},
                              {"hora": "2026-12-21T14:10:00-03:00", "precio": (p-100)/100, "tipo": "MINIMO"}],
        "objetivo_precio": (p-100)/100, "momento_objetivo": "2026-12-21T14:10:00-03:00",
        "incertidumbre": "Simulada", "fundamentos": ["Pronóstico"], "invalidacion": ["Hipótesis de IA"],
        # Un modelo que intenta inventar campos operativos nunca los controla.
        "marea": "BAJA", "activa": False, "gatillo": 999, "stop": 1, "tomar_ganancia": "inventada"
    }]}


class TestContratoElder(unittest.TestCase):
    def setUp(self):
        self.d, self.r = fixture()
        express._HECHAS.clear()

    def entrada(self, r=None, o="estocastico", i="COMPRA"):
        return entrada_n2(self.d, CORTE, self.r if r is None else r, o, i)

    def principal(self, salida, entrada):
        self.assertIsNone(contrato.validar_salida(salida, entrada))
        return next(e for e in salida["escenarios"] if e["principal"])

    def chat_json(self, entrada, estado="COMPLETO"):
        def chat(config, sistema, usuario, esquema):
            self.assertIsNotNone(esquema)
            self.assertIn("Python calcula las pantallas", sistema)
            self.assertEqual({t["tecnica"] for t in usuario["tecnicas"]},
                             {t["tecnica"] for t in elder.tecnicas_proyeccion(entrada)})
            return json_pronostico(entrada, estado), {"modelo": "ficticio"}
        return chat

    def chat_texto(self, entrada):
        def chat(config, sistema, usuario, esquema):
            self.assertIsNone(esquema)
            self.assertIn("Python calcula las tres pantallas", sistema)
            self.assertIn("barra_previa 10min", usuario)
            p = entrada["ultimo"]["precio"]
            return ("ESTADO: COMPLETO\nCONFIANZA: BAJA\nPRINCIPAL: BAJISTA 14:10 "
                    f"{(p-100)/100:.2f}\nALTERNATIVO: -\nINVALIDA: abajo - | arriba -\n"
                    "USA: marea 60min\nMOTIVO: Pronóstico simulado"), {"modelo": "ficticio"}
        return chat

    def test_williams_ambas_direcciones_banda_y_vigencia(self):
        for direccion in ("ALCISTA", "BAJISTA"):
            for fuerte in (False, True):
                for edad in (0, 1):
                    r = {"valor": 50., "zona": "MEDIA", "divergencias": [
                        {"direccion": direccion, "fuerte": fuerte, "antiguedad_barras": edad}]}
                    compra, venta, _ = elder._senal("williams_r", r)
                    self.assertEqual(compra, direccion == "ALCISTA" and fuerte and edad == 0)
                    self.assertEqual(bool(venta), direccion == "BAJISTA" and fuerte and edad == 0)
        self.assertTrue(elder._senal("williams_r", {"valor": 95., "zona": "SOBREVENTA", "divergencias": []})[0])
        self.assertTrue(elder._senal("estocastico", {"k": 50., "d": 50., "zona": "MEDIA",
                        "divergencias": [{"direccion":"ALCISTA","fuerte":False,"antiguedad_barras":0}]})[0])

    def test_onda_no_equivale_a_puerta(self):
        for direccion in ("SUBE", "BAJA", "PLANA", None):
            r = sin(self.r, "marea") if direccion is None else con(self.r, "marea", marea=direccion)
            e = self.principal(elder.interpretar(self.entrada(r)), self.entrada(r))
            self.assertTrue(e["onda_activa"])
            self.assertEqual(e["activa"], direccion == "SUBE")
            self.assertEqual(e["estado_pantallas"], "PARCIAL" if direccion is None else "COMPLETO")

    def test_falta_canal_no_bloquea_pantallas_ni_inventa_proyeccion(self):
        ent = self.entrada(sin(self.r, "canal"))
        s = elder.interpretar(ent)
        e = self.principal(s, ent)
        self.assertEqual((s["estado"], e["estado_pantallas"], e["estado_proyeccion"]), ("PARCIAL","COMPLETO","NO_DISPONIBLE"))
        self.assertTrue(e["activa"])
        self.assertIsNone(e["objetivo_precio"])
        self.assertEqual(len(e["recorrido_temporal"]), 1)
        self.assertGreater(e["gatillo"], e["stop"])

    def test_falta_sigma_no_bloquea_pantallas(self):
        ent = self.entrada()
        ent["datos"] = deepcopy(ent["datos"])
        for serie in ("intradiaria", "anual"):
            for b in ent["datos"][serie]["barras"]:
                b["c"] = ent["ultimo"]["precio"]
        e = self.principal(elder.interpretar(ent), ent)
        self.assertTrue(e["activa"])
        self.assertIsNone(e["objetivo_precio"])
        self.assertIsNotNone(e["canal_referencia"])

    def test_salida_oscilador_sin_canal_ni_sigma(self):
        ent = self.entrada(sin(con(self.r,"estocastico",zona="SOBRECOMPRA",k=75.,d=75.), "canal"), i="VENTA")
        ent["datos"] = {}
        e = self.principal(elder.interpretar(ent), ent)
        self.assertIn("Estocástico", e["tomar_ganancia"])
        self.assertFalse(e["activa"])
        self.assertIsNone(e["objetivo_precio"])

    def test_salida_canal_sin_volatilidad(self):
        p = self.d["ultimo"]["precio"]
        ent = self.entrada(con(self.r,"canal", arriba=p, abajo=p-100),i="VENTA")
        ent["datos"] = {}
        e = self.principal(elder.interpretar(ent), ent)
        self.assertIn("canal", e["tomar_ganancia"])
        self.assertIsNone(e["objetivo_precio"])

    def test_sin_barra_previa_no_se_entrega_compra_evaluable(self):
        ent = self.entrada(sin(self.r,"barra_previa"))
        s = elder.interpretar(ent)
        self.assertEqual(s["estado"], "INDETERMINADO")
        self.assertIsNone(contrato.validar_salida(s,ent))
        def no_consultar(*args):
            self.fail("No hay gatillo, no se consulta IA.")
        self.assertEqual(interprete.ollama(ent,chat=no_consultar)["estado"], "INDETERMINADO")

    def test_mismos_campos_en_mecanico_y_tres_ia(self):
        ent = self.entrada()
        original = self.principal(elder.interpretar(ent),ent)
        for motor, funcion, chat in (("ollama", interprete.ollama, self.chat_json(ent)),
                                    ("gemini", interprete.gemini, self.chat_json(ent)),
                                    ("ollama_express", express.interpretar, self.chat_texto(ent))):
            with self.subTest(motor=motor):
                e = self.principal(funcion(ent,chat=chat),ent)
                for k in ("marea","onda_activa","activa","gatillo","stop","precio_invalidacion","tomar_ganancia",
                          "pantallas","estado_pantallas","direccion","referencias_evidencia","canal_referencia"):
                    self.assertEqual(e[k],original[k],k)
                self.assertEqual(e["origen_proyeccion"],motor)
                self.assertEqual(e["direccion_proyectada"],"BAJISTA")
                self.assertEqual(e["direccion"],"ALCISTA")
                self.assertNotEqual(e["objetivo_precio"], original["objetivo_precio"])

    def test_ia_no_habilita_onda_omitida_o_marea_bajista(self):
        for r,o in ((sin(self.r,"indice_fuerza"),"indice_fuerza"),(con(self.r,"marea",marea="BAJA"),"estocastico")):
            ent = self.entrada(r,o)
            def chat(*args):
                bruto = json_pronostico(ent)
                bruto["escenarios"][0].update(marea="SUBE",activa=True)
                return bruto, {}
            e = self.principal(interprete.ollama(ent,chat=chat),ent)
            self.assertFalse(e["activa"])

    def test_ia_indeterminada_conserva_pantallas_no_fallback(self):
        ent = self.entrada()
        e = self.principal(interprete.ollama(ent,chat=self.chat_json(ent,"INDETERMINADO")),ent)
        self.assertTrue(e["activa"])
        self.assertIsNone(e["objetivo_precio"])
        self.assertEqual(e["estado_proyeccion"],"NO_DISPONIBLE")
        self.assertIsNone(e["origen_proyeccion"])
        self.assertEqual(len(e["recorrido_temporal"]),1)
        def error(*args):
            raise TimeoutError("falla simulada")
        with self.assertRaises(TimeoutError):
            interprete.ollama(ent,chat=error)

    def test_pronostico_ia_invalido_no_se_sanea_en_silencio(self):
        ent = self.entrada()
        def chat(*args):
            r = json_pronostico(ent)
            r["escenarios"][0]["recorrido_temporal"][1]["hora"] = CORTE
            return r, {}
        with self.assertRaises(ValueError):
            interprete.ollama(ent,chat=chat)

    def test_contrato_rechaza_ausencias_e_incoherencias(self):
        ent = self.entrada()
        s = elder.interpretar(ent)
        for k, v in (("activa", False), ("onda_activa", False), ("gatillo", 0), ("stop", 999999999),
                     ("marea", "BAJA"), ("tomar_ganancia", "inventada"), ("origen_pantallas", "ia")):
            alterada = deepcopy(s)
            alterada["escenarios"][0][k] = v
            self.assertIsNotNone(contrato.validar_salida(alterada,ent), k)
        alterada = deepcopy(s)
        del alterada["escenarios"][0]["pantallas"]
        self.assertIsNotNone(contrato.validar_salida(alterada,ent))

    def test_unidades_por_tecnica_y_divergencias(self):
        f = lambda n,r: interprete.resultado_a_pesos(n,r,elder=True)
        self.assertEqual(f("marea",{"media":10000,"histograma":25.5}),{"media":100.,"histograma":.255})
        self.assertEqual(f("barra_previa",{"gatillo":10001,"stop":9999,"recorrido":100}),{"gatillo":100.01,"stop":99.99,"recorrido":1.})
        self.assertEqual(f("canal",{"abajo":9800,"arriba":10200,"ancho_pct":2.}),{"abajo":98.,"arriba":102.,"ancho_pct":2.})
        div = {"precio_primero":10000,"oscilador_primero":20}
        self.assertEqual(f("estocastico",{"k":25.5,"valor":30,"divergencias":[div]}),
                         {"k":25.5,"valor":30,"divergencias":[{"precio_primero":100.,"oscilador_primero":20}]})
        self.assertEqual(f("williams_r",{"valor":90}),{"valor":90})
        self.assertEqual(f("elder_ray",{"bear_power":-50.5,"divergencias":[div]}),
                         {"bear_power":-.505,"divergencias":[{"precio_primero":100.,"oscilador_primero":.2}]})
        fuerza = f("indice_fuerza",{"valor":-100,"ema_larga":200.5,"divergencia":div})
        self.assertEqual((fuerza["valor"],fuerza["ema_larga"],fuerza["divergencia"]["oscilador_primero"]),(-100,200.5,20))
        self.assertIn("unidad_fuerza",fuerza)
        self.assertEqual(interprete.resultado_a_pesos("rsi",{"valor":10000}),{"valor":100.})

    def test_referencias_no_confunden_alternativas(self):
        ent = self.entrada()
        e = self.principal(elder.interpretar(ent),ent)
        self.assertEqual({r["tecnica"] for r in e["referencias_evidencia"]},{"marea","estocastico","barra_previa"})
        self.assertEqual({r["tecnica"] for r in e["referencias_proyeccion"]},{"canal"})
        self.assertEqual({r["tecnica"] for r in e["referencias_informativas"]},{"elder_ray","williams_r","indice_fuerza"})

    def test_n3_mecanico_recibe_senal_sin_pronostico(self):
        ent = self.entrada(sin(self.r,"canal"))
        s = elder.interpretar(ent)
        entrada3 = {"intencion":"COMPRA","ultimo":ent["ultimo"]["precio"],"corte":CORTE,
                    "proyeccion":s,"lotes":[],"datos":ent["datos"],"cartera":{"saldo_disponible":100000000,"lotes":[],"ordenes_pendientes":[]},
                    "config":{"nivel3.cantidad_maxima_compra":1,"nivel3.comision_compra_pct":0.6655,"nivel3.comision_venta_pct":0.6655},
                    "estrategia":ESTRATEGIA,"revision":None}
        p = proponente_elder.proponer(entrada3)
        self.assertEqual(p["accion"],"COMPRAR")
        self.assertEqual(p["precio"],s["escenarios"][0]["gatillo"])
        entrada3["proyeccion"] = elder.interpretar(self.entrada(con(self.r,"marea",marea="BAJA")))
        self.assertEqual(proponente_elder.proponer(entrada3)["accion"],"ESPERAR")


if __name__ == "__main__":
    unittest.main()
