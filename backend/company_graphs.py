"""Cola persistente y perfiles públicos compartidos, sin acceso a IOL ni al motor de decisiones."""
import json
import logging
import re
import threading
import time
import uuid

import sqlalchemy as sa

from datetime import datetime

from . import company_profiles, listas
from .company_graph_quality import incomplete, improves_incomplete
from .store import accounts, company_graphs as graphs, company_graph_versions as versions, company_graph_renewals as renewals, connect_insert, transaction

logger = logging.getLogger(__name__)
MAX_AGE = 30 * 86400  # criterio inicial, revisión futura según cambios de informes
AGENDA_MINUTE = 8 * 60 + 50
LEASE = 15 * 60


def pedir(c, symbol, name, kind, *, force=False, now=None):
    now = int(time.time() if now is None else now)
    existing = c.execute(graphs.select().where(graphs.c.symbol == symbol)).mappings().first()
    if existing:
        if existing["status"] in ("pending", "running"):
            return False
        if not force and existing["status"] not in ("error", "incomplete") and existing["updated_at"] is not None and now - existing["updated_at"] < MAX_AGE:
            return False
        return bool(c.execute(graphs.update().where(graphs.c.symbol == symbol, graphs.c.status == existing["status"])
                              .values(name=name, kind=kind, status="pending", requested_at=now, started_at=None, lease=None, detail="En espera.")).rowcount)
    return bool(c.execute(connect_insert(c)(graphs).values(symbol=symbol, name=name, kind=kind,
                status="pending", requested_at=now, detail="En espera.").on_conflict_do_nothing(index_elements=[graphs.c.symbol])).rowcount)


def catalog(c, account, mode):
    """Universo de conocimiento propio de cada cuenta y modo: el archivo no elimina conocimiento."""
    return {r["symbol"]: {**r, "archived": not active}
            for active in (False, True) for r in listas.leer(c, account, mode, activas=active)}


def known_catalog(c, account, mode):
    return {s: r for s, r in catalog(c, account, mode).items() if mode == "real" or r["name"] != s}


def universo(c):
    """Única cola global por símbolo; una empresa real tiene preferencia ante coincidencias."""
    seen = {}
    ids = list(c.scalars(sa.select(accounts.c.id)))
    for mode in ("simulation", "real"):
        for account in ids:
            seen.update(known_catalog(c, account, mode))
    return seen


def pedir_lista(c, *, force=False, catalogo=None, now=None, since=None):
    """Mismo lote para reparación, agenda y acción de la cuenta. Sin consultas externas.
    since limita la agenda a un intento diario; la acción explícita permite reintentar errores.
    """
    now = int(time.time() if now is None else now)
    catalogo = universo(c) if catalogo is None else catalogo
    existing = {r["symbol"]: r for r in c.execute(sa.select(
        graphs.c.symbol, graphs.c.status, graphs.c.updated_at, graphs.c.requested_at
    ).where(graphs.c.symbol.in_(catalogo))).mappings()}
    queued = 0
    for symbol, row in catalogo.items():
        old = existing.get(symbol)
        if old:
            if old["status"] in ("pending", "running") or since is not None and old["requested_at"] >= since:
                continue
            if not force and old["status"] not in ("error", "incomplete") and old["updated_at"] is not None and now - old["updated_at"] < MAX_AGE:
                continue
        queued += pedir(c, symbol, row["name"], row["kind"], force=force or bool(old and old["status"] in ("error", "incomplete")), now=now)
    return queued


def publico(c, symbol, now=None):
    now = int(time.time() if now is None else now)
    row = c.execute(graphs.select().where(graphs.c.symbol == symbol)).mappings().first()
    if not row:
        return {"symbol": symbol, "status": "missing", "version": 0, "updatedAt": None, "stale": False, "data": None, "lastAttempt": None, "detail": "Todavía no tiene grafo. Podés crearlo."}
    return {"symbol": symbol, "status": row["status"], "version": row["version"], "updatedAt": row["updated_at"],
            "stale": row["updated_at"] is not None and now - row["updated_at"] >= MAX_AGE,
            "detail": row["detail"], "data": row["data"], "lastAttempt": row["last_attempt"]}


