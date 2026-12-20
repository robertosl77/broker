"""Agenda independiente del navegador. El calendario y los precios son de prueba."""

import logging
import os
import time
from datetime import date, datetime
from zoneinfo import ZoneInfo

from .scenario import snapshot
from .store import accounts, audit, connect, exclusive, snapshots, state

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


def tick(db, now, account_id):
    with exclusive(db, account_id) as (c, row):
        c.execute(
            state.update()
            .where(state.c.account_id == account_id)
            .values(heartbeat=int(time.time()))
        )
        if row["paused"]:
            return False
        stamp = slot(now)
        if not stamp or c.scalar(
            snapshots.select()
            .with_only_columns(snapshots.c.stamp)
            .where(snapshots.c.account_id == account_id, snapshots.c.stamp == stamp)
        ):
            return False
        c.execute(
            snapshots.insert().values(
                account_id=account_id, stamp=stamp, data=snapshot(stamp)
            )
        )
        audit(
            c,
            account_id,
            "Nivel 4",
            stamp + " · Corte sintético · 5 instrumentos · Sin envíos",
        )
        return True


def run():
    db = connect()
    while True:
        try:
            with db.connect() as c:
                ids = c.scalars(
                    accounts.select().with_only_columns(accounts.c.id)
                ).all()
            now = datetime.now(ZONE)
            for account_id in ids:
                try:
                    tick(db, now, account_id)
                except Exception as exc:  # noqa: BLE001 - aislamos fallos de una cuenta
                    logger.error(
                        "Ciclo de cuenta interrumpido (%s)", type(exc).__name__
                    )
        except Exception as exc:  # noqa: BLE001 - keep the scheduler alive on failure
            logger.error("Ciclo interrumpido (%s)", type(exc).__name__)
        time.sleep(15)


if __name__ == "__main__":
    run()
