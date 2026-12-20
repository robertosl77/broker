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


def claim_next(db, account, flow, now, lease_ms):
    """Asignar una tarea del flujo indicado; recuperar asignaciones vencidas."""
    if lease_ms <= 0:
        raise ValueError("Lease inválido")
    with exclusive(db, account) as (c, _):
        scope = sa.and_(tasks.c.account_id == account, tasks.c.flow == flow)
        c.execute(tasks.update().where(
            scope, tasks.c.status == "running",
            tasks.c.claimed_at <= now - lease_ms,
        ).values(status="failed", claim=None, claimed_at=None,
                 retry_at=now, error="Asignación vencida"))
        row = c.execute(tasks.select().where(
            scope,
            sa.or_(tasks.c.status == "pending",
                   sa.and_(tasks.c.status == "failed", tasks.c.retry_at <= now)),
        ).order_by(tasks.c.window_start, tasks.c.window_end,
                   tasks.c.scope_kind, tasks.c.scope_key).limit(1)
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
