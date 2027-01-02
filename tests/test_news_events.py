"""N7 etapa 2: coincidencias de evidencia, no interpretación de mercado."""
from copy import deepcopy
from datetime import datetime

import pytest
import sqlalchemy as sa

from backend import news, news_free
from backend.news_events import consolidate_events, figures, day
from backend.store import free_news_notes, news_graph_versions, transaction
from backend.worker import ZONE
from test_broker import api, db, login  # noqa: F401

DAY = "2027-01-02"
STAMP = int(datetime(2027, 1, 2, 12, tzinfo=ZONE).timestamp())


def article(id_, label, **extra):
    return {"id": id_, "label": label, "kind": "noticia", "detail": label, "articleUrl": f"https://example.test/{id_}",
            "publishedAt": DAY + "T10:30:00-03:00", "eventDate": None,
            "incorporatedAt": STAMP, "sources": [], **extra}


def fixture(*articles, entities=("Alpha",), associations=None):
    nodes = [{"id": e, "kind": "empresa", "label": e, "detail": e, "sources": []} for e in entities]
    edges, sources = [], []
    for n in articles:
        n = deepcopy(n)
        n["sources"] = [len(sources)]
        sources.append({"url": n.get("articleUrl") or "https://claim.test/" + n["id"], "title": n["label"],
                        "publishedAt": day(n.get("publishedAt")) or DAY})
        nodes.append(n)
        for e in (associations.get(n["id"], ()) if associations is not None else entities[:1]):
            edges.append({"from": n["id"], "to": e, "label": "menciona a", "sources": n["sources"][:]})
    return {"nodes": nodes, "edges": edges, "sources": sources, "impacts": [], "model": "Prueba", "generatedAt": STAMP}


def events(g):
    return [n for n in g["nodes"] if n.get("eventGroup")]


def test_same_headline_different_urls_group_without_counting_verified_sources():
    a = article("a", "Alpha anuncia inversión para ampliar su planta industrial", incorporatedAt=STAMP-30)
    b = article("b", a["label"], incorporatedAt=STAMP)
    raw = fixture(a, b)
    raw["impacts"] = [{"event": "a", "affected": "Alpha", "direction": "incierta", "sources": [0]}]
    keep = deepcopy(raw)
    view = consolidate_events(raw)
    assert raw == keep and view["impacts"] == keep["impacts"]
    assert len(view["sources"]) == 2 and len(view["nodes"]) == len(raw["nodes"]) + 1
    group, = events(view)
    assert group["eventGroup"]["articles"] == ["a", "b"]
    assert group["eventGroup"]["independentSourcesVerified"] is False
    assert group["eventGroup"]["availableAt"] == STAMP
    assert group["eventDate"] is None and group["confirmation"] is None
    assert {e["from"] for e in view["edges"] if e.get("derived")} == {"a","b"}
    assert group["sources"] == [0,1]
    assert news.graph_quality(view)["danglingReferences"] == 0
    assert news.graph_quality(view)["temporalNodes"] == 0
    assert view == consolidate_events(view)


def test_paraphrases_with_shared_actor_and_equivalent_currency_notation():
    a = article("a", "Gobierno autorizó compra de fábrica industrial de Alpha por USD 780 millones")
    b = article("b", "Gobierno autorizó formalmente compra de fábrica industrial de Alpha por US$780 millones")
    assert figures(a["label"]) == figures(b["label"])
    group, = events(consolidate_events(fixture(a, b)))
    assert group["eventGroup"]["matches"][0]["method"] == "similar_statement"
    assert group["eventGroup"]["publicationDates"] == [DAY]


@pytest.mark.parametrize("a,b", [
    ("Alpha anuncia inversión industrial para planta solar por USD 50 millones", "Alpha anuncia inversión industrial para planta solar por USD 70 millones"),
    ("Alpha anuncia inversión industrial para planta solar por USD 50 millones", "Alpha anuncia inversión industrial para planta solar por ARS 50 millones"),
    ("Alpha podría aprobar inversión industrial para nueva planta", "Alpha aprobó inversión industrial para nueva planta"),
    ("Alpha anuncia inversión industrial para nueva planta", "Alpha no anuncia inversión industrial para nueva planta"),
    ("Alpha suspende ampliación de planta industrial para producto B300", "Alpha reanuda ampliación de planta industrial para producto B300"),
    ("Alpha instala servidores industriales para nuevo centro de datos B300", "Alpha instala servidores industriales para nuevo centro de datos B200"),
    ("Alpha compra fábrica industrial de Beta por USD 70 millones", "Beta compra fábrica industrial de Alpha por USD 70 millones"),
])
def test_different_facts_are_not_linked(a, b):
    g = consolidate_events(fixture(article("a",a),article("b",b),entities=("Alpha","Beta"),
                                    associations={"a":["Alpha","Beta"],"b":["Alpha","Beta"]}))
    assert events(g) == []
    assert g["eventConsolidation"]["unlinkedArticles"] == 2


def test_different_dates_no_group_and_publication_not_occurrence():
    title = "Alpha anuncia inversión para ampliación de planta de energía"
    a = article("a", title, eventDate="2026-12-29")
    b = article("b", title, eventDate="2026-12-30")
    assert not events(consolidate_events(fixture(a,b)))
    a = article("a", title)
    b = article("b", title, publishedAt="2027-01-03T01:00:00-03:00")
    assert not events(consolidate_events(fixture(a,b)))
    b["publishedAt"] = "2027-01-03T01:00:00Z"  # todavía 02/01 en ART
    assert events(consolidate_events(fixture(a,b)))
    b["otherPublishedAt"] = ["2027-01-04"]
    assert not events(consolidate_events(fixture(a,b)))


