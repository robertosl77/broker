"""Persistencia exclusiva del entorno de demostración."""

import os
import time
from contextlib import contextmanager
from pathlib import Path

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

from .config import load_local_env

meta = sa.MetaData()
state = sa.Table(
    "demo_control",
    meta,
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("paused", sa.Boolean, nullable=False),
    sa.Column("revision", sa.Integer, nullable=False),
    sa.Column("heartbeat", sa.BigInteger),
)
snapshots = sa.Table(
    "demo_cuts",
    meta,
    sa.Column("stamp", sa.String(16), primary_key=True),
    sa.Column("data", sa.JSON().with_variant(JSONB, "postgresql"), nullable=False),
)
sessions = sa.Table(
    "demo_sessions",
    meta,
    sa.Column("digest", sa.String(64), primary_key=True),
    sa.Column("subject", sa.String(255), nullable=False),
    sa.Column("expires", sa.BigInteger, nullable=False),
)
google_owner = sa.Table(
    "broker_google_owner",
    meta,
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("client_id", sa.String(255), nullable=False),
    sa.Column("subject", sa.String(255), nullable=False),
)
events = sa.Table(
    "demo_events",
    meta,
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("at", sa.BigInteger, nullable=False),
    sa.Column("source", sa.String(32), nullable=False),
    sa.Column("text", sa.String(255), nullable=False),
)


def connect():
    load_local_env()
    url = (
        os.environ.get("BROKER_DEMO_DB")
        or "sqlite:///"
        + (Path(__file__).resolve().parents[1] / "broker-demo.db").as_posix()
    )
    return sa.create_engine(url, pool_pre_ping=True)


def audit(c, source, text):
    c.execute(events.insert().values(at=int(time.time()), source=source, text=text))


@contextmanager
def exclusive(db):
    # La pausa y el ciclo comparten el mismo bloqueo entre procesos.
    with db.begin() as c:
        if db.dialect.name == "sqlite":
            c.exec_driver_sql("BEGIN IMMEDIATE")
        row = (
            c.execute(state.select().where(state.c.id == 1).with_for_update())
            .mappings()
            .one()
        )
        yield c, row


def initialize(db):
    from .scenario import historical

    meta.create_all(db)
    with db.begin() as c:
        if c.scalar(sa.select(state.c.id)) is None:
            c.execute(state.insert().values(id=1, paused=True, revision=0))
            for stamp, data in historical():
                c.execute(snapshots.insert().values(stamp=stamp, data=data))
            audit(c, "Sistema", "Demostración inicializada en pausa")


if __name__ == "__main__":
    initialize(connect())
