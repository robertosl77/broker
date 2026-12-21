r"""Diagnóstico aislado para Broker version-1. No abre DB ni escribe órdenes.
Ejecutar desde la raíz de Broker, con su Python:
  .venv\Scripts\python.exe -m scripts.diagnostico_ollama_broker --inventario
  .venv\Scripts\python.exe -m scripts.diagnostico_ollama_broker --modelo granite4.2:8b --contexto 8192
Los casos y noticias son ficticios. No usa Gemini. No instalar ni iniciar Ollama automáticamente.
"""
import argparse
import json
import statistics
from math import ceil
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime, time as hora_reloj
import sys
import time
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError

def args():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--repo", default=".", help="Raíz de Broker")
    p.add_argument("--url", default="http://127.0.0.1:11434")
    p.add_argument("--modelo", default="granite4.2:8b")
    p.add_argument("--contexto", type=int, default=8192)
    p.add_argument("--hora", default="14:00")
    p.add_argument("--dia", default="2026-12-18")
    p.add_argument("--perfil", choices=["completo", "resumen", "analizado", "sin-noticias", "todos"], default="todos")
    p.add_argument("--flujo", choices=["actual","comun","comun-filtro","comun-breve","express","todos"], default="actual")
    p.add_argument("--formato-express", choices=["texto","json"], default="texto", help="Salida del flujo express")
    p.add_argument("--n3-express", choices=["ia","python"], default="ia",
                   help="Nivel 3 del flujo express: ia (formato breve, mismas reglas) o python (solo para comparar)")
    p.add_argument("--validacion", choices=["estricta","produccion"], default="estricta",
                   help="produccion = solo el contrato que exige Broker hoy; los defectos semánticos se anotan")
    p.add_argument("--paralelo", type=int, choices=[1,2], default=1, help="Consultas de empresas concurrentes; el servidor puede encolarlas")
    p.add_argument("--fixture", choices=["rebote","sin-rebote"], default="rebote", help="Solo inventario; escenario sintético para verificar filtro")
    p.add_argument("--hechos", type=int, default=23, choices=range(0, 24), metavar="0..23")
    p.add_argument("--empresas", type=int, choices=range(1, 21), default=1, metavar="1..20")
    p.add_argument("--intencion", choices=["COMPRA", "VENTA", "AMBAS"], default="AMBAS")
    p.add_argument("--repeticiones", type=int, default=1)
    p.add_argument("--revision", action="store_true", help="Agrega consulta de revisión de una orden ficticia por intención")
    p.add_argument("--solo-n2", action="store_true", help="Aísla proyección, valida el contrato y no consulta N3 ni revisiones")
    p.add_argument("--timeout", type=int, default=180)
    p.add_argument("--keep-alive", help="Ej. 30m. Omitido = configuración actual de Broker")
    p.add_argument("--num-predict", type=int, help="Tope de salida experimental; un corte truncado es fallo")
    p.add_argument("--inventario", action="store_true", help="No conecta a Ollama; mide payload y valida fixtures")
    p.add_argument("--salida", help="Archivo JSON opcional de métricas (no contiene cartera o datos reales)")
    return p.parse_args()

def compact_news(n, symbol, corte, noticias):
    nodes = [{"id":"co","kind":"empresa","label":symbol,"distance":0},
             {"id":"sec","kind":"sector","label":"Sector ficticio","distance":1}]
    edges = [{"from":"co","to":"sec","label":"pertenece a"}]
    impacts = []
    for i in range(n):
        nid = f"e{i+1}"
        desc = ("Comunicado ficticio: revisión de expectativas de demanda frente a cambios de costos, "
                "condiciones comerciales y riesgos operativos del sector. Su efecto depende de la duración "
                "de la medida y de la respuesta de proveedores y clientes.")
        target = "co" if i % 2 == 0 else "sec"
        nodes.append({"id":nid,"kind":"noticia","label":f"Evento ficticio {i+1}", "detail":desc,
                      "distance":1 if target=="co" else 2, "eventDate":"2026-12-17",
                      "confirmation":"hecho" if i%3 else "rumor","sources":[0]})
        edges.append({"from":nid,"to":target,"label":"afecta"})
        impacts.append({"event":nid,"affected":target,"direction":"positiva" if i%2 else "negativa",
                        "intensity":"media","duration":"corto plazo"})
    sub = {"graphVersion":1,"nodes":nodes,"edges":edges,"impacts":impacts,
           "sources":[{"id":0,"publishedAt":"2026-12-17"}],"coverage":{"status":"partial"},
           "resolution":{"matched":["co"]},"omitted":[]}
    return noticias.para_modelo(sub,corte)

