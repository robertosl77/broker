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


# ---------------------------------------------------------------------------------------------------------
# Flujo «express» (laboratorio, 21/12/2026). Hipótesis medidas en la PC del titular (medición 02): el 78 % del
# tiempo es GENERAR la respuesta (1.428 tokens a ~24 tokens/s) y el resto es leer la entrada. Por eso:
#   1. Una sola consulta N2 por empresa y corte, con salida mínima: direccion + puntos de giro + invalidación
#      numérica + una frase. Python reconstruye el contrato completo de N2 y deriva mínimo y máximo (el modelo no
#      repite extremos ni horarios, que en la medición 02 no coincidían con su propio recorrido).
#   2. Entrada compacta en texto: técnicas en una línea cada una, curva como lista de precios, noticias ya
#      analizadas (I-068) en una línea por ámbito. Instrucciones fijas primero: Ollama reutiliza su caché de
#      prompt entre empresas cuando el comienzo del mensaje es idéntico.
#   3. Nivel 3 sin IA: las reglas del prompt de N3 ya son determinísticas (comprar en el mínimo previsto si
#      después sube; vender en el máximo; revisar pendientes). Python aplica esas mismas reglas (proponente
#      `prueba` vigente). No es una política nueva: son las reglas que hoy se le piden al modelo.
# Nada de esto toca el motor operativo; se compara contra los flujos actuales con los mismos datos.

VERSION_EXPRESS = "lab-express-1"
# Sin anyOf ni additionalProperties: en la PC del titular (21/12) un esquema con anyOf hizo que Ollama tardara
# 74 s preparando la gramática del formato, con solo 10 s de lectura y escritura reales.
_PUNTO_EXPRESS = {"type": "object", "properties": {"h": {"type": "string"}, "p": {"type": "number"}},
                  "required": ["h", "p"]}
_ESCENARIO_EXPRESS = {"type": "object", "properties": {
    "direccion": {"type": "string", "enum": ["ALCISTA", "BAJISTA", "NEUTRA"]},
    "puntos": {"type": "array", "items": _PUNTO_EXPRESS}},
    "required": ["direccion", "puntos"]}


def esquema_express(evidencias):
    return {"type": "object", "properties": {
        "estado": {"type": "string", "enum": ["COMPLETO", "PARCIAL", "INDETERMINADO"]},
        "confianza": {"type": "string", "enum": ["ALTA", "MEDIA", "BAJA"]},
        "principal": _ESCENARIO_EXPRESS,
        "alternativos": {"type": "array", "items": _ESCENARIO_EXPRESS},
        "invalida_abajo": {"type": ["number", "null"]},
        "invalida_arriba": {"type": ["number", "null"]},
        "usa": {"type": "array", "items": {"type": "string", "enum": list(evidencias)}},
        "motivo": {"type": "string"}},
        "required": ["estado", "confianza", "principal", "alternativos", "invalida_abajo", "invalida_arriba",
                     "usa", "motivo"]}


_REGLAS_EXPRESS = """Proyectás el precio de UNA acción argentina desde el corte hasta el cierre (16:30, Buenos Aires).
Recibís técnicas ya calculadas por Python, la curva de 5 minutos y, si hay, noticias ya analizadas.
- Precios en PESOS, misma escala que el último precio.
- Recorrido principal: dirección y como máximo 5 puntos FUTUROS (HH:MM después del corte y hasta 16:30, precio),
  en orden: SOLO los giros (cada mínimo y máximo que esperás), no una grilla de horarios. No repitas el corte.
  Python toma de esos puntos el mejor precio de compra (mínimo) y de venta (máximo): ponelos donde los esperás.
- Alternativo: otro recorrido solo si la evidencia lo sustenta; normalmente ninguno.
- Estado: COMPLETO si proyectás un recorrido (aunque sea con dudas: la duda va en CONFIANZA BAJA).
  INDETERMINADO si la evidencia no alcanza para proyectar ningún recorrido (regla de la estrategia: sin
  objetivo defendible, INDETERMINADO; nunca inventes un precio).
- Invalida: precio que, si se cruza hacia abajo o hacia arriba, invalida el principal (- si no hay).
- Usa: la evidencia en la que te apoyaste, con los nombres recibidos. Motivo: una frase de hasta 20 palabras.
- No inventes datos, horarios ni probabilidades. No des órdenes de compra o venta."""

