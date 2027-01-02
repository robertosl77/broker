"""Calidad inicial del perfil, independiente del tiempo que lleva guardado."""

# Una arista instrumento→emisor o solo ubicación/país no aporta contexto económico.
ECONOMIC = frozenset(("classified_as", "produces", "distributes", "buys", "uses", "offers", "sells",
                      "operates", "regulated_by", "operates_in", "parent", "subsidiary", "depends_on",
                      "depends_on_technology", "owns"))


def economic_edges(data):
    return [e for e in (data or {}).get("edges", []) if e.get("type") in ECONOMIC]


def incomplete(data):
    """Criterio mínimo del perfil inicial, no certificación económica completa."""
    return not data or not data.get("identityVerified") or bool(data.get("warnings")) or not economic_edges(data)


def _facts(data):
    return {(e.get("from"), e.get("type"), e.get("to"), e.get("validFrom"), e.get("validTo"),
             ev.get("url"), ev.get("status"), ev.get("detail"))
            for e in (data or {}).get("edges", []) if e.get("type") != "represents"
            for ev in (e.get("evidence") or [{}])}


def improves_incomplete(old, new):
    """Una actualización parcial no sustituye una versión sana ni pierde hechos/fuentes previos."""
    if not incomplete(old) or old.get("identityVerified") and not new.get("identityVerified"):
        return False
    before, after = _facts(old), _facts(new)
    if old.get("entity") != new.get("entity"):
        # Únicamente reemplazar una identidad candidata sin hechos por una contrastada.
        return not old.get("identityVerified") and new.get("identityVerified") and not before
    aliases = lambda data: {a["name"] for a in data.get("identityAliases", []) if a.get("name")}
    old_aliases, new_aliases = aliases(old), aliases(new)
    return before <= after and old_aliases <= new_aliases and (
        before < after or old_aliases < new_aliases or not old.get("identityVerified") and new.get("identityVerified"))