def summary_news(compact):
    # Resumen fixture, no es una evaluación real ni demuestra precisión de un resumidor.
    ids = [h["id"] for h in compact["hechos"]]
    return {"version_grafo":compact["version_grafo"],"cobertura":compact["cobertura"],
            "evaluacion_contextual":"MIXTA" if ids else "SIN_EVIDENCIA",
            "confianza":"baja","hechos_referenciados":ids,
            "catalizadores":[{"hechos":ids[1::2],"direccion":"positiva","vigencia":"corto plazo","descripcion":"Revisión de demanda y costos con posible apoyo sectorial."},
                            {"hechos":ids[::2],"direccion":"negativa","vigencia":"corto plazo","descripcion":"Riesgo de presión sobre costos y márgenes del sector."}],
            "hechos":[{"id":h["id"],"confirmacion":h["confirmacion"],"alcance":h["alcance"],
                        "fecha":h["fecha_hecho"]} for h in compact["hechos"]],
            "incertidumbre":"Hay rumores e impactos estimados; el efecto sobre el precio no está confirmado.",
            "limitaciones":compact["limitaciones"]}

def fake_response(user, schema, fixture="rebote"):
    if schema is None and "intención" in user.splitlines()[0]:
        revision="ORDEN EN REVISIÓN" in user
        return ("ACCION: MANTENER\nMODALIDAD: -\nPRECIO: -\nCANTIDAD: 0\nLOTE: -\nMOTIVO: fixture" if revision else
                "ACCION: ESPERAR\nMODALIDAD: -\nPRECIO: -\nCANTIDAD: 0\nLOTE: -\nMOTIVO: fixture")
    if schema is None and user.startswith("Ámbito:"):
        ids=[l.split(" | ")[0] for l in user.splitlines() if l.startswith("n")]
        return ("SIGNO: INCIERTO\nINTENSIDAD: MEDIA\nCONFIANZA: BAJA\nHORIZONTE: corto plazo\n"
                f"HECHOS: {'; '.join(ids[:3])}\nLIMITACIONES: fixture\nEXPLICACION: Interpretación ficticia.")
    if schema is None:
        r=fake_response(user,{"properties":{"principal":1,"usa":{"items":{"enum":["curva"]}}}},fixture)
        pts=" | ".join(f'{x["h"]} {x["p"]:.2f}' for x in r["principal"]["puntos"])
        return (f'ESTADO: {r["estado"]}\nCONFIANZA: {r["confianza"]}\nPRINCIPAL: {r["principal"]["direccion"]} {pts}\n'
                f'INVALIDA: abajo {r["invalida_abajo"]:.2f} | arriba -\nUSA: curva\nMOTIVO: {r["motivo"]}')
    if "principal" in schema["properties"]:
        # express: el usuario es texto; se toma el último precio de la primera línea
        ultimo=float(user.splitlines()[0].rsplit(" ",1)[1]); corte=user.splitlines()[0].split("corte ")[1][:5]
        otro=round(ultimo*(0.99 if fixture=="sin-rebote" else 1.01),2)
        h=int(corte[:2]); medio=f"{min(h+1,16):02}:{corte[3:]}" if h<15 else "16:00"
        return {"estado":"COMPLETO","confianza":"MEDIA","principal":{"direccion":"ALCISTA" if otro>ultimo else "BAJISTA",
                "puntos":[{"h":medio,"p":round(ultimo*0.995,2)},{"h":"16:30","p":otro}]},"alternativos":[],
                "invalida_abajo":round(ultimo*0.98,2),"invalida_arriba":None,
                "usa":schema["properties"]["usa"]["items"]["enum"][:1],"motivo":"fixture sin inferencia"}
    if "signo" in schema["properties"]:
        ids=[h["id"] for h in user["contexto"].get("hechos",[])]
        return {"signo":"FAVORABLE" if user["ambito"]=="rubro" else "DESFAVORABLE",
                "intensidad":"MEDIA","confianza":"BAJA","horizonte":"corto plazo",
                "explicacion":"Interpretación ficticia","hechos":ids,"limitaciones":["fixture"]}
    if "escenarios" in schema["properties"]:
        p = user["ultimo"]["precio"]; cut = user["corte"]; end = cut[:11]+"16:30:00-03:00"
        compra = user["intencion"]=="COMPRA"
        other = round(p*(0.99 if fixture=="sin-rebote" else 1.01),2)
        result = {"estado":"COMPLETO","motivo":"fixture sin inferencia","escenarios":[{
            "id":"p","principal":True,"direccion":"BAJISTA" if other<p else "ALCISTA",
            "recorrido_temporal":[{"hora":cut,"precio":p,"tipo":"CORTE"},
                                  {"hora":end,"precio":other,"tipo":"EXTREMO"}],
            "objetivo_precio":min(p,other) if compra else max(p,other),
            "momento_objetivo":cut if (compra and p<=other) or (not compra and p>=other) else end,
            "incertidumbre":"fixture","fundamentos":["fixture"],"invalidacion":[]}]}
        if user["intencion"]=="AMBAS":
            esc=result["escenarios"][0]
            esc.pop("objetivo_precio"); esc.pop("momento_objetivo")
            esc.update(minimo_defendible=True,maximo_defendible=True)
            if "puntos" in schema["properties"]["escenarios"]["items"]["properties"]:
                esc["puntos"]=[{"h":x["hora"][11:16],"p":x["precio"],"t":x["tipo"]}
                               for x in esc.pop("recorrido_temporal")[1:]]
        return result
    return {"accion":"MANTENER" if "orden_pendiente" in user else "ESPERAR","modalidad":None,"precio":None,"cantidad":0,
            "lote":None,"motivo":"fixture sin inferencia","fundamentos":["fixture"]}