PROMPT_EXPRESS = _REGLAS_EXPRESS + """
Respondé SOLO estas 7 líneas, reemplazando cada <…> por tu valor (sin los signos < >):
ESTADO: <COMPLETO|INDETERMINADO>
CONFIANZA: <ALTA|MEDIA|BAJA>
PRINCIPAL: <ALCISTA|BAJISTA|NEUTRA> <HH:MM> <precio> | <HH:MM> <precio>
ALTERNATIVO: <- si no hay; si hay, igual que PRINCIPAL>
INVALIDA: abajo <precio o -> | arriba <precio o ->
USA: <nombres de la evidencia recibida, separados por ;>
MOTIVO: <una frase>"""

PROMPT_EXPRESS_JSON = _REGLAS_EXPRESS + """
Respondé SOLO el JSON."""


def _num(v):
    return round(v, 2) if isinstance(v, float) else v


def _plano(valor, anidado=False):
    """Una técnica en una línea: claves y valores, sin anidar JSON. Listas largas se recortan a 6."""
    if isinstance(valor, dict):
        texto = " ".join(f"{k}={_plano(v, True)}" for k, v in valor.items() if v is not None and k not in ("hasta",))
        return f"({texto})" if anidado else texto
    if isinstance(valor, list):
        partes = [(_plano(v) if not isinstance(v, dict) else
                   ",".join(f"{k} {_num(x)}" for k, x in v.items() if x is not None and not isinstance(x, (dict, list))))
                  for v in valor[:6]]
        return "[" + "; ".join(partes) + (" …" if len(valor) > 6 else "") + "]"
    return str(_num(valor))


def _aclarar(tecnica, resultado):
    """«relacion ARRIBA» no decía quién está arriba de quién y el modelo lo usó como argumento bajista."""
    if tecnica != "medias_moviles" or not isinstance(resultado, dict) or not resultado.get("posicion"):
        return resultado
    lado = {"ARRIBA": "POR ENCIMA", "ABAJO": "POR DEBAJO", "IGUAL": "IGUAL"}
    return {**resultado, "posicion": [
        {"media": p.get("periodo"), "precio_respecto_de_la_media": lado.get(p.get("relacion"), p.get("relacion")),
         "distancia_pct": p.get("distancia_pct")} for p in resultado["posicion"]]}


def _linea_noticias(ambito, n):
    if not isinstance(n, dict):
        return None
    return (f"Noticias {ambito}: {n.get('signo')} intensidad {n.get('intensidad')} confianza {n.get('confianza')} "
            f"horizonte {n.get('horizonte')}. {n.get('explicacion') or ''}").strip()


def entrada_express(entrada):
    """Texto compacto para el modelo y lista de evidencias citables. Precios en pesos."""
    ultimo = entrada["ultimo"]["precio"] / 100
    corte = _fecha(entrada["corte"])
    lineas = [f"{entrada['instrumento']['simbolo']} · corte {corte:%H:%M} · último {ultimo:.2f}", "Técnicas:"]
    evidencias = []
    for t in entrada["tecnicas"]:
        clave = f"{t['tecnica']} {t['marco']}"
        evidencias.append(clave)
        lineas.append(f"- {clave}: {_plano(_aclarar(t['tecnica'], n2.a_pesos(t['resultado'])))}")
    barras = ((entrada.get("datos") or {}).get("intradiaria") or {}).get("barras") or []
    barras = barras[-36:]
    if barras:
        evidencias.append("curva")
        lineas.append(f"Curva 5 min desde {barras[0]['t'][11:16]}: " + " ".join(str(round(b["c"] / 100, 2)) for b in barras))
    noticias = entrada.get("noticias")
    if isinstance(noticias, dict) and ("empresa" in noticias or "rubro" in noticias):
        for ambito in ("empresa", "rubro"):
            linea = _linea_noticias(ambito, noticias.get(ambito))
            if linea:
                evidencias.append("noticias " + ambito)
                lineas.append(linea)
    elif noticias:
        evidencias.append("noticias")
        lineas.append("Noticias: " + json.dumps(noticias, ensure_ascii=False, separators=(",", ":")))
    lineas.append("Evidencia disponible para USA: " + "; ".join(evidencias))
    return "\n".join(lineas), evidencias


