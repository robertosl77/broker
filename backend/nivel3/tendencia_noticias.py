"""Tendencia de noticias de cada empresa (decisión 187, #69 y #95): qué dice la última novedad, sin consultar a ninguna IA.

Sale de lo que el grafo ya trae en campos (a quién afecta, sentido, fechas, hecho o rumor). El análisis se hace una sola vez por
versión del grafo: mientras no llega una noticia nueva, los cortes consultan la conclusión vigente. Se muestra en cada corte con
cualquier estrategia y no cambia lo que deciden. Solo la usa para decidir la que declara `exigir_noticia` (Aziz, reglas 4 y 7)."""

import contextvars
import time
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from weakref import WeakKeyDictionary

import sqlalchemy as sa

from .. import tecnica
from ..store import news_graph_versions, sim_runs

ANTIGUEDAD = timedelta(days=365)  # I-011: 12 meses de referencia, igual que noticias.py
# otros nombres con que las noticias llaman a la misma empresa; el grafo los guarda como entidades distintas (#36)
ALIAS = {"GGAL": ("Banco Galicia",)}
SIN_VALOR = ("rumor", "estimacion")  # una noticia publicada, no una versión ni un pronóstico

# Las estrategias se comparan en una base en memoria que no tiene el grafo: ahí se lee de la base de Broker (base, cuenta)
ORIGEN = contextvars.ContextVar("origen_de_las_noticias", default=None)
_ANALIZADAS = WeakKeyDictionary()  # {motor: {cuenta: (versión, grafo, {símbolo: noticias})}}


@contextmanager
def leer_de(db, account):
    token = ORIGEN.set((db, account))
    try:
        yield
    finally:
        ORIGEN.reset(token)


def _dia(texto):
    try:
        return date.fromisoformat(texto)
    except (TypeError, ValueError):
        return None


def _entidades(datos, simbolo):
    from ..empresas_sim import (
        CONOCIDAS,  # import diferido: depende de simulation, que usa este nivel
    )
    from ..news_subgraph import resolve_entities
    from .noticias import _nombre
    nombre = _nombre(simbolo)
    if nombre == simbolo and simbolo in CONOCIDAS:
        nombre = CONOCIDAS[simbolo][0]
    return {i for n in (nombre, *ALIAS.get(simbolo, ())) for i in resolve_entities(datos, simbolo, n)}


def analizar(datos, simbolo):
    """None si la empresa no está en el grafo; si está, sus noticias propias, de la más nueva a la más vieja."""
    empresa = _entidades(datos, simbolo)
    if not empresa:
        return None
    sentidos, unidas = {}, set()
    for i in datos.get("impacts") or ():
        if i["affected"] in empresa:
            unidas.add(i["event"])
            sentidos.setdefault(i["event"], set()).add(i["direction"])
    for e in datos.get("edges") or ():
        if e["from"] in empresa or e["to"] in empresa:
            unidas |= {e["from"], e["to"]}
    fuentes, salida = datos.get("sources") or [], []
    for n in datos["nodes"]:
        if n["id"] not in unidas or not (n.get("kind") == "noticia" or n.get("kind") == "contexto" and n.get("eventDate")):
            continue
        citadas = [fuentes[i] for i in n.get("sources") or () if isinstance(i, int) and i < len(fuentes)]
        # cuándo se supo: la primera publicación; si ninguna fuente la declara, el día del hecho
        fecha = min((f["publishedAt"] for f in citadas if _dia(f.get("publishedAt"))), default=None) or n.get("eventDate")
        if not _dia(fecha):
            continue
        s = sentidos.get(n["id"], set())
        salida.append({"titulo": n["label"], "fecha": fecha, "hasta": n.get("validTo"), "confirmacion": n.get("confirmation"),
                       "sentido": "negativa" if s == {"negativa"} else "positiva" if s == {"positiva"} else
                       "contradictoria" if {"positiva", "negativa"} <= s else None,
                       "sin_comprobar": bool(citadas) and all(f.get("linkCheck") == "sin_comprobar" for f in citadas)})
    return sorted(salida, key=lambda x: (x["fecha"], x["titulo"]), reverse=True)


def _version_al(c, account, corte):
    hasta = min(int(datetime.fromisoformat(corte).timestamp() * 1000), int(time.time() * 1000))
    t = news_graph_versions.c
    return c.scalar(sa.select(t.version).where(t.account_id == account, t.incorporated_at <= hasta).order_by(t.version.desc()).limit(1))


