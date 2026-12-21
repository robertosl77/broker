"""Pruebas del laboratorio; fixtures sin IA, DB, ni red."""
import unittest
from copy import deepcopy
from scripts import ollama_experimentos as lab
from backend import ollama_cliente
from backend.nivel2 import contrato
from scripts.diagnostico_ollama_broker import fake_response

CORTE="2026-12-18T11:00:00-03:00"
H2="2026-12-18T12:00:00-03:00"
H3="2026-12-18T13:00:00-03:00"
CONFIG={"ollama.modelo":"fixture","ollama.contexto":4096}
ENTRADA={"horizonte":"INTRADIA","corte":CORTE,"instrumento":{"simbolo":"FICTICIO","moneda":"ARS"},
         "ultimo":{"precio":10000,"hora":CORTE},"tecnicas":[{"tecnica":"rsi","marco":"5min","resultado":{"valor":50.0}}],
         "config":CONFIG,"datos":{}}
CONTEXTO={"version_grafo":1,"hechos":[{"id":"e1"}],"limitaciones":["Cobertura parcial"]}
def escenario(values=(100,90,120), flags=(True,True)):
    return {"id":"p","principal":True,"direccion":"ALCISTA","recorrido_temporal":[
        {"hora":h,"precio":p,"tipo":"CORTE" if i==0 else "EXTREMO"}
        for i,(h,p) in enumerate(zip([CORTE,H2,H3],values))],
        "minimo_defendible":flags[0],"maximo_defendible":flags[1],"incertidumbre":"fixture",
        "fundamentos":["tecnica:rsi"],"invalidacion":[]}
def responder(escenarios):
    return lambda *args: ({"estado":"COMPLETO","motivo":"fixture","escenarios":deepcopy(escenarios)}, {"modelo":"fixture"})
def e3(proy,revision=None):
    return {"intencion":"COMPRA","proyeccion":proy,"revision":revision}