def sistema_express(reglas, formato="texto"):
    reglas = [r for r in reglas or [] if r]
    return (PROMPT_EXPRESS if formato == "texto" else PROMPT_EXPRESS_JSON) + ("\nReglas de la estrategia vigente:\n" + "\n".join("- " + r for r in reglas) if reglas else "")


def _recorrido_express(esc, corte, ultimo):
    if not isinstance(esc, dict) or esc.get("direccion") not in ("ALCISTA", "BAJISTA", "NEUTRA") \
            or not isinstance(esc.get("puntos"), list):
        raise ValueError("Escenario express inválido")
    recorrido = [{"hora": corte.isoformat(), "precio": ultimo, "tipo": "CORTE"}]
    anterior = corte
    for p in esc["puntos"]:
        if (not isinstance(p, dict) or not isinstance(p.get("h"), str) or not re.fullmatch(r"[0-9]{2}:[0-9]{2}", p["h"])
                or isinstance(p.get("p"), bool) or not isinstance(p.get("p"), (int, float)) or not isfinite(p["p"])):
            raise ValueError("Punto express inválido")
        hora = corte.replace(hour=int(p["h"][:2]), minute=int(p["h"][3:]), second=0, microsecond=0)
        if hora <= anterior or hora.time() > time(16, 30):
            raise ValueError("Punto fuera del horizonte o no cronológico")
        precio = round(p["p"] * 100)
        if not ultimo / 2 <= precio <= ultimo * 2:
            raise ValueError("Precio fuera de escala: posible confusión de unidades")
        anterior = hora
        recorrido.append({"hora": hora.isoformat(), "precio": precio, "tipo": "PUNTO"})
    return recorrido


def _precio_txt(v):
    v = v.strip().replace("$", "")
    if "," in v and "." not in v:
        v = v.replace(",", ".")
    return float(v)


def _escenario_txt(resto):
    partes = resto.strip().split(None, 1)
    if not partes:
        raise ValueError("Escenario vacío")
    puntos = []
    for tramo in (partes[1] if len(partes) > 1 else "").split("|"):
        if tramo.strip():
            h, p = tramo.split()
            puntos.append({"h": h, "p": _precio_txt(p)})
    return {"direccion": partes[0].upper(), "puntos": puntos}


def leer_texto_express(texto, evidencias):
    """Las líneas «CLAVE: valor» del modelo → el mismo dict que el formato JSON. Formato roto = error."""
    if not isinstance(texto, str):
        raise ValueError("Respuesta express no es texto")
    bruto = {"alternativos": [], "invalida_abajo": None, "invalida_arriba": None, "usa": [], "motivo": "",
             "principal": None, "confianza": None, "estado": None}
    pendientes = []  # los recorridos se leen al final: con INDETERMINADO se ignoran (el 3b deja los marcadores)
    for linea in texto.strip().strip("`").splitlines():
        if ":" not in linea:
            continue
        clave, resto = linea.split(":", 1)
        clave = clave.strip().upper()
        try:
            if clave == "ESTADO":
                bruto["estado"] = resto.strip().upper()
            elif clave == "CONFIANZA":
                bruto["confianza"] = resto.strip().upper()
            elif clave == "PRINCIPAL":
                pendientes.append(("principal", linea, resto))
            elif clave == "ALTERNATIVO":
                if resto.strip() not in ("", "-", "ninguno", "NINGUNO"):
                    pendientes.append(("alternativo", linea, resto))
            elif clave == "INVALIDA":
                for tramo in resto.split("|"):
                    lado, _, valor = tramo.strip().partition(" ")
                    if valor.strip().strip("<>-").strip():  # «-», «->» o vacío = sin precio
                        bruto["invalida_" + lado.lower()] = _precio_txt(valor)
            elif clave == "USA":
                bruto["usa"] = [u.strip() for u in resto.split(";") if u.strip()]
            elif clave == "MOTIVO":
                bruto["motivo"] = resto.strip()
        except ValueError as e:
            raise ValueError(f"Línea express mal formada: {linea[:80]}") from e
    if bruto["estado"] != "INDETERMINADO":
        for tipo, linea, resto in pendientes:
            try:
                esc = _escenario_txt(resto)
            except ValueError as e:
                raise ValueError(f"Línea express mal formada: {linea[:80]}") from e
            if tipo == "principal":
                bruto["principal"] = esc
            else:
                bruto["alternativos"].append(esc)
        if bruto["principal"] is None:
            raise ValueError("Falta la línea PRINCIPAL")
    return bruto


