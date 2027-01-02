"""Log central (I-041, decisión 56): un único historial para decisiones, resultados e incidencias.

Reglas de las bases: se registran también los problemas que permiten continuar; resultado, gravedad y
seguimiento son cosas distintas; el seguimiento se cambia agregando eventos, nunca borrando la causa;
una espera deliberada no es una incidencia. La gravedad la fija la estrategia (aún sin definir): queda vacía.
"""

import contextvars
import json
import logging
import os
import sys
import time

import sqlalchemy as sa

from .store import central_log

console = logging.getLogger("broker.registro")
console.propagate = False
if not console.handlers:
    class _Stdout(logging.StreamHandler):
        """Escribe siempre en la salida estándar vigente (también si se redirige)."""

        @property
        def stream(self):
            return sys.stdout

        @stream.setter
        def stream(self, value):
            pass

    _handler = _Stdout()
    _handler.setFormatter(logging.Formatter("%(asctime)s %(message)s", "%H:%M:%S"))
    console.addHandler(_handler)
console.setLevel(logging.INFO)


EN_SILENCIO = contextvars.ContextVar("registro_en_silencio", default=False)  # repasar una jornada entera taparía la consola


RESUMIDA = contextvars.ContextVar("consola_resumida", default=False)  # con el reloj acelerado


def _sale_por_consola(level, kind, severity):
    """Con la simulación acelerada, un día son 42.000 líneas en medio minuto: nadie las lee y la ventana de Windows frena al motor
    (decisión 310). Salen el resumen de cada corte, las órdenes, las ejecuciones y las fallas graves. El registro guarda todo igual."""
    modo = os.getenv("BROKER_LOG_CONSOLE", "1").strip().lower()
    if EN_SILENCIO.get() or modo in ("0", "false", "no", "off"):
        return False
    return modo == "todo" or not RESUMIDA.get() or level == "5" or kind in (ORDEN, EJECUCION) or severity == "CRITICA"


def _line(r):
    """Una línea legible por evento. Solo caracteres que soporta la consola de Windows."""
    cut = (r["cut"] or "")[11:16] or "--:--"
    who = f"N{r['level']} {r['symbol'] or '-'}"
    what = " ".join(x for x in (r["kind"], r["technique"], r["result"], r["code"]) if x)
    extra = ""
    detail = r["detail"] or {}
    if r["kind"] == "RESULTADO" and r["level"] == "1" and detail.get("resultado"):
        extra = json.dumps(detail["resultado"], ensure_ascii=False, separators=(",", ":"))
    elif r["level"] == "2" and r["kind"] == "RESULTADO":
        esc = next((e for e in detail.get("escenarios", []) if e.get("principal")), None)
        extra = (f"{detail.get('intencion')} {esc['direccion']} objetivo={esc['objetivo_precio']} "
                 + " ".join(esc["fundamentos"])) if esc else str(detail.get("intencion"))
    elif r["level"] in ("3", "4") and r["kind"] == "DECISION":
        vetos = ",".join(v["codigo"] for v in detail.get("vetos", []))
        extra = (f"{detail.get('intencion')} accion={detail.get('accion')} validacion={detail.get('validacion')} "
                 f"cantidad {detail.get('cantidad_propuesta')}->{detail.get('cantidad_validada')} "
                 f"precio={detail.get('precio_limite')}" + (f" vetos={vetos}" if vetos else "")
                 + (f" nivel1={','.join(n1)}" if (n1 := (detail.get("tecnica") or {}).get("nivel1")) else ""))
    elif r["kind"] in ("ORDEN", "EJECUCION") and detail:
        extra = json.dumps(detail, ensure_ascii=False, separators=(",", ":"))
    elif r["level"] in ("3", "4", "5") and detail:
        extra = json.dumps(detail, ensure_ascii=False, separators=(",", ":"))
    text = f"[{r['mode']}] corte {cut} {who} {what}"
    if r["reason"]:
        text += f" - {r['reason']}"
    if extra:
        text += f" | {extra}"
    return text[:400]


ABIERTA, EN_REVISION, RESUELTA = "ABIERTA", "EN_REVISION", "RESUELTA"
INCIDENCIA, RESULTADO, DECISION, SEGUIMIENTO = "INCIDENCIA", "RESULTADO", "DECISION", "SEGUIMIENTO"
ORDEN, EJECUCION = "ORDEN", "EJECUCION"


_INSERTAR = central_log.insert()  # decisión 310: una sola sentencia; armarla en cada evento costaba más que guardarlo


def record(c, account_id, *, day, mode, level, component, kind, cut=None, technique=None,
           symbol=None, result=None, code=None, reason=None, strategy=None,
           strategy_version=None, origin_id=None, detail=None, severity=None):
    """Agrega un evento y devuelve su id. Una incidencia nace ABIERTA. Cada evento también sale por la
    consola del servidor, salvo que BROKER_LOG_CONSOLE valga 0; con la simulación acelerada, solo lo principal."""
    new_id = c.execute(
        _INSERTAR, {
            "account_id": account_id, "at": int(time.time() * 1000), "day": day, "cut": cut, "mode": mode,
            "level": level, "component": component, "technique": technique, "symbol": symbol, "kind": kind,
            "result": result, "severity": severity, "followup": ABIERTA if kind == INCIDENCIA else None,
            "code": code, "reason": (reason or "")[:255] or None, "strategy": strategy,
            "strategy_version": strategy_version, "origin_id": origin_id, "detail": detail,
        }
    ).inserted_primary_key[0]
    if _sale_por_consola(level, kind, severity):
        console.info(_line({"mode": mode, "cut": cut, "level": level, "symbol": symbol, "kind": kind,
                            "technique": technique, "result": result, "code": code, "reason": reason,
                            "detail": detail}))
    return new_id


def _already_notified(c, account_id, day, technique, code):
    return c.scalar(sa.select(central_log.c.id).where(
        central_log.c.account_id == account_id, central_log.c.day == day,
        central_log.c.technique == technique, central_log.c.code == code,
        central_log.c.kind == INCIDENCIA).limit(1)) is not None


def record_level1(c, account_id, results, *, day, mode, cut, strategy=None, strategy_version=None):
    """Registra las respuestas del nivel 1: toda técnica deja un RESULTADO; las que no son VALIDO,
    además, una INCIDENCIA enlazada al resultado. Una técnica declarada y aún no desarrollada
    (TECNICA_NO_REGISTRADA) se avisa una sola vez por jornada. Devuelve los ids de las incidencias."""
    if EN_SILENCIO.get():  # al repasar una jornada nadie lee el detalle de cada técnica
        return []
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
          symbol=None, technique=None, pending=False, mode=None):
    """Eventos filtrados, en orden cronológico. Cada incidencia muestra su seguimiento vigente.
    `pending=True` excluye las incidencias resueltas sin perderlas del historial."""
    q = sa.select(central_log).where(central_log.c.account_id == account_id)
    for column, value in ((central_log.c.day, day), (central_log.c.level, level),
                          (central_log.c.component, component), (central_log.c.kind, kind),
                          (central_log.c.code, code), (central_log.c.symbol, symbol),
                          (central_log.c.technique, technique), (central_log.c.mode, mode)):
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
