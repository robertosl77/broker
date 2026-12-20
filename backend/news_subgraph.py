"""Consulta local de conocimiento relevante al corte real, sin llamadas a IA."""

import hashlib
import json
import unicodedata
from datetime import datetime

import sqlalchemy as sa

from .simulation import ZONE
from .store import news_graph_versions, news_research_tasks


def _tokens(text):
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return {t for t in "".join(ch if ch.isalnum() else " " for ch in plain.lower()).split()}


def resolve_entities(data, symbol, name):
    """Entidades-empresa cuyo nombre contiene el del catálogo, o el símbolo exacto.

    Resolución conservadora contra el catálogo de prueba (símbolo, nombre). Nunca
    toca sectores ni noticias; el resultado se informa como inferido por nombre.
    """
    wanted, ticker = _tokens(name), symbol.lower()
    return sorted(
        n["id"] for n in data["nodes"]
        if n.get("kind") == "empresa"
        and (wanted <= _tokens(n["label"]) or ticker in _tokens(n["label"])))


def digest(result):
    """Huella del conocimiento entregado, independiente del corte y de la versión."""
    body = {key: result[key] for key in ("nodes", "edges", "impacts", "sources")}
    return hashlib.sha256(json.dumps(
        body, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:24]


def subgraph(c, account, instrument, entity_ids, scopes, start_ms, cutoff_ms,
             max_depth, max_nodes, catalog_name=None):
    """Identidades conciliadas y límites explícitos suministrados por el consumidor.

    Si entity_ids es None se resuelven desde catalog_name; la resolución se
    informa en el resultado para que el consumidor declare la limitación.
    """
    if start_ms >= cutoff_ms or max_depth < 1 or max_nodes < 1:
        raise ValueError("Intervalo o límites inválidos")
    scopes = sorted(set(scopes))
    seeds = set(entity_ids or ())
    row = c.execute(news_graph_versions.select().where(
        news_graph_versions.c.account_id == account,
        news_graph_versions.c.incorporated_at <= cutoff_ms,
    ).order_by(news_graph_versions.c.version.desc()).limit(1)).mappings().first()
    gaps = []
    for kind, key in scopes:
        t = news_research_tasks.c
        windows = c.execute(sa.select(t.window_start, t.window_end).where(
            t.account_id == account, t.scope_kind == kind, t.scope_key == key,
            t.status == "completed", t.completed_at <= cutoff_ms,
            t.graph_version.is_not(None), t.window_end > start_ms,
            t.window_start < cutoff_ms,
        ).order_by(t.window_start)).all()
        cursor = start_ms
        for left, right in windows:
            if left > cursor:
                gaps.append(dict(scopeKind=kind, scopeKey=key, start=cursor,
                                 end=min(left, cutoff_ms)))
            cursor = max(cursor, right)
        if cursor < cutoff_ms:
            gaps.append(dict(scopeKind=kind, scopeKey=key, start=cursor, end=cutoff_ms))
    result = dict(instrument=instrument, cutoff=cutoff_ms,
                  resolution=dict(method="provided" if entity_ids else None, matched=[]),
                  graphVersion=row["version"] if row else None,
                  coverage=dict(status="unknown" if not scopes or not row else
                                ("partial" if gaps else "covered"), missing=gaps),
                  nodes=[], edges=[], impacts=[], sources=[], evidence=[],
                  omitted=[], unresolvedEntityIds=sorted(seeds), digest=None)
    if not row:
        return result
    data = row["data"]
    if entity_ids is None:
        if catalog_name is None:
            raise ValueError("Se requiere identidad o nombre de catálogo")
        seeds = set(resolve_entities(data, instrument, catalog_name))
        result["resolution"] = dict(method="catalog-name", matched=sorted(seeds))
        result["unresolvedEntityIds"] = sorted(seeds)
    else:
        result["resolution"]["matched"] = sorted(seeds)
    day = datetime.fromtimestamp(cutoff_ms / 1000, ZONE).date().isoformat()
    nodes = {n["id"]: n for n in data["nodes"]
             if not n.get("validTo") or n["validTo"] >= day}
    result["unresolvedEntityIds"] = sorted(seeds - nodes.keys())
    # Una relación vencida al corte no se entrega; una futura ya conocida se marca.
    edges = [{**e, **({"notYetEffective": True}
                      if e.get("validFrom") and e["validFrom"] > day else {})}
             for e in data["edges"]
             if e["from"] in nodes and e["to"] in nodes
             and not (e.get("validTo") and e["validTo"] < day)]
    for key, node in nodes.items():
        if node.get("validFrom") and node["validFrom"] > day:
            nodes[key] = {**node, "notYetEffective": True}
    impacts = [i for i in data.get("impacts", [])
               if i["event"] in nodes and i["affected"] in nodes]
    adjacency = {key: set() for key in nodes}
    for a, b in [(e["from"], e["to"]) for e in edges] + [
            (i["event"], i["affected"]) for i in impacts]:
        adjacency[a].add(b)
        adjacency[b].add(a)
    distance = {key: 0 for key in seeds & nodes.keys()}
    frontier = set(distance)
    for depth in range(1, max_depth + 1):
        frontier = {other for key in frontier for other in adjacency[key]} - distance.keys()
        distance.update({key: depth for key in frontier})
    ordered = sorted(distance, key=lambda key: (distance[key], key))
    selected = set(ordered[:max_nodes])
    result["omitted"] = ordered[max_nodes:]
    result["depthBoundary"] = sorted({other for key in selected
                                      for other in adjacency[key] if other not in distance})
    result["nodes"] = [{**nodes[key], "distance": distance[key]}
                       for key in ordered if key in selected]
    result["edges"] = [e for e in edges if {e["from"], e["to"]} <= selected]
    result["impacts"] = [i for i in impacts if {i["event"], i["affected"]} <= selected]
    refs = sorted({ref for item in result["nodes"] + result["edges"] + result["impacts"]
                   for ref in item["sources"]})
    result["sources"] = [{"id": ref, **data["sources"][ref]} for ref in refs]
    result["evidence"] = [{**e, "sources": sorted(set(e["sources"]) & set(refs))}
                          for e in data.get("evidence", []) if set(e["sources"]) & set(refs)]
    result["digest"] = digest(result)
    result["provider"] = data.get("provider")
    result["model"] = data.get("model")
    return result
