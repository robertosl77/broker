"""Ollama express en el nivel 2 (decisión 155, #55): el mismo modelo local que `ollama`, con una consulta corta por empresa.

El modelo escribe pocas líneas de texto en lugar de un JSON largo (en la PC del titular: 13 s por empresa contra 153 s). Devuelve
un solo recorrido hasta el cierre; Python lo lee, lo valida, arma el contrato de siempre y toma de ahí el mínimo (COMPRA) y el
máximo (VENTA). Por eso la compra y la venta de una empresa en un corte comparten una única consulta.

No lee noticias: el grafo completo de una empresa tarda más en leerse que todo el resto del análisis (I-068)."""

import re
import threading
from collections import OrderedDict
from copy import deepcopy
from datetime import datetime
from math import isfinite

from ..simulation_inputs import CIERRE, HORA_CIERRE

NOMBRE, VERSION = "ollama_express", "1"

REGLAS = """Proyectás el precio de UNA acción argentina desde el corte hasta el cierre ([CIERRE], Buenos Aires).
Recibís técnicas ya calculadas por Python y la curva de 5 minutos.
- Precios en PESOS, misma escala que el último precio.
- Recorrido principal: dirección y como máximo 5 puntos FUTUROS (HH:MM después del corte y hasta [CIERRE], precio),
  en orden: SOLO los giros (cada mínimo y máximo que esperás), no una grilla de horarios. No repitas el corte.
  Python toma de esos puntos el mejor precio de compra (mínimo) y de venta (máximo): ponelos donde los esperás.
- Alternativo: otro recorrido solo si la evidencia lo sustenta; normalmente ninguno.
- Estado: COMPLETO si proyectás un recorrido (aunque sea con dudas: la duda va en CONFIANZA BAJA).
  INDETERMINADO si la evidencia no alcanza para proyectar ningún recorrido (regla de la estrategia: sin
  objetivo defendible, INDETERMINADO; nunca inventes un precio).
- Invalida: precio que, si se cruza hacia abajo o hacia arriba, invalida el principal (- si no hay).
- Usa: la evidencia en la que te apoyaste, con los nombres recibidos. Motivo: una frase de hasta 20 palabras.
- No inventes datos, horarios ni probabilidades. No des órdenes de compra o venta.""".replace("[CIERRE]", HORA_CIERRE)

SISTEMA = REGLAS + """
Respondé SOLO estas 7 líneas, reemplazando cada <…> por tu valor (sin los signos < >):
ESTADO: <COMPLETO|INDETERMINADO>
CONFIANZA: <ALTA|MEDIA|BAJA>
PRINCIPAL: <ALCISTA|BAJISTA|NEUTRA> <HH:MM> <precio> | <HH:MM> <precio>
ALTERNATIVO: <- si no hay; si hay, igual que PRINCIPAL>
INVALIDA: abajo <precio o -> | arriba <precio o ->
USA: <nombres de la evidencia recibida, separados por ;>
MOTIVO: <una frase>"""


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


def entrada_texto(entrada):
    """Lo que lee el modelo y la lista de evidencias que puede citar. Precios en pesos."""
    from . import elder
    from .interprete import resultado_a_pesos
    es_elder = elder.es_elder(entrada)
    tecnicas = elder.tecnicas_proyeccion(entrada) if es_elder else entrada["tecnicas"]
    lineas = [f"{entrada['instrumento']['simbolo']} · corte {entrada['corte'][11:16]} · último {entrada['ultimo']['precio'] / 100:.2f}", "Técnicas:"]
    evidencias = []
    for t in tecnicas:
        clave = f"{t['tecnica']} {t['marco']}"
        evidencias.append(clave)
        lineas.append(f"- {clave}: {_plano(_aclarar(t['tecnica'], resultado_a_pesos(t['tecnica'], t['resultado'], elder=es_elder)))}")
    barras = (((entrada.get("datos") or {}).get("intradiaria") or {}).get("barras") or [])[-36:]
    if barras:
        evidencias.append("curva")
        lineas.append(f"Curva 5 min desde {barras[0]['t'][11:16]}: " + " ".join(str(round(b["c"] / 100, 2)) for b in barras))
    lineas.append("Evidencia disponible para USA: " + "; ".join(evidencias))
    return "\n".join(lineas), evidencias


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


def leer(texto):
    """Las líneas «CLAVE: valor» del modelo ya separadas. Formato roto = error."""
    if not isinstance(texto, str):
        raise ValueError("Respuesta express no es texto")  # noqa: TRY004 — el corte trata igual toda respuesta inválida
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


def _recorrido(esc, corte, ultimo):
    """El recorrido en centavos, desde el corte. Un punto en la hora del corte o después del cierre no es una proyección de esta
    rueda: se descarta y se informa cuántos fueron. Horas desordenadas o precios de otra escala son una respuesta inválida (I-040)."""
    if esc["direccion"] not in ("ALCISTA", "BAJISTA", "NEUTRA"):
        raise ValueError(f"Dirección no admitida: {esc['direccion'][:20]}")
    recorrido, anterior, descartados = [{"hora": corte.isoformat(), "precio": ultimo, "tipo": "CORTE"}], None, 0
    for p in esc["puntos"]:
        if not re.fullmatch(r"[0-2][0-9]:[0-5][0-9]", p["h"]) or p["h"] > "23:59" or not isfinite(p["p"]):
            raise ValueError("Hora o precio del recorrido mal escritos")
        hora = corte.replace(hour=int(p["h"][:2]), minute=int(p["h"][3:]), second=0, microsecond=0)
        if anterior and hora <= anterior:
            raise ValueError("El recorrido no está en orden de hora")
        anterior = hora
        precio = round(p["p"] * 100)
        if not ultimo / 2 <= precio <= ultimo * 2:
            raise ValueError("Precio fuera de escala: posible confusión de unidades")
        if hora <= corte or hora.hour * 60 + hora.minute > CIERRE:
            descartados += 1
            continue
        recorrido.append({"hora": hora.isoformat(), "precio": precio, "tipo": "PUNTO"})
    if len(recorrido) < 2:
        raise ValueError("El recorrido no tiene ningún punto entre el corte y el cierre")
    return recorrido, descartados