def neighborhood(c, symbol, node_id, allowed, *, archived=(), catalogo=None, now=None):
    """Vecindad de un salto, de las últimas versiones del conocimiento autorizado (seguimiento y archivo).
    Solo lectura local; no revela perfiles de otras cuentas, no consulta proveedores ni altera evidencia.
    """
    if symbol not in allowed:
        return None
    all_rows = c.execute(sa.select(graphs.c.symbol, graphs.c.data, graphs.c.version, graphs.c.updated_at, graphs.c.status)
                     .where(graphs.c.symbol.in_(allowed))
                     .order_by(graphs.c.symbol)).mappings().all()
    rows = [r for r in all_rows if isinstance(r["data"], dict)]
    if not any(row["symbol"] == symbol for row in rows):
        return None
    # Preferir las etiquetas del perfil abierto; reconciliar CIK/QID solo con identidad contrastada.
    rows.sort(key=lambda row: row["symbol"] != symbol)
    matches = {}
    for row in rows:
        data = row["data"]
        ids = data.get("identifiers", {})
        cik, qid = ids.get("cik"), ids.get("wikidata")
        if data.get("identityVerified") and cik and qid and re.fullmatch(r"\d{10}", cik) and re.fullmatch(r"Q\d+", qid) and data.get("entity") == "cik:" + cik:
            matches.setdefault("wikidata:" + qid, set()).add("cik:" + cik)
    aliases = {q: next(iter(cs)) for q, cs in matches.items() if len(cs) == 1}

    def canonical(key):
        return aliases.get(key, key)

    focus = canonical(node_id)
    nodes = {}
    for row in rows:
        data = row["data"]
        for node in data.get("nodes", []):
            key = canonical(node["id"])
            nodes.setdefault(key, {**node, "id": key})
    if focus not in nodes:
        return None
    # Preservar una arista por dirección, tipo y vigencia, con todas las fuentes y versiones de origen.
    merged, seen = {}, {}
    for row in rows:
        for edge in row["data"].get("edges", []):
            src, dst = canonical(edge["from"]), canonical(edge["to"])
            if focus not in (src, dst) or src not in nodes or dst not in nodes:
                continue
            key = (src, edge["type"], dst, edge.get("validFrom"), edge.get("validTo"))
            item = merged.setdefault(key, {**edge, "from": src, "to": dst, "evidence": [], "origins": []})
            origin = {"symbol": row["symbol"], "version": row["version"], "updatedAt": row["updated_at"],
                      "archived": row["symbol"] in archived}
            if origin not in item["origins"]:
                item["origins"].append(origin)
            unique = seen.setdefault(key, set())
            for evidence in edge.get("evidence", []):
                fingerprint = json.dumps(evidence, sort_keys=True, ensure_ascii=False)
                if fingerprint not in unique:
                    unique.add(fingerprint)
                    item["evidence"].append(evidence)
    edges = list(merged.values())
    connected = {focus, *(e["from"] for e in edges), *(e["to"] for e in edges)}
    target = None
    if catalogo is not None and nodes[focus]["kind"] == "empresa":
        # Solo ofrecer una solicitud al catálogo propio. Una coincidencia de nombre
        # NO cambia identidades, ni crea aristas, ni sirve para fusionar perfiles.
        own = {r["symbol"]: r for r in all_rows}
        identified = [r["symbol"] for r in rows if canonical(r["data"]["entity"]) == focus]
        if symbol in identified:
            identified = [symbol]
        named = []
        label = company_profiles.normalized(nodes[focus]["label"])
        if label and not identified:
            for ticker, item in catalogo.items():
                names = [item["name"]]
                mapped = company_profiles.ARGENTINAS.get(ticker)
                if mapped and any(company_profiles.compatible(item["name"], n) for n in mapped[1]):
                    names.extend(mapped[1])
                # La coincidencia debe ser exacta tras quitar sufijos societarios.
                if label in {company_profiles.normalized(n) for n in names}:
                    named.append(ticker)
        candidates = identified or named
        if len(candidates) == 1:
            ticker = candidates[0]
            item, saved = catalogo[ticker], own.get(ticker)
            data = saved["data"] if saved else None
            stamp = int(time.time() if now is None else now)
            updated = saved["updated_at"] if saved else None
            target = {"symbol": ticker, "name": item["name"], "archived": item["archived"],
                      "status": saved["status"] if saved else "missing",
                      "version": saved["version"] if saved else 0,
                      "stale": updated is not None and stamp - updated >= MAX_AGE,
                      "linked": bool(identified), "root": canonical(data["entity"]) if data else None,
                      "match": "identifier" if identified else "name"}
    return {"focus": focus, "nodes": [nodes[k] for k in sorted(connected)], "edges": edges,
            "profiles": len(rows), "scope": len(allowed), "archivedScope": sum(s in archived for s in allowed),
            "archivedProfiles": sum(r["symbol"] in archived for r in rows), "target": target}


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
    data, status, detail, save = None, "error", "No se pudieron consultar las fuentes. Podés reintentar.", False
    diagnostics = []
    try:
        data = build(job["symbol"], job["name"], job["kind"])
        diagnostics = data.get("diagnostics", [])
        if not data.get("identityVerified") and len(data.get("edges", [])) <= 1:
            detail = "Identidad sin confirmar; no se encontró un perfil suficiente."
        elif job["data"] and job["data"].get("identityVerified") and not data.get("identityVerified"):
            detail = "La identidad ya contrastada no se confirmó en este intento; se conserva la última versión."
        elif incomplete(data):
            status = "incomplete"
            save = not job["data"] or improves_incomplete(job["data"], data)
            detail = ("Perfil inicial incompleto; se reintentará en la próxima verificación."
                      if save else "Actualización incompleta; se conserva la última versión y se reintentará.")
        else:
            status, detail, save = "partial", data["detail"], True
    except Exception as exc:
        logger.warning("Grafo empresarial %s: %s", job["symbol"], type(exc).__name__)
        status, detail, save = "error", "No se pudo procesar el perfil. Podés reintentar.", False
        diagnostics = [company_profiles.diagnostic("Broker", "Construcción del perfil", "unavailable",
                                                   "Error interno al procesar la consulta; no se guardó una nueva versión.")]
    stamp = int(time.time())
    attempt = {"at": stamp, "status": status, "sources": diagnostics}
    with transaction(db) as c:
        cond = sa.and_(graphs.c.symbol == job["symbol"], graphs.c.lease == job["lease"])
        changes = dict(status=status, lease=None, detail=detail, last_attempt=attempt)
        if save:
            version = job["version"] + 1
            changes.update(data=data, updated_at=stamp, version=version)
            if c.execute(graphs.update().where(cond).values(**changes)).rowcount:
                c.execute(versions.insert().values(symbol=job["symbol"], version=version, incorporated_at=stamp, data=data))
        else:
            c.execute(graphs.update().where(cond).values(**changes))
    return True


