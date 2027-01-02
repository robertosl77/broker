from copy import deepcopy
from datetime import datetime

from backend import listas, news, news_free
from backend.company_identity import CompanyDictionary, review_candidates
from backend.company_graph_quality import improves_incomplete
from backend.store import transaction
from backend.worker import ZONE
from test_broker import api, db, login  # noqa: F401
from test_company_graphs import _profile, _saved
from test_news_graph_review import graph, node


def profile(root, name, aliases, identifiers=None):
    data = _profile(root, [(root, name)], [], identifiers)
    data["nodes"][0]["kind"] = "empresa"
    data["identityAliases"] = [{"name": a, "source": "Fuente de prueba"} for a in aliases]
    return data


def test_dictionary_matches_aliases_without_merging_instruments_or_subsidiaries(api, db):
    account = login(api)
    at = datetime(2027, 1, 2, 12, tzinfo=ZONE)
    with transaction(db) as c:
        listas.anotar(c, account, "real", "GGAL", False)
        _saved(c, "GGAL", int(at.timestamp()), profile("cik:0001114700", "Grupo Financiero Galicia", ["Grupo Galicia"]))
        base = graph(node("a", "Grupo Galicia"), node("b", "Grupo Financiero Galicia"),
                     node("i", "GGAL"), node("s", "Banco Galicia"),
                     node("m", "Micron"), node("m2", "Micron Technology"),
                     node("h", "Nota A", "noticia"), node("j", "Nota B", "noticia"))
        base["sources"] = [{"title": "A", "url": "https://example.test/a"}, {"title": "B", "url": "https://example.test/b"}]
        base["edges"] = [{"from":"i","to":"b","label":"instrumento de","sources":[0]},
                         {"from":"h","to":"a","label":"menciona","sources":[0]},
                         {"from":"j","to":"b","label":"menciona","sources":[1]}]
        base["impacts"] = [{"event":"h","affected":"a","direction":"incierta","sources":[0]}]
        original = deepcopy(base)
        view = news_free.en_el_grafo(c, account, base, at)
        assert base == original
        issuer = next(n for n in view["nodes"] if n["label"] == "Grupo Financiero Galicia")
        assert issuer["companyIdentity"]["id"] == "cik:0001114700"
        assert issuer["companyGraph"]["modes"]["real"] is True
        assert "Grupo Galicia" in issuer["aliases"] and "GGAL" in issuer["aliases"]
        assert len([n for n in view["nodes"] if n["kind"] == "empresa"]) == 4
        assert next(n for n in view["nodes"] if n["label"] == "GGAL")["kind"] == "instrumento"
        assert sum(e["to"] == issuer["id"] for e in view["edges"]) == 3
        assert view["impacts"][0]["affected"] == issuer["id"]
        assert news.graph_quality(view)["danglingReferences"] == 0
        assert any(set(p["labels"]) == {"Micron", "Micron Technology"} for p in view["identityReview"])
        assert len(view["sources"]) == 2


def test_ambiguous_aliases_and_cik_qid_bridge():
    cat = {s: {"name": name} for s, name in [("AAA", "Alpha"), ("BBB", "Beta"), ("CCC", "Gamma")]}
    rows = {"AAA":{"data":profile("cik:0000000001", "Alpha", ["Compartida"], {"cik":"0000000001","wikidata":"Q1"})},
            "BBB":{"data":profile("wikidata:Q1", "Alpha", ["Otro nombre"], {"wikidata":"Q1"})},
            "CCC":{"data":profile("cik:0000000002", "Gamma", ["Compartida"])}}
    d = CompanyDictionary(cat, rows)
    assert d.resolve("Otro nombre")["id"] == "cik:0000000001"
    assert d.resolve("Compartida") is None
    assert d.describe("Compartida")["state"] == "ambiguous"
    assert d.resolve("Alpha Subsidiaria") is None
    assert d.resolve("Alpha S.A.") is None
    assert d.resolve("Alpha")["symbols"] == ["AAA","BBB"]
    rows["CCC"]["data"]["identityVerified"] = False
    d = CompanyDictionary(cat, rows)
    assert d.resolve("Gamma") is None
    assert d.resolve("Compartida")["id"] == "cik:0000000001"


def test_legacy_aliases_and_unverified_catalog_collision():
    a = profile("cik:0000000001", "Alpha", [])
    a["aliases"] = ["Nombre previo contrastado"]
    rows = {"AAA":{"data":a}}
    d = CompanyDictionary({"AAA":{"name":"Alpha"},"BBB":{"name":"Nombre previo contrastado"}}, rows)
    assert d.resolve("Nombre previo contrastado") is None
    assert d.describe("Nombre previo contrastado")["state"] == "ambiguous"
    assert d.resolve("Alpha")["id"] == a["entity"]


def test_alias_enrichment_counts_as_improvement_without_erasing_prior_evidence():
    old = profile("cik:0000000001", "Alpha", ["A"])
    new = deepcopy(old)
    new["identityAliases"].append({"name":"Alpha nueva", "source":"Prueba"})
    assert improves_incomplete(old, new)
    assert not improves_incomplete(new, old)


def test_unverified_catalog_does_not_merge_different_nodes(api, db):
    account = login(api)
    at = datetime(2027, 1, 2, 12, tzinfo=ZONE)
    with transaction(db) as c:
        view = news_free.en_el_grafo(c, account, graph(node("a","EDN"), node("b","Edenor")), at)
        assert len(view["nodes"]) == 2
        assert all(n["companyIdentity"]["state"] == "unresolved" for n in view["nodes"])


def test_candidates_do_not_assert_identity():
    candidates = review_candidates([node("1","Eni"),node("2","Eni S.p.A."),node("3","Edenor Inversiones SAU"),node("4","Edenor")])
    assert any(set(p["nodes"]) == {"1","2"} for p in candidates)
    assert any(set(p["nodes"]) == {"3","4"} for p in candidates)