def _armar(bruto, evidencias, entrada):
    """Lo que escribió el modelo → {COMPRA, VENTA} con el contrato del nivel 2."""
    corte, ultimo = datetime.fromisoformat(entrada["corte"]), entrada["ultimo"]["precio"]
    if bruto["estado"] not in ("COMPLETO", "INDETERMINADO"):
        raise ValueError("Falta el estado de la proyección o no es válido")
    motivo, escenarios = bruto["motivo"].strip(), []
    if not motivo:
        raise ValueError("Proyección sin motivo")
    if bruto["estado"] == "COMPLETO":
        usa = citadas(bruto["usa"], evidencias)
        apoyo = "Se apoyó en: " + ", ".join(usa) + "." if usa else "El modelo no citó ninguna técnica de las recibidas."
        # precio debajo del cual la proyección deja de valer; solo sirve como stop si está debajo del precio actual
        abajo = bruto["invalida_abajo"] and round(bruto["invalida_abajo"] * 100)
        invalidacion = [f"{texto} {bruto[k]:.2f}" for k, texto in (("invalida_abajo", "Cae debajo de"), ("invalida_arriba", "Supera")) if bruto[k]]
        for i, esc in enumerate([bruto["principal"], *bruto["alternativos"]]):
            recorrido, descartados = _recorrido(esc, corte, ultimo)
            nota = f" Broker descartó {descartados} punto(s) fuera de la rueda." if descartados else ""
            escenarios.append({"id": "principal" if i == 0 else f"alternativo_{i}", "principal": i == 0, "direccion": esc["direccion"],
                               "recorrido_temporal": recorrido, "incertidumbre": f"Confianza {(bruto['confianza'] or 'baja').lower()}.{nota}",
                               "fundamentos": [motivo, apoyo], "invalidacion": invalidacion if i == 0 else [],
                               "referencias_evidencia": [{"tecnica": t["tecnica"], "marco": t["marco"]} for t in entrada["tecnicas"]],
                               **({"precio_invalidacion": abajo} if i == 0 and abajo and abajo < ultimo else {})})
    salidas = {}
    for intencion, extremo in (("COMPRA", min), ("VENTA", max)):
        propios = deepcopy(escenarios)
        for e in propios:
            p = extremo(e["recorrido_temporal"], key=lambda x: x["precio"])
            e["objetivo_precio"], e["momento_objetivo"] = p["precio"], p["hora"]
        salidas[intencion] = {"estado": bruto["estado"], "motivo": motivo, "intencion": intencion, "horizonte": entrada["horizonte"], "escenarios": propios}
    return salidas


# la compra y la venta de una empresa en un corte leen exactamente lo mismo: se consulta una vez y se guarda un rato
_HECHAS, _CANDADO, _MAXIMO = OrderedDict(), threading.Lock(), 64


def interpretar(entrada, *, chat=None):
    from . import elder
    es_elder = elder.es_elder(entrada)
    if es_elder:
        previo = elder.interpretar(entrada, proyectar=False)
        if not previo["escenarios"]:
            return previo
    if chat is None:
        from .. import ollama_cliente
        chat = ollama_cliente.chat
    if (entrada.get("ultimo") or {}).get("precio") is None or not entrada["tecnicas"]:
        return {"estado": "INDETERMINADO", "motivo": "No hay precio o técnicas válidas que interpretar.",
                "intencion": entrada["intencion"], "horizonte": entrada["horizonte"], "escenarios": []}
    reglas = [r for r in [*(entrada.get("reglas") or []), *(entrada.get("instrucciones") or [])] if r]
    sistema = SISTEMA + ("\nReglas de la estrategia vigente:\n" + "\n".join("- " + r for r in reglas) if reglas else "")
    if es_elder:
        sistema += "\nElder: Python calcula las tres pantallas; respondé solo el pronóstico, no decidas ni modifiques las señales operativas. K/D y %R conservan escala; Fuerza está etiquetada aparte."
    texto, evidencias = entrada_texto(entrada)
    config = entrada["config"]
    clave = (config.get("ollama.url"), config.get("ollama.modelo"), config.get("ollama.contexto"), entrada["corte"], sistema, texto)
    with _CANDADO:
        hecha = _HECHAS.get(clave)
    if hecha is None:
        crudo, meta = chat(config, sistema, texto, None)  # None: texto, sin esquema
        hecha = _armar(leer(crudo), evidencias, entrada), meta
        with _CANDADO:
            _HECHAS[clave] = hecha
            while len(_HECHAS) > _MAXIMO:
                _HECHAS.popitem(last=False)
    else:
        hecha = hecha[0], {**hecha[1], "segundos": 0, "reutilizada": True}
    resultado = {**deepcopy(hecha[0][entrada["intencion"]]), "ollama": hecha[1]}
    return elder.integrar_proyeccion_ia(entrada, resultado, NOMBRE) if es_elder else resultado
