"""Etapa 2 de N7: proponer acontecimientos comunes sin confundirlos con artículos.

Vista derivada, no verificación factual, no inferencia causal ni reescritura de
snapshots. La agrupación es deliberadamente conservadora y auditable.
"""
import hashlib
import itertools
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from zoneinfo import ZoneInfo

from .news_identity import article_url, name_key

METHOD = "lexical-event-v1"
ZONE = ZoneInfo("America/Argentina/Buenos_Aires")
# Criterios técnicos versionados, no reglas económicas ni parámetros de trading.
MIN_COMMON = 3
MIN_TITLE_WORDS = 4
MIN_JACCARD = 0.60
FIGURE_JACCARD = 0.35
MIN_FIGURE_COMMON = 4
STOP = frozenset("""a al ante bajo con como de del desde durante e el ella en entre es esta este
    fue ha hacia la las le lo los mas o para por que se segun sin sobre su sus un una uno unos y ya
    the a an and as at by for from in into is it its of on or over that this to up with will was
    are be been has have had after before about amid says said""".split())
# Contrastes lingüísticos: preservan modalidad/estado y dirección del relato.
# No infieren consecuencias económicas ni catalogan empresas/sectores.
MARKERS = {
    "negacion": {"no", "not", "never", "sin", "without", "niega", "denies", "denied", "desmiente"},
    "prevision": {"podria", "podrian", "could", "might", "would", "forecast", "prediction", "prevision",
                  "preve", "espera", "expects", "expected", "proyecta", "proyectado"},
    "propuesta": {"propone", "propuesta", "propose", "proposes", "proposal", "planea", "plans", "plan"},
    "exploracion": {"eyes", "exploring", "explores", "considering", "considers", "evalua", "estudia", "explora"},
    "acuerdo": {"agrees", "agreed", "agreement", "acuerda", "acordo", "pacta"},
    "ejecucion": {"secures", "secured", "arranges", "arranged", "obtiene", "obtuvo", "completed", "completa", "completado", "installs", "installed", "instalo"},
    "anuncio": {"anuncia", "anuncio", "anuncian", "announces", "announced", "announcement"},
    "aprobacion": {"aprueba", "aprobo", "aprobado", "approves", "approved", "approval", "autoriza", "autorizo", "authorized"},
    "rechazo": {"rechaza", "rechazo", "rechazado", "rejects", "rejected", "denegado", "denied"},
    "suspension": {"suspende", "suspendio", "suspension", "suspends", "suspended", "pausa", "paused"},
    "reanudacion": {"reanuda", "reanudo", "reanudacion", "resumes", "resumed", "restart"},
    "cancelacion": {"cancela", "cancelo", "cancelacion", "cancels", "cancelled", "canceled"},
    "correccion": {"corrige", "correccion", "rectifica", "corrects", "correction", "revises", "revision"},
    "subida": {"sube", "subio", "aumenta", "aumento", "rises", "rose", "gain", "gains", "increase", "increases", "raises", "boosts"},
    "bajada": {"cae", "cayo", "baja", "bajo", "reduce", "recorta", "falls", "fell", "drop", "drops", "cut", "cuts", "lowers", "halving", "halves"},
    "vigencia": {"vigente", "efectivo", "efectiva", "effective", "implements", "implementa"},
}
CONTRASTS = (("aprobacion", "rechazo"), ("suspension", "reanudacion"),
             ("subida", "bajada"), ("anuncio", "cancelacion"), ("prevision", "vigencia"),
             ("propuesta", "vigencia"), ("negacion", "aprobacion"), ("exploracion", "ejecucion"),
             ("exploracion", "acuerdo"), ("prevision", "ejecucion"))
NUMBER = re.compile(r"(?<!\w)(?:[+\-−]\s*)?(?:(?:us\$|u\$s|\$|€|usd|ars|eur)\s*)?"
                    r"\d+(?:[.,]\d+)*(?:\s*(?:%|mil millones\b|millones\b|million\b|billion\b|trillion\b|bn\b|b\b))?",
                    re.I)