def _norm(x):
    return " ".join(re.sub(r"[_\-]", " ", str(x).lower()).split())


def citadas(usa, evidencias):
    """Evidencia citada → nombres recibidos. Admite el nombre sin el marco («macd» → «macd 1D») o con agregados
    («curva_5min» → «curva»); lo que no corresponde a ninguna evidencia recibida se descarta."""
    salida = []
    for u in usa:
        n = _norm(u)
        for e in evidencias:
            m = _norm(e)
            if n and (m == n or m.startswith(n + " ") or n.startswith(m + " ")) and e not in salida:
                salida.append(e)
    return salida


def proyeccion_express(entrada, chat, formato="texto"):
    """Una consulta → el contrato vigente de N2 para COMPRA y para VENTA (objetivo = extremo del recorrido)."""
    corte = _fecha(entrada["corte"])
    ultimo = entrada["ultimo"]["precio"]
    texto, evidencias = entrada_express(entrada)
    sistema = sistema_express((entrada.get("reglas") or []) + (entrada.get("instrucciones") or []), formato)
    if formato == "texto":  # sin gramática: en la PC del titular el esquema JSON sumaba 16 a 74 s
        crudo, meta = chat(entrada["config"], sistema, texto, None)
        bruto = leer_texto_express(crudo, evidencias)
    else:
        bruto, meta = chat(entrada["config"], sistema, texto, esquema_express(evidencias))
    if not isinstance(bruto, dict) or bruto.get("estado") not in ("COMPLETO", "PARCIAL", "INDETERMINADO"):
        raise ValueError("Contrato express inválido")
    motivo = str(bruto.get("motivo") or "").strip()
    usa = citadas(bruto.get("usa") or [], evidencias)
    if bruto["estado"] != "INDETERMINADO" and (not motivo or not usa):
        raise ValueError("Proyección sin motivo o sin evidencia citada")
    invalidacion = []
    for campo, texto_inv in (("invalida_abajo", "Cae debajo de"), ("invalida_arriba", "Supera")):
        valor = bruto.get(campo)
        if isinstance(valor, (int, float)) and not isinstance(valor, bool):
            invalidacion.append(f"{texto_inv} {valor:.2f}")
    escenarios = []
    if bruto["estado"] != "INDETERMINADO":
        alternativos = bruto.get("alternativos") or []
        if not isinstance(alternativos, list):
            raise ValueError("Alternativos inválidos")
        pares = [("principal", bruto.get("principal"))] + [
            ("alternativo" + (f"_{i + 1}" if i else ""), a) for i, a in enumerate(alternativos)]
        for ident, esc in pares:
            if esc is None:
                raise ValueError("Falta el escenario principal")
            escenarios.append({"id": ident, "principal": ident == "principal", "direccion": esc.get("direccion"),
                               "recorrido_temporal": _recorrido_express(esc, corte, ultimo),
                               "incertidumbre": f"Confianza {str(bruto.get('confianza') or 'BAJA').lower()}",
                               "fundamentos": [motivo] + [f"evidencia: {u}" for u in usa],
                               "invalidacion": invalidacion if ident == "principal" else [],
                               "referencias_evidencia": [{"tecnica": t["tecnica"], "marco": t["marco"]}
                                                         for t in entrada["tecnicas"]]})
    resultados = {}
    for intencion, elegir in (("COMPRA", min), ("VENTA", max)):
        salida = {"estado": bruto["estado"], "motivo": motivo or None, "intencion": intencion,
                  "horizonte": entrada["horizonte"], "escenarios": deepcopy(escenarios), "ollama": meta}
        for esc in salida["escenarios"]:
            esc["objetivo_precio"] = esc["momento_objetivo"] = None
            if bruto["estado"] == "COMPLETO":
                p = elegir(esc["recorrido_temporal"], key=lambda x: x["precio"])
                esc["objetivo_precio"], esc["momento_objetivo"] = p["precio"], p["hora"]
        error = contrato.validar_salida(salida, {**entrada, "intencion": intencion})
        if error:
            raise ValueError(error)
        resultados[intencion] = salida
    return resultados


