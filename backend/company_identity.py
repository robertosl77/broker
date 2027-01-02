"""Diccionario de identidad del grafo empresarial, derivado de perfiles persistidos.

No consulta redes ni promueve nombres aportados por noticias a alias contrastados.
"""
import re
from collections import defaultdict

from .news_identity import company_key, name_key


def identity_key(label, symbol=None):
    """Una mención con otro sufijo jurídico no es un alias abreviado."""
    raw = re.sub(r"^(?:cedears?|adr|acciones?)\s+", "", str(label or ""), flags=re.I)
    if symbol:
        raw = re.sub(r"\s*\(" + re.escape(symbol) + r"\)\s*$", "", raw, flags=re.I)
    key = name_key(raw)
    return re.sub(r"\bs a(?: u)?$", lambda m: m[0].replace(" ", ""), key)


def alias_keys(label, symbol):
    return {k for k in (identity_key(label, symbol), company_key(label, symbol)) if k}


def profile_aliases(data, catalog_name=None):
    """Compatibilidad con perfiles v1: los alias ya persistidos siguen siendo útiles."""
    if not data or not data.get("identityVerified"):
        return []
    result = {}
    def add(name, source, url=None):
        if isinstance(name, str) and name.strip():
            result.setdefault((name.strip(), source), {"name": name.strip(), "source": source, **({"url": url} if url else {})})
    for alias in data.get("identityAliases", []):
        add(alias.get("name"), alias.get("source", "Perfil"), alias.get("url"))
    for name in data.get("aliases", []):
        add(name, "Perfil empresarial")
    for n in data.get("nodes", []):
        if n["id"] == data.get("entity"):
            add(n["label"], "Emisor del perfil")
    add(catalog_name, "Catálogo del instrumento contrastado")
    return list(result.values())


class CompanyDictionary:
    """Índice de los perfiles actuales autorizados; un alias compartido nunca decide."""
    def __init__(self, catalog, rows):
        self.entities = {}
        self.by_alias = defaultdict(set)
        self.by_symbol = {}
        self.catalog = catalog
        bridges = defaultdict(set)
        for row in rows.values():
            data = row.get("data") or {}
            ids = data.get("identifiers", {})
            cik, qid = ids.get("cik"), ids.get("wikidata")
            if (data.get("identityVerified") and cik and qid and
                    re.fullmatch(r"\d{10}", cik) and re.fullmatch(r"Q\d+", qid)
                    and data.get("entity") == "cik:" + cik):
                bridges["wikidata:" + qid].add("cik:" + cik)
        for symbol, row in sorted(rows.items()):
            data = row.get("data") or {}
            if not data.get("identityVerified") or not data.get("entity"):
                continue
            root = data["entity"]
            if len(bridges[root]) == 1:
                root = next(iter(bridges[root]))
            names = profile_aliases(data, catalog[symbol]["name"])
            names.append({"name": symbol, "source": "Símbolo del instrumento contrastado"})
            label = next((n["label"] for n in data.get("nodes", []) if n["id"] == data["entity"]), catalog[symbol]["name"])
            entry = self.entities.setdefault(root, {"id": root, "name": label, "aliases": [], "symbols": []})
            entry["symbols"].append(symbol)
            self.by_symbol[symbol] = root
            for a in names:
                # El prefijo CEDEAR del catálogo es una presentación del instrumento:
                # no se convierte por sí solo en un nombre jurídico.
                for key in alias_keys(a["name"], symbol):
                    self.by_alias[key].add(root)
                if a not in entry["aliases"]:
                    entry["aliases"].append(a)
        # También bloquea un nombre si lo reclama un catálogo sin perfil contrastado.
        self.unverified = defaultdict(set)
        for symbol, item in catalog.items():
            if symbol not in self.by_symbol:
                for name in (item["name"], symbol):
                    for key in alias_keys(name, symbol):
                        self.unverified[key].add(symbol)

    def candidates(self, label):
        keys = {identity_key(label)}
        # Quitar solo un ticker explícito, y únicamente si el catálogo lo conoce.
        suffix = re.search(r"\(([^()]*)\)\s*$", str(label))
        if suffix and suffix[1].upper() in self.catalog:
            keys.add(identity_key(label, suffix[1].upper()))
        roots = set().union(*(self.by_alias.get(k, set()) for k in keys))
        unknown = set().union(*(self.unverified.get(k, set()) for k in keys))
        return roots, unknown

    def resolve(self, label):
        roots, unknown = self.candidates(label)
        if len(roots) == 1 and not unknown:
            return self.entities[next(iter(roots))]
        return None

    def describe(self, label):
        roots, unknown = self.candidates(label)
        if len(roots) == 1 and not unknown:
            entry = self.entities[next(iter(roots))]
            return {"state": "matched", **entry}
        return {"state": "ambiguous" if len(roots) + len(unknown) > 1 else "unresolved",
                "candidates": sorted(roots), "unverifiedSymbols": sorted(unknown)}


def review_candidates(nodes):
    """Sugerencias nominales, nunca equivalencias. Sin comparación cuadrática global."""
    names = defaultdict(list)
    for n in nodes:
        if n.get("kind") == "empresa":
            # S.p.A. es una variante no cubierta por el normalizador histórico.
            key = company_key(re.sub(r"\bs\.?\s*p\.?\s*a\.?$", "", n["label"], flags=re.I))
            if key:
                names[key].append(n)
    pairs = set()
    result = []
    for key, group in sorted(names.items()):
        prefix = key.split()[0]
        others = group + (names.get(prefix, []) if prefix != key and len(prefix) >= 3 else [])
        for a in group:
            for b in others:
                if a["id"] == b["id"]:
                    continue
                pair = tuple(sorted((a["id"], b["id"])))
                if pair in pairs:
                    continue
                ia, ib = a.get("companyIdentity", {}), b.get("companyIdentity", {})
                if ia.get("state") == ib.get("state") == "matched":
                    continue  # dos identidades contrastadas distintas no son duplicados
                pairs.add(pair)
                result.append({"nodes": list(pair), "labels": [a["label"], b["label"]],
                               "reason": "nombre coincidente" if b in group else "nombre abreviado posible"})
    return result
