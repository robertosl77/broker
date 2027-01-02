"""Estrategias y sus vigencias (I-039, decisión 59).

Una sola estrategia vigente por cuenta, que elige cada una (decisión 168). Cambiarla cierra la anterior y abre la nueva
con su fecha de inicio; el historial se conserva. Quien no eligió sigue con la que regía para todas. Cada ciclo consulta la vigente una sola vez al comenzar, por lo
que un cambio nunca afecta a un ciclo ya iniciado. Cada autor tiene su template en docs/estrategias."""

import json
import os
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import sqlalchemy as sa

from . import rapido
from .settings import DE_LA_ESTRATEGIA
from .store import (
    account_settings,
    iol_accounts,
    sim_active,
    sim_cuts,
    strategy_terms,
    transaction,
)

CARPETA = Path(__file__).resolve().parents[1] / "docs" / "estrategias"
ZONA = ZoneInfo("America/Argentina/Buenos_Aires")
POR_DEFECTO = "murphy"  # se usa mientras nadie haya elegido otra
# Plazos (decisión 127): cada estrategia declara en `configuracion.plazos` para cuáles sirve y para cuál se recomienda.
# La versión 1 solo opera en el día; los demás se muestran y se habilitan en la versión 2, salvo que la estrategia declare
# `operativo` en ese plazo: Connors decide en el día pero espera el rebote los días que haga falta (decisión 130).
PLAZOS = {"INTRADIA": "Intradiaria", "CORTO": "Corto plazo", "MEDIANO": "Mediano plazo", "LARGO": "Largo plazo"}
PLAZOS_OPERATIVOS = ("INTRADIA",)


def _solo_simulacion(estrategia):
    """Decisión 285: el titular aprobó esta estrategia solo para la Simulación. En Real sigue la última que eligió para Real."""
    return (estrategia.get("configuracion") or {}).get("solo_simulacion") is True


def _plazos(estrategia):
    declarados = (estrategia.get("configuracion") or {}).get("plazos") or [{"id": "INTRADIA"}]
    return [{"id": p["id"], "nombre": PLAZOS[p["id"]], "recomendado": p.get("ajuste") == "RECOMENDADO",
             "motivo": p.get("motivo"), "disponible": p["id"] in PLAZOS_OPERATIVOS or p.get("operativo") is True} for p in declarados]


_FICHAS = {}  # {carpeta: (archivos con su fecha y tamaño, {id: texto}, lista de `available`)}


def _fichas():
    """Las fichas leídas, mientras ningún archivo de la carpeta cambie (decisión 310): en cada corte se consultan decenas de veces."""
    with os.scandir(CARPETA) as archivos:
        firma = sorted((f.name, (s := f.stat()).st_mtime_ns, s.st_size) for f in archivos if f.name.endswith(".json"))
    previas = _FICHAS.get(CARPETA)
    if previas is None or previas[0] != firma:
        textos = {n[:-5]: (CARPETA / n).read_text(encoding="utf-8") for n, _, _ in firma if not n.startswith("template")}
        previas = _FICHAS[CARPETA] = firma, textos, _disponibles(textos)
    return previas


def available():
    """Estrategias con template en la carpeta (el template vacío no es una estrategia)."""
    return [dict(x) for x in _fichas()[2]]


def _disponibles(textos):
    out = []
    for ident_archivo, texto in textos.items():
        estrategia = json.loads(texto)
        ident = estrategia.get("identificacion") or {}
        out.append({"id": ident_archivo, "nombre": ident.get("nombre"), "autor": ident.get("autor"),
                    "version": ident.get("version"), "estado": ident.get("estado"), "plazos": _plazos(estrategia),
                    "solo_simulacion": _solo_simulacion(estrategia),
                    "frecuencias": (estrategia.get("configuracion") or {}).get("frecuencias"),  # decisión 261
                    "tecnicas": [t["id"] for t in (estrategia.get("nivel_1") or {}).get("tecnicas") or []]})
    return out


