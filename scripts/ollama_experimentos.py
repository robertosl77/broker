"""Prototipos aislados de I-063/I-068. No los importa el motor operativo.

El laboratorio compara, no reemplaza, los contratos vigentes. No abre la base de
Broker ni envía órdenes. Las referencias y casos de ejemplo son ficticios.
"""
from copy import deepcopy
from datetime import datetime, time
import hashlib
import json
import re
from math import isfinite

from backend.nivel2 import interprete as n2, contrato

VERSION_PROMPT_NOTICIAS = "lab-1"
SIGNOS = ("FAVORABLE", "DESFAVORABLE", "NEUTRAL", "MIXTO", "INCIERTO")
ESQUEMA_NOTICIAS = {
    "type": "object", "properties": {
        "signo": {"type": "string", "enum": list(SIGNOS)},
        "intensidad": {"type": "string", "enum": ["BAJA", "MEDIA", "ALTA", "DESCONOCIDA"]},
        "confianza": {"type": "string", "enum": ["BAJA", "MEDIA", "ALTA", "DESCONOCIDA"]},
        "horizonte": {"type": "string"},
        "explicacion": {"type": "string"},
        "hechos": {"type": "array", "items": {"type": "string"}},
        "limitaciones": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["signo", "intensidad", "confianza", "horizonte", "explicacion", "hechos", "limitaciones"],
    "additionalProperties": False,
}
PROMPT_NOTICIAS = """Interpretá exclusivamente el contexto noticioso provisto para el ámbito indicado
(empresa o rubro), sin recomendar operaciones ni proyectar precios. Separá el signo del impacto estimado
de la confirmación del hecho. Un sector favorable puede tener una empresa desfavorecida; no extrapoles
automáticamente. Identificá conflictos, impactos directos e indirectos y limitaciones. Si faltan hechos o
su impacto se desconoce, INCIERTO, no NEUTRAL. Usá solamente los IDs de los hechos recibidos. No inventes
fuentes, cifras, vigencia ni probabilidades. Explicación breve y horizonte cualitativo cuando sea defendible.
Respondé exclusivamente el JSON solicitado."""

def huella_contexto(contexto):
    # Una versión global nueva no obliga a regenerar un ámbito cuyo contenido relevante y cobertura son iguales.
    contenido = {k:v for k,v in contexto.items() if k != "version_grafo"}
    return hashlib.sha256(json.dumps(contenido, sort_keys=True, ensure_ascii=False,
                                    allow_nan=False, separators=(",", ":")).encode()).hexdigest()

def identidad_contexto(cuenta, ambito, clave, contexto, config):
    if ambito not in ("empresa", "rubro") or not cuenta or not clave:
        raise ValueError("Cuenta, ámbito y clave requeridos")
    # Incluye parámetros que pueden cambiar el análisis. No guardar claves ni URL.
    return (cuenta, ambito, clave, huella_contexto(contexto),
            config.get("ollama.modelo"), config.get("ollama.contexto"), VERSION_PROMPT_NOTICIAS)

def analizar_contexto(config, ambito, clave, contexto, chat):
    """Una consulta por contexto relevante; los resultados no son instrucciones al motor."""
    ids = {h["id"] for h in contexto.get("hechos", [])}
    limitaciones = list(contexto.get("limitaciones") or [])
    if not ids:
        return {"signo":"INCIERTO", "intensidad":"DESCONOCIDA", "confianza":"DESCONOCIDA",
                "horizonte":"DESCONOCIDO", "explicacion":"No hay evidencia noticiosa.",
                "hechos":[], "limitaciones":limitaciones}, None
    salida, meta = chat(config, PROMPT_NOTICIAS, {"ambito":ambito,"entidad":clave,"contexto":contexto}, ESQUEMA_NOTICIAS)
    if not isinstance(salida,dict) or set(salida) != set(ESQUEMA_NOTICIAS["required"]):
        raise ValueError("Contrato de contexto incompleto")
    for k in ("signo","intensidad","confianza"):
        if salida[k] not in ESQUEMA_NOTICIAS["properties"][k]["enum"]:
            raise ValueError(f"Valor no admitido: {k}")
    for k in ("horizonte","explicacion"):
        if not isinstance(salida[k],str) or not salida[k].strip():
            raise ValueError(f"Campo no válido: {k}")
    for k in ("hechos","limitaciones"):
        if not isinstance(salida[k],list) or any(not isinstance(x,str) for x in salida[k]):
            raise ValueError(f"Campo no válido: {k}")
    if not set(salida["hechos"]) <= ids or (salida["signo"] != "INCIERTO" and not salida["hechos"]):
        raise ValueError("La interpretación no referencia evidencia existente")
    salida["limitaciones"] = list(dict.fromkeys(limitaciones + salida["limitaciones"]))
    return salida, meta

class CacheContexto:
    """Materialización experimental en memoria; nunca publica un resultado válido después del corte."""
    def __init__(self):
        self._datos = {}
    def guardar(self, identidad, resultado, disponible, vigencia_hasta=None):
        disponible = _fecha(disponible)
        hasta = _fecha(vigencia_hasta) if vigencia_hasta else None
        if hasta and hasta <= disponible:
            raise ValueError("El análisis ya venció antes de quedar disponible")
        self._datos.setdefault(identidad, []).append((disponible, hasta, deepcopy(resultado)))
    def consultar(self, identidad, corte):
        corte = _fecha(corte)
        opciones = [x for x in self._datos.get(identidad,[]) if x[0] <= corte and (x[1] is None or corte < x[1])]
        return deepcopy(max(opciones,key=lambda x:x[0])[2]) if opciones else None

def _fecha(v):
    f = datetime.fromisoformat(v) if isinstance(v,str) else v
    if not isinstance(f,datetime) or f.tzinfo is None or f.utcoffset() is None:
        raise ValueError("Fecha/hora con zona obligatoria")
    return f

def combinar_contextos(empresa, rubro):
    """No mezcla signos ni presupone que un rubro favorable favorezca a sus empresas."""
    return {"empresa":deepcopy(empresa), "rubro":deepcopy(rubro)}

def _esquema_comun():
    esquema=deepcopy(n2.ESQUEMA)
    esc=esquema["properties"]["escenarios"]["items"]
    for k in ("objetivo_precio","momento_objetivo"):
        del esc["properties"][k]
        esc["required"].remove(k)
    for k in ("minimo_defendible","maximo_defendible"):
        esc["properties"][k]={"type":"boolean"}
        esc["required"].append(k)
    return esquema

PROMPT_COMUN = """- Proyectá UN recorrido del precio que sirva tanto a COMPRA como a VENTA.
  No emitas objetivos separados ni órdenes. Para cada escenario indicá minimo_defendible y maximo_defendible
  solo si el extremo respectivo del recorrido puede sustentarse; si no, false. El recorrido comienza con el
  precio al corte, incluye puntos relevantes y conserva su orden temporal. No mezcles escenarios."""

def _esquema_breve():
    esquema=_esquema_comun()
    esc=esquema["properties"]["escenarios"]["items"]
    del esc["properties"]["recorrido_temporal"]
    esc["required"].remove("recorrido_temporal")
    esc["properties"]["puntos"]={"type":"array","items":{
        "type":"object","properties":{"h":{"type":"string"},"p":{"type":"number"},"t":{"type":"string"}},
        "required":["h","p","t"],"additionalProperties":False}}
    esc["required"].append("puntos")
    esc["additionalProperties"]=False
    esquema["additionalProperties"]=False
    return esquema

PROMPT_BREVE = """Formato breve obligatorio:
- NO repitas el punto al corte: Python lo incorpora con el precio conocido.
- puntos: solo hitos FUTUROS relevantes hasta 16:30. h = HH:MM local, p = precio en PESOS, t = tipo breve.
  Conservá extremos, orden y los cambios necesarios del recorrido; no rellenes una malla de horarios.
- minimo_defendible y maximo_defendible: cada extremo se deriva en Python, no calcules ni repitas objetivo ni fecha.
- Una frase corta en motivo, fundamentos concretos y breves (identificá indicador/barra o hecho), e invalidaciones
  concisas. No repitas el fundamento en el motivo, ni redactes párrafos. No descartes evidencia relevante ni
  alternativas sustentadas para ahorrar tokens. Si no hay evidencia suficiente, declaralo.
"""

def _expandir_breve(bruto, usuario):
    """Expande representación de transporte, sin cambiar predicción ni inventar puntos futuros."""
    if not isinstance(bruto,dict) or set(bruto)!={"estado","motivo","escenarios"}:
        raise ValueError("Contrato breve de proyección inválido")
    if bruto["estado"] not in ("COMPLETO","PARCIAL","INDETERMINADO"):
        raise ValueError("Estado inválido")
    if bruto["motivo"] is not None and not isinstance(bruto["motivo"],str):
        raise ValueError("Motivo inválido")
    if not isinstance(bruto["escenarios"],list) or (bruto["estado"]=="INDETERMINADO" and bruto["escenarios"]):
        raise ValueError("Escenarios inválidos")
    corte=_fecha(usuario["corte"])
    esperado=set(_esquema_breve()["properties"]["escenarios"]["items"]["required"])
    salida=deepcopy(bruto)
    for esc in salida["escenarios"]:
        if not isinstance(esc,dict) or set(esc)!=esperado:
            raise ValueError("Escenario breve incompleto")
        if (not isinstance(esc["id"],str) or not esc["id"] or type(esc["principal"]) is not bool
            or not isinstance(esc["incertidumbre"],str) or not esc["incertidumbre"].strip()
            or any(not isinstance(esc[k],list) or any(not isinstance(x,str) or not x.strip() for x in esc[k])
                   for k in ("fundamentos","invalidacion"))):
            raise ValueError("Campos de evidencia o identidad inválidos")
        if bruto["estado"]=="COMPLETO" and not esc["fundamentos"]:
            raise ValueError("Escenario completo sin fundamentos")
        puntos=esc.pop("puntos")
        if not isinstance(puntos,list) or (not puntos and (esc["minimo_defendible"] or esc["maximo_defendible"])):
            raise ValueError("Extremo defendible sin recorrido futuro")
        recorrido=[{"hora":usuario["corte"],"precio":usuario["ultimo"]["precio"],"tipo":"CORTE"}]
        for p in puntos:
            if (not isinstance(p,dict) or set(p)!={"h","p","t"}
                or not isinstance(p["h"],str) or not re.fullmatch(r"[0-9]{2}:[0-9]{2}",p["h"])
                or not isinstance(p["t"],str) or not p["t"].strip()
                or isinstance(p["p"],bool) or not isinstance(p["p"],(int,float)) or not isfinite(p["p"])):
                raise ValueError("Punto breve inválido")
            hora,minuto=map(int,p["h"].split(":"))
            fecha=corte.replace(hour=hora,minute=minuto,second=0,microsecond=0)
            recorrido.append({"hora":fecha.isoformat(),"precio":p["p"],"tipo":p["t"]})
        esc["recorrido_temporal"]=recorrido
    return salida

def proyecciones_compartidas(entrada, chat, *, breve=False):
    """Una llamada de IA, dos salidas del contrato existente. El experimento no modifica nivel 2 operativo."""
    def adaptador(config, sistema, usuario, esquema):
        # Reutiliza el constructor, contexto noticioso, estrategia y conversiones de unidades del nivel 2.
        comienzo=sistema.index("- Intención COMPRA:")
        fin=sistema.index("- Exactamente un escenario",comienzo)
        sistema=sistema[:comienzo]+PROMPT_COMUN+"\n"+sistema[fin:]
        sistema=sistema.replace("Si no hay un objetivo defendible, objetivo_precio\n  null y estado PARCIAL;",
                               "Si un extremo no es defendible, indicá false y estado PARCIAL;")
        usuario={**usuario,"intencion":"AMBAS"}
        if breve:
            sistema=sistema.replace(
                '- recorrido_temporal: puntos en orden cronológico; el primero es el corte con el último precio (tipo "CORTE").\n  Las horas en formato ISO con zona -03:00, del mismo día y no después de las 16:30.',
                '- puntos: hitos futuros del mismo día en orden cronológico, hora local HH:MM hasta 16:30.')
            sistema=sistema.replace("El recorrido comienza con el\n  precio al corte, incluye puntos relevantes y conserva su orden temporal.",
                                    "Python incorpora el precio del corte. Conservá puntos futuros relevantes en orden temporal.")
            sistema += "\n"+PROMPT_BREVE
            bruto,meta=chat(config,sistema,usuario,_esquema_breve())
            bruto=_expandir_breve(bruto,usuario)
        else:
            bruto,meta=chat(config,sistema,usuario,_esquema_comun())
        if not isinstance(bruto,dict) or not isinstance(bruto.get("escenarios"),list):
            raise ValueError("Proyección común inválida")
        for esc in bruto["escenarios"]:
            if not isinstance(esc,dict) or any(type(esc.get(k)) is not bool for k in ("minimo_defendible","maximo_defendible")):
                raise ValueError("Falta indicar si los extremos son defendibles")
            esc["objetivo_precio"]=None
            esc["momento_objetivo"]=None
        return bruto,meta
    base=n2.ollama({**entrada,"intencion":"COMPRA"},chat=adaptador)
    error=contrato.validar_salida(base,{**entrada,"intencion":"COMPRA"})
    if error: raise ValueError(error)
    corte=_fecha(entrada["corte"])
    precio=entrada["ultimo"]["precio"]
    resultados={}
    for intencion, campo, elegir in (("COMPRA","minimo_defendible",min),("VENTA","maximo_defendible",max)):
        salida=deepcopy(base)
        salida["intencion"]=intencion
        for esc in salida["escenarios"]:
            puntos=esc["recorrido_temporal"]
            horas=[]
            for p in puntos:
                hora=_fecha(p.get("hora"))
                if (hora.utcoffset()!=corte.utcoffset() or hora.date()!=corte.date()
                        or hora<corte or hora.time()>time(16,30) or
                        isinstance(p.get("precio"),bool) or not isinstance(p.get("precio"),int)
                        or not isfinite(p["precio"]) or p["precio"]<=0
                        or not precio/2 <= p["precio"] <= precio*2):
                    raise ValueError("Punto fuera del corte, horizonte o escala")
                horas.append(hora)
            if any(b<=a for a,b in zip(horas,horas[1:])) or horas[0]!=corte or puntos[0]["precio"]!=precio:
                raise ValueError("Recorrido no cronológico o punto inicial incorrecto")
            defendible=esc[campo]
            if defendible:
                p=elegir(puntos,key=lambda p:p["precio"])
                esc["objetivo_precio"]=p["precio"]
                esc["momento_objetivo"]=p["hora"]
            else:
                if salida["estado"]=="COMPLETO":
                    salida["estado"]="PARCIAL"
            esc.pop("minimo_defendible")
            esc.pop("maximo_defendible")
        error=contrato.validar_salida(salida,{**entrada,"intencion":intencion})
        if error: raise ValueError(error)
        resultados[intencion]=salida
    return resultados

def espera_deterministica(entrada):
    """Propuesta conservadora para el laboratorio. Las revisiones jamás se omiten.

    Solo declara ESPERAR si TODOS los escenarios válidos de compra tienen objetivo
    defendible e indican que no habrá un precio mayor DESPUÉS de alcanzarlo.
    No decide una venta, no emite ni cancela órdenes, no confunde falta de datos con señal.
    """
    if entrada.get("revision") or entrada["intencion"]!="COMPRA":
        return None
    proy=entrada["proyeccion"]
    if proy.get("estado")!="COMPLETO" or not proy.get("escenarios"):
        return None
    for esc in proy["escenarios"]:
        puntos=esc.get("recorrido_temporal") or []
        objetivo=esc.get("objetivo_precio")
        momento=esc.get("momento_objetivo")
        if type(objetivo) is not int or not momento or not puntos:
            return None
        try:
            horas=[_fecha(p["hora"]) for p in puntos]
            if any(b<=a for a,b in zip(horas,horas[1:])):
                return None
            indice=next((i for i,p in enumerate(puntos) if p["precio"]==objetivo and horas[i]==_fecha(momento)),None)
            precios=[p["precio"] for p in puntos]
            if any(type(p) is not int or p<=0 for p in precios) or indice is None or objetivo!=min(precios):
                return None
            # Si se toca el mínimo varias veces y en alguna hay una recuperación posterior, no omitir IA.
            if any(max(precios[i:])>objetivo for i,p in enumerate(precios) if p==objetivo):
                return None
        except (KeyError,TypeError,ValueError):
            return None
    return {"accion":"ESPERAR","evaluable":True,"modalidad":None,"precio":None,"cantidad":0,"lote":None,
            "motivo":"Ningún escenario completo prevé un rebote posterior al mínimo.",
            "fundamentos":["Filtro de laboratorio; conserva escenarios originales."]}