def propuesta_python(entrada):
    """Nivel 3 sin IA: el proponente mecánico de Broker, con las reglas de la estrategia (decisión 120)."""
    from backend.nivel3 import proponente, proponente_python
    escenario = proponente.principal(entrada["proyeccion"])
    return proponente_python.proponer({**entrada, "salida_prevista": proponente.salida_prevista(escenario)})


# Análisis de noticias express (I-068, laboratorio). Medición 06 en la PC del titular: el análisis por empresa
# leía ~5.200 tokens (70 s, porque la lectura en esa placa va a ~75–125 tokens/s) y escribía ~450 (JSON con
# sangría y la lista completa de IDs). Aquí: un hecho por línea con su impacto, descripciones repetidas
# referidas al primero, y respuesta en líneas de texto. Mismo contrato de salida que `analizar_contexto`.
PROMPT_NOTICIAS_EXPRESS = """Interpretá SOLO el contexto noticioso recibido para el ámbito indicado (empresa o rubro).
No recomiendes operaciones ni proyectes precios. Separá el hecho confirmado del rumor y del impacto estimado.
Un rubro favorable puede tener una empresa desfavorecida: no extrapoles. Si faltan hechos o el impacto se
desconoce, INCIERTO (no NEUTRAL). No inventes fuentes, cifras, vigencias ni probabilidades.
Respondé SOLO estas 7 líneas, reemplazando cada <…> por tu valor (sin los signos < >):
SIGNO: <FAVORABLE|DESFAVORABLE|NEUTRAL|MIXTO|INCIERTO>
INTENSIDAD: <BAJA|MEDIA|ALTA|DESCONOCIDA>
CONFIANZA: <BAJA|MEDIA|ALTA|DESCONOCIDA>
HORIZONTE: <pocas palabras>
HECHOS: <hasta 5 IDs de los hechos que más pesan, separados por ;>
LIMITACIONES: <hasta 2, separadas por ;>
EXPLICACION: <hasta 2 frases>"""


def texto_noticias(ambito, clave, contexto):
    impactos = {}
    for i in contexto.get("impactos_estimados") or []:
        impactos.setdefault(i.get("hecho"), []).append(
            f"{i.get('sobre')}: {i.get('direccion')} {i.get('intensidad')}, {i.get('duracion')}")
    lineas = [f"Ámbito: {ambito} {clave} · cobertura {contexto.get('cobertura')}"]
    rel = [f"{e.get('nombre')} ({e.get('tipo')})" for e in contexto.get("entidades_relacionadas") or []]
    if rel:
        lineas.append("Relacionadas: " + "; ".join(rel))
    vistas = {}
    lineas.append("Hechos (id | fecha | confirmación | alcance | impacto estimado | descripción):")
    for h in contexto.get("hechos") or []:
        desc = str(h.get("descripcion") or "")
        titulo, _, cuerpo = desc.partition(" — ")
        cuerpo = cuerpo or titulo
        if cuerpo in vistas:
            desc = (titulo + " — " if titulo != cuerpo else "") + f"(misma descripción que {vistas[cuerpo]})"
        else:
            vistas[cuerpo] = h.get("id")
        lineas.append(" | ".join(str(x) for x in (h.get("id"), h.get("fecha_hecho"), h.get("confirmacion"),
                                                  h.get("alcance"), "; ".join(impactos.get(h.get("id"), [])) or "-",
                                                  desc)))
    for lim in contexto.get("limitaciones") or []:
        lineas.append("Limitación: " + str(lim))
    return "\n".join(lineas)


