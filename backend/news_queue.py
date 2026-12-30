"""Ciclo persistente de tareas de investigación, aislado por cuenta."""
import uuid

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from .store import exclusive, news_research_tasks as tasks

KEYS = ("account_id", "flow", "scope_kind", "scope_key", "window_start", "window_end")


def predicate(task):
    return sa.and_(*(tasks.c[k] == task[k] for k in KEYS))


def enqueue(db, account, flow, scope_kind, scope_key, start, end):
    """Registrar una ventana una sola vez, sin reiniciar tareas completadas."""
    with exclusive(db, account) as (c, _):
        insert = sqlite_insert if c.dialect.name == "sqlite" else pg_insert
        c.execute(insert(tasks).values(
            account_id=account, flow=flow, scope_kind=scope_kind,
            scope_key=scope_key, window_start=start, window_end=end,
        ).on_conflict_do_nothing(index_elements=[tasks.c[k] for k in KEYS]))


def order(flow, rank, tasks):
    """Histórico: ventana más reciente primero (decisión 34); incremental: más antigua."""
    if flow == "historical":
        return (tasks.c.window_end.desc(), tasks.c.window_start.desc(), rank,
                tasks.c.scope_kind, tasks.c.scope_key)
    return (rank, tasks.c.window_start, tasks.c.window_end,
            tasks.c.scope_kind, tasks.c.scope_key)


def claim_next(db, account, flow, now, lease_ms, active_scopes=None, priority=()):
    """Asignar una tarea del flujo indicado; recuperar asignaciones vencidas.

    priority: ámbitos (tipo, clave) en orden; los no listados quedan después.
    """
    if lease_ms <= 0:
        raise ValueError("Lease inválido")
    with exclusive(db, account) as (c, _):
        scope = sa.and_(tasks.c.account_id == account, tasks.c.flow == flow)
        c.execute(tasks.update().where(
            scope, tasks.c.status == "running",
            tasks.c.claimed_at <= now - lease_ms,
        ).values(status="failed", claim=None, claimed_at=None,
                 retry_at=now, error="Asignación vencida"))
        eligible = sa.true() if active_scopes is None else sa.or_(
            sa.false(), *(sa.and_(tasks.c.scope_kind == kind, tasks.c.scope_key == key)
                          for kind, key in set(active_scopes)),
        )
        listed = list(dict.fromkeys(priority))
        rank = sa.case(
            *((sa.and_(tasks.c.scope_kind == kind, tasks.c.scope_key == key), i)
              for i, (kind, key) in enumerate(listed)),
            else_=len(listed),
        )
        row = c.execute(tasks.select().where(
            scope, eligible,
            sa.or_(tasks.c.status == "pending",
                   sa.and_(tasks.c.status == "failed", tasks.c.retry_at <= now)),
        ).order_by(*order(flow, rank, tasks)).limit(1)
        .with_for_update()).mappings().first()
        if row is None:
            return None
        values = dict(status="running", claim=uuid.uuid4().hex,
                      claimed_at=now, attempts=row["attempts"] + 1,
                      retry_at=None)
        c.execute(tasks.update().where(predicate(row)).values(**values))
        return {**row, **values}


def finish(c, task, now, graph_version):
    """Completar en la misma transacción que persiste el resultado validado."""
    if graph_version is None:
        raise ValueError("Se requiere una versión de resultado")
    return c.execute(tasks.update().where(
        predicate(task), tasks.c.status == "running",
        tasks.c.claim == task["claim"],
    ).values(status="completed", completed_at=now, graph_version=graph_version,
             claim=None, claimed_at=None, retry_at=None, error=None)).rowcount == 1


def fail(db, task, now, retry_at, error):
    """Liberar una asignación propia; el llamador fija la espera y error seguro."""
    if retry_at < now:
        raise ValueError("Reintento anterior al fallo")
    with exclusive(db, task["account_id"]) as (c, _):
        return c.execute(tasks.update().where(
            predicate(task), tasks.c.status == "running",
            tasks.c.claim == task["claim"],
        ).values(status="failed", claim=None, claimed_at=None,
                 retry_at=retry_at, error=error)).rowcount == 1


def plan_historical(db, account, scopes, start, end, window_ms):
    """Planificar la carga histórica con el corte y granularidad indicados."""
    return plan_windows(db, account, "historical", scopes, start, end, window_ms)


def plan_incremental(db, account, scopes, start, end, window_ms):
    """Registrar intervalos faltantes sin borrar tareas fallidas ni pendientes."""
    return plan_windows(db, account, "incremental", scopes, start, end, window_ms)


