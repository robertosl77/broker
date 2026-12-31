"""Cola persistente y perfiles públicos compartidos, sin acceso a IOL ni al motor de decisiones."""
import logging
import threading
import time
import uuid

import sqlalchemy as sa

from . import company_profiles, listas
from .store import accounts, company_graphs as graphs, company_graph_versions as versions, connect_insert, transaction

logger = logging.getLogger(__name__)
MAX_AGE = 30 * 86400  # criterio inicial, revisión futura según cambios de informes
LEASE = 15 * 60


def pedir(c, symbol, name, kind, *, force=False, now=None):
    now = int(time.time() if now is None else now)
    existing = c.execute(graphs.select().where(graphs.c.symbol == symbol)).mappings().first()
    if existing:
        if existing["status"] in ("pending", "running"):
            return False
        if not force and existing["updated_at"] is not None and now - existing["updated_at"] < MAX_AGE:
            return False
        return bool(c.execute(graphs.update().where(graphs.c.symbol == symbol, graphs.c.status == existing["status"])
                              .values(name=name, kind=kind, status="pending", requested_at=now, started_at=None, lease=None, detail="En espera.")).rowcount)
    return bool(c.execute(connect_insert(c)(graphs).values(symbol=symbol, name=name, kind=kind,
                status="pending", requested_at=now, detail="En espera.").on_conflict_do_nothing(index_elements=[graphs.c.symbol])).rowcount)


def catalog(c, account, mode):
    return {r["symbol"]: r for r in listas.leer(c, account, mode)}


def pedir_lista(c, *, force=False):
    """Reparación: solo listas seguidas, sin traer a las archivadas ni tocar cuentas."""
    seen = {}
    ids = list(c.scalars(sa.select(accounts.c.id)))
    for mode in ("simulation", "real"):  # ante coincidencia, identidad real preferida
        for account in ids:
            seen.update({s: r for s, r in catalog(c, account, mode).items() if mode == "real" or r["name"] != s})
    return sum(pedir(c, r["symbol"], r["name"], r["kind"], force=force) for r in seen.values())


def publico(c, symbol, now=None):
    now = int(time.time() if now is None else now)
    row = c.execute(graphs.select().where(graphs.c.symbol == symbol)).mappings().first()
    if not row:
        return {"symbol": symbol, "status": "missing", "version": 0, "updatedAt": None, "stale": False, "data": None, "detail": "Todavía no tiene grafo. Podés crearlo."}
    return {"symbol": symbol, "status": row["status"], "version": row["version"], "updatedAt": row["updated_at"],
            "stale": row["updated_at"] is not None and now - row["updated_at"] >= MAX_AGE,
            "detail": row["detail"], "data": row["data"]}


def claim(db, now=None):
    now = int(time.time() if now is None else now)
    with transaction(db) as c:
        eligible = sa.or_(graphs.c.status == "pending", sa.and_(graphs.c.status == "running", graphs.c.started_at <= now - LEASE))
        row = c.execute(graphs.select().where(eligible).order_by(graphs.c.requested_at, graphs.c.symbol).limit(1)).mappings().first()
        if not row:
            return None
        token = uuid.uuid4().hex
        if not c.execute(graphs.update().where(graphs.c.symbol == row["symbol"], eligible).values(
            status="running", started_at=now, lease=token, detail="Consultando fuentes públicas…")).rowcount:
            return None
        return {**row, "lease": token}


def process_one(db, build=None):
    """La red se consulta FUERA de una transacción y únicamente en el hilo de perfiles."""
    job = claim(db)
    if job is None:
        return False
    build = build or company_profiles.build
    data, error = None, None
    try:
        data = build(job["symbol"], job["name"], job["kind"])
        if not data.get("identityVerified") and len(data.get("edges", [])) <= 1:
            error = "Identidad sin confirmar; no se encontró un perfil suficiente."
        elif job["data"] and (not data.get("identityVerified") and job["data"].get("identityVerified") or data.get("warnings")):
            error = "Actualización incompleta; se conserva la última versión."
    except Exception as exc:
        logger.warning("Grafo empresarial %s: %s", job["symbol"], type(exc).__name__)
        error = "No se pudieron consultar las fuentes. Podés reintentar."
    with transaction(db) as c:
        cond = sa.and_(graphs.c.symbol == job["symbol"], graphs.c.lease == job["lease"])
        if error:
            c.execute(graphs.update().where(cond).values(status="error", lease=None, detail=error))
        else:
            stamp, version = int(time.time()), job["version"] + 1
            if c.execute(graphs.update().where(cond).values(status="partial", lease=None, data=data, updated_at=stamp,
                        version=version, detail=data["detail"])).rowcount:
                c.execute(versions.insert().values(symbol=job["symbol"], version=version, incorporated_at=stamp, data=data))
    return True


def mirar(db):
    """Trabajo de fondo, incluso altas/reparaciones a pedido fuera de la rueda; sin consultas si cola vacía."""
    from . import reposo

    def loop():
        while True:
            try:
                if process_one(db):
                    time.sleep(1)
                    continue
            except Exception as exc:
                logger.warning("Cola de grafos empresariales: %s", type(exc).__name__)
            reposo.dormir(15)
    thread = threading.Thread(target=loop, daemon=True, name="grafos-empresariales")
    thread.start()
    return thread


def paso(c, account, mode, now, market_clock=None):
    """Comprobación de vigencia visible, sin encolar ni analizar; reloj real para evidencia."""
    symbols = list(catalog(c, account, mode))
    rows = {r["symbol"]: r for r in c.execute(sa.select(graphs.c.symbol, graphs.c.status, graphs.c.updated_at)
            .where(graphs.c.symbol.in_(symbols))).mappings()}
    clock = market_clock or now
    due = (mode == "real" or market_clock is not None) and clock.hour * 60 + clock.minute >= 530
    missing = [s for s in symbols if s not in rows]
    pending = [s for s, x in rows.items() if x["status"] in ("pending", "running")]
    errors = [s for s, x in rows.items() if x["status"] == "error"]
    stale = [s for s, x in rows.items() if x["updated_at"] is not None and now.timestamp() - x["updated_at"] >= MAX_AGE]
    fresh = [s for s, x in rows.items() if s not in pending + errors + stale and x["updated_at"] is not None]
    status = "pending" if not due else "running" if pending else "warning" if missing or errors or stale or not symbols else "ok"
    detail = f"{len(fresh)}/{len(symbols)} perfiles iniciales vigentes (cobertura parcial, no validación económica completa)."
    for name, subset in (("Sin grafo", missing), ("En cola", pending), ("Con error", errors), ("Desactualizados", stale)):
        if subset:
            detail += f" {name}: {', '.join(sorted(subset))}."
    detail += " Verificación informativa; no modifica ni frena el análisis bursátil."
    if mode == "simulation":
        detail += " Perfiles actuales reales; no se usan como conocimiento histórico."
    return {"key": "company_graphs", "label": "Grafos de empresas", "planned": "08:50", "actual": None, "status": status,
            "detail": detail, "next": None}