def analizar_contexto_express(config, ambito, clave, contexto, chat):
    ids = [h["id"] for h in contexto.get("hechos", [])]
    limitaciones = list(contexto.get("limitaciones") or [])
    if not ids:
        return {"signo": "INCIERTO", "intensidad": "DESCONOCIDA", "confianza": "DESCONOCIDA",
                "horizonte": "DESCONOCIDO", "explicacion": "No hay evidencia noticiosa.",
                "hechos": [], "limitaciones": limitaciones}, None
    crudo, meta = chat(config, PROMPT_NOTICIAS_EXPRESS, texto_noticias(ambito, clave, contexto), None)
    if not isinstance(crudo, str):
        raise ValueError("Respuesta de noticias no es texto")
    campos = {}
    for linea in crudo.strip().strip("`").splitlines():
        clave_l, sep, resto = linea.partition(":")
        if sep:
            campos[clave_l.strip().upper()] = resto.strip()
    salida = {"signo": campos.get("SIGNO", "").upper(), "intensidad": campos.get("INTENSIDAD", "").upper(),
              "confianza": campos.get("CONFIANZA", "").upper(), "horizonte": campos.get("HORIZONTE", ""),
              "explicacion": campos.get("EXPLICACION") or campos.get("EXPLICACIÓN", ""),
              "hechos": [x.strip() for x in campos.get("HECHOS", "").split(";") if x.strip().strip("-<>")],
              "limitaciones": [x.strip() for x in campos.get("LIMITACIONES", "").split(";") if x.strip().strip("-<>")]}
    for k in ("signo", "intensidad", "confianza"):
        if salida[k] not in ESQUEMA_NOTICIAS["properties"][k]["enum"]:
            raise ValueError(f"Valor no admitido: {k}")
    for k in ("horizonte", "explicacion"):
        if not salida[k]:
            raise ValueError(f"Campo no válido: {k}")
    if not set(salida["hechos"]) <= set(ids) or (salida["signo"] != "INCIERTO" and not salida["hechos"]):
        raise ValueError("La interpretación no referencia evidencia existente")
    salida["limitaciones"] = list(dict.fromkeys(limitaciones + salida["limitaciones"]))
    return salida, meta


# Nivel 3 express CON IA (21/12/2026). El titular: la IA es el motor interpretador y se queda; un Python que la
# reemplace solo vale si iguala o mejora su calidad. Por eso el flujo express consulta al modelo también en el
# nivel 3, con las mismas reglas que el prompt vigente, entrada en texto y respuesta en líneas. La validación es
# la del motor (`proponente.validar` / `validar_revision`). `propuesta_python` queda solo para comparar.
_LINEAS_N3 = """Respondé SOLO estas 6 líneas, reemplazando cada <…> por tu valor (sin los signos < >):
ACCION: <{acciones}>
MODALIDAD: <INMEDIATA|PROGRAMADA|->
PRECIO: <precio en pesos o ->
CANTIDAD: <entero: 1 o más con COMPRAR, VENDER o MODIFICAR; 0 con ESPERAR, MANTENER o CANCELAR>
LOTE: <id del lote o ->
MOTIVO: <una frase corta con los precios en pesos>"""

