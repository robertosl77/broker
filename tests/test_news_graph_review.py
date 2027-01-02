"""Conciliación de noticias y perfiles guardados, sin red ni IOL."""
from copy import deepcopy
from datetime import datetime, timedelta

from backend import listas, news, news_free
from backend.news_company_links import CompanyLinks
from backend.news_identity import article_url
from backend.store import free_news_notes, transaction
from backend.worker import ZONE
from test_broker import api, db, login  # noqa: F401
from test_company_graphs import _profile, _saved
from test_news_cycle import setup, cycle, now, DAY  # noqa: F401


def node(id, name, kind="empresa", **extra):
    return {"id": id, "kind": kind, "label": name, "detail": name, "sources": [], **extra}


def graph(*nodes):
    return {"nodes": list(nodes), "edges": [], "sources": [], "generatedAt": 0, "model": "Prueba"}


def test_company_bridge_archived_and_scope(api, db):
    account = login(api)
    stamp = int(datetime(2026, 12, 31, 12, tzinfo=ZONE).timestamp())
    with transaction(db) as c:
        listas.anotar(c, account, "real", "GGAL", False)
        profile = _profile("company:galicia", [("company:galicia", "Grupo Galicia")], [])
        _saved(c, "GGAL", stamp, profile)
        _saved(c, "OUTSIDE", stamp, profile)
        links = CompanyLinks(c, account)
        assert links.target(node("1", "Grupo Galicia"))["symbol"] == "GGAL"
        assert links.target(node("1", "GGAL"))["modes"]["real"] is True
        assert links.target(node("1", "Galicia Subsidiaria")) is None
        assert links.target(node("1", "GGAL", "sector")) is None
        assert links.target(node("1", "OUTSIDE")) is None
        assert links.target(node("1", "EDN")) is None
        merged = news_free.en_el_grafo(c, account, graph(node("1", "GGAL"), node("2", "Grupo Galicia")),
                                       datetime.fromtimestamp(stamp, ZONE))
        assert len(merged["nodes"]) == 1
        assert merged["nodes"][0]["companyGraph"]["symbol"] == "GGAL"
    other = login(api, "somebody-else")
    with transaction(db) as c:
        # Perfiles públicos globales: cuenta ajena solo puede navegar empresas de su catálogo.
        assert CompanyLinks(c, other).target(node("1", "OUTSIDE")) is None


def test_merge_preserves_input_distinct_facts_and_source_parameters():
    url = "https://n.test/story?id=2&utm_source=feed"
    assert article_url(url) == "https://n.test/story?id=2"
    assert article_url("https://n.test/story?id=3") != article_url(url)
    a = graph(node("n", "Un hecho", "noticia", eventDate="2026-12-01"),
              node("c", "Edenor S.A.", aliases=["EDN"]))
    a["sources"] = [{"url": url, "title": "nota", "originalUrls": ["https://n.test/old"]}]
    b = graph(node("x", "Otro hecho", "noticia", eventDate=None), node("y", "Edenor"))
    b["sources"] = [{"url": "https://n.test/story?id=2", "title": "nota"}]
    original = deepcopy(a)
    g = news.merge_graph(a, b)
    assert a == original
    assert len(g["sources"]) == 1 and len(g["nodes"]) == 3
    assert news.graph_quality(g)["temporalNodes"] == 2
    assert news.graph_quality(g)["factsWithoutEventDate"] == 1


def test_free_articles_dedup_and_asof(api, db):
    account = login(api)
    cut = datetime(2026, 12, 31, 12, tzinfo=ZONE)
    t = int(cut.timestamp())
    with transaction(db) as c:
        for symbol, digest, url, found in [
            ("EDN", "a", "https://n.test/1?utm_source=x", t-1),
            ("GGAL", "b", "https://n.test/1", t-2),
            ("EDN", "c", "https://n.test/future", t+1),
            ("OUTSIDE", "d", "https://n.test/other", t-1),
        ]:
            c.execute(free_news_notes.insert().values(symbol=symbol, digest=digest,
                source="yahoo", title="Prueba", medium="Medio", url=url, summary="Nota",
                published_at=t-100, found_at=found))
        view = news_free.en_el_grafo(c, account, None, cut)
        notes = [n for n in view["nodes"] if n["kind"] == "noticia"]
        assert len(notes) == 1 and len(view["edges"]) == 2
        assert notes[0]["eventDate"] is None and notes[0]["publishedAt"]
        assert not view["impacts"] and view["freeCoverage"]["shown"] == 2


def test_manual_requests_are_idempotent_and_keep_history_first(setup):
    db, account, provider, api = setup
    at = now(20, 21, 0)
    news.request_update(db, account, at)
    news.request_update(db, account, at + timedelta(minutes=1))
    with db.connect() as c:
        assert news.manual_cut(c, account) == int(at.timestamp()*1000)
        assert news.schedule_state(c, account, at)["manual"]
    assert cycle(db, account, at, history_ms=30*DAY) == "historical"
    assert len(provider.prompts) == 1
    for _ in range(4):
        assert cycle(db, account, at, history_ms=30*DAY) == "historical"
    assert cycle(db, account, at, history_ms=30*DAY) is None
    with db.connect() as c:
        assert news.manual_cut(c, account) is None
    news.request_update(db, account, at + timedelta(minutes=2))
    assert cycle(db, account, at + timedelta(minutes=2), history_ms=30*DAY) == "incremental"