def load(strategy_id=POR_DEFECTO):
    texto = _fichas()[1].get(strategy_id)
    if texto is None:
        raise ValueError("Estrategia inexistente.")
    return rapido.leer(texto)


def current_term(c, account=None, at_ms=None, real=False):
    """La vigencia de esa cuenta. `real`: la que rige en Real, que es la misma salvo que sea una estrategia solo para simular: entonces,
    la última anterior que no lo era (decisión 285)."""
    at_ms = at_ms if at_ms is not None else time.time_ns() // 1_000_000
    if real:
        solo = [s["id"] for s in available() if s["solo_simulacion"]]
        term = current_term(c, account, at_ms)
        if not term or term["strategy_id"] not in solo:
            return term
        t = strategy_terms.c
        return c.execute(sa.select(strategy_terms).where(t.start_at <= at_ms, t.strategy_id.not_in(solo), sa.or_(t.account_id.is_(None), t.account_id == account))
                         .order_by(t.account_id.is_(None), t.start_at.desc(), t.id.desc())).mappings().first()
    return c.execute(sa.select(strategy_terms).where(
        strategy_terms.c.start_at <= at_ms,
        sa.or_(strategy_terms.c.end_at.is_(None), strategy_terms.c.end_at > at_ms),
        sa.or_(strategy_terms.c.account_id.is_(None), strategy_terms.c.account_id == account),
    ).order_by(strategy_terms.c.account_id.is_(None), strategy_terms.c.start_at.desc(), strategy_terms.c.id.desc())).mappings().first()


def active(c, account=None, at_ms=None, real=False):
    term = current_term(c, account, at_ms, real)
    return load(term["strategy_id"] if term else POR_DEFECTO)


def delta_minimo(estrategia):
    """La ganancia mínima por acción que trae la propia estrategia (I-034), en centavos. None si no trae."""
    return ((estrategia.get("configuracion") or {}).get("parametros") or {}).get("delta_minimo_neto_por_unidad")


def quien_cuida(autor, vigente):
    """(estrategia, id si no es la vigente o None): lo comprado lo sigue cuidando el autor que lo compró (decisión 269). Sin autor
    conocido, o si ya no está instalado, el vigente."""
    if autor is None or autor == label(vigente)[0]:
        return vigente, None
    try:
        return load(autor), autor
    except ValueError:
        return vigente, None


def repartir(lotes, vigente):
    """[(estrategia, id si no es la vigente, sus lotes)], en el orden en que se compraron."""
    grupos = {}
    for lote in lotes:
        estrategia, otro = quien_cuida(lote.get("autor"), vigente)
        grupos.setdefault(otro, (estrategia, otro, []))[2].append(lote)
    return list(grupos.values())


def _retirar_compras(c, account, meta, cambia_real=True):
    """Al cambiar de autor se cancela lo que el anterior todavía no había comprado, en Real y en Simulación (decisión 269). Real no se
    toca si ahí sigue el mismo autor (decisión 285)."""
    from .intermediario import simulado
    real = c.scalar(sa.select(iol_accounts.c.run_id).where(iol_accounts.c.account_id == account))
    simulada = c.scalar(sa.select(sim_active.c.run_id).where(sim_active.c.account_id == account))
    for run_id in filter(None, (real if cambia_real else None, simulada)):
        # en la simulación, la hora de su último corte: es hasta donde se cumplieron las órdenes
        ultimo = c.scalar(sa.select(sa.func.max(sim_cuts.c.stamp)).where(sim_cuts.c.run_id == run_id))
        stamp = datetime.now(ZONA).strftime("%Y-%m-%d %H:%M") if run_id == real or not ultimo else ultimo
        retiradas = simulado.retirar_compras(c, account, run_id, stamp, meta["id"], f"Pasaste a {meta['autor']}: lo que no se había comprado se cancela.")
        if not retiradas or not ultimo:
            continue
        data = c.scalar(sa.select(sim_cuts.c.data).where(sim_cuts.c.run_id == run_id, sim_cuts.c.stamp == ultimo))
        liberado = sum(o["reserved"] for o in retiradas.values())  # que se vea ya, sin esperar el corte siguiente
        ordenes = [{**o, "state": "CANCELADA", "switched": True} if o.get("orderId") in retiradas else o for o in data.get("orders") or []]
        if {"reserved", "available"} <= data.keys():
            data = {**data, "reserved": max(0, data["reserved"] - liberado), "available": data["available"] + liberado}
        c.execute(sim_cuts.update().where(sim_cuts.c.run_id == run_id, sim_cuts.c.stamp == ultimo).values(data={**data, "orders": ordenes}))


