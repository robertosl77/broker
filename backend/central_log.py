"""Log central (I-041, decisión 56): un único historial para decisiones, resultados e incidencias.

Reglas de las bases: se registran también los problemas que permiten continuar; resultado, gravedad y
seguimiento son cosas distintas; el seguimiento se cambia agregando eventos, nunca borrando la causa;
una espera deliberada no es una incidencia. La gravedad la fija la estrategia (aún sin definir): queda vacía.
"""

import time

import sqlalchemy as sa

from .store import central_log

ABIERTA, EN_REVISION, RESUELTA = "ABIERTA", "EN_REVISION", "RESUELTA"
INCIDENCIA, RESULTADO, DECISION, SEGUIMIENTO = "INCIDENCIA", "RESULTADO", "DECISION", "SEGUIMIENTO"


def record(c, account_id, *, day, mode, level, component, kind, cut=None, technique=None,
           symbol=None, result=None, code=None, reason=None, strategy=None,
           strategy_version=None, origin_id=None, detail=None, severity=None):
    """Agrega un evento y devuelve su id. Una incidencia nace ABIERTA."""
    return c.execute(
        central_log.insert().values(
            account_id=account_id, at=int(time.time() * 1000), day=day, cut=cut, mode=mode,
            level=level, component=component, technique=technique, symbol=symbol, kind=kind,
            result=result, severity=severity, followup=ABIERTA if kind == INCIDENCIA else None,
            code=code, reason=(reason or "")[:255] or None, strategy=strategy,
            strategy_version=strategy_version, origin_id=origin_id, detail=detail,
        )
    ).inserted_primary_key[0]


def _already_notified(c, account_id, day, technique, code):
    return c.scalar(sa.select(central_log.c.id).where(
        central_log.c.account_id == account_id, central_log.c.day == day,
        central_log.c.technique == technique, central_log.c.code == code,
        central_log.c.kind == INCIDENCIA).limit(1)) is not None


def record_level1(c, account_id, results, *, day, mode, cut, strategy=None, strategy_version=None):
    """Registra las respuestas del nivel 1: toda técnica deja un RESULTADO; las que no son VALIDO,
    además, una INCIDENCIA enlazada al resultado. Una técnica declarada y aún no desarrollada
    (TECNICA_NO_REGISTRADA) se avisa una sola vez por jornada. Devuelve los ids de las incidencias."""
    incidents = []
    seen = set()
    for r in results:
        if r["codigo"] == "TECNICA_NO_REGISTRADA":
            if (r["tecnica"] in seen) or _already_notified(c, account_id, day, r["tecnica"], r["codigo"]):
                continue
            seen.add(r["tecnica"])
        base = dict(day=day, mode=mode, level="1", component="nivel1", technique=r["tecnica"],
                    symbol=r["instrumento"], cut=cut, strategy=strategy,
                    strategy_version=strategy_version)
        detail = {k: r[k] for k in ("marco", "parametros", "cobertura", "resultado", "version")}
        rid = record(c, account_id, kind=RESULTADO, result=r["estado"], code=r["codigo"],
                     reason=r["motivo"], detail=detail, **base)
        if r["incidencia"]:
            incidents.append(record(c, account_id, kind=INCIDENCIA, result=r["estado"],
                                    code=r["codigo"], reason=r["motivo"], origin_id=rid,
                                    detail=detail, **base))
    return incidents


def follow(c, account_id, incident_id, followup, action):
    """Cambia el seguimiento de una incidencia agregando un evento; la causa original no se toca."""
    row = c.execute(sa.select(central_log).where(central_log.c.id == incident_id,
                    central_log.c.account_id == account_id, central_log.c.kind == INCIDENCIA)).mappings().first()
    if row is None:
        raise ValueError("Incidencia inexistente.")
    return record(c, account_id, day=row["day"], mode=row["mode"], level=row["level"],
                  component=row["component"], technique=row["technique"], symbol=row["symbol"],
                  cut=row["cut"], kind=SEGUIMIENTO, result=followup, reason=action,
                  origin_id=incident_id)


def query(c, account_id, *, day=None, level=None, component=None, kind=None, code=None,
          symbol=None, technique=None, pending=False):
    """Eventos filtrados, en orden cronológico. Cada incidencia muestra su seguimiento vigente.
    `pending=True` excluye las incidencias resueltas sin perderlas del historial."""
    q = sa.select(central_log).where(central_log.c.account_id == account_id)
    for column, value in ((central_log.c.day, day), (central_log.c.level, level),
                          (central_log.c.component, component), (central_log.c.kind, kind),
                          (central_log.c.code, code), (central_log.c.symbol, symbol),
                          (central_log.c.technique, technique)):
        if value is not None:
            q = q.where(column == value)
    rows = [dict(r) for r in c.execute(q.order_by(central_log.c.id)).mappings()]
    current = {}
    for r in c.execute(sa.select(central_log.c.origin_id, central_log.c.result).where(
            central_log.c.account_id == account_id, central_log.c.kind == SEGUIMIENTO
    ).order_by(central_log.c.id)):
        current[r.origin_id] = r.result
    for r in rows:
        if r["kind"] == INCIDENCIA:
            r["followup"] = current.get(r["id"], r["followup"])
    if pending:
        rows = [r for r in rows if not (r["kind"] == INCIDENCIA and r["followup"] == RESUELTA)]
    return rows