PERIOD = re.compile(r"\b(?:[qt][1-4]|[1-4]t)\b", re.I)
PRODUCT_CODE = re.compile(r"\b(?=[a-z0-9]*[a-z])(?=[a-z0-9]*[0-9])[a-z0-9]{2,}\b", re.I)
SCOPE_KINDS = frozenset(("empresa", "institucion", "persona", "sector", "instrumento"))


def day(value):
    """Fecha declarada, nunca fabricada desde otra clase de fecha."""
    if not isinstance(value, str):
        return None
    try:
        if len(value) == 10:
            return date.fromisoformat(value).isoformat()
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return (dt.astimezone(ZONE) if dt.tzinfo else dt).date().isoformat()
    except ValueError:
        return None


def event_day(value):
    return day(value) if isinstance(value, str) and len(value) == 10 else None


def words(text):
    return set(name_key(text).split())


def stem(word):
    # Flexión superficial: evita imponer equivalencias de sentido o traducciones.
    if len(word) > 5 and word.endswith("ciones"):
        return word[:-2]
    if len(word) > 4 and word.endswith("s"):
        return word[:-1]
    return word


def informative(text):
    return {stem(w) for w in words(text) if w not in STOP and len(w) >= 3 and not w.isdigit()}


def markers(text):
    tokens = words(text)
    return frozenset(k for k, options in MARKERS.items() if tokens & options)


def figures(text):
    # Retener signos, unidades y cifras: no equiparar 5 %, $5, $50 ni Q1/Q2.
    def normalize(value):
        key = re.sub(r"\s+", "", value.casefold()).replace("−", "-")
        key = re.sub(r"^(?P<sign>[+-]?)(?:us\$|u\$s|usd)", r"\g<sign>usd", key)
        # Equivalencias de notación, no conversiones de monedas o importes.
        return re.sub(r"(?<=\d)(?:bn|b)$", "billion", key)
    return frozenset(normalize(m[0]) for m in NUMBER.finditer(text)) | frozenset(
        m[0].casefold() for m in PERIOD.finditer(text)) | frozenset(
        m[0].casefold() for m in PRODUCT_CODE.finditer(text)
        if not PERIOD.fullmatch(m[0]) and not re.fullmatch(r"\d+(?:bn|b)", m[0], re.I)
        and not re.fullmatch(r"(?i)(?:usd|ars|eur)\d+", m[0]))


def availability(node):
    value = node.get("incorporatedAt")
    return value if type(value) is int and 0 < value < 10**10 else None


@dataclass(frozen=True)
class Item:
    id: str
    role: str
    title: str
    tokens: frozenset
    numbers: frozenset
    state: frozenset
    detail_state: frozenset
    actual: str | None
    conflicting_date: bool
    published: str | None
    scope: frozenset
    scope_words: frozenset
    actor_positions: tuple
    urls: frozenset
    refs: tuple
    claims: tuple
    topic: str | None
    available: int | None


