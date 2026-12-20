"""I-011: subgrafo por instrumento y corte, y contrato de contexto para niveles 2 y 3."""

import json
from datetime import date, datetime, timedelta, timezone

import pytest
import sqlalchemy as sa

from backend import news_context, news_providers
from backend.store import (
    accounts,
    news_corporate_events,
    news_graph_versions,
    news_research_tasks,
)

DAY = 86_400_000
CUT = int(datetime(2026, 12, 21, 13, 30, tzinfo=timezone.utc).timestamp() * 1000)
TODAY = datetime.fromtimestamp(CUT / 1000, timezone.utc).date()


def iso(offset):
    return (TODAY + timedelta(days=offset)).isoformat()


def graph(**changes):
    data = dict(
        nodes=[
            dict(id="co", label="Edenor S.A.", kind="empresa", detail="Distribuidora",
                 confirmation="hecho", sources=[0]),
            dict(id="sec", label="Sector eléctrico", kind="sector", detail="Sector",
                 confirmation="hecho", sources=[0]),
            dict(id="reg", label="Cambio tarifario", kind="noticia", detail="Anuncio",
                 eventDate=iso(-3), confirmation="declaracion", sources=[1]),
            dict(id="old", label="Medida vencida", kind="noticia", detail="Ya no rige",
                 validTo=iso(-10), confirmation="hecho", sources=[1]),
            dict(id="other", label="Apple Inc.", kind="empresa", detail="Otra empresa",
                 confirmation="hecho", sources=[1]),
        ],
        edges=[
            dict(**{"from": "co", "to": "sec"}, label="pertenece a", sources=[0]),
            dict(**{"from": "reg", "to": "sec"}, label="afecta al sector", sources=[1],
                 validFrom=iso(+5), confirmation="declaracion"),
            dict(**{"from": "old", "to": "sec"}, label="afectaba", sources=[1]),
            dict(**{"from": "co", "to": "reg"}, label="relación vencida", sources=[1],
                 validTo=iso(-1)),
        ],
        impacts=[dict(event="reg", affected="co", direction="incierta", intensity=None,
                      duration=None, sources=[1], confirmation="estimacion")],
        evidence=[dict(text="Evidencia", sources=[0, 1])],
        sources=[dict(title="A", url="https://example.test/a", publishedAt=None),
                 dict(title="B", url="https://example.test/b", publishedAt=iso(-3))],
        provider="GEMINI", model="modelo")
    data.update(changes)
    return data


@pytest.fixture
def c():
    engine = sa.create_engine("sqlite://")
    for table in (accounts, news_graph_versions, news_research_tasks,
                  news_corporate_events):
        table.create(engine)
    conn = engine.connect()
    for who in ("a", "b"):
        conn.execute(accounts.insert().values(
            id=who, google_sub=who, email=who + "@example.invalid"))
    yield conn
    conn.close()
    engine.dispose()


def version(c, number, at, data, account="a"):
    c.execute(news_graph_versions.insert().values(
        account_id=account, version=number, incorporated_at=at, data=data))


def covered(c, scope=("instrument", "EDN"), start=CUT - 30 * DAY, end=CUT):
    c.execute(news_research_tasks.insert().values(
        account_id="a", flow="historical", scope_kind=scope[0], scope_key=scope[1],
        window_start=start, window_end=end, status="completed",
        completed_at=end, graph_version=1))


def context(c, cutoff=CUT, **kw):
    args = dict(account="a", instrument="EDN", entity_ids=None,
                scopes=[("instrument", "EDN")], start_ms=CUT - 30 * DAY,
                cutoff_ms=cutoff, max_depth=2, max_nodes=10,
                intention="COMPRA", horizon="intradía", market={"price": 1},
                history={"ok": True}, strategy={"id": "e1"}, techniques={"rsi": 50},
                catalog_name="Edenor")
    args.update(kw)
    return news_context.prepare_projection(c, **args)


