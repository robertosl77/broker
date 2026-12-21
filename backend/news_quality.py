"""Diagnóstico de una instantánea de noticias, sin modificar datos ni consultar IA."""

import re
import unicodedata
from datetime import date
from urllib.parse import urlsplit


ENTITY_KINDS = {"empresa", "sector", "institucion", "persona"}


def _date(value):
    """Solo fechas explícitas y válidas del contrato YYYY-MM-DD."""
    if not isinstance(value, str):
        return None
    try:
        parsed = date.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.isoformat() == value else None


def _category(node):
    """Misma distinción estructural/temporal que la fusión de I-011."""
    kind = node.get("kind")
    if kind in ENTITY_KINDS:
        return "entity"
    if kind == "noticia":
        return "event"
    if kind == "contexto":
        if any(node.get(field) for field in ("eventDate", "validFrom", "validTo")):
            return "event"
        return "entity"
    return "unknown"


def _percent(known, total):
    """Una categoría sin observaciones no equivale a 0% de completitud."""
    return round(100 * known / total, 1) if total else None


def _legacy_key(label):
    """Conserva la métrica de coincidencias nominales de las exportaciones V1."""
    text = unicodedata.normalize("NFKD", label.lower())
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = re.sub(r"\b(s\.?a\.?|s\.?r\.?l\.?)\b", "", text)
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def graph_quality(graph, as_of=None):
    """Conserva los campos V1 y añade diagnóstico por semántica y tipo de nodo.

    La fecha de publicación es declarada por el proveedor, no verificada. Los
    grupos de nombres son candidatos a revisión, no identidades resueltas.
    La conectividad combina aristas e impactos y no implica causalidad.
    """
    nodes = graph.get("nodes", [])
    edges = graph.get("edges", [])
    impacts = graph.get("impacts", [])
    sources = graph.get("sources", [])
    node_by_id = {n["id"]: n for n in nodes if n.get("id")}
    dated_refs = {i for i, source in enumerate(sources) if _date(source.get("publishedAt"))}

    def known(items, field):
        return sum(1 for item in items if item.get(field) not in (None, ""))

    def valid_refs(item):
        return {
            ref for ref in (item.get("sources") or [])
            if type(ref) is int and 0 <= ref < len(sources)
        }

    def has_dated_source(item):
        return bool(valid_refs(item) & dated_refs)

    def measures(items):
        events = [n for n in items if _category(n) == "event"]
        dated = sum(_date(n.get("eventDate")) is not None for n in events)
        published = sum(has_dated_source(n) for n in events)
        return {
            "nodes": len(items),
            "temporalNodes": len(events),
            "temporalNodesWithEventDate": dated,
            "percentTemporalEventDateKnown": _percent(dated, len(events)),
            "temporalNodesWithDatedSource": published,
            "percentTemporalWithDatedSource": _percent(published, len(events)),
            "nodesWithEventDate": known(items, "eventDate"),
            "nodesWithValidFrom": known(items, "validFrom"),
            "nodesWithValidTo": known(items, "validTo"),
            "nodesWithConfirmation": known(items, "confirmation"),
            "nodesWithoutValidSource": sum(not valid_refs(n) for n in items),
        }

    groups, by_kind, by_category = {}, {}, {"entity": [], "event": [], "unknown": []}
    for node in nodes:
        groups.setdefault(_legacy_key(node.get("label", "")), []).append(node)
        by_kind.setdefault(node.get("kind", "?"), []).append(node)
        by_category[_category(node)].append(node)
    entities = by_category["entity"]
    events = by_category["event"]

    def dangling(items, left, right):
        return sum(
            item.get(left) not in node_by_id or item.get(right) not in node_by_id
            for item in items
        )

    connected = set()
    explicit_pairs = set()
    for items, left, right in ((edges, "from", "to"), (impacts, "event", "affected")):
        for item in items:
            a, b = item.get(left), item.get(right)
            if a in node_by_id and b in node_by_id and a != b:
                connected.update((a, b))
                if left == "from":
                    explicit_pairs.add(frozenset((a, b)))

    origin_kinds = {}
    for impact in impacts:
        origin = node_by_id.get(impact.get("event"))
        kind = origin.get("kind", "?") if origin else "unresolved"
        origin_kinds[kind] = origin_kinds.get(kind, 0) + 1

    def inverted(items):
        result = 0
        for item in items:
            start, end = _date(item.get("validFrom")), _date(item.get("validTo"))
            result += bool(start and end and start > end)
        return result

    def invalid_dates(items, fields):
        return {
            field: sum(item.get(field) not in (None, "") and _date(item[field]) is None
                       for item in items)
            for field in fields
        }

    def source_host(source):
        try:
            return urlsplit(source.get("url", "")).hostname
        except (TypeError, ValueError):
            return None

    return {
        # Campos históricos de la exportación: no cambiar significado ni nombres.
        "nodes": len(nodes), "edges": len(edges), "sources": len(sources),
        "kinds": {kind: len(items) for kind, items in by_kind.items()},
        "nodesWithEventDate": known(nodes, "eventDate"),
        "nodesWithValidity": known(nodes, "validFrom"),
        "nodesWithConfirmation": known(nodes, "confirmation"),
        "nodesWithoutSources": sum(not n.get("sources") for n in nodes),
        "percentEventDateKnown": _percent(known(nodes, "eventDate"), len(nodes)) or 0.0,
        "impacts": len(impacts),
        "impactsByDirection": {d: sum(i.get("direction") == d for i in impacts)
                               for d in ("positiva", "negativa", "incierta")},
        "impactsWithIntensity": sum(bool(i.get("intensity")) for i in impacts),
        "impactsWithDuration": sum(bool(i.get("duration")) for i in impacts),
        "possibleDuplicates": [[n.get("label", "") for n in group]
                               for group in groups.values() if len(group) > 1],
        # Diagnóstico nuevo: los campos de fecha se interpretan según tipo y categoría.
        "qualityByKind": {kind: measures(items) for kind, items in by_kind.items()},
        "qualityByCategory": {category: measures(items) for category, items in by_category.items()},
        "entitiesWithEventDate": known(entities, "eventDate"),
        "sourcesWithDeclaredPublicationDate": len(dated_refs),
        "percentSourcesWithDeclaredPublicationDate": _percent(len(dated_refs), len(sources)),
        "groundingRedirectReferences": sum(
            source_host(s) == "vertexaisearch.cloud.google.com" for s in sources
        ),
        "futureDatedEvents": (
            sum(bool((event_date := _date(n.get("eventDate"))) and event_date > as_of)
                for n in events) if as_of is not None else None
        ),
        "invalidDateFields": {
            "nodes": invalid_dates(nodes, ("eventDate", "validFrom", "validTo")),
            "edges": invalid_dates(edges, ("validFrom", "validTo")),
            "sources": invalid_dates(sources, ("publishedAt",)),
        },
        "integrity": {
            "duplicateNodeIds": sum(bool(n.get("id")) for n in nodes) - len(node_by_id),
            "danglingEdges": dangling(edges, "from", "to"),
            "danglingImpacts": dangling(impacts, "event", "affected"),
            "itemsWithInvalidSourceRefs": {
                name: sum(any(type(ref) is not int or ref < 0 or ref >= len(sources)
                              for ref in (item.get("sources") or [])) for item in items)
                for name, items in (
                    ("nodes", nodes), ("edges", edges), ("impacts", impacts),
                    ("evidence", graph.get("evidence", [])),
                )
            },
            "nodesWithInvertedValidity": inverted(nodes),
            "edgesWithInvertedValidity": inverted(edges),
            "isolatedNodes": sum(n.get("id") not in connected for n in nodes),
            "isolatedTemporalNodes": sum(n.get("id") not in connected for n in events),
        },
        "impactQuality": {
            "originKinds": origin_kinds,
            "entityOrigins": sum(
                _category(node_by_id[i["event"]]) == "entity"
                for i in impacts if i.get("event") in node_by_id
            ),
            "withoutExplicitRelation": sum(
                frozenset((i.get("event"), i.get("affected"))) not in explicit_pairs
                for i in impacts
            ),
            "withoutValidSource": sum(not valid_refs(i) for i in impacts),
        },
        # Colisión de nombre, no diagnóstico definitivo de duplicado.
        "nameCollisionsByCategory": {
            category: [
                [n.get("label", "") for n in group if _category(n) == category]
                for group in groups.values()
                if sum(_category(n) == category for n in group) > 1
            ]
            for category in by_category
        },
    }