def prepare(graph):
    nodes = {n["id"]: n for n in graph.get("nodes", [])}
    sources = graph.get("sources", [])
    scopes = defaultdict(set)
    for e in graph.get("edges", []):
        a, b = e.get("from"), e.get("to")
        if a not in nodes or b not in nodes:
            continue
        for item, neighbor in ((a, b), (b, a)):
            if nodes[item].get("kind") == "noticia" and nodes[neighbor].get("kind") in SCOPE_KINDS:
                scopes[item].add(neighbor)
    items = {}
    for n in nodes.values():
        if n.get("kind") != "noticia":
            continue
        label = n.get("label") or ""
        refs = tuple(sorted({i for i in n.get("sources", []) if type(i) is int and 0 <= i < len(sources)}))
        urls = frozenset(article_url(sources[i]["url"]) for i in refs if isinstance(sources[i].get("url"), str))
        published = day(n.get("publishedAt"))
        actual = event_day(n.get("eventDate"))
        actual_claims = {d for d in (actual, *(event_day(v) for v in ((n.get("otherClaims") or {}).get("eventDate") or []))) if d}
        publication_claims = {d for d in (published, *(day(v) for v in (n.get("otherPublishedAt") or []))) if d}
        for i in refs:
            source = sources[i]
            source_days = {d for d in (day(source.get("publishedAt")), *(day(v) for v in (source.get("otherPublishedAt") or []))) if d}
            same_article = (n.get("articleUrl") and isinstance(source.get("url"), str) and
                            article_url(n["articleUrl"]) == article_url(source["url"]))
            if len(source_days) > 1 or same_article:
                publication_claims.update(source_days)
        conflicting_date = len(actual_claims) > 1 or len(publication_claims) > 1
        # Una afirmación previa puede tener varias fuentes de fechas diferentes:
        # si no hay una única fecha de publicación declarada, se deja sin fecha.
        if not published:
            days = {day(sources[i].get("publishedAt")) for i in refs}
            if len(days) == 1:
                published = next(iter(days))
        scope = scopes[n["id"]]
        scope_words, positions = set(), []
        normalized_title = name_key(label)
        for id_ in scope:
            entity = nodes[id_]
            if entity.get("kind") != "sector":
                # Alias del perfil contrastado únicamente; los alias libres no son prueba.
                identity = entity.get("companyIdentity") or {}
                names = [entity.get("label", "")]
                if identity.get("state") == "matched":
                    names.extend(a.get("name", "") for a in identity.get("aliases", []))
                hits = []
                for name in names:
                    scope_words.update(informative(name))
                    key = name_key(name)
                    if key:
                        match = re.search(r"(?<!\w)" + re.escape(key) + r"(?!\w)", normalized_title)
                        if match:
                            hits.append(match.start())
                if hits and entity.get("kind") in ("empresa", "institucion", "persona"):
                    positions.append((min(hits), id_))
        items[n["id"]] = Item(
            n["id"], "article" if n.get("articleUrl") else "legacy_claim",
            name_key(label), frozenset(informative(label)), figures(label),
            markers(label), markers(n.get("detail") or ""),
            actual, conflicting_date, published, frozenset(scope),
            frozenset(scope_words), tuple(id_ for _, id_ in sorted(positions)), urls, refs,
            tuple(n.get(k) for k in ("validFrom", "validTo", "confirmation")),
            n.get("topic"), availability(n),
        )
    return nodes, items


def compatible(a, b, nodes):
    """Devuelve fundamento de coincidencia, o None. Nunca devuelve 'confirmado'."""
    if a.conflicting_date or b.conflicting_date or not a.refs or not b.refs or not a.urls or not b.urls:
        return None
    if a.actual and b.actual and a.actual != b.actual:
        return None
    if any(x and y and x != y for x, y in zip(a.claims, b.claims)):
        return None
    same_actual = bool(a.actual and a.actual == b.actual)
    same_publication = bool(a.published and a.published == b.published)
    if not (same_actual or same_publication):
        return None
    # Dos afirmaciones sin artículo explícito requieren fecha del hecho coincidente.
    if a.role == b.role == "legacy_claim" and not same_actual:
        return None
    # Una cifra adicional en solo uno de los titulares no es una contradicción.
    # Si los dos declaran cifras distintas, mantenerlos separados.
    if (a.numbers and b.numbers and a.numbers != b.numbers) or a.state != b.state:
        return None
    # Un resumen puede denunciar lo contrario de otro aunque el titular parezca igual.
    if any((x in a.detail_state and y in b.detail_state and y not in a.detail_state and x not in b.detail_state)
           or (y in a.detail_state and x in b.detail_state and x not in a.detail_state and y not in b.detail_state)
           for x, y in CONTRASTS):
        return None
    if a.topic and b.topic and a.topic != b.topic and "sin_clasificar" not in (a.topic, b.topic):
        return None
    date_basis = "fecha del hecho declarada coincidente" if same_actual else "día de publicación coincidente"
    if a.title == b.title and len(a.tokens) >= MIN_TITLE_WORDS:
        return {"method": "same_headline", "reason": "titulares normalizados iguales; " + date_basis}
    # La proximidad textual no basta: exigir un actor común, no solo un rubro.
    comparison = similarity(a, b, nodes)
    if not comparison or "opinion" in (a.topic, b.topic):
        return None
    common, score = comparison
    actors_a, actors_b = set(a.actor_positions), set(b.actor_positions)
    common_actors = actors_a & actors_b
    if (len(common_actors) > 1 and
            [i for i in a.actor_positions if i in common_actors] !=
            [i for i in b.actor_positions if i in common_actors]):
        return None
    if actors_a - actors_b and actors_b - actors_a:
        return None
    specific_figure = bool(a.numbers and a.numbers == b.numbers and any(
        ("%" in v or any(unit in v for unit in ("usd", "$", "ars", "eur", "€", "million", "millones", "billion")))
        for v in a.numbers))
    strong_text = len(common) >= MIN_COMMON and score >= MIN_JACCARD
    amount_anchor = specific_figure and len(common) >= MIN_FIGURE_COMMON and score >= FIGURE_JACCARD
    if not (strong_text or amount_anchor):
        return None
    reason = "actor común y contenido próximo" if strong_text else "actor e importe/porcentaje coincidentes, contenido próximo"
    return {"method": "similar_statement", "reason": reason + "; " + date_basis,
            "score": round(score, 3), "sharedWords": sorted(common)}