SISTEMA_N3_EXPRESS = """Decidís qué hacer en este corte con UNA acción argentina y UNA intención, usando la proyección
del nivel 2. Python controla después saldo, costos, cantidades y límites, y puede vetar.
- Precios en PESOS, misma escala que el último precio.
- COMPRA: COMPRAR o ESPERAR. minimo_previsto es el precio MÁS BAJO esperado hasta el cierre: el mejor precio para
  comprar, no una meta de suba. Si el último precio ≤ minimo_previsto: INMEDIATA al último precio. Si es mayor:
  PROGRAMADA con precio minimo_previsto (o ESPERAR). La ganancia sale de la suba DESPUÉS del mínimo: si el
  recorrido no sube por encima del precio de compra, ESPERAR. Si ya hay una compra pendiente, ESPERAR.
- VENTA: VENDER o ESPERAR. maximo_previsto es el precio MÁS ALTO esperado hasta el cierre: el mejor precio para
  vender. Si el último precio ≥ maximo_previsto: INMEDIATA al último precio. Si es menor, todavía NO llegó:
  PROGRAMADA con precio maximo_previsto (o ESPERAR), aunque falte poco. Indicá uno de los lotes recibidos y su cantidad.
- Cantidad: entero mayor que cero para COMPRAR o VENDER. Saldo, costos y límites de cantidad los controla Python.
- ESPERAR va con MODALIDAD -, PRECIO -, CANTIDAD 0 y LOTE -. ESPERAR también es una decisión válida y fundada.
- Usá solo los datos recibidos. No inventes indicadores, precios ni horarios.
""" + _LINEAS_N3.format(acciones="COMPRAR|VENDER|ESPERAR")

SISTEMA_N3_REVISION_EXPRESS = """Hay una orden PENDIENTE de esta acción enviada en un corte anterior. Con la proyección nueva
del nivel 2 decidís qué hacer con ella. Python controla después saldo, costos, cantidades y límites.
- Precios en PESOS, misma escala que el último precio.
- MANTENER: la orden sigue conveniente a su precio (MODALIDAD -, PRECIO -, CANTIDAD 0, LOTE -).
- MODIFICAR: la proyección nueva justifica otro precio límite o pasar a inmediata; cantidad como máximo la
  pendiente. Compra: precio en minimo_previsto (INMEDIATA si el último ya está en ese mínimo o debajo). Venta:
  precio en maximo_previsto (INMEDIATA solo si el último precio ≥ maximo_previsto).
- CANCELAR: la oportunidad ya no existe (MODALIDAD -, PRECIO -, CANTIDAD 0, LOTE -).
- Si el precio nuevo es prácticamente el mismo, MANTENER. Usá solo los datos recibidos.
""" + _LINEAS_N3.format(acciones="MANTENER|MODIFICAR|CANCELAR")


def _reglas_n3(estrategia):
    n3e = (estrategia or {}).get("nivel_3") or {}
    reglas = [r.get("descripcion") for r in (n3e.get("reglas") or []) + (n3e.get("gestion_posiciones") or [])
              if r.get("descripcion")] + [i for i in n3e.get("instrucciones_ollama") or [] if i]
    return "\nReglas de la estrategia vigente:\n" + "\n".join("- " + r for r in reglas) if reglas else ""


def _p2(v):
    return "-" if v is None else f"{v:.2f}"


