"""Pruebas del laboratorio; fixtures sin IA, DB, ni red."""
import json
import unittest
from copy import deepcopy
from scripts import ollama_experimentos as lab
from scripts.comparar_calidad import cumple_regla_n3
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
    def test_medias_dicen_quien_esta_arriba_de_quien(self):
        medias={"tecnica":"medias_moviles","marco":"1D","resultado":{"ultimo":10000,
            "medias":[{"periodo":20,"valor":9000},{"periodo":50,"valor":11000}],
            "posicion":[{"periodo":20,"relacion":"ARRIBA","distancia_pct":11.1},
                        {"periodo":50,"relacion":"ABAJO","distancia_pct":-9.1}],"orden":"CORTA_BAJO_LARGA"}}
        texto,_=lab.entrada_express({**ENTRADA,"tecnicas":[medias]})
        self.assertIn("media 20,precio_respecto_de_la_media POR ENCIMA",texto)
        self.assertIn("media 50,precio_respecto_de_la_media POR DEBAJO",texto)
        self.assertNotIn("relacion ARRIBA",texto)
    def test_n3_venta_recibe_la_comparacion_hecha(self):
        proy=lab.proyecciones_compartidas(ENTRADA,responder([escenario()]))
        base={**ENTRADA,"ultimo":10000,"lotes":[],"pendientes":[],"ordenes":[],"cartera":{}}
        self.assertIn("todavía NO llegó",lab.texto_n3({**base,"intencion":"VENTA","proyeccion":proy["VENTA"]}))
        arriba={**base,"ultimo":12000,"intencion":"VENTA","proyeccion":proy["VENTA"]}
        self.assertIn("ya llegó",lab.texto_n3(arriba))
        self.assertNotIn("Comparación",lab.texto_n3({**base,"intencion":"COMPRA","proyeccion":proy["COMPRA"]}))
    def test_regla_n3_del_informe(self):
        venta=lambda m,p: {"accion":"VENDER","modalidad":m,"precio":p}
        self.assertFalse(cumple_regla_n3(venta("INMEDIATA",10000),12000,10000))
        self.assertTrue(cumple_regla_n3(venta("PROGRAMADA",12000),12000,10000))
        self.assertTrue(cumple_regla_n3(venta("INMEDIATA",12000),12000,12000))
        self.assertIsNone(cumple_regla_n3({"accion":"ESPERAR"},12000,10000))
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


ENT_EXPRESS={**ENTRADA,"tecnicas":[{"tecnica":"rsi","marco":"5min","resultado":{"rsi":55.5,"umbrales":{"sobreventa":30}}}],
    "datos":{"intradiaria":{"barras":[{"t":"2026-12-18T10:55:00-03:00","c":9950},{"t":"2026-12-18T11:00:00-03:00","c":10000}]}}}


