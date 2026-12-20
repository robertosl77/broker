"""Agenda independiente del navegador. El calendario y los precios son de prueba."""

import logging
import os
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from zoneinfo import ZoneInfo

from .news import run_due, startup_authorized
from .simulation import active_run, advance
from .store import accounts, connect, exclusive, state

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


def tick(db, now, account_id, news_gate=None):
    with exclusive(db, account_id) as (c, row):
        c.execute(
            state.update()
            .where(state.c.account_id == account_id)
            .values(heartbeat=int(time.time()))
        )
        run = active_run(c, account_id)
        if row["paused"] or not run:
            return False
        if news_gate is False:
            return False  # I-040: sin noticias del día anterior confirmadas no avanza
        return advance(c, run, now)


def run():
    db = connect()
    pool = ThreadPoolExecutor(max_workers=4)
    jobs = {}
    while True:
        try:
            with db.connect() as c:
                ids = c.scalars(
                    accounts.select().with_only_columns(accounts.c.id)
                ).all()
            now = datetime.now(ZONE)
            for account_id in ids:
                try:
                    with db.connect() as c:
                        gate = startup_authorized(c, account_id, now)
                    tick(db, now, account_id, news_gate=gate)
                    if account_id not in jobs or jobs[account_id].done():
                        if account_id in jobs:
                            jobs[account_id].result()
                        jobs[account_id] = pool.submit(run_due, db, account_id, now)
                except Exception as exc:  # noqa: BLE001 - aislamos fallos de una cuenta
                    logger.error(
                        "Ciclo de cuenta interrumpido (%s)", type(exc).__name__
                    )
        except Exception as exc:  # noqa: BLE001 - keep the scheduler alive on failure
            logger.error("Ciclo interrumpido (%s)", type(exc).__name__)
        time.sleep(5)


if __name__ == "__main__":
    run()