def test_indirect_sector_context_is_resolved_by_catalog_without_calling_ai(c, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("La consulta local no debe contactar al proveedor")

    monkeypatch.setattr(news_providers, "request_model", forbidden)
    version(c, 1, CUT - DAY, graph())
    covered(c)
    result = context(c)
    payload = json.loads(result["context"])
    news = payload["news"]
    ids = {n["id"]: n["distance"] for n in news["nodes"]}
    # La otra empresa no se confunde con Edenor; el sector entra como contexto indirecto.
    assert ids["co"] == 0 and ids["sec"] == 1 and "other" not in ids
    assert news["resolution"] == dict(method="catalog-name", matched=["co"])
    assert news["coverage"]["status"] == "covered"
    assert result["newsReference"]["graphVersion"] == 1 and result["newsReference"]["digest"]
    assert "Identidad de la empresa inferida por nombre del catálogo" in result["limitations"]
    # Los impactos y las declaraciones se identifican como hipótesis, no como hechos.
    assert any("estimaciones" in item for item in result["limitations"])
    assert news["impacts"][0]["confirmation"] == "estimacion"


def test_relation_validity_at_the_cut(c):
    version(c, 1, CUT - DAY, graph())
    covered(c)
    news = json.loads(context(c)["context"])["news"]
    labels = {e["label"]: e for e in news["edges"]}
    assert "afectaba" not in labels and "relación vencida" not in labels  # vencidas
    assert labels["afecta al sector"]["notYetEffective"] is True  # futura ya conocida
    assert "old" not in {n["id"] for n in news["nodes"]}


def test_cut_before_any_version_reports_absence_instead_of_using_future_evidence(c):
    version(c, 1, CUT - DAY, graph())
    result = context(c, cutoff=CUT - 2 * DAY)
    news = json.loads(result["context"])["news"]
    assert news["graphVersion"] is None and news["nodes"] == [] and news["digest"] is None
    assert any("Sin versión del grafo" in item for item in result["limitations"])
    assert result["newsReference"]["coverage"]["status"] == "unknown"


def test_correction_keeps_previous_version_and_flags_pending_decisions(c):
    version(c, 1, CUT - 2 * DAY, graph())
    covered(c)
    before = context(c, cutoff=CUT - DAY)
    corrected = graph()
    corrected["nodes"][2] = {**corrected["nodes"][2], "detail": "Anuncio corregido",
                             "confirmation": "rumor"}
    version(c, 2, CUT - DAY // 2, corrected)
    # El corte anterior sigue resolviéndose con la versión de entonces.
    again = context(c, cutoff=CUT - DAY)
    assert again["newsReference"] == before["newsReference"]
    assert again["newsReference"]["graphVersion"] == 1
    # Una decisión aún no enviada con la referencia vieja debe recalcularse.
    args = dict(entity_ids=None, scopes=[("instrument", "EDN")], start_ms=CUT - 30 * DAY,
                max_depth=2, max_nodes=10, catalog_name="Edenor")
    assert news_context.needs_recalculation(
        c, "a", before["newsReference"], now_ms=CUT, **args)
    fresh = context(c)["newsReference"]
    assert fresh["graphVersion"] == 2
    assert not news_context.needs_recalculation(c, "a", fresh, now_ms=CUT, **args)


def test_missing_coverage_and_other_accounts_stay_visible_and_private(c):
    version(c, 1, CUT - DAY, graph())
    result = context(c)  # sin tareas completadas
    assert result["newsReference"]["coverage"]["status"] == "partial"
    assert "Cobertura de noticias no acreditada completamente" in result["limitations"]
    other = news_context.prepare_projection(
        c, "b", "EDN", None, [("instrument", "EDN")], CUT - 30 * DAY, CUT, 2, 10,
        "VENTA", "intradía", {}, {}, {}, {}, catalog_name="Edenor")
    assert json.loads(other["context"])["news"]["nodes"] == []


def test_contract_requires_intention_and_never_emits_orders(c):
    version(c, 1, CUT - DAY, graph())
    with pytest.raises(ValueError):
        context(c, intention="MANTENER")
    with pytest.raises(ValueError):
        context(c, horizon=None)
    payload = json.loads(context(c)["context"])
    assert set(payload) == {"instrument", "cutoff", "corporateEvents", "intention",
                            "horizon", "market", "history", "strategy", "techniques",
                            "news", "limitations"}
    assert date.fromisoformat(iso(0))


def test_unverified_split_is_declared_to_level_two(c):
    version(c, 1, CUT - DAY, graph())
    c.execute(news_corporate_events.insert().values(
        account_id="a", identity="x" * 40, seq=1, at=CUT - DAY, status="pending",
        instrument="EDN", kind="split", factor="10",
        announcement_date=iso(-20), effective_date=iso(-1), graph_version=1,
        verification=None, sources=[0]))
    result = context(c)
    events = json.loads(result["context"])["corporateEvents"]
    assert events["curveVerified"] is False and events["verified"] == []
    assert events["unverified"][0]["status"] == "pending"
    assert any("Evento corporativo sin verificar" in x for x in result["limitations"])