def _noticias(c, account, simbolo, corte):
    """(versión del grafo, noticias de la empresa) de lo que se sabía en ese corte."""
    version = _version_al(c, account, corte)
    if version is None:
        return None, None
    cuentas = _ANALIZADAS.setdefault(c.engine, {})
    guardada = cuentas.get(account)
    if not guardada or guardada[0] != version:
        t = news_graph_versions.c
        guardada = cuentas[account] = (version, c.scalar(sa.select(t.data).where(t.account_id == account, t.version == version)), {})
    _, datos, hechas = guardada
    if simbolo not in hechas:
        hechas[simbolo] = analizar(datos, simbolo)
    return version, hechas[simbolo]


def vigente(c, account, simbolo, corte):
    """La conclusión que rige en ese corte. Nunca lanza: si algo falla queda «sin información» y el corte sigue."""
    try:
        if origen := ORIGEN.get():
            with origen[0].connect() as otra:
                version, noticias = _noticias(otra, origen[1], simbolo, corte)
        else:
            version, noticias = _noticias(c, account, simbolo, corte)
    except Exception as e:  # noqa: BLE001 - las noticias no frenan el corte; se declara la falta
        return {"estado": "SIN_INFORMACION", "version": None, "ultima": None, "noticias": [], "error": type(e).__name__}
    if noticias is None:
        return {"estado": "SIN_INFORMACION", "version": version, "ultima": None, "noticias": []}
    hoy = date.fromisoformat(corte[:10])
    # las fechas se miran en cada corte, sin volver a analizar
    rigen = [n for n in noticias if hoy - ANTIGUEDAD <= _dia(n["fecha"]) <= hoy and not ((h := _dia(n["hasta"])) and h < hoy)]
    con_sentido = [n for n in rigen if n["sentido"]]
    ultimas = [n for n in con_sentido if n["fecha"] == con_sentido[0]["fecha"]] if con_sentido else []
    sentidos = {n["sentido"] for n in ultimas}
    estado = ("SIN_NOVEDADES" if not rigen else "INCIERTA" if not ultimas else "FAVORABLE" if sentidos == {"positiva"}
              else "DESFAVORABLE" if sentidos == {"negativa"} else "CONTRADICTORIA")
    return {"estado": estado, "version": version, "ultima": (ultimas or rigen or [None])[0], "noticias": rigen}


def _rueda_anterior(datos, corte):
    """El último día con precios antes de hoy: el lunes, la noticia del viernes o del fin de semana sigue siendo reciente."""
    hoy = date.fromisoformat(corte[:10])
    dias = [d for b in ((datos or {}).get("anual") or {}).get("barras") or () if (d := _dia(str(b.get("t"))[:10])) and d < hoy]
    return max(dias, default=hoy - timedelta(days=1))


def precios_inventados(c, mode, run_id, corte):
    """En la curva inventada ninguna noticia real puede explicar un salto. En un día real grabado, sí."""
    if mode == "real":
        return False
    run = c.execute(sa.select(sim_runs.c.replay, sim_runs.c.random_from).where(sim_runs.c.id == run_id)).first()
    return not (run and run.replay) or bool(run.random_from) and corte[:10] >= run.random_from  # decisión 209


def reciente(tendencia, datos, corte):
    """La noticia propia de la empresa que pide Aziz: publicada hoy o desde la rueda anterior, buena o mala. None si no hay."""
    desde = _rueda_anterior(datos, corte).isoformat()
    return next((n for n in tendencia["noticias"] if n["fecha"] >= desde and n["confirmacion"] not in SIN_VALOR), None)


def exigir(propuesta, tendencia, datos, corte, inventados):
    """La compra tal como estaba si hay noticia, o una espera que dice por qué."""
    if inventados:
        return {**propuesta, "motivo": propuesta["motivo"] + " Con precios inventados no se exige la noticia."}
    if n := reciente(tendencia, datos, corte):
        aviso = " (enlace sin comprobar)" if n["sin_comprobar"] else ""
        return {**propuesta, "motivo": f"{propuesta['motivo']} La mueve una noticia: «{n['titulo']}»{aviso}."}
    if tendencia["estado"] == "SIN_INFORMACION":
        falta = "Broker no tiene noticias de esta empresa"
    elif tendencia["ultima"]:
        u = tendencia["ultima"]["fecha"]
        falta = f"la última noticia que sirve es del {u[8:]}/{u[5:7]}" if tendencia["ultima"]["confirmacion"] not in SIN_VALOR else "solo hay rumores o estimaciones"
    else:
        falta = "no hay ninguna de esta empresa"
    return {"evaluable": True, "accion": "ESPERAR", "modalidad": None, "precio": None, "cantidad": 0, "lote": None, "fundamentos": [],
            "tecnica": tecnica.regla("Noticia propia de la empresa (regla 7)"),
            "motivo": f"No compra porque falta la noticia: {falta}. Aziz pide una noticia propia de la empresa, de hoy o de la rueda "
                      "anterior, que explique el movimiento (regla 7)."}