class TestExpress(unittest.TestCase):
    """Flujo express: una consulta N2 con salida mínima; extremos y nivel 3 los resuelve Python."""
    def bruto(self, **cambios):
        b={"estado":"COMPLETO","confianza":"MEDIA","principal":{"direccion":"ALCISTA","puntos":[
            {"h":"12:00","p":95.0},{"h":"15:00","p":112.5}]},"alternativos":[],
           "invalida_abajo":90.0,"invalida_arriba":None,"usa":["rsi 5min","curva"],"motivo":"Rebote previsto."}
        b.update(cambios); return b
    def correr(self, bruto):
        vistos=[]
        def chat(config,sistema,usuario,esquema):
            vistos.append((sistema,usuario,esquema)); return deepcopy(bruto),{"modelo":"fixture"}
        return lab.proyeccion_express(ENT_EXPRESS,chat,"json"),vistos
    def test_una_consulta_y_extremos_derivados(self):
        sal,vistos=self.correr(self.bruto())
        self.assertEqual(len(vistos),1)
        compra=sal["COMPRA"]["escenarios"][0]; venta=sal["VENTA"]["escenarios"][0]
        self.assertEqual((compra["objetivo_precio"],compra["momento_objetivo"]),(9500,"2026-12-18T12:00:00-03:00"))
        self.assertEqual((venta["objetivo_precio"],venta["momento_objetivo"]),(11250,"2026-12-18T15:00:00-03:00"))
        self.assertEqual(compra["recorrido_temporal"][0],{"hora":CORTE,"precio":10000,"tipo":"CORTE"})
        self.assertEqual(compra["invalidacion"],["Cae debajo de 90.00"])
        for k,v in sal.items(): self.assertIsNone(contrato.validar_salida(v,{**ENT_EXPRESS,"intencion":k}))
    def test_esquema_sin_anyof(self):
        _,vistos=self.correr(self.bruto())
        self.assertNotIn("anyOf",json.dumps(vistos[0][2]))
    def test_alternativo(self):
        alt={"direccion":"BAJISTA","puntos":[{"h":"13:00","p":92.0}]}
        sal,_=self.correr(self.bruto(alternativos=[alt]))
        self.assertEqual([e["id"] for e in sal["COMPRA"]["escenarios"]],["principal","alternativo"])
        self.assertEqual(sal["COMPRA"]["escenarios"][1]["objetivo_precio"],9200)
    def test_entrada_compacta_en_pesos_y_texto(self):
        _,vistos=self.correr(self.bruto())
        sistema,usuario,esquema=vistos[0]
        self.assertIsInstance(usuario,str)
        self.assertIn("último 100.00",usuario)
        self.assertIn("Curva 5 min desde 10:55: 99.5 100.0",usuario)
        self.assertIn("umbrales=(sobreventa=30)",usuario)
        self.assertEqual(esquema["properties"]["usa"]["items"]["enum"],["rsi 5min","curva"])
        self.assertTrue(sistema.startswith(lab.PROMPT_EXPRESS_JSON))
    def test_parcial_sin_objetivos(self):
        sal,_=self.correr(self.bruto(estado="PARCIAL"))
        self.assertIsNone(sal["COMPRA"]["escenarios"][0]["objetivo_precio"])
    def test_indeterminado_sin_escenarios(self):
        sal,_=self.correr(self.bruto(estado="INDETERMINADO",usa=[],motivo=""))
        self.assertEqual(sal["VENTA"]["escenarios"],[])
    def test_rechazos(self):
        malos=[self.bruto(principal={"direccion":"ALCISTA","puntos":[{"h":"10:30","p":99.0}]}),
               self.bruto(principal={"direccion":"ALCISTA","puntos":[{"h":"16:45","p":99.0}]}),
               self.bruto(principal={"direccion":"ALCISTA","puntos":[{"h":"13:00","p":99.0},{"h":"12:00","p":98.0}]}),
               self.bruto(principal={"direccion":"ALCISTA","puntos":[{"h":"12:00","p":9900.0}]}),
               self.bruto(principal=None), self.bruto(usa=[]), self.bruto(motivo=" ")]
        for b in malos:
            with self.assertRaises(ValueError): self.correr(b)
    def test_nivel3_python_compra_en_minimo_y_revisa(self):
        sal,_=self.correr(self.bruto())
        e3={"intencion":"COMPRA","ultimo":10000,"proyeccion":sal["COMPRA"],"lotes":[],"cartera":{}}
        self.assertIn("stop",lab.propuesta_python(e3)["motivo"])  # el motor mecánico no compra sin stop (R2)
        next(e for e in sal["COMPRA"]["escenarios"] if e["principal"])["precio_invalidacion"]=9400
        prop=lab.propuesta_python(e3)
        self.assertEqual((prop["accion"],prop["modalidad"],prop["precio"]),("COMPRAR","PROGRAMADA",9500))
        orden={"id":1,"lado":"COMPRA","tipo":"PROGRAMADA","cantidad":1,"limite":9500}
        rev=lab.propuesta_python({**e3,"cartera":{"ordenes_pendientes":[orden]},"revision":orden})
        self.assertEqual(rev["accion"],"MANTENER")
        sin_suba=self.bruto(principal={"direccion":"BAJISTA","puntos":[{"h":"15:00","p":95.0}]})
        sal,_=self.correr(sin_suba)
        self.assertEqual(lab.propuesta_python({**e3,"proyeccion":sal["COMPRA"]})["accion"],"ESPERAR")

    def test_formato_texto_sin_esquema(self):
        texto=("ESTADO: COMPLETO\nCONFIANZA: baja\nPRINCIPAL: ALCISTA 12:00 95.00 | 15:00 112,5\n"
               "ALTERNATIVO: -\nINVALIDA: abajo 90 | arriba -\nUSA: rsi 5min; curva\nMOTIVO: Rebote previsto.")
        esquemas=[]
        def chat(config,sistema,usuario,esquema):
            esquemas.append(esquema); return texto,{"modelo":"fixture"}
        sal=lab.proyeccion_express(ENT_EXPRESS,chat)
        self.assertEqual(esquemas,[None])
        self.assertEqual(sal["COMPRA"]["escenarios"][0]["objetivo_precio"],9500)
        self.assertEqual(sal["VENTA"]["escenarios"][0]["objetivo_precio"],11250)
        self.assertEqual(sal["VENTA"]["escenarios"][0]["invalidacion"],["Cae debajo de 90.00"])
    def test_formato_texto_roto(self):
        for texto in ("ESTADO: COMPLETO\nMOTIVO: x","ESTADO: COMPLETO\nPRINCIPAL: ALCISTA 12:00\nUSA: curva\nMOTIVO: x",
                      "PRINCIPAL: ALCISTA 12:00 95\nUSA: curva\nMOTIVO: x"):
            with self.assertRaises(ValueError):
                lab.proyeccion_express(ENT_EXPRESS,lambda *a,t=texto:(t,{}))
    def test_cita_evidencia_flexible(self):
        ev=["medias_moviles 1D","rsi 1D","rsi 5min","macd 1D","curva"]
        self.assertEqual(lab.citadas(["medias_moviles","macd","curva_5min","inventada"],ev),
                         ["medias_moviles 1D","macd 1D","curva"])
        self.assertEqual(lab.citadas(["rsi"],ev),["rsi 1D","rsi 5min"])
        self.assertEqual(lab.citadas(["rsi 5min"],ev),["rsi 5min"])
    def test_invalida_sin_precio_variantes(self):
        b=lab.leer_texto_express("ESTADO: PARCIAL\nPRINCIPAL: BAJISTA 14:10 81.55\nINVALIDA: abajo -> | arriba 81.80\nUSA: curva\nMOTIVO: x",["curva"])
        self.assertEqual((b["invalida_abajo"],b["invalida_arriba"]),(None,81.8))
    def test_noticias_express(self):
        ctx={"cobertura":"parcial","hechos":[{"id":"n1","descripcion":"A — igual","fecha_hecho":"2026-12-17","confirmacion":"hecho","alcance":"directo"},
                                             {"id":"n2","descripcion":"B — igual","fecha_hecho":"2026-12-17","confirmacion":"rumor","alcance":"indirecto"}],
             "impactos_estimados":[{"hecho":"n1","sobre":"X","direccion":"negativa","intensidad":"media","duracion":"corto plazo"}],
             "limitaciones":["Cobertura parcial"]}
        texto=lab.texto_noticias("empresa","X",ctx)
        self.assertIn("n1 | 2026-12-17 | hecho | directo | X: negativa media, corto plazo | A — igual",texto)
        self.assertIn("B — (misma descripción que n1)",texto)
        resp="SIGNO: DESFAVORABLE\nINTENSIDAD: MEDIA\nCONFIANZA: BAJA\nHORIZONTE: corto plazo\nHECHOS: n1\nLIMITACIONES: -\nEXPLICACION: Costos."
        sal,_=lab.analizar_contexto_express({},"empresa","X",ctx,lambda *a:(resp,{}))
        self.assertEqual((sal["signo"],sal["hechos"],sal["limitaciones"]),("DESFAVORABLE",["n1"],["Cobertura parcial"]))
        with self.assertRaises(ValueError):
            lab.analizar_contexto_express({},"empresa","X",ctx,lambda *a:(resp.replace("n1","n9"),{}))
    def test_nivel3_ia_express(self):
        sal,_=self.correr(self.bruto())
        e3={"intencion":"COMPRA","ultimo":10000,"proyeccion":sal["COMPRA"],"lotes":[],"cartera":{},"config":{},
            "corte":CORTE,"instrumento":{"simbolo":"FICTICIO"},"estrategia":{}}
        vistos=[]
        def chat(config,sistema,usuario,esquema):
            vistos.append((sistema,usuario,esquema))
            return "ACCION: COMPRAR\nMODALIDAD: PROGRAMADA\nPRECIO: 95.00\nCANTIDAD: 1\nLOTE: -\nMOTIVO: Compra en el mínimo.",{}
        prop=lab.propuesta_ia_express(e3,chat)
        self.assertEqual((prop["accion"],prop["modalidad"],prop["precio"],prop["cantidad"]),("COMPRAR","PROGRAMADA",9500,1))
        sistema,usuario,esquema=vistos[0]
        self.assertIsNone(esquema)
        self.assertIn("minimo_previsto 95.00 (12:00)",usuario)
        self.assertNotIn("saldo",usuario.lower())
        espera=lambda *a:("ACCION: ESPERAR\nMODALIDAD: -\nPRECIO: -\nCANTIDAD: 0\nLOTE: -\nMOTIVO: No sube.",{})
        self.assertEqual(lab.propuesta_ia_express(e3,espera)["accion"],"ESPERAR")
        with self.assertRaises(ValueError):
            lab.propuesta_ia_express(e3,lambda *a:("ACCION: VENDER\nMODALIDAD: INMEDIATA\nPRECIO: -\nCANTIDAD: 1\nLOTE: -\nMOTIVO: x",{}))
        orden={"id":1,"lado":"COMPRA","tipo":"PROGRAMADA","cantidad":1,"limite":9500,"enviada":CORTE}
        rev=lambda *a:("ACCION: MANTENER\nMODALIDAD: -\nPRECIO: -\nCANTIDAD: 0\nLOTE: -\nMOTIVO: Sigue.",{})
        r=lab.propuesta_ia_express({**e3,"cartera":{"ordenes_pendientes":[orden]},"revision":orden},rev)
        self.assertEqual(r["accion"],"MANTENER")
    def test_indeterminado_con_marcadores(self):
        texto="ESTADO: INDETERMINADO\nCONFIANZA: MEDIA\nPRINCIPAL: NEUTRA <HH:MM> <precio> | <HH:MM> <precio>\nALTERNATIVO: -\nINVALIDA: -\nUSA: curva\nMOTIVO: sin objetivo defendible."
        sal=lab.proyeccion_express(ENT_EXPRESS,lambda *a:(texto,{}))
        self.assertEqual((sal["COMPRA"]["estado"],sal["COMPRA"]["escenarios"]),("INDETERMINADO",[]))
        with self.assertRaises(ValueError):
            lab.proyeccion_express(ENT_EXPRESS,lambda *a:(texto.replace("INDETERMINADO","COMPLETO",1),{}))