def api(url, path, body=None, timeout=180):
    req = Request(url.rstrip("/")+path, data=None if body is None else json.dumps(body).encode(),
                  headers={"Content-Type":"application/json"})
    with urlopen(req,timeout=timeout) as r:
        return json.load(r)

class CorteParcial(Exception):
    """Timeout o tope de tokens: conserva lo que el modelo alcanzó a escribir."""
    def __init__(self, motivo, parcial):
        super().__init__(motivo); self.parcial = parcial

def api_stream(url, body, timeout):
    """/api/chat con stream: el plazo es total y, si se agota, se conserva el texto parcial."""
    req = Request(url.rstrip("/")+"/api/chat", data=json.dumps({**body,"stream":True}).encode(),
                  headers={"Content-Type":"application/json"})
    inicio = time.monotonic(); limite = inicio+timeout; partes = []; primero = None
    with urlopen(req,timeout=timeout) as r:
        for linea in r:
            if not linea.strip(): continue
            dato = json.loads(linea)
            if primero is None: primero = time.monotonic()
            partes.append((dato.get("message") or {}).get("content") or "")
            if dato.get("done"):
                dato["message"] = {"content":"".join(partes)}
                # hasta el primer fragmento = espera en cola + lectura de la entrada
                dato["_primer_fragmento_s"] = round(primero-inicio,3)
                return dato
            if time.monotonic() > limite:
                raise CorteParcial("timed out", "".join(partes))
    raise CorteParcial("respuesta incompleta", "".join(partes))