def similarity(a, b, nodes):
    shared = {i for i in a.scope & b.scope if nodes[i].get("kind") in ("empresa", "institucion", "persona")}
    if not shared:
        return None
    # Comparar contenido una vez retirados los nombres de los actores de ambos textos.
    removal = a.scope_words | b.scope_words
    left, right = a.tokens - removal, b.tokens - removal
    common, total = left & right, left | right
    return common, len(common) / len(total) if total else 0.0


def related_but_distinct(a, b, nodes):
    """Ofrece revisión de cobertura parecida cuando agrupar sería imprudente."""
    if not a.refs or not b.refs or not (a.actual and a.actual == b.actual or
                                       a.published and a.published == b.published):
        return None
    comparison = similarity(a, b, nodes)
    if not comparison:
        return None
    common, score = comparison
    # El indicio adicional de un importe/porcentaje común puede descubrir
    # paráfrasis, pero solo como relación pendiente (no agrupación).
    specific_figure = any(not v.isdigit() and not PERIOD.fullmatch(v) for v in a.numbers & b.numbers)
    if not (len(common) >= MIN_COMMON and score >= MIN_JACCARD or
            len(common) >= MIN_FIGURE_COMMON and score >= FIGURE_JACCARD and specific_figure):
        return None
    reasons = []
    if a.numbers and b.numbers and a.numbers != b.numbers:
        reasons.append("cifras distintas")
    if a.state != b.state:
        reasons.append("modalidad o estado del hecho distintos")
    if a.actual and b.actual and a.actual != b.actual:
        reasons.append("fechas del hecho distintas")
    if a.conflicting_date or b.conflicting_date:
        reasons.append("fechas en conflicto dentro de una fuente o afirmación")
    if a.topic and b.topic and a.topic != b.topic:
        reasons.append("clasificación distinta")
    return {"method": "related_not_grouped", "reason": ", ".join(reasons) or "evidencia insuficiente para unir",
            "score": round(score, 3), "sharedWords": sorted(common)}


def candidate_pairs(items, nodes):
    """Indexar por día/titular o día/actor; no comparar todo el histórico consigo mismo."""
    buckets = defaultdict(list)
    for i in items.values():
        if not i.refs:
            continue
        for kind, value in (("event", i.actual), ("publication", i.published)):
            if not value:
                continue
            if i.title:
                buckets[(kind, value, "title", i.title)].append(i.id)
            for scope in i.scope:
                if nodes[scope].get("kind") in ("empresa", "institucion", "persona"):
                    buckets[(kind, value, "scope", scope)].append(i.id)
    seen = set()
    for ids in buckets.values():
        for pair in itertools.combinations(sorted(ids), 2):
            if pair not in seen:
                seen.add(pair)
                yield pair