def test_legacy_claims_keep_declared_event_date_and_existing_sources():
    a = article("a", "Emisión obligaciones negociables clase 28", eventDate="2026-12-29")
    b = article("b", "Obligaciones negociables clase 28", eventDate="2026-12-29")
    del a["articleUrl"], b["articleUrl"]
    view = consolidate_events(fixture(a,b))
    group, = events(view)
    assert group["eventGroup"]["articles"] == []
    assert group["eventGroup"]["claims"] == ["a","b"]
    assert group["eventDate"] == "2026-12-29"
    assert len(group["eventGroup"]["eventDateEvidence"]) == 2
    assert news.graph_quality(view)["temporalNodes"] == 2
    assert view["eventConsolidation"]["linkedClaims"] == 2
    assert all(n.get("newsRole")=="legacy_claim" for n in view["nodes"] if n["id"] in ("a","b"))


def test_legacy_claim_and_article_match_without_erasing_original_kind_or_date():
    a = article("a", "Alpha anuncia inversión para ampliar planta industrial", eventDate="2027-01-01")
    del a["articleUrl"]
    b = article("b", a["label"])
    view = consolidate_events(fixture(a,b))
    group, = events(view)
    assert group["eventGroup"]["articles"] == ["b"] and group["eventGroup"]["claims"] == ["a"]
    assert group["eventDate"] == "2027-01-01"
    assert group["eventGroup"]["eventDateEvidence"] == [{"node":"a","date":"2027-01-01"}]
    assert next(n for n in view["nodes"] if n["id"]=="b")["eventDate"] is None


def test_conflicting_source_date_abstains_and_original_isolation_is_preserved():
    title = "Alpha anuncia inversión para ampliar planta industrial"
    raw = fixture(article("a",title),article("b",title), associations={})
    view = consolidate_events(raw)
    assert events(view)
    quality = news.graph_quality(view)
    assert set(quality["isolatedOriginalNodes"]) == {"a","b","Alpha"}
    assert quality["isolatedNodes"] == ["Alpha"]
    raw["sources"][0]["publishedAt"] = "2027-01-03"
    assert not events(consolidate_events(raw))


def test_no_transitive_group_and_no_forced_match_without_actor():
    articles = [article("a", "Proyecto planta urea"), article("b", "Proyecto planta urea Bahía Blanca"),
                article("c", "Proyecto urea Bahía Blanca")]
    view = consolidate_events(fixture(*articles))
    assert not events(view)
    assert len(view["eventConsolidation"]["review"]) == 2
    unrelated = consolidate_events(fixture(articles[0],articles[1], associations={}))
    assert not events(unrelated)


def test_stable_anchor_incremental_and_no_invented_date_or_availability():
    a = article("a", "Alpha anuncia inversión para ampliar planta industrial", incorporatedAt=STAMP-5)
    b = article("b", a["label"], incorporatedAt=STAMP)
    first, = events(consolidate_events(fixture(a,b)))
    c = article("c", a["label"], incorporatedAt=STAMP+2)
    later, = events(consolidate_events(fixture(c,b,a)))
    assert first["id"] == later["id"] and later["eventGroup"]["availableAt"] == STAMP+2
    c["incorporatedAt"] = None
    group, = events(consolidate_events(fixture(a,b,c)))
    assert group["eventGroup"]["availableAt"] is None and group["eventDate"] is None


def test_articles_and_claims_without_evidence_remain_visible():
    g = fixture(article("a","Alpha anuncia inversión para ampliar planta industrial"),
                article("b","Alpha anuncia inversión para ampliar planta industrial"))
    g["nodes"][-1]["sources"] = []
    view = consolidate_events(g)
    assert not events(view) and view["eventConsolidation"]["articles"] == 2


def test_export_and_visible_view_use_same_grouping_and_no_future(api, db):  # noqa: F811
    account = login(api)
    at = datetime.now(ZONE)
    stamp = int(at.timestamp())
    title = "Edenor anuncia inversión para ampliar planta de energía industrial"
    with transaction(db) as c:
        for digest, url, found in [("a","https://n.test/a",stamp-5),("b","https://n.test/b",stamp-2),
                                  ("dup","https://n.test/a?utm_source=x",stamp-3),("future","https://n.test/c",stamp+3600)]:
            c.execute(free_news_notes.insert().values(symbol="EDN",digest=digest,source="yahoo",title=title,
                medium="Medio",url=url,summary="Nota",published_at=stamp-60,found_at=found))
        view = news_free.en_el_grafo(c, account, None, at, full=True)
        group, = events(view)
        assert len(group["eventGroup"]["articles"]) == 2
        assert len(view["sources"]) == 2 and view["eventConsolidation"]["linkedArticles"] == 2
        assert c.scalar(sa.select(sa.func.count()).select_from(news_graph_versions)) == 0
    actual = api.get("/api/news/export", params={"full":True})
    assert actual.status_code == 200
    data = actual.json()
    assert events(data["graph"])[0]["id"] == group["id"]
    assert data["quality"]["danglingReferences"] == 0