def extra_semantic(proy, entry):
    issues = []
    cutoff=datetime.fromisoformat(entry["corte"])
    for sc in proy.get("escenarios",[]):
        points=sc.get("recorrido_temporal",[])
        if not points: continue
        try:
            hours=[datetime.fromisoformat(p["hora"]) for p in points]
            values=[p["precio"] for p in points]
            if (any(h.utcoffset()!=cutoff.utcoffset() or h.date()!=cutoff.date() or h<cutoff
                    or h.time()>hora_reloj(16,30) for h in hours)
                    or any(b<=a for a,b in zip(hours,hours[1:]))):
                issues.append("recorrido fuera de corte/horizonte o no cronológico")
            if hours[0]!=cutoff or values[0]!=entry["ultimo"]["precio"]:
                issues.append("primer punto no coincide con corte/precio")
            if any(type(v) is not int or v<=0 or not values[0]/2<=v<=values[0]*2 for v in values):
                issues.append("precio no válido o fuera de escala")
                continue
            objetivo=sc.get("objetivo_precio")
            if objetivo is not None:
                expected=min(values) if entry["intencion"]=="COMPRA" else max(values)
                if objetivo!=expected:
                    issues.append("objetivo no coincide con extremo del recorrido")
                momento=sc.get("momento_objetivo")
                if momento and not any(v==objetivo and h==datetime.fromisoformat(momento) for v,h in zip(values,hours)):
                    issues.append("momento de objetivo no corresponde a su extremo")
        except (KeyError,TypeError,ValueError):
            issues.append("punto del recorrido no evaluable")
    return issues