def renovar_vencidos(db, now):
    """Paso real de agenda. Una verificación durable al día desde 08:50; completa faltantes, incompletos y vencidos.
    Respeta trabajos pedidos hoy (incluidos fallidos), la cola y las versiones existentes.
    Devuelve None si todavía no corresponde; de lo contrario el número de perfiles encolados.
    """
    from . import reposo
    if now.weekday() >= 5 or not AGENDA_MINUTE <= reposo.minuto(now) < reposo.DUERME:
        return None
    day, stamp = now.date().isoformat(), int(now.timestamp())
    midnight = int(now.replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
    with transaction(db) as c:
        if not reposo.real(c, now):
            return None
        prior = c.scalar(sa.select(renewals.c.queued).where(renewals.c.day == day))
        if prior is not None:
            return prior
        if not c.execute(connect_insert(c)(renewals).values(day=day, checked_at=stamp, queued=0)
                         .on_conflict_do_nothing(index_elements=[renewals.c.day])).rowcount:
            return 0
        queued = pedir_lista(c, now=stamp, since=midnight)
        c.execute(renewals.update().where(renewals.c.day == day).values(queued=queued))
        return queued


def mirar(db):
    """Trabajo de fondo, incluso altas/reparaciones a pedido fuera de la rueda; sin consultas si cola vacía."""
    from . import reposo
    from .iol import mercado

    def loop():
        last_check = None
        while True:
            try:
                now = datetime.now(mercado.ZONA)
                if now.date() != last_check and reposo.minuto(now) >= AGENDA_MINUTE:
                    if renovar_vencidos(db, now) is not None:
                        last_check = now.date()
            except Exception as exc:
                logger.warning("Verificación de grafos empresariales: %s", type(exc).__name__)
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
    """Lectura del estado de la agenda; nunca dispara trabajo desde la pantalla."""
    own = known_catalog(c, account, mode)
    symbols = list(own)
    rows = {r["symbol"]: r for r in c.execute(sa.select(graphs.c.symbol, graphs.c.status, graphs.c.updated_at)
            .where(graphs.c.symbol.in_(symbols))).mappings()}
    clock = market_clock or now
    due = (mode == "real" or market_clock is not None) and clock.hour * 60 + clock.minute >= AGENDA_MINUTE
    missing = [s for s in symbols if s not in rows]
    pending = [s for s, x in rows.items() if x["status"] in ("pending", "running")]
    errors = [s for s, x in rows.items() if x["status"] == "error"]
    incomplete_profiles = [s for s, x in rows.items() if x["status"] == "incomplete"]
    stale = [s for s, x in rows.items() if x["updated_at"] is not None and now.timestamp() - x["updated_at"] >= MAX_AGE]
    fresh = [s for s, x in rows.items() if s not in pending + errors + incomplete_profiles + stale and x["updated_at"] is not None]
    actual = None
    if mode == "real":
        from .iol import mercado
        checked = c.scalar(sa.select(renewals.c.checked_at).where(renewals.c.day == now.date().isoformat()))
        if checked is not None:
            actual = datetime.fromtimestamp(checked, mercado.ZONA).strftime("%H:%M")
    status = "running" if pending else "pending" if not due else "warning" if missing or errors or incomplete_profiles or stale or not symbols or mode == "real" and not actual else "ok"
    detail = f"{len(fresh)}/{len(symbols)} perfiles iniciales vigentes (calidad mínima, no validación económica completa)."
    archived = {s for s,r in own.items() if r["archived"]}
    if archived:
        detail += f" Incluye {len(archived)} empresas archivadas ({len(archived.intersection(fresh))} vigentes); no se reactivan."

    for name, subset in (("Sin grafo", missing), ("En cola", pending), ("Con error", errors), ("Incompletos", incomplete_profiles), ("Desactualizados", stale)):
        if subset:
            detail += f" {name}: {', '.join(sorted(subset))}."
    if mode == "real":
        detail += (" Verificación real a las " + actual + "; faltantes, incompletos y vencidos encolados cuando corresponde." if actual else " Verificación automática pendiente.")
    else:
        detail += " Perfiles actuales reales; no se usan como conocimiento histórico. La renovación sigue la agenda Real."
    detail += " No modifica ni frena el análisis bursátil."
    return {"key": "company_graphs", "label": "Grafos de empresas", "planned": "08:50", "actual": actual, "status": status,
            "detail": detail, "next": None,
            "action": bool(missing or set(errors + incomplete_profiles + stale).difference(pending))}