def pending_since(c, account, scopes):
    """Desde cuándo falta la incremental: su ventana sin completar más vieja o, si no hay, el último corte buscado."""
    starts = []
    for kind, key in sorted(set(scopes)):
        start = c.scalar(sa.select(sa.func.min(tasks.c.window_start)).where(
            tasks.c.account_id == account, tasks.c.flow == "incremental", tasks.c.status != "completed",
            tasks.c.scope_kind == kind, tasks.c.scope_key == key))
        start = start if start is not None else frontier(c, account, kind, key)
        if start is not None:
            starts.append(start)
    return min(starts) if starts else None


def cover_by_hand(c, account, scope, start, end, now, lease_ms, version=None):
    """Una búsqueda hecha a mano sobre [start, end) cumple la incremental de ese ámbito (decisión 272).

    Devuelve (ventanas que cumple, ventanas que siguen faltando). Sin versión solo calcula. No toca el histórico ni una
    consulta en curso. La ventana que siguió abierta después del pedido se corta ahí: el resto entra en la ronda siguiente,
    que arranca en la última frontera.
    """
    kind, key = scope
    mine = sa.and_(tasks.c.account_id == account, tasks.c.scope_kind == kind, tasks.c.scope_key == key)
    done = dict(status="completed", completed_at=now, graph_version=version, claim=None, claimed_at=None,
                retry_at=None, error=None)
    covered = missing = 0
    last = frontier(c, account, kind, key)
    for row in c.execute(tasks.select().where(
            mine, tasks.c.flow == "incremental", tasks.c.status != "completed",
    ).order_by(tasks.c.window_start)).mappings().all():
        live = row["status"] == "running" and row["claimed_at"] is not None and row["claimed_at"] > now - lease_ms
        whole = row["window_end"] <= end
        if live or row["window_start"] < start or row["window_start"] >= end or not (whole or row["window_end"] == last):
            missing += 1
            continue
        covered += 1
        if version is not None:
            c.execute(tasks.update().where(predicate(row)).values(**done, window_end=min(row["window_end"], end)))
    historical = c.scalars(sa.select(tasks.c.status).where(mine, tasks.c.flow == "historical")).all()
    if last is not None and start <= last < end and historical and set(historical) == {"completed"}:
        covered += 1
        if version is not None:
            c.execute(tasks.insert().values(account_id=account, flow="incremental", scope_kind=kind, scope_key=key,
                                            window_start=last, window_end=end, **done))
    return covered, missing


def plan_windows(db, account, flow, scopes, start, end, window_ms):
    """Intervalos semiabiertos; una tarea registrada no certifica cobertura."""
    if flow not in ("historical", "incremental"):
        raise ValueError("Flujo inválido")
    if start >= end or window_ms <= 0:
        raise ValueError("Intervalo de investigación inválido")
    created = 0
    with exclusive(db, account) as (c, _):
        insert = sqlite_insert if c.dialect.name == "sqlite" else pg_insert
        for kind, key in sorted(set(scopes)):
            if not kind or not key:
                raise ValueError("Ámbito vacío")
            existing = c.execute(sa.select(
                tasks.c.window_start, tasks.c.window_end,
            ).where(
                tasks.c.account_id == account, tasks.c.flow == flow,
                tasks.c.scope_kind == kind, tasks.c.scope_key == key,
                tasks.c.window_end > start, tasks.c.window_start < end,
            ).order_by(tasks.c.window_start)).all()
            gaps = []
            cursor = start
            for left, right in existing:
                if left > cursor:
                    gaps.append((cursor, min(left, end)))
                cursor = max(cursor, right)
            if cursor < end:
                gaps.append((cursor, end))
            for left, right in gaps:
                while left < right:
                    stop = min(left + window_ms, right)
                    created += c.execute(insert(tasks).values(
                        account_id=account, flow=flow, scope_kind=kind,
                        scope_key=key, window_start=left, window_end=stop,
                    ).on_conflict_do_nothing(
                        index_elements=[tasks.c[k] for k in KEYS]
                    )).rowcount
                    left = stop
    return created


def coverage_gaps(c, account, kind, key, start, end):
    """Ventanas sin cobertura efectiva, independientemente del flujo."""
    if start >= end:
        raise ValueError("Intervalo inválido")
    rows = c.execute(sa.select(tasks.c.window_start, tasks.c.window_end).where(
        tasks.c.account_id == account,
        tasks.c.scope_kind == kind, tasks.c.scope_key == key,
        tasks.c.status == "completed", tasks.c.graph_version.is_not(None),
        tasks.c.window_end > start, tasks.c.window_start < end,
    ).order_by(tasks.c.window_start)).all()
    cursor = start
    gaps = []
    for left, right in rows:
        if left > cursor:
            gaps.append((cursor, min(left, end)))
        cursor = max(cursor, right)
    if cursor < end:
        gaps.append((cursor, end))
    return gaps


