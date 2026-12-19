"""Agenda independiente del navegador. El calendario y los precios son de prueba."""

import logging
import os
import time
from datetime import date, datetime
from zoneinfo import ZoneInfo

from .scenario import snapshot
from .store import audit, connect, exclusive, snapshots, state

logger = logging.getLogger(__name__)
ZONE = ZoneInfo("America/Argentina/Buenos_Aires")


def slot(now):
    local = now.astimezone(ZONE)
    holidays = {
        date.fromisoformat(s.strip())
        for s in os.getenv("BROKER_DEMO_HOLIDAYS", "").split(",")
        if s.strip()
    }
    if local.weekday() >= 5 or local.date() in holidays:
        return None
    minute = local.hour * 60 + local.minute
    if not 630 <= minute < 990:
        return None
    return local.replace(minute=local.minute // 10 * 10).strftime("%Y-%m-%d %H:%M")


def tick(db, now):
    with exclusive(db) as (c, row):
        c.execute(state.update().values(heartbeat=int(time.time())))
        if row["paused"]:
            return False
        stamp = slot(now)
        if not stamp or c.scalar(
            snapshots.select()
            .with_only_columns(snapshots.c.stamp)
            .where(snapshots.c.stamp == stamp)
        ):
            return False
        c.execute(snapshots.insert().values(stamp=stamp, data=snapshot(stamp)))
        audit(c, "Nivel 4", stamp + " · Corte sintético · 5 instrumentos · Sin envíos")
        return True


def run():
    db = connect()
    while True:
        try:
            tick(db, datetime.now(ZONE))
        except Exception as exc:  # noqa: BLE001 - keep the scheduler alive on failure
            logger.error("Ciclo interrumpido (%s)", type(exc).__name__)
        time.sleep(15)


if __name__ == "__main__":
    run()
