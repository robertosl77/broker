"""I-012: registro versionado de eventos corporativos; nada se ajusta sin verificación."""

import json
from datetime import date, datetime, timezone

import pytest
import sqlalchemy as sa

from backend import corporate_events as ce
from backend.store import accounts, news_corporate_events as registry

CATALOG = {"EDN", "GGAL"}
EVENT = dict(instrument="EDN", kind="split", factor="10",
             announcementDate="2026-12-01", effectiveDate="2027-01-15", sources=[0])


def ms(day):
    return int(datetime.fromisoformat(day).replace(tzinfo=timezone.utc).timestamp() * 1000)


@pytest.fixture
def db():
    engine = sa.create_engine("sqlite://", poolclass=sa.pool.StaticPool)
    for table in (accounts, registry):
        table.create(engine)
    with engine.begin() as c:
        for who in ("a", "b"):
            c.execute(accounts.insert().values(
                id=who, google_sub=who, email=who + "@example.invalid"))
    yield engine
    engine.dispose()


def register(db, events, at="2026-12-02", account="a", version=1):
    with db.begin() as c:
        return ce.register_candidates(c, account, events, version, ms(at), CATALOG)


def view(db, instrument="EDN", cut="2027-01-20", account="a"):
    day = date.fromisoformat(cut)
    with db.connect() as c:
        return ce.normalizer_input(c, account, instrument, ms(cut), day)


def record(**changes):
    return dict(EVENT, provider="authorized", observedAt=ms("2026-12-10"),
                url="https://example.test/oficial", status="confirmed", **changes)


def test_announced_split_stays_pending_and_blocks_a_normalized_curve(db):
    assert register(db, [EVENT, EVENT]) == 1  # idempotente
    assert register(db, [EVENT], version=2) == 0
    after = view(db)
    assert after["verified"] == [] and not after["curveVerified"]
    assert after["unverified"][0]["status"] == "pending"
    # Antes de la fecha efectiva no altera la serie, pero se informa.
    before = view(db, cut="2026-12-20")
    assert before["curveVerified"] and before["unverified"][0]["affectsSeries"] is False


def test_no_adapter_means_nothing_is_verified(db):
    register(db, [EVENT])
    assert ce.verify_registry(db, "a", None, {"authorized"}, ms("2027-01-20"), 1) == 0
    assert view(db)["verified"] == []


def test_independent_record_verifies_and_history_is_append_only(db):
    register(db, [EVENT])
    changed = ce.verify_registry(
        db, "a", lambda instrument: [record()], {"authorized"}, ms("2026-12-12"), 3)
    assert changed == 1
    with db.connect() as c:
        rows = c.execute(registry.select().order_by(registry.c.seq)).mappings().all()
    assert [(r["seq"], r["status"], r["graph_version"]) for r in rows] == [
        (1, "pending", 1), (2, "verified", 3)]
    # Repetir la misma verificación no genera filas nuevas.
    assert ce.verify_registry(
        db, "a", lambda instrument: [record()], {"authorized"}, ms("2026-12-12"), 3) == 0
    ready = view(db)
    assert ready["curveVerified"] and ready["verified"][0]["factor"] == "10"
    # Reproducción de un corte previo a la verificación: no usa conocimiento posterior.
    earlier = view(db, cut="2026-12-05")
    assert earlier["verified"] == [] and earlier["unverified"][0]["status"] == "pending"


def test_conflict_and_news_ai_are_not_authorized_sources(db):
    register(db, [EVENT])
    ce.verify_registry(db, "a", lambda i: [record(factor="5")], {"authorized"},
                       ms("2026-12-12"), 2)
    assert view(db)["unverified"][0]["status"] == "conflict"
    ce.verify_registry(db, "a", lambda i: [dict(record(), provider="news-ai")],
                       {"authorized"}, ms("2026-12-13"), 2)
    assert view(db)["unverified"][0]["status"] == "pending"


def test_unknown_instrument_and_invalid_candidates_cannot_adjust_anything(db):
    bad = [dict(EVENT, instrument="XYZ"), dict(EVENT, factor="abc"),
           dict(EVENT, kind="dividend"), dict(EVENT, effectiveDate="no-fecha"), {}]
    assert register(db, bad) == 1  # solo el instrumento fuera del catálogo queda visible
    with db.connect() as c:
        row = c.execute(registry.select()).mappings().one()
    assert row["status"] == "unresolved" and row["instrument"] == "XYZ"
    ce.verify_registry(db, "a", lambda i: [record(instrument="XYZ")], {"authorized"},
                       ms("2026-12-12"), 1)
    assert view(db, "XYZ")["verified"] == []


def test_accounts_do_not_share_events(db):
    register(db, [EVENT])
    assert view(db, account="b")["unverified"] == []
    assert json.dumps(view(db, account="b"))
