"""Identidad conservadora y referencias de artículos. Sin red ni heurística causal."""
import re
import unicodedata
from urllib.parse import parse_qsl, urlsplit, urlunsplit

LEGAL_END = re.compile(r"\b(?:s\.?\s*a\.?\s*u?\.?|s\.?\s*r\.?\s*l\.?|inc\.?|corp\.?|corporation|ltd\.?|limited|plc|saic)$", re.I)
TRACKING = {"fbclid", "gclid", "dclid", "mc_cid", "mc_eid"}


def name_key(label, symbol=None, company=False):
    """Nombre completo; no resolver por substring ni confundir una filial con la matriz."""
    raw = unicodedata.normalize("NFKD", str(label or "").casefold())
    raw = "".join(ch for ch in raw if not unicodedata.combining(ch)).strip()
    if company:
        raw = re.sub(r"^(?:cedears?|adr|acciones?)\s+", "", raw)
        if symbol:
            raw = re.sub(r"\s*\(" + re.escape(symbol.casefold()) + r"\)\s*$", "", raw)
        raw = re.sub(r"[,\s]+$", "", raw)
        raw = LEGAL_END.sub("", raw).strip(" ,.")
    return " ".join(re.findall(r"[a-z0-9]+", raw))


def company_key(label, symbol=None):
    return name_key(label, symbol, company=True)


def exact_company(label, symbol, names):
    # Aceptar ticker aislado o sufijo explícito de un nombre exacto, no una
    # palabra contenida en el nombre de otra entidad.
    key = company_key(label, symbol)
    return bool(key and key in {company_key(n, symbol) for n in (*names, symbol)})


def article_url(url):
    """Normalizar solo parámetros inequívocos de rastreo. No seguir redirecciones."""
    try:
        p = urlsplit(url)
        if p.scheme.lower() != "https" or not p.hostname or p.username or p.password:
            return url
        host = p.hostname
        authority = f"[{host}]" if ":" in host else host
        if p.port not in (None, 443):
            authority += f":{p.port}"
        # Conservar orden, parámetros/fragmentos significativos y encoding original.
        parts = [frag for frag in p.query.split("&") if frag]
        kept = []
        for frag in parts:
            keys = parse_qsl(frag, keep_blank_values=True)
            k = keys[0][0].lower() if keys else frag.lower()
            if not (k.startswith("utm_") or k in TRACKING):
                kept.append(frag)
        return urlunsplit(("https", authority, p.path or "/", "&".join(kept), p.fragment))
    except (TypeError, ValueError):
        return url


def is_redirect(url):
    try:
        p = urlsplit(url)
        host = p.hostname or ""
        return host == "news.google.com" or host == "vertexaisearch.cloud.google.com" or (
            host in ("google.com", "www.google.com") and p.path == "/url")
    except (TypeError, ValueError):
        return False