def activate(db, account, strategy_id, horizon="INTRADIA"):
    """Solo para esa cuenta. Cierra la vigencia anterior y abre la nueva ahora, con su plazo."""
    meta = next((s for s in available() if s["id"] == strategy_id), None)
    if meta is None:
        raise ValueError("Estrategia inexistente.")
    if horizon not in {p["id"] for p in meta["plazos"] if p["disponible"]}:
        raise ValueError("La estrategia no opera en ese plazo, o todavía no está disponible.")
    now = time.time_ns() // 1_000_000
    with transaction(db) as c:
        term = current_term(c, account, now)
        if term and (term["strategy_id"], term["horizon"]) == (strategy_id, horizon):
            raise FileExistsError
        antes = _en_real(c, account, now)
        if term and term["account_id"]:  # la de todas sigue abierta para las demás
            c.execute(strategy_terms.update().where(strategy_terms.c.id == term["id"]).values(end_at=now))
        c.execute(strategy_terms.insert().values(strategy_id=strategy_id, version=meta["version"], horizon=horizon,
                                                 start_at=now, end_at=None, changed_by=account, account_id=account))
        solo = {s["id"] for s in available() if s["solo_simulacion"]}
        real_igual = bool(solo & {strategy_id, term and term["strategy_id"]}) and _en_real(c, account, now) == antes
        if not real_igual:  # decisión 265: con el autor cambia la frecuencia; lo que se hubiera puesto a mano era para el anterior
            c.execute(account_settings.delete().where(account_settings.c.account_id == account, account_settings.c.key.in_(DE_LA_ESTRATEGIA)))
        _retirar_compras(c, account, meta, not real_igual)
    return meta


def solo_para_simular(c, account):
    """Si la estrategia elegida rige nada más que en la Simulación."""
    return _solo_simulacion(active(c, account))


def _en_real(c, account, at_ms):
    term = current_term(c, account, at_ms, real=True)
    return term["strategy_id"] if term else POR_DEFECTO


def _historial(c, account):
    """Las vigencias de esa cuenta y, antes de su primera elección, las que regían para todas."""
    t = strategy_terms.c
    filas = [dict(r) for r in c.execute(sa.select(t.id, t.strategy_id, t.version, t.horizon, t.start_at, t.end_at, t.account_id).where(
        sa.or_(t.account_id.is_(None), t.account_id == account)).order_by(t.start_at.desc(), t.id.desc())).mappings()]
    desde = min((r["start_at"] for r in filas if r["account_id"]), default=None)
    salida = []
    for r in filas:
        propia = r.pop("account_id")
        if not propia and desde is not None:
            if r["start_at"] >= desde:
                continue
            r["end_at"] = min(r["end_at"] or desde, desde)
        salida.append(r)
    return salida


def state(c, account):
    from . import ritmo
    term, reglas = current_term(c, account), ritmo.de(c, account)
    return {
        "available": available(),
        "active": {"id": term["strategy_id"] if term else POR_DEFECTO,
                   "version": term["version"] if term else load()["identificacion"]["version"],
                   "horizon": term["horizon"] if term else "INTRADIA",
                   "since": term["start_at"] if term else None,
                   "default": term is None,
                   "decide": reglas[ritmo.CLAVE],
                   "real": _en_real(c, account, None)},  # distinta de `id` solo con una estrategia que es solo para simular
        "history": _historial(c, account),
    }


def label(strategy):
    ident = strategy.get("identificacion") or {}
    return ident.get("id") or ident.get("nombre"), ident.get("version")