def research_progress(c, account, scopes=None, lease_cutoff=None):
    """Avance sobre tareas planificadas, separado por flujo y ámbito."""
    query = tasks.select().where(tasks.c.account_id == account)
    if scopes is not None:
        scopes = sorted(set(scopes))
        query = query.where(sa.or_(
            sa.false(),
            *(sa.and_(tasks.c.scope_kind == kind, tasks.c.scope_key == key)
              for kind, key in scopes),
        ))
    def empty():
        return dict(planned=0, completed=0, pending=0, running=0,
                    failed=0, lastSuccessfulAt=None, latestCoveredEnd=None,
                    missing=[], percent=None)
    totals = {flow: empty() for flow in ("historical", "incremental")}
    groups = {}
    for row in c.execute(query.order_by(tasks.c.window_start)).mappings():
        flow = row["flow"]
        key = (row["scope_kind"], row["scope_key"], flow)
        group = groups.setdefault(key, empty())
        completed = (row["status"] == "completed"
                     and row["graph_version"] is not None
                     and row["completed_at"] is not None)
        status = "completed" if completed else (
            row["status"] if row["status"] in ("pending", "running", "failed")
            else "pending")
        # Un proceso que cayó no sigue apareciendo como consulta activa en el panel.
        if status == "running" and lease_cutoff is not None and (
                row["claimed_at"] is None or row["claimed_at"] <= lease_cutoff):
            status = "pending"
        for bucket in (totals[flow], group):
            bucket["planned"] += 1
            bucket[status] += 1
            if completed:
                for field, value in (("lastSuccessfulAt", row["completed_at"]),
                                     ("latestCoveredEnd", row["window_end"])):
                    previous = bucket[field]
                    bucket[field] = value if previous is None else max(previous, value)
            else:
                bucket["missing"].append(dict(
                    scopeKind=row["scope_kind"], scopeKey=row["scope_key"],
                    start=row["window_start"], end=row["window_end"],
                    status=status,
                ))
    for bucket in (*totals.values(), *groups.values()):
        if bucket["planned"]:
            bucket["percent"] = 100 * bucket["completed"] / bucket["planned"]
        bucket["remaining"] = bucket["planned"] - bucket["completed"]
    return dict(flows=totals, scopes=[
        dict(scopeKind=kind, scopeKey=key, flow=flow, **bucket)
        for (kind, key, flow), bucket in sorted(groups.items())
    ])


def frontier(c, account, kind, key):
    """Fin de la última ventana planificada del ámbito; None si nunca se planificó.

    Es un límite de planificación, no de cobertura: las ventanas pendientes o
    fallidas anteriores siguen en la cola y no se vuelven a planificar.
    """
    return c.scalar(sa.select(sa.func.max(tasks.c.window_end)).where(
        tasks.c.account_id == account,
        tasks.c.scope_kind == kind, tasks.c.scope_key == key))


def sync_universe(db, account, holdings, watchlist, context_scopes,
                  history_ms, cut, window_ms):
    """Planificar el histórico de los ámbitos nuevos, sin borrar los anteriores.

    Holdings y watchlist contienen identificadores de instrumentos ya conciliados.
    El histórico se planifica una sola vez por ámbito (al darlo de alta); el
    tiempo posterior lo cubre el flujo incremental. Devuelve (ámbitos activos,
    ámbitos en orden de prioridad): posiciones, seguimiento y contexto.
    """
    if holdings is None or watchlist is None or context_scopes is None:
        raise ValueError("Universo de investigación no disponible")
    ordered = list(dict.fromkeys(
        [("instrument", key) for key in holdings]
        + [("instrument", key) for key in watchlist]
        + [tuple(scope) for scope in context_scopes]))
    with db.connect() as c:
        new = [scope for scope in ordered if frontier(c, account, *scope) is None]
    if new:
        plan_historical(db, account, new, cut - history_ms, cut, window_ms)
    return sorted(ordered), ordered


def plan_due_incremental(db, account, scopes, cut, interval_ms, window_ms):
    """Planificar [frontera, corte) por ámbito cuando transcurrió el intervalo."""
    created = 0
    for kind, key in scopes:
        with db.connect() as c:
            start = frontier(c, account, kind, key)
        if start is not None and cut - start >= interval_ms:
            created += plan_incremental(db, account, [(kind, key)], start, cut, window_ms)
    return created
