"""Decisión 44: las entidades se fusionan por nombre; los hechos conservan la regla prudente."""

from backend import news


def batch(nodes, edges=(), impacts=()):
    return {"nodes": nodes, "edges": list(edges), "impacts": list(impacts), "evidence": [],
            "corporateEvents": [],
            "sources": [{"url": "https://example.test/a", "title": "A"}]}


def node(ident, label, kind="empresa", detail="Descripción", **extra):
    return {"id": ident, "label": label, "kind": kind, "detail": detail, "sources": [0], **extra}


def test_entity_name_ignores_case_accents_punctuation_and_company_suffix():
    assert news.entity_name("Edenor S.A.") == news.entity_name("EDENOR") == "edenor"
    assert news.entity_name("Economía Argentina") == news.entity_name("economia  argentina")
    assert news.entity_name("Edenor Inversiones SAU") != news.entity_name("Edenor")
    assert news.entity_name("Banco Galicia") != news.entity_name("Grupo Financiero Galicia")


def test_same_entity_with_other_description_or_kind_is_one_node_keeping_descriptions():
    merged = news.merge_graph(None, batch([
        node("a", "Javier Milei", "persona", "Presidente de Argentina"),
        node("b", "javier milei", "persona", "Presidente argentino", eventDate="2026-12-15"),
        node("c", "Economía Argentina", "contexto", "Entró en recesión"),
        node("d", "Economia Argentina", "contexto", "Desempeño macroeconómico"),
    ]))
    names = [n["label"] for n in merged["nodes"]]
    assert sorted(names) == ["Economía Argentina", "Javier Milei"]
    milei = next(n for n in merged["nodes"] if n["label"] == "Javier Milei")
    assert milei["detail"] == "Presidente de Argentina"
    assert milei["otherDetails"] == ["Presidente argentino"]
    assert milei["eventDate"] == "2026-12-15"  # completa lo que faltaba


def test_facts_with_different_descriptions_stay_separate():
    merged = news.merge_graph(None, batch([
        node("a", "Ajuste tarifario", "noticia", "Aumento del 2%", eventDate="2026-12-01"),
        node("b", "Ajuste tarifario", "noticia", "Aumento del 3%", eventDate="2026-12-01"),
        node("c", "Recesión", "contexto", "Caída del PBI", eventDate="2026-12-16"),
        node("d", "Recesión", "contexto", "Caída del PBI", eventDate="2026-09-30"),
    ]))
    assert len(merged["nodes"]) == 4


def test_edges_and_impacts_follow_merged_nodes_without_self_loops():
    merged = news.merge_graph(None, batch(
        [node("a", "Edenor"), node("b", "Edenor S.A."),
         node("h", "Ajuste", "noticia", "Hecho", eventDate="2026-12-01")],
        edges=[{"from": "h", "to": "a", "label": "afecta", "sources": [0]},
               {"from": "h", "to": "b", "label": "afecta", "sources": [0]},
               {"from": "a", "to": "b", "label": "es", "sources": [0]}],
        impacts=[{"event": "h", "affected": "a", "direction": "positiva", "sources": [0]},
                 {"event": "h", "affected": "b", "direction": "positiva", "sources": [0]}],
    ))
    ids = {n["id"] for n in merged["nodes"]}
    assert len(ids) == 2
    assert len(merged["edges"]) == 1 and len(merged["impacts"]) == 1
    assert all(e["from"] in ids and e["to"] in ids for e in merged["edges"])


def test_previous_duplicates_are_consolidated_on_the_next_incorporation():
    legacy = batch([node("x1", "YPF", "empresa", "Petrolera"),
                    node("x2", "YPF S.A.", "empresa", "Empresa energética"),
                    node("x3", "YPF", "contexto", "Otra descripción")])
    merged = news.merge_graph(legacy, batch([node("n1", "Pampa Energía")]))
    assert sorted(n["label"] for n in merged["nodes"]) == ["Pampa Energía", "YPF", "YPF"]
    again = news.merge_graph(merged, batch([node("n2", "ypf")]))
    assert len(again["nodes"]) == 3 and again["nodes"][0]["id"] == merged["nodes"][0]["id"]
