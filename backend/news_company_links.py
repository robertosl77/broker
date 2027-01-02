"""Puente de lectura entre noticias y perfiles empresariales propios.

La coincidencia de un nombre/alias en el catálogo no acredita que una nota
se refiera inequívocamente a esa empresa. Solo se usa en el visor.
"""
import sqlalchemy as sa

from . import company_graphs
from .company_identity import CompanyDictionary
from .news_identity import company_key, exact_company
from .store import company_graphs as profiles


def universe(c, account):
    """Catálogo propio conocido, incluidas archivadas, en ambos modos."""
    result = {}
    for mode in ("simulation", "real"):
        for symbol, item in company_graphs.known_catalog(c, account, mode).items():
            modes = result.get(symbol, {}).get("modes", {})
            result[symbol] = {**item, "modes": {**modes, mode: item["archived"]}}
    return dict(sorted(result.items()))


class CompanyLinks:
    def __init__(self, c, account):
        self.catalog = universe(c, account)
        rows = c.execute(sa.select(profiles.c.symbol, profiles.c.version, profiles.c.updated_at,
                                   profiles.c.status, profiles.c.data).where(
                                       profiles.c.symbol.in_(self.catalog))).mappings().all()
        self.rows = {row["symbol"]: row for row in rows}
        self.dictionary = CompanyDictionary(self.catalog, self.rows)
        self.names = {}
        for symbol, item in self.catalog.items():
            row = self.rows.get(symbol)
            data = row["data"] if row else None
            names = [item["name"]]
            if data and data.get("identityVerified"):
                names.extend(data.get("aliases", []))
                names.extend(a["name"] for a in data.get("identityAliases", []) if a.get("name"))
                names.extend(n["label"] for n in data.get("nodes", [])
                             if n["id"] == data.get("entity") and n.get("kind") == "empresa")
            self.names[symbol] = tuple(names)

    def matches(self, node):
        if node.get("kind") != "empresa":
            return []
        label = node.get("label", "")
        return [s for s, names in self.names.items() if exact_company(label, s, names)]

    def identity(self, node):
        if node.get("kind") != "empresa" or node.get("_instrumentRole"):
            return None
        info = self.describe(node)
        return info["id"] if info["state"] == "matched" else None

    def describe(self, node):
        info = self.dictionary.describe(node["label"])
        # Los alias legados no acreditan identidad; si contradicen el perfil,
        # impiden la fusión en lugar de propagar el error.
        if info["state"] == "matched":
            conflicts = set()
            for alias in node.get("aliases", []):
                roots, _ = self.dictionary.candidates(alias)
                conflicts.update(roots - {info["id"]})
            if conflicts:
                return {"state": "ambiguous", "candidates": sorted(conflicts | {info["id"]}),
                        "unverifiedSymbols": []}
        return info

    def target(self, node):
        if node.get("kind") != "empresa" or node.get("_instrumentRole"):
            return None
        info = self.describe(node)
        if info["state"] == "ambiguous":
            return None
        candidates = info["symbols"] if info["state"] == "matched" else info["unverifiedSymbols"]
        if len(candidates) != 1:
            return None
        symbol = candidates[0]
        row = self.rows.get(symbol)
        if not row or not row["data"]:
            return None
        return {"symbol": symbol, "name": self.catalog[symbol]["name"],
                "modes": self.catalog[symbol]["modes"], "version": row["version"],
                "match": "name", "identityVerified": bool(row["data"].get("identityVerified"))}

    def stamp(self):
        return (tuple((s, r["name"], tuple(r["modes"].items())) for s, r in self.catalog.items()),
                tuple(sorted((s, r["version"], r["updated_at"], r["status"]) for s, r in self.rows.items())))

    def named_node(self, symbol, base):
        """Etiqueta equivalente única de un nodo existente, sin usar subcadenas."""
        names = self.names[symbol]
        candidates = [n for n in (base or {}).get("nodes", [])
                      if n.get("kind") == "empresa" and exact_company(n["label"], symbol, names)
                      and self.matches(n) == [symbol]]
        # Una etiqueta ya normalizada exacta sirve incluso si hay copias.
        preferred = company_key(self.catalog[symbol]["name"], symbol)
        candidates.sort(key=lambda n: (company_key(n["label"], symbol) != preferred, n["id"]))
        return candidates[0] if candidates else None