def texto_n3(entrada):
    """La misma información que la consulta vigente del nivel 3 (sin datos de dinero, decisión 89), en texto."""
    from backend.nivel3 import proponente as n3
    consulta = n3._consulta_revision(entrada) if entrada.get("revision") else n3._consulta(entrada)
    lineas = [f"{consulta['instrumento']} · corte {str(consulta['corte'])[11:16]} · intención {consulta['intencion']}"
              f" · último {consulta['ultimo_precio']:.2f}"]
    for e in consulta["proyeccion_nivel_2"]:
        nombre = "minimo_previsto" if consulta["intencion"] == "COMPRA" else "maximo_previsto"
        puntos = " → ".join(f"{str(p['hora'])[11:16]} {p['precio']:.2f}" for p in e["recorrido_temporal"]
                            if p.get("precio") is not None)
        extremo = e.get(nombre)
        lineas.append(f"Escenario {'principal' if e.get('principal') else e.get('id')} {e.get('direccion')}: {puntos}"
                      f" | {nombre} {_p2(extremo)}"
                      f" ({str(e.get('momento_' + nombre) or '-')[11:16] or '-'})")
        if nombre == "maximo_previsto" and e.get("principal") and extremo is not None:
            # el 8b daba por alcanzado un máximo todavía lejano (15 de 15 casos): la comparación va hecha
            ultimo = consulta["ultimo_precio"]
            lineas.append(f"Comparación: último {ultimo:.2f} " + (
                f"≥ maximo_previsto {extremo:.2f}: ya llegó" if ultimo >= extremo else
                f"< maximo_previsto {extremo:.2f}: todavía NO llegó"))
    for x in consulta["lotes"]:
        lineas.append(f"Lote {x['lote']}: cantidad {x['cantidad']}, costo por unidad {x['costo_por_unidad']:.2f}")
    for o in consulta["ordenes_pendientes"]:
        lineas.append(f"Orden pendiente: {o['lado']} {o['tipo']} cantidad {o['cantidad']} límite "
                      f"{_p2(o['limite'])}")
    if consulta.get("orden_pendiente"):
        o = consulta["orden_pendiente"]
        lineas.append(f"ORDEN EN REVISIÓN: {o['lado']} {o['tipo']} cantidad pendiente {o['cantidad_pendiente']} límite "
                      f"{_p2(o['limite'])} enviada {str(o.get('enviada'))[11:16]}")
    return "\n".join(lineas)


def leer_texto_n3(texto):
    if not isinstance(texto, str):
        raise ValueError("Respuesta N3 no es texto")
    campos = {}
    for linea in texto.strip().strip("`").splitlines():
        clave, sep, resto = linea.partition(":")
        if sep:
            campos[clave.strip().upper()] = resto.strip()

    def vacio(v):
        return not (v or "").strip().strip("<>-").strip()
    try:
        precio = None if vacio(campos.get("PRECIO")) else _precio_txt(campos["PRECIO"])
        cantidad = 0 if vacio(campos.get("CANTIDAD")) else int(campos["CANTIDAD"].split()[0])
    except (ValueError, KeyError) as e:
        raise ValueError("Respuesta N3 mal formada") from e
    lote = None if vacio(campos.get("LOTE")) else campos["LOTE"].split()[0]
    return {"accion": (campos.get("ACCION") or campos.get("ACCIÓN") or "").upper(),
            "modalidad": None if vacio(campos.get("MODALIDAD")) else campos["MODALIDAD"].upper(),
            "precio": precio, "cantidad": cantidad, "lote": lote,
            "motivo": campos.get("MOTIVO", ""), "fundamentos": []}


def propuesta_ia_express(entrada, chat):
    """Nivel 3 con IA: mismas reglas y mismas validaciones del motor; cambia solo el formato de ida y vuelta."""
    from backend.nivel3 import proponente as n3
    escenario = n3.principal(entrada["proyeccion"])
    entrada = {**entrada, "salida_prevista": n3.salida_prevista(escenario)}
    if escenario is None or escenario.get("objetivo_precio") is None or entrada["ultimo"] is None:
        # igual que el motor: no se pregunta lo que el nivel 2 no entregó
        return {"evaluable": False, "motivo": "El nivel 2 no entregó un objetivo de precio."}
    sistema = (SISTEMA_N3_REVISION_EXPRESS if entrada.get("revision") else SISTEMA_N3_EXPRESS) + _reglas_n3(entrada.get("estrategia"))
    crudo, meta = chat(entrada["config"], sistema, texto_n3(entrada), None)
    salida = leer_texto_n3(crudo)
    if entrada.get("revision"):
        return {**n3.validar_revision(salida, entrada), "ollama": meta}
    return {**n3.validar(salida, entrada), "ollama": meta}
