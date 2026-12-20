"""Reloj y agenda de una rueda ficticia. Nunca invoca proveedores reales."""

import uuid
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import sqlalchemy as sa

from .scenario import snapshot
from .store import audit, sim_active, sim_cuts, sim_events, sim_runs

ZONE = ZoneInfo("America/Argentina/Buenos_Aires")
OPEN, CLOSE = 630, 990
NEWS = tuple(range(570, CLOSE, 60))
CALIBRATION = 1000
PHASES = (
    ("news", "Grafo de noticias", NEWS[0]),
    ("open", "Inicio de rueda", OPEN),
    ("history", "Históricos", OPEN),
    ("cycle", "Ciclo de análisis", OPEN),
    ("close", "Cierre de rueda", CLOSE),
    ("calibration", "Calibración", CALIBRATION),
)


def clock_label(minutes):
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def active_run(c, account_id):
    return (
        c.execute(
            sim_runs.select()
            .join(sim_active, sim_active.c.run_id == sim_runs.c.id)
            .where(
                sim_active.c.account_id == account_id,
                sim_runs.c.account_id == account_id,
            )
        )
        .mappings()
        .first()
    )


def virtual_now(run, real_now):
    anchor = datetime.fromtimestamp(run["virtual_anchor"], ZONE)
    elapsed = max(0, int(real_now.timestamp()) - run["real_anchor"])
    end = datetime.combine(anchor.date(), time(23, 59, 59), ZONE)
    return min(anchor + timedelta(seconds=elapsed), end)


def minute(now):
    return now.hour * 60 + now.minute


def in_window(now):
    return OPEN <= minute(now) < CLOSE


def event(c, run, key, phase, planned, now, status, detail):
    if c.scalar(
        sa.select(sim_events.c.key).where(
            sim_events.c.run_id == run["id"], sim_events.c.key == key
        )
    ):
        return
    c.execute(
        sim_events.insert().values(
            run_id=run["id"],
            key=key,
            phase=phase,
            planned=clock_label(planned),
            actual=now.strftime("%H:%M"),
            status=status,
            detail=detail,
        )
    )
    audit(
        c,
        run["account_id"],
        "Simulación",
        f"Rueda {run['id'][:8]} · {now:%H:%M} · {detail}"[:255],
    )


def prepare(c, run, now):
    """Actualizar fases transversales ficticias, una sola vez por evento."""
    current = minute(now)
    # Una actualización al último horario vencido, sin repetir llamadas atrasadas.
    due_news = [n for n in NEWS if n <= min(current, CLOSE - 1)]
    if due_news:
        planned = due_news[-1]
        event(
            c,
            run,
            f"news-{planned}",
            "news",
            planned,
            now,
            "ok",
            "Grafo de noticias de prueba disponible; no se consultó Gemini.",
        )
    if current >= OPEN:
        event(c, run, "open", "open", OPEN, now, "ok", "Rueda ficticia iniciada.")
        event(
            c,
            run,
            "history",
            "history",
            OPEN,
            now,
            "ok",
            "Históricos anuales sintéticos disponibles para cinco instrumentos.",
        )
    if current >= CLOSE:
        event(c, run, "close", "close", CLOSE, now, "ok", "Rueda ficticia cerrada.")
    if current >= CALIBRATION:
        event(
            c,
            run,
            "calibration",
            "calibration",
            CALIBRATION,
            now,
            "warning",
            "Calibración pendiente de implementar; no se ejecutó.",
        )


def store_cut(c, run, now):
    stamp = now.strftime("%Y-%m-%d %H:%M")
    if c.scalar(
        sa.select(sim_cuts.c.stamp).where(
            sim_cuts.c.run_id == run["id"], sim_cuts.c.stamp >= stamp
        )
    ):
        return False
    c.execute(
        sim_cuts.insert().values(
            run_id=run["id"], stamp=stamp, data=snapshot(stamp, scripted=False)
        )
    )
    return True


def start(c, account_id, hour, real_now, day: date | None = None):
    virtual = datetime.combine(day or real_now.astimezone(ZONE).date(), hour, ZONE)
    run = {
        "id": uuid.uuid4().hex,
        "account_id": account_id,
        "real_anchor": int(real_now.timestamp()),
        "virtual_anchor": int(virtual.timestamp()),
    }
    c.execute(sim_runs.insert().values(**run))
    c.execute(sim_active.delete().where(sim_active.c.account_id == account_id))
    c.execute(sim_active.insert().values(account_id=account_id, run_id=run["id"]))
    store_cut(c, run, virtual)
    prepare(c, run, virtual)
    audit(
        c,
        account_id,
        "Simulación",
        f"Nueva rueda ficticia {run['id'][:8]} · {virtual:%Y-%m-%d %H:%M} · ritmo 1:1",
    )
    return run


def advance(c, run, real_now):
    now = virtual_now(run, real_now)
    prepare(c, run, now)
    if not in_window(now):
        if minute(now) >= CLOSE:
            return store_cut(
                c, run, now.replace(hour=16, minute=30, second=0, microsecond=0)
            )
        return False
    cut = now.replace(minute=now.minute // 10 * 10, second=0, microsecond=0)
    created = store_cut(c, run, cut)
    if not created and not c.scalar(
        sa.select(sim_cuts.c.stamp).where(
            sim_cuts.c.run_id == run["id"],
            sim_cuts.c.stamp == cut.strftime("%Y-%m-%d %H:%M"),
        )
    ):
        return False
    event(
        c,
        run,
        f"cycle-{minute(cut)}",
        "cycle",
        minute(cut),
        now,
        "warning",
        "Precios e indicadores de cinco instrumentos actualizados. Decisiones pendientes de implementar.",
    )
    return created


def agenda(c, run, now):
    completed = (
        c.execute(
            sim_events.select()
            .where(sim_events.c.run_id == run["id"])
            .order_by(sim_events.c.planned, sim_events.c.actual)
        )
        .mappings()
        .all()
        if run
        else []
    )
    current = minute(now) if now else 0
    result = []
    for key, label, planned in PHASES:
        records = [x for x in completed if x["phase"] == key]
        last = records[-1] if records else None
        next_time = None
        if key in ("news", "cycle"):
            times = NEWS if key == "news" else range(OPEN, CLOSE, 10)
            future = [n for n in times if n > current]
            next_time = clock_label(future[0]) if future else None
        result.append(
            {
                "key": key,
                "label": label,
                "planned": last["planned"] if last else clock_label(planned),
                "actual": last["actual"] if last else None,
                "status": last["status"] if last else "pending",
                "detail": last["detail"]
                if last
                else "Pendiente de ejecución simulada.",
                "next": next_time,
            }
        )
    return result