def consolidate_events(graph):
    """Agrega una capa candidata navegable, preservando cada nota y afirmación original."""
    # Reconstrucción idempotente; no confiar en agrupaciones anteriores. Solo se
    # quitan los objetos derivados de este método, no hechos del grafo de origen.
    original_nodes = [n for n in graph.get("nodes", []) if not (n.get("kind") == "acontecimiento" and
                      (n.get("eventGroup") or {}).get("algorithm") == METHOD)]
    removed = {n["id"] for n in graph.get("nodes", [])} - {n["id"] for n in original_nodes}
    original_edges = [e for e in graph.get("edges", []) if e.get("from") not in removed and e.get("to") not in removed]
    result = {**graph, "nodes": [dict(n) for n in original_nodes], "edges": list(original_edges)}
    nodes, items = prepare(result)
    for item in items.values():
        n = nodes[item.id]
        n.pop("eventGroupId", None)
        n["newsRole"] = item.role
    pairs, neighbors, related = {}, defaultdict(set), []
    for a, b in candidate_pairs(items, nodes):
        if match := compatible(items[a], items[b], nodes):
            pairs[(a, b)] = match
            neighbors[a].add(b)
            neighbors[b].add(a)
        elif possible := related_but_distinct(items[a], items[b], nodes):
            related.append({"nodes": [a, b], **possible})
    visited, reports, review = set(), [], sorted(related, key=lambda p: p["nodes"])
    grouped = set()
    for first in sorted(neighbors):
        if first in visited:
            continue
        pending, component = [first], set()
        while pending:
            current = pending.pop()
            if current in component:
                continue
            component.add(current)
            pending.extend(neighbors[current] - component)
        visited.update(component)
        members = sorted(component)
        # Usar solo aristas ya halladas; evitar materializar todos los pares
        # ausentes en componentes amplios o ambiguos.
        member_pairs = sorted((a, b) for a in members for b in neighbors[a] if a < b)
        # No usar transitividad: A≈B y B≈C no bastan para decir A≈C.
        if len(member_pairs) != len(members) * (len(members) - 1) // 2:
            review.extend({"nodes": list(p), **pairs[p], "reason": "candidatos incompatibles entre sí; " + pairs[p]["reason"]}
                          for p in member_pairs)
            continue
        group = [items[i] for i in members]
        # El ancla más antigua por disponibilidad conserva normalmente el ID
        # cuando llega otra nota posterior; una corrección de historia puede cambiarlo.
        anchor = min(group, key=lambda i: (i.available is None, i.available or 0, i.id))
        group_id = "event:" + hashlib.sha256((METHOD + ":" + anchor.id).encode()).hexdigest()[:32]
        while group_id in nodes:
            group_id = "event:" + hashlib.sha256(group_id.encode()).hexdigest()[:32]
        source_indices = sorted({i for m in group for i in m.refs})
        dates = sorted({m.actual for m in group if m.actual})
        publications = sorted({m.published for m in group if m.published})
        times = [m.available for m in group]
        available_at = max(times) if all(t is not None for t in times) else None
        group_info = {"algorithm": METHOD, "state": "candidate",
                      "members": members, "articles": [m.id for m in group if m.role == "article"],
                      "claims": [m.id for m in group if m.role == "legacy_claim"],
                      "matches": [{"nodes": list(p), **pairs[p]} for p in member_pairs],
                      "publicationDates": publications,
                      "eventDateEvidence": [{"node": m.id, "date": m.actual} for m in group if m.actual],
                      "referencedEntities": sorted({i for m in group for i in m.scope}),
                      "sourceUrls": len(set().union(*(m.urls for m in group))),
                      "independentSourcesVerified": False, "availableAt": available_at}
        event = {"id": group_id, "kind": "acontecimiento", "label": nodes[anchor.id]["label"],
                 "detail": "Posible acontecimiento común; las notas y afirmaciones originales se conservan. No verifica el hecho ni un impacto.",
                 "eventDate": dates[0] if len(dates) == 1 else None, "validFrom": None, "validTo": None,
                 "confirmation": None, "incorporatedAt": available_at, "sources": source_indices,
                 "eventGroup": group_info}
        result["nodes"].append(event)
        reports.append(group_id)
        grouped.update(members)
        for m in group:
            nodes[m.id]["eventGroupId"] = group_id
            result["edges"].append({"from": m.id, "to": group_id, "label": "posiblemente describe",
                                    "confirmation": "candidata", "sources": list(m.refs),
                                    "derived": METHOD})
    articles = {i.id for i in items.values() if i.role == "article"}
    claims = set(items) - articles
    result["eventConsolidation"] = {
        "algorithm": METHOD, "candidateEvents": len(reports), "articles": len(articles),
        "linkedArticles": len(articles & grouped), "unlinkedArticles": len(articles - grouped),
        "legacyClaims": len(claims), "linkedClaims": len(claims & grouped),
        "review": review, "groups": reports,
    }
    return result