class TestExperimentos(unittest.TestCase):
    def test_extremos_de_una_consulta_y_conversion_unidades(self):
        calls=[]
        def chat(config,system,user,schema):
            calls.append(user)
            self.assertEqual(user["intencion"],"AMBAS")
            self.assertNotIn("objetivo_precio",schema["properties"]["escenarios"]["items"]["properties"])
            return responder([escenario()])()
        sal=lab.proyecciones_compartidas(ENTRADA,chat)
        self.assertEqual(len(calls),1)
        self.assertEqual(sal["COMPRA"]["escenarios"][0]["objetivo_precio"],9000)
        self.assertEqual(sal["VENTA"]["escenarios"][0]["objetivo_precio"],12000)
        for k,v in sal.items():
            self.assertIsNone(contrato.validar_salida(v,{**ENTRADA,"intencion":k}))
    def test_no_combinar_distintos_escenarios(self):
        alt=escenario((100,150,95)); alt.update(id="alternativo",principal=False)
        sal=lab.proyecciones_compartidas(ENTRADA,responder([escenario(),alt]))
        self.assertEqual([e["objetivo_precio"] for e in sal["VENTA"]["escenarios"]],[12000,15000])
        self.assertEqual([e["objetivo_precio"] for e in sal["COMPRA"]["escenarios"]],[9000,9500])
    def test_indefendible_conserva_nulos(self):
        sal=lab.proyecciones_compartidas(ENTRADA,responder([escenario(flags=(False,True))]))
        self.assertIsNone(sal["COMPRA"]["escenarios"][0]["objetivo_precio"])
        self.assertEqual(sal["COMPRA"]["estado"],"PARCIAL")
        self.assertEqual(sal["VENTA"]["estado"],"COMPLETO")
    def test_rechaza_punto_inicial_incorrecto_y_futuro(self):
        with self.assertRaises(ValueError):
            lab.proyecciones_compartidas(ENTRADA,responder([escenario((99,90,120))]))
        s=escenario(); s["recorrido_temporal"][2]["hora"]="2026-12-19T11:00:00-03:00"
        with self.assertRaises(ValueError):
            lab.proyecciones_compartidas(ENTRADA,responder([s]))
    def test_filtro_reserva_orden_y_no_ignora_alternativa(self):
        sal=lab.proyecciones_compartidas(ENTRADA,responder([escenario((100,95,90))]))["COMPRA"]
        self.assertEqual(lab.espera_deterministica(e3(sal))["accion"],"ESPERAR")
        self.assertIsNone(lab.espera_deterministica(e3(sal,{"id":"pendiente"})))
        alt=escenario(); alt.update(id="alternativo",principal=False)
        sal=lab.proyecciones_compartidas(ENTRADA,responder([escenario((100,95,90)),alt]))["COMPRA"]
        self.assertIsNone(lab.espera_deterministica(e3(sal)))
    def test_mismo_extremo_no_implica_mismo_recorrido(self):
        antes=lab.proyecciones_compartidas(ENTRADA,responder([escenario((100,120,90))]))["COMPRA"]
        despues=lab.proyecciones_compartidas(ENTRADA,responder([escenario((100,90,120))]))["COMPRA"]
        self.assertIsNotNone(lab.espera_deterministica(e3(antes)))
        self.assertIsNone(lab.espera_deterministica(e3(despues)))
    def test_cache_no_invalida_por_version_global_sin_cambio_local(self):
        base=lab.identidad_contexto("a","empresa","X",CONTEXTO,CONFIG)
        self.assertEqual(base,lab.identidad_contexto("a","empresa","X",{**CONTEXTO,"version_grafo":2},CONFIG))
        self.assertNotEqual(base,lab.identidad_contexto("a","empresa","X",{**CONTEXTO,"hechos":[{"id":"e2"}]},CONFIG))
        self.assertNotEqual(base,lab.identidad_contexto("b","empresa","X",CONTEXTO,CONFIG))
        self.assertNotEqual(base,lab.identidad_contexto("a","rubro","X",CONTEXTO,CONFIG))
        self.assertNotEqual(base,lab.identidad_contexto("a","empresa","X",CONTEXTO,{**CONFIG,"ollama.modelo":"otro"}))
    def test_cache_ignora_analisis_futuro_y_vencido(self):
        key=lab.identidad_contexto("a","empresa","X",CONTEXTO,CONFIG); cache=lab.CacheContexto()
        cache.guardar(key,{"signo":"MIXTO"},H2,H3)
        self.assertIsNone(cache.consultar(key,CORTE))
        self.assertEqual(cache.consultar(key,H2)["signo"],"MIXTO")
        self.assertIsNone(cache.consultar(key,H3))
    def test_signos_sector_y_empresa_distintos(self):
        def chat(config,system,user,schema): return fake_response(user,schema),{}
        empresa,_=lab.analizar_contexto(CONFIG,"empresa","X",CONTEXTO,chat)
        rubro,_=lab.analizar_contexto(CONFIG,"rubro","R",CONTEXTO,chat)
        result=lab.combinar_contextos(empresa,rubro)
        self.assertEqual(result["empresa"]["signo"],"DESFAVORABLE")
        self.assertEqual(result["rubro"]["signo"],"FAVORABLE")
        self.assertIn("Cobertura parcial",result["empresa"]["limitaciones"])
    def test_no_evidencia_no_consulta(self):
        def chat(*args): self.fail("No hay evidencia para consultar")
        result,_=lab.analizar_contexto(CONFIG,"empresa","X",{"hechos":[]},chat)
        self.assertEqual(result["signo"],"INCIERTO")
    def test_rechaza_referencias_inexistentes(self):
        def chat(config,system,user,schema):
            value=fake_response(user,schema)
            value["hechos"]=["inexistente"]
            return value,{}
        with self.assertRaises(ValueError): lab.analizar_contexto(CONFIG,"empresa","X",CONTEXTO,chat)