def main():
    a=args(); root=Path(a.repo).resolve()
    if not (root/"backend"/"nivel2"/"interprete.py").exists():
        raise SystemExit("Indicá la raíz de Broker con --repo.")
    sys.path.insert(0,str(root))
    from backend.nivel1.ejecutor import ejecutar_estrategia
    from backend.nivel2 import interprete as n2, contrato
    from backend.nivel3 import proponente as n3, noticias
    from backend.scenario import snapshot
    from backend.simulation_inputs import datos_nivel1
    from scripts import ollama_experimentos as lab
    strategy=json.loads((root/"docs/estrategias/murphy.json").read_text(encoding="utf-8"))
    if not "10:30" <= a.hora < "16:30": raise SystemExit("Elegí un corte intradiario entre 10:30 y 16:29.")
    if a.repeticiones<1 or a.contexto<1: raise SystemExit("Valores inválidos.")
    if a.solo_n2 and a.revision: raise SystemExit("--solo-n2 no admite --revision.")
    if a.flujo!="actual" and a.intencion!="AMBAS": raise SystemExit("La comparación de flujos requiere --intencion AMBAS.")
    if a.fixture!="rebote" and not a.inventario: raise SystemExit("--fixture solo se admite con --inventario.")
    stamp=f"{a.dia} {a.hora}"; corte=f"{a.dia}T{a.hora}:00-03:00"
    profiles=["completo","resumen","analizado","sin-noticias"] if a.perfil=="todos" else [a.perfil]
    flows=["actual","comun","comun-filtro","comun-breve","express"] if a.flujo=="todos" else [a.flujo]
    intentions=["COMPRA","VENTA"] if a.intencion=="AMBAS" else [a.intencion]
    print("SOLO INVENTARIO, IA SIMULADA" if a.inventario else "MEDICIÓN OLLAMA REAL, DATOS FICTICIOS")
    if not a.inventario:
        print("Servidor:", api(a.url,"/api/version",timeout=5))
        installed=api(a.url,"/api/tags",timeout=5).get("models",[])
        if not any(m.get("name")==a.modelo or m.get("model")==a.modelo for m in installed):
            raise SystemExit("Modelo no instalado. Comprobá ollama list.")
        print("Modelos cargados antes:",json.dumps(api(a.url,"/api/ps",timeout=5),ensure_ascii=False))
    metrics=[]
    config={"ollama.modelo":a.modelo,"ollama.url":a.url,"ollama.contexto":a.contexto,"ollama.tiempo_maximo_s":a.timeout}
    def chat_for(label, level, records):
        def chat(config, system, user, schema):
            contexto=user.get("noticias") if isinstance(user,dict) else None
            if isinstance(contexto,dict) and "empresa" in contexto and "rubro" in contexto:
                system += ("\nContexto de noticias precalculado (experimento): empresa y rubro son evaluaciones "
                           "independientes. Pueden tener signos opuestos; respetá confianza, horizonte y "
                           "limitaciones, y citá únicamente IDs de hechos disponibles. No sumes signos "
                           "mecánicamente ni trates incertidumbre como neutralidad.")
            serial=user if isinstance(user,str) else json.dumps(user,ensure_ascii=False)
            body={"model":a.modelo,"stream":False,"think":False,
                  "options":{"temperature":0,"num_ctx":a.contexto},
                  "messages":[{"role":"system","content":system},{"role":"user","content":serial}]}
            if schema is not None: body["format"]=schema
            if a.keep_alive is not None: body["keep_alive"]=a.keep_alive
            if a.num_predict is not None: body["options"]["num_predict"]=a.num_predict
            rec={**label,"nivel":level,"modelo":a.modelo,"contexto":a.contexto,
                 "bytes_sistema":len(system.encode()),"bytes_usuario":len(serial.encode()),
                 "bytes_noticias":len(json.dumps(user["noticias"],ensure_ascii=False).encode()) if isinstance(user,dict) and "noticias" in user else 0,
                 "bytes_esquema":len(json.dumps(schema,ensure_ascii=False).encode()) if schema is not None else 0,
                 "inventario":a.inventario}
            records.append(rec)
            if a.inventario:
                rec["estado"]="FIXTURE"; return fake_response(user,schema,a.fixture),{}
            start=time.monotonic()
            try:
                retries=0
                try: response=api_stream(a.url,body,a.timeout)
                except HTTPError as err:
                    msg=err.read().decode(errors="replace")
                    if err.code!=400 or "think" not in msg.lower(): raise RuntimeError(f"HTTP {err.code}: {msg[:200]}")
                    body.pop("think"); retries=1; response=api_stream(a.url,body,a.timeout)
                rec["reenvios"]=retries
                for key in ("total_duration","load_duration","prompt_eval_duration","eval_duration"):
                    rec[key+"_s"]=round(response[key]/1e9,3) if isinstance(response.get(key),(int,float)) else None
                rec["primer_fragmento_s"]=response.get("_primer_fragmento_s")
                if rec["total_duration_s"] is not None:
                    rec["sin_explicar_s"]=round(rec["total_duration_s"]-sum(rec[k+"_s"] or 0 for k in
                        ("load_duration","prompt_eval_duration","eval_duration")),3)
                for key in ("prompt_eval_count","prompt_eval_cached_count","eval_count","done_reason"): rec[key]=response.get(key)
                if rec["eval_duration_s"] and rec["eval_count"]:
                    rec["tokens_s_salida"]=round(rec["eval_count"]/rec["eval_duration_s"],2)
                text=response["message"]["content"]
                rec["thinking_chars"]=len(response["message"].get("thinking") or "")
                if "</think>" in text: text=text.rsplit("</think>",1)[1]
                if response.get("done_reason")=="length": raise CorteParcial("Respuesta truncada",text)
                result=text if schema is None else json.loads(text)
                rec["estado"]="JSON_OK"
                rec["salida_ia"]=deepcopy(result)
                return result,{"modelo":a.modelo,"segundos":round(time.monotonic()-start,3)}
            except Exception as exc:
                rec["estado"]="ERROR"; rec["error"]=str(exc)
                if isinstance(exc,CorteParcial):
                    rec["texto_parcial"]=exc.parcial[:1500]+(" …" if len(exc.parcial)>1500 else "")
                    rec["caracteres_parciales"]=len(exc.parcial)
                raise
            finally: rec["segundos_pared"]=round(time.monotonic()-start,3)
        return chat
    base_assets=snapshot(stamp,scripted=False)["assets"]
    assets=list(base_assets[:a.empresas])
    # Para medir capacidad con 20, ampliar las 5 curvas sintéticas existentes. No son instrumentos reales adicionales.
    for i in range(len(assets),a.empresas):
        asset=deepcopy(base_assets[i%len(base_assets)])
        asset.update(symbol=f"FICTICIO-{i+1:02}",name=f"Empresa ficticia {i+1}")
        factor=1+(i//len(base_assets))*0.035
        for key in ("prices","annual"): asset[key]=[round(x*factor) for x in asset[key]]
        assets.append(asset)
    cache=lab.CacheContexto()
    grupos=[]
    resultados=[]
    def sector_de(compact):
        # Fixture con un rubro compartido; no inferir que el impacto sectorial aplica por igual.
        ids={h["id"] for h in compact["hechos"] if h["alcance"]=="indirecto"}
        return {**compact,"hechos":[h for h in compact["hechos"] if h["id"] in ids],
                "relaciones":[e for e in compact["relaciones"] if "Sector ficticio" in (e["de"],e["a"])
                               and "Evento ficticio" in e["de"]],
                "impactos_estimados":[i for i in compact["impactos_estimados"] if i["hecho"] in ids],
                "entidades_relacionadas":[]}
    def contexto_analizado(contexto, scope, key, rep):
        ident=lab.identidad_contexto("CUENTA-FICTICIA",scope,key,contexto,config)
        previo=cache.consultar(ident,corte)
        if previo is not None:
            return previo
        records=[]
        etiqueta={"empresa":key,"intencion":"NINGUNA","perfil":"analizado","flujo":"preparacion",
                  "repeticion":rep+1}
        try:
            analizar=lab.analizar_contexto_express if a.flujo=="express" else lab.analizar_contexto
            value,_=analizar(config,scope,key,contexto,chat_for(etiqueta,"NOTICIAS",records))
            # SOLO fixture: el conocimiento ficticio se declara disponible al corte. No es un backtest histórico.
            cache.guardar(ident,value,corte)
            return value
        except Exception as e:
            records.append({**etiqueta,"nivel":"NOTICIAS_ERROR","estado":"ERROR","error":str(e)})
            raise
        finally:
            metrics.extend(records)

    def evaluar_empresa(asset, rep, profile, flow, contextual):
        records=[]; outputs=[]; start=time.monotonic()
        symbol=asset["symbol"]; datos=datos_nivel1(asset,stamp); instrumento={"simbolo":symbol,"moneda":"ARS"}
        valid=[r for r in ejecutar_estrategia(strategy,corte,instrumento,datos) if r["estado"]=="VALIDO"]
        compact=compact_news(a.hechos,symbol,corte,noticias)
        label={"empresa":symbol,"perfil":profile,"flujo":flow,"repeticion":rep+1}
        entrada={"horizonte":"INTRADIA","corte":corte,"instrumento":instrumento,"ultimo":datos["ultimo"],
                 "tecnicas":valid,"datos":datos,"config":config,
                 "reglas":[r.get("descripcion") for r in strategy["nivel_2"]["reglas"]],
                 "instrucciones":strategy["nivel_2"].get("instrucciones_ollama")}
        if profile=="completo": entrada["noticias"]=compact
        elif profile=="resumen": entrada["noticias"]=summary_news(compact)
        elif profile=="analizado": entrada["noticias"]=contextual
        def evaluar_n3(intent,proy):
            e={**entrada,"intencion":intent}
            invalid=contrato.validar_salida(proy,e)
            semantic=extra_semantic(proy,e)
            if a.validacion=="produccion" and not invalid and semantic:
                # Broker hoy solo exige el contrato: se sigue como lo haría el motor y el defecto queda anotado
                records.append({**label,"intencion":intent,"nivel":"DEFECTO_SEMANTICO","estado":"AVISO","defectos":semantic})
            elif invalid or semantic: raise ValueError(str(invalid or semantic))
            if a.solo_n2:
                records.append({**label,"intencion":intent,"nivel":"VALIDACION_N2","estado":"OK",
                                "proyeccion_estado":proy["estado"],"escenarios":len(proy["escenarios"]),
                                "objetivos":[{"id":x["id"],"precio_centavos":x["objetivo_precio"],
                                              "momento":x["momento_objetivo"]} for x in proy["escenarios"]]})
                outputs.append({**label,"intencion":intent,"proyeccion":proy})
                return
            cartera={"lotes":[{"id":"LOTE-FICTICIO","cantidad":1,"costo":datos["ultimo"]["precio"]}]} if intent=="VENTA" else {"lotes":[]}
            e3={"intencion":intent,"ultimo":datos["ultimo"]["precio"],"proyeccion":proy,"lotes":cartera["lotes"],
                "cartera":cartera,"config":config,"estrategia":strategy,"datos":datos,"corte":corte,"instrumento":instrumento}
            tag={**label,"intencion":intent}
            filtro=lab.espera_deterministica(e3) if flow=="comun-filtro" else None
            if flow=="express" and a.n3_express=="python":
                prop=lab.propuesta_python(e3)
                records.append({**tag,"nivel":"N3_PYTHON","estado":"OK","resultado":prop.get("accion") or "NO_EVALUABLE"})
            elif flow=="express":
                n_before=len(records)
                prop=lab.propuesta_ia_express(e3,chat_for(tag,"N3_EXPRESS",records))
                if len(records)>n_before: records[-1]["resultado"]=prop.get("accion")
                else: records.append({**tag,"nivel":"N3_EXPRESS","estado":"OMITIDO","resultado":"NO_EVALUABLE"})
            elif filtro is not None:
                prop=filtro
                records.append({**tag,"nivel":"N3_OMITIDO","estado":"FILTRO","resultado":prop["accion"]})
            else:
                n_before=len(records)
                prop=n3.ollama(e3,chat=chat_for(tag,"N3",records))
                if len(records)>n_before: records[-1]["resultado"]=prop.get("accion")
            out={**tag,"proyeccion":proy,"propuesta":prop}
            if a.revision:
                order={"id":"ORDEN-FICTICIA","lado":intent,"tipo":"PROGRAMADA","cantidad":1,
                       "limite":datos["ultimo"]["precio"],"enviada":corte,
                       "lote":cartera["lotes"][0] if intent=="VENTA" else None}
                e_rev={**e3,"cartera":{**cartera,"ordenes_pendientes":[order]},"revision":order}
                if flow=="express" and a.n3_express=="ia":
                    n_before=len(records)
                    revision=lab.propuesta_ia_express(e_rev,chat_for(tag,"N3_REVISION_EXPRESS",records))
                    if len(records)>n_before: records[-1]["resultado"]=revision.get("accion")
                elif flow=="express":
                    revision=lab.propuesta_python(e_rev)
                    records.append({**tag,"nivel":"N3_REVISION_PYTHON","estado":"OK","resultado":revision.get("accion") or "NO_EVALUABLE"})
                else:
                    n_before=len(records)
                    revision=n3.ollama(e_rev,chat=chat_for(tag,"N3_REVISION",records))
                    if len(records)>n_before: records[-1]["resultado"]=revision.get("accion")
                out["revision"]=revision
            outputs.append(out)
        try:
            if flow=="actual":
                for intent in intentions:
                    e={**entrada,"intencion":intent}
                    proy=n2.ollama(e,chat=chat_for({**label,"intencion":intent},"N2",records))
                    evaluar_n3(intent,proy)
            elif flow=="express":
                proys=lab.proyeccion_express(entrada,chat_for({**label,"intencion":"AMBAS"},"N2_EXPRESS",records),a.formato_express)
                for intent in intentions: evaluar_n3(intent,proys[intent])
            else:
                breve=flow=="comun-breve"
                proys=lab.proyecciones_compartidas(entrada,chat_for({**label,"intencion":"AMBAS"},
                                                   "N2_COMUN_BREVE" if breve else "N2_COMUN",records),breve=breve)
                for intent in intentions: evaluar_n3(intent,proys[intent])
        except Exception as exc:
            records.append({**label,"intencion":"AMBAS","nivel":"VALIDACION","estado":"ERROR","error":str(exc)})
        return records,outputs,{**label,"segundos":None if a.inventario else round(time.monotonic()-start,3),
                                "consultas":sum("bytes_usuario" in r for r in records),
                                "errores":sum(r["estado"]=="ERROR" for r in records)}

    for rep in range(a.repeticiones):
      for profile in (profiles if rep%2==0 else list(reversed(profiles))):
        contextos={}
        if profile=="analizado":
            inicio=time.monotonic()
            try:
                rubro_contexto=sector_de(compact_news(a.hechos,assets[0]["symbol"],corte,noticias))
                rubro=contexto_analizado(rubro_contexto,"rubro","Sector ficticio",rep)
                for asset in assets:
                    compact=compact_news(a.hechos,asset["symbol"],corte,noticias)
                    empresa=contexto_analizado(compact,"empresa",asset["symbol"],rep)
                    contextos[asset["symbol"]]={"version_grafo":compact["version_grafo"],
                       "cobertura":compact["cobertura"],"hechos":[{"id":h["id"],"confirmacion":h["confirmacion"],
                       "alcance":h["alcance"],"fecha":h["fecha_hecho"]} for h in compact["hechos"]],
                       **lab.combinar_contextos(empresa,rubro),"limitaciones":compact["limitaciones"]}
            except Exception as exc:
                print("Falló la preparación de noticias:",str(exc))
                continue
            grupos.append({"perfil":profile,"flujo":"preparacion","repeticion":rep+1,
                          "segundos":None if a.inventario else round(time.monotonic()-inicio,3)})
        for flow in (flows if rep%2==0 else list(reversed(flows))):
            inicio=time.monotonic()
            def job(asset): return evaluar_empresa(asset,rep,profile,flow,contextos.get(asset["symbol"]))
            with ThreadPoolExecutor(max_workers=a.paralelo) as pool:
                paquetes=list(pool.map(job,assets))
            empresas=[]
            for rec,out,summary in paquetes:
                metrics.extend(rec); resultados.extend(out); empresas.append(summary)
            segundos=None if a.inventario else round(time.monotonic()-inicio,3)
            mediciones=sorted(e["segundos"] for e in empresas if e["segundos"] is not None)
            grupos.append({"perfil":profile,"flujo":flow,"repeticion":rep+1,"paralelo":a.paralelo,
                           "segundos":segundos,"empresas":empresas,
                           "p95_empresa_s":mediciones[ceil(len(mediciones)*.95)-1] if mediciones else None,
                           "max_empresa_s":max(mediciones) if mediciones else None,
                           "alcance":"solo_n2" if a.solo_n2 else "N2_N3",
                           "cumple_60s_por_empresa":all(e["segundos"]<=60 and not e["errores"] for e in empresas)
                               if mediciones and not a.solo_n2 else None,
                           "cumple_ideal_20_empresas_180s":segundos<=180 and not any(e["errores"] for e in empresas)
                               if segundos is not None and len(empresas)==20 and not a.solo_n2 else None})
    if hasattr(sys.stdout,"reconfigure"): sys.stdout.reconfigure(errors="replace")
    for r in metrics: print(json.dumps(r,ensure_ascii=False))
    if not a.inventario:
        print("Modelos cargados después:",json.dumps(api(a.url,"/api/ps",timeout=5),ensure_ascii=False))
    print("\nResumen por grupo:")
    for group in grupos:
        print(json.dumps(group,ensure_ascii=False))
    print("\nResumen por nivel, perfil y flujo (bytes de entrada UTF-8, NO tokens):")
    keys=sorted({(r["nivel"],r["perfil"],r["flujo"]) for r in metrics if "bytes_usuario" in r})
    for level,profile,flow in keys:
        rs=[r for r in metrics if r["nivel"]==level and r["perfil"]==profile and r["flujo"]==flow and "bytes_usuario" in r]
        vals=[r["bytes_sistema"]+r["bytes_usuario"] for r in rs]
        secs=[r["segundos_pared"] for r in rs if "segundos_pared" in r]
        print(level,profile,flow,"consultas",len(rs),"bytes medios",round(statistics.mean(vals)),
              "mediana segundos",round(statistics.median(secs),2) if secs else "NO MEDIDO")
    if a.salida: Path(a.salida).write_text(json.dumps({"config_experimento":{
        "modelo":a.modelo,"contexto":a.contexto,"inventario":a.inventario,"paralelo":a.paralelo,
        "keep_alive":a.keep_alive,"num_predict":a.num_predict,"corte":corte,"hechos":a.hechos,"fixture":a.fixture},
        "metricas":metrics,"grupos":grupos,"resultados":resultados},ensure_ascii=False,indent=2),encoding="utf-8")
    return int(any(r["estado"]=="ERROR" for r in metrics))

if __name__=="__main__": sys.exit(main())
