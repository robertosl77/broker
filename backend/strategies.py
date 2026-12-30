"""Estrategias y sus vigencias (I-039, decisión 59).

Una sola estrategia vigente por cuenta, que elige cada una (decisión 168). Cambiarla cierra la anterior y abre la nueva
con su fecha de inicio; el historial se conserva. Quien no eligió sigue con la que regía para todas. Cada ciclo consulta la vigente una sola vez al comenzar, por lo
que un cambio nunca afecta a un ciclo ya iniciado. Cada autor tiene su template en docs/estrategias."""

import json
import time
from pathlib import Path

import sqlalchemy as sa

from .settings import DE_LA_ESTRATEGIA
from .store import account_settings, strategy_terms, transaction

CARPETA = Path(__file__).resolve().parents[1] / "docs" / "estrategias"
POR_DEFECTO = "murphy"  # se usa mientras nadie haya elegido otra
# Plazos (decisión 127): cada estrategia declara en `configuracion.plazos` para cuáles sirve y para cuál se recomienda.
# La versión 1 solo opera en el día; los demás se muestran y se habilitan en la versión 2, salvo que la estrategia declare
# `operativo` en ese plazo: Connors decide en el día pero espera el rebote los días que haga falta (decisión 130).
PLAZOS = {"INTRADIA": "Intradiaria", "CORTO": "Corto plazo", "MEDIANO": "Mediano plazo", "LARGO": "Largo plazo"}
PLAZOS_OPERATIVOS = ("INTRADIA",)


def _plazos(estrategia):
    declarados = (estrategia.get("configuracion") or {}).get("plazos") or [{"id": "INTRADIA"}]
    return [{"id": p["id"], "nombre": PLAZOS[p["id"]], "recomendado": p.get("ajuste") == "RECOMENDADO",
             "motivo": p.get("motivo"), "disponible": p["id"] in PLAZOS_OPERATIVOS or p.get("operativo") is True} for p in declarados]


def available():
    """Estrategias con template en la carpeta (el template vacío no es una estrategia)."""
    out = []
    for f in sorted(CARPETA.glob("*.json")):
        if f.stem.startswith("template"):
            continue
        estrategia = json.loads(f.read_text(encoding="utf-8"))
        ident = estrategia.get("identificacion") or {}
        out.append({"id": f.stem, "nombre": ident.get("nombre"), "autor": ident.get("autor"),
                    "version": ident.get("version"), "estado": ident.get("estado"), "plazos": _plazos(estrategia),
                    "frecuencias": (estrategia.get("configuracion") or {}).get("frecuencias"),  # decisión 261
                    "tecnicas": [t["id"] for t in (estrategia.get("nivel_1") or {}).get("tecnicas") or []]})
    return out


def load(strategy_id=POR_DEFECTO):
    if strategy_id not in {s["id"] for s in available()}:
        raise ValueError("Estrategia inexistente.")
    return json.loads((CARPETA / f"{strategy_id}.json").read_text(encoding="utf-8"))


def current_term(c, account=None, at_ms=None):
    at_ms = at_ms if at_ms is not None else time.time_ns() // 1_000_000
    return c.execute(sa.select(strategy_terms).where(
        strategy_terms.c.start_at <= at_ms,
        sa.or_(strategy_terms.c.end_at.is_(None), strategy_terms.c.end_at > at_ms),
        sa.or_(strategy_terms.c.account_id.is_(None), strategy_terms.c.account_id == account),
    ).order_by(strategy_terms.c.account_id.is_(None), strategy_terms.c.start_at.desc(), strategy_terms.c.id.desc())).mappings().first()


def active(c, account=None, at_ms=None):
    term = current_term(c, account, at_ms)
    return load(term["strategy_id"] if term else POR_DEFECTO)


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
        if term and term["account_id"]:  # la de todas sigue abierta para las demás
            c.execute(strategy_terms.update().where(strategy_terms.c.id == term["id"]).values(end_at=now))
        c.execute(strategy_terms.insert().values(strategy_id=strategy_id, version=meta["version"], horizon=horizon,
                                                 start_at=now, end_at=None, changed_by=account, account_id=account))
        # decisión 265: con el autor cambia la frecuencia; lo que se hubiera puesto a mano era para el anterior
        c.execute(account_settings.delete().where(account_settings.c.account_id == account, account_settings.c.key.in_(DE_LA_ESTRATEGIA)))
    return meta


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
                   "decide": reglas[ritmo.CLAVE], "fulfil": reglas[ritmo.CLAVE_ORDENES]},
        "history": _historial(c, account),
    }


def label(strategy):
    ident = strategy.get("identificacion") or {}
    return ident.get("id") or ident.get("nombre"), ident.get("version")