class TestFormatoBreve(unittest.TestCase):
    def respuesta_breve(self):
        sc=escenario()
        sc["puntos"]=[{"h":x["hora"][11:16],"p":x["precio"],"t":x["tipo"]}
                      for x in sc.pop("recorrido_temporal")[1:]]
        return {"estado":"COMPLETO","motivo":"fixture","escenarios":[sc]}
    def probar(self, value):
        def chat(config,system,user,schema):
            self.assertIn("HH:MM",system)
            self.assertIn("puntos",schema["properties"]["escenarios"]["items"]["properties"])
            self.assertNotIn("recorrido_temporal",schema["properties"]["escenarios"]["items"]["properties"])
            return deepcopy(value),{}
        return lab.proyecciones_compartidas(ENTRADA,chat,breve=True)
    def test_expande_fecha_y_extremos_sin_repetir_corte(self):
        value=self.respuesta_breve()
        sal=self.probar(value)
        self.assertEqual(sal["COMPRA"]["escenarios"][0]["momento_objetivo"],H2)
        self.assertEqual(sal["COMPRA"]["escenarios"][0]["objetivo_precio"],9000)
        self.assertEqual(sal["VENTA"]["escenarios"][0]["momento_objetivo"],H3)
        self.assertEqual(sal["VENTA"]["escenarios"][0]["objetivo_precio"],12000)
        self.assertEqual(sal["COMPRA"]["escenarios"][0]["recorrido_temporal"][0],
                         {"hora":CORTE,"precio":10000,"tipo":"CORTE"})
    def test_rechaza_hora_fuera_del_corte_o_mal_formada(self):
        for hora in ("10:50","11:00","16:31","12:60","12","2026-12-19T12:00:00-03:00"):
            with self.subTest(hora=hora):
                value=self.respuesta_breve(); value["escenarios"][0]["puntos"][0]["h"]=hora
                with self.assertRaises(ValueError): self.probar(value)
    def test_rechaza_extremos_inventados_sin_recorrido(self):
        value=self.respuesta_breve(); value["escenarios"][0]["puntos"]=[]
        with self.assertRaises(ValueError): self.probar(value)
    def test_preserva_evidencia_y_giros(self):
        value=self.respuesta_breve()
        value["escenarios"][0]["fundamentos"]=["RSI subiendo","n1 contexto incierto"]
        value["escenarios"][0]["invalidacion"]=["Ruptura de 88"]
        sal=self.probar(value)["COMPRA"]["escenarios"][0]
        self.assertEqual(sal["fundamentos"],value["escenarios"][0]["fundamentos"])
        self.assertEqual(sal["invalidacion"],value["escenarios"][0]["invalidacion"])
        self.assertEqual(len(sal["recorrido_temporal"]),3)
    def test_rechaza_tipo_de_precio_o_campos_invalidos(self):
        value=self.respuesta_breve(); value["escenarios"][0]["puntos"][0]["p"]=True
        with self.assertRaises(ValueError): self.probar(value)
        value=self.respuesta_breve(); value["escenarios"][0]["fundamentos"]=[]
        with self.assertRaises(ValueError): self.probar(value)

class TestTelemetria(unittest.TestCase):
    def test_desglose_y_compatibilidad(self):
        class Respuesta:
            status_code=200
            def json(self):
                return {"message":{"content":'{"ok":1}'}, "total_duration":1000000000,
                        "load_duration":200000000,"prompt_eval_duration":300000000,
                        "eval_duration":500000000,"prompt_eval_count":80,"eval_count":20,
                        "prompt_eval_cached_count":25,"done_reason":"stop"}
        value,meta=ollama_cliente.chat(CONFIG,"sistema",{"a":1},{"type":"object"},post=lambda *a,**k:Respuesta())
        self.assertEqual(value,{"ok":1})
        self.assertEqual(meta["tokens"]["entrada"],80)
        self.assertEqual(meta["tokens"]["salida"],20)
        self.assertEqual(meta["desglose"]["carga_s"],0.2)
        self.assertEqual(meta["desglose"]["tokens_s_salida"],40)
        self.assertEqual(meta["tokens"]["entrada_cache"],25)
    def test_metrica_no_disponible_no_es_cero(self):
        class Respuesta:
            status_code=200
            def json(self): return {"message":{"content":'{"ok":1}'}}
        _,meta=ollama_cliente.chat(CONFIG,"sistema",{},{"type":"object"},post=lambda *a,**k:Respuesta())
        self.assertIsNone(meta["desglose"]["carga_s"])
        self.assertIsNone(meta["desglose"]["total_servidor_s"])

if __name__=="__main__": unittest.main()
