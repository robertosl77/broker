"""I-095. Fuentes públicas de identidad y relaciones; no analiza noticias ni cotizaciones."""
import os
import re
import time
import unicodedata
from datetime import datetime, UTC
from functools import lru_cache

import requests

from .news_feeds import ARGENTINAS

WD = "https://www.wikidata.org/w/api.php"
SEC = "https://data.sec.gov/submissions/"
SEC_INDEX = "https://www.sec.gov/files/company_tickers.json"
CANONICAL_WD = {"Q12725": "commodity:electricity", "Q663": "commodity:aluminium", "Q183484": "product:gpu"}
SOURCES = (
    {"id": "wikidata", "name": "Wikidata", "key": False, "state": "active"},
    {"id": "sec", "name": "SEC EDGAR", "key": False, "state": "active"},
    {"id": "primary", "name": "Informes empresariales y reguladores", "key": False, "state": "reference"},
    {"id": "gleif", "name": "GLEIF", "key": False, "state": "planned"},
    {"id": "cnv", "name": "CNV", "key": False, "state": "planned"},
    {"id": "byma", "name": "BYMA Instruments / News", "key": None, "state": "planned"},
)

# Estructura inicial, contrastada manualmente el 31/12/2026. No son hechos de noticias ni inferencias de impacto.
# El ID Q/CIK se aplica solo si símbolo y nombre identifican a la misma empresa.
EDN = "https://www.sec.gov/Archives/edgar/data/1395213/000129281426002270/ednform20f_2025.htm"
YPF = "https://www.sec.gov/Archives/edgar/data/904851/000119312526126363/d95578d20f.htm"
ALUA = "https://www.aluar.com.ar/assets/admin/archivos/menu_principal/pdf/132/Reporte-sostenibilidad-2024-2025.pdf"
NVDA = "https://www.sec.gov/Archives/edgar/data/1045810/000104581026000021/nvda-20260125.htm"
MSFT = "https://www.sec.gov/Archives/edgar/data/789019/000119312526323660/msft-20260630.htm"
AZURE = "https://azure.microsoft.com/en-us/blog/microsoft-and-nvidia-accelerate-ai-development-and-performance/"
ENRE = "https://www.argentina.gob.ar/enre/competencias-del-enre/distribucion"
# (CIK, QID, aliases, relaciones (tipo, id, etiqueta, clase, fuente, explicación))
KNOWN = {
    "EDN": ("0001395213", "Q2843192", ("Edenor", "Empresa Distribuidora y Comercializadora Norte"), (
        ("distributes", "activity:ar:electricity_distribution", "Distribución eléctrica", "rubro", EDN, "Concesión de distribución y venta de electricidad."),
        ("buys", "commodity:electricity", "Electricidad mayorista", "insumo", EDN, "Compra electricidad en el mercado mayorista."),
        ("regulated_by", "regulator:ar:enre", "ENRE", "organismo", ENRE, "Distribución eléctrica de jurisdicción nacional en AMBA."),
        ("operates_in", "market:ar:amba", "AMBA", "mercado", ENRE, "Ámbito de la concesión."))),
    "YPF": ("0000904851", "Q2006989", ("YPF",), (
        ("operates", "activity:oil_refining", "Refinación de petróleo", "rubro", YPF, "Segmento downstream."),
        ("uses", "commodity:crude_oil", "Petróleo crudo", "insumo", YPF, "Refinación de crudo."),
        ("sells", "commodity:crude_oil", "Petróleo crudo", "producto", YPF, "Comercialización de crudo."),
        ("sells", "product:fuels", "Combustibles", "producto", YPF, "Comercialización de productos refinados."))),
    "ALUA": (None, "Q2840527", ("Aluar", "Aluar Aluminio Argentino"), (
        ("produces", "commodity:aluminium", "Aluminio", "producto", ALUA, "Producción primaria y elaborados."),
        ("uses", "commodity:alumina", "Alúmina", "insumo", ALUA, "Proceso de electrólisis de óxido de aluminio."),
        ("uses", "commodity:electricity", "Electricidad", "insumo", ALUA, "Consumo eléctrico del proceso industrial."),
        ("operates", "activity:electricity_generation", "Generación eléctrica", "rubro", ALUA, "Actividad de generación y comercialización energética."))),
    "NVDA": ("0001045810", "Q182477", ("NVIDIA",), (
        ("depends_on", "cik:0001046179", "TSMC", "empresa", NVDA, "Fabricación de obleas por terceros."),
        ("depends_on", "wikidata:Q20718", "Samsung Electronics", "empresa", NVDA, "Fabricación de obleas por terceros."),
        ("offers", "product:gpu", "Procesadores gráficos (GPU)", "producto", NVDA, "Diseño de procesadores y plataformas de computación."))),
    "MSFT": ("0000789019", "Q2283", ("Microsoft",), (
        ("operates", "activity:cloud", "Servicios en la nube", "rubro", MSFT, "Azure y servicios de nube."),
        ("depends_on_technology", "cik:0001045810", "NVIDIA", "empresa", AZURE, "Uso de tecnología NVIDIA en Azure; no prueba contrato directo."),
        ("uses", "product:gpu", "Procesadores gráficos (GPU)", "insumo", MSFT, "Infraestructura de centros de datos."))),
    "TSM": ("0001046179", "Q713418", ("TSMC", "Taiwan Semiconductor Manufacturing"), ()),
    "GGAL": ("0001114700", "Q3118234", ("Grupo Financiero Galicia", "Grupo Galicia"), ()),
}

def normalized(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    tokens = re.findall(r"[a-z0-9]+", s)
    return " ".join(t for t in tokens if t not in {"s", "a", "sa", "saic", "inc", "corp", "corporation", "company", "co", "ltd", "limited", "sociedad", "anonima", "cedear", "cedears", "adr", "ads", "accion", "acciones", "class", "clase"})

def compatible(a, b):
    x, y = normalized(a), normalized(b)
    return bool(x and y and (x == y or (len(x) >= 4 and (" " + x + " ") in (" " + y + " ")) or (len(y) >= 4 and (" " + y + " ") in (" " + x + " "))))

class SourceProblem(RuntimeError):
    """Solo diagnóstico seguro: no incluir cuerpos, URL, credenciales ni excepciones crudas."""
    def __init__(self, status, detail, http=None):
        super().__init__(detail)
        self.status, self.detail, self.http = status, detail, http


def get_json(url, params=None):
    # Identificación real de la aplicación; nunca simular navegador ni pedir API key.
    default_agent = "Broker/1.0 (https://github.com/robertosl77/broker)"
    variable = "BROKER_WIKIDATA_USER_AGENT" if url == WD else "BROKER_SEC_USER_AGENT"
    agent = os.getenv(variable, default_agent)
    try:
        r = requests.get(url, params=params, headers={"User-Agent": agent, "Accept": "application/json"}, timeout=(5, 18))
        r.raise_for_status()
    except requests.HTTPError as e:
        status = e.response.status_code if e.response is not None else None
        raise SourceProblem("http_error", f"HTTP {status}" if status is not None else "Error HTTP sin código.", status) from None
    except requests.exceptions.SSLError:
        raise SourceProblem("tls_error", "Falló la verificación TLS/certificado.") from None
    except requests.Timeout:
        raise SourceProblem("timeout", "Tiempo de espera agotado.") from None
    except requests.ConnectionError:
        raise SourceProblem("connection_error", "No se pudo conectar (red, DNS o proxy).") from None
    except requests.RequestException:
        raise SourceProblem("connection_error", "No se obtuvo respuesta del proveedor.") from None
    try:
        data = r.json()
    except ValueError:
        raise SourceProblem("invalid_response", "La respuesta no es JSON válido.") from None
    if not isinstance(data, dict):
        raise SourceProblem("invalid_response", "Formato inesperado de respuesta JSON.")
    if "error" in data:
        raw = data["error"]
        code = raw.get("code") if isinstance(raw, dict) else None
        safe = code if code in ("maxlag", "ratelimited", "readonly", "permissiondenied") else None
        raise SourceProblem("api_error", "La API devolvió un error" + (f" ({safe})." if safe else "."))
    return data


def diagnostic(source, step, status, detail, *, query=None, http=None):
    d = {"source": source, "step": step, "status": status, "detail": detail}
    if query is not None:
        d["query"] = str(query)[:120]
    if http is not None:
        d["httpStatus"] = http
    return d


def failure(source, step, exc, *, query=None):
    if isinstance(exc, SourceProblem):
        return diagnostic(source, step, exc.status, exc.detail, query=query, http=exc.http)
    status = "invalid_response" if isinstance(exc, (KeyError, TypeError, AttributeError, IndexError, ValueError)) else "unavailable"
    return diagnostic(source, step, status,
                      "Formato o campos de respuesta inesperados." if status == "invalid_response" else "No se pudo consultar la fuente.", query=query)

@lru_cache(maxsize=1)
def _sec_index(day):
    return tuple(get_json(SEC_INDEX).values())

def values(entity, prop):
    out = []
    for stmt in entity.get("claims", {}).get(prop, []):
        if stmt.get("rank") == "deprecated":
            continue
        val = stmt.get("mainsnak", {}).get("datavalue", {}).get("value")
        if isinstance(val, dict):
            val = val.get("id")
        if not isinstance(val, str):
            continue
        def date(p):
            for q in stmt.get("qualifiers", {}).get(p, []):
                t = q.get("datavalue", {}).get("value", {}).get("time", "")
                if re.fullmatch(r"\+\d{4}-\d\d-\d\dT.*", t or ""):
                    return t[1:11]  # 00 significa precisión año/mes, no inventar día.
            return None
        out.append((val, bool(stmt.get("references")), date("P580"), date("P582")))
    return out

def label(entity, default):
    return next((entity.get("labels", {}).get(lang, {}).get("value") for lang in ("es", "en") if entity.get("labels", {}).get(lang, {}).get("value")), default)

def entity_names(entity):
    return [v["value"] for v in entity.get("labels", {}).values()] + [v["value"] for group in entity.get("aliases", {}).values() for v in group]

def wikidata(ids, props="labels|aliases|claims"):
    if not ids:
        return {}
    return get_json(WD, {"action": "wbgetentities", "ids": "|".join(ids), "props": props, "languages": "es|en", "format": "json"})["entities"]

def evidence(source, detail, state, observed):
    return {"url": source, "detail": detail, "status": state, "observedAt": observed}

def build(symbol, name, kind, now=None):
    """Instantánea de conocimiento: fuentes contrastadas o candidatas explícitas. Ninguna relación causal."""
    observed = int(now if now is not None else time.time())
    day = datetime.fromtimestamp(observed, UTC).date().isoformat()
    errors, diagnostics, sec, entity, qid = [], [], None, None, None
    ticker = ARGENTINAS.get(symbol, (symbol,))[0]
    known = KNOWN.get(ticker or symbol)
    if known and not any(compatible(name, alias) for alias in known[2]):
        known = None

    def record(source, step, status, detail, **kw):
        diagnostics.append(diagnostic(source, step, status, detail, **kw))

    def problem(source, step, exc, query=None):
        d = failure(source, step, exc, query=query)
        diagnostics.append(d)
        errors.append(f"{source}: {d['detail']}")

    # Identidad SEC: el ticker no basta. Una referencia previamente contrastada
    # permite consultar el CIK directamente, sin depender del índice general.
    if ticker:
        step = "Índice de emisores"
        query = ticker
        hits = []
        try:
            if known and known[0]:
                cik = known[0]
            else:
                hits = [r for r in _sec_index(day) if r.get("ticker") == ticker and compatible(name, r.get("title"))]
                if len(hits) != 1:
                    status = "ambiguous" if hits else "no_match"
                    msg = "Varias coincidencias de ticker y nombre." if hits else "Índice consultado; no coincide ticker y nombre del emisor."
                    record("SEC", step, status, msg, query=ticker)
                    errors.append("SEC: " + msg)
                else:
                    cik = str(hits[0]["cik_str"]).zfill(10)
                    record("SEC", step, "ok", "Emisor localizado por ticker y nombre.", query=ticker)
            if (known and known[0]) or len(hits) == 1:
                step, query = "Ficha del emisor", cik
                if not re.fullmatch(r"\d{10}", cik):
                    raise SourceProblem("invalid_response", "CIK con formato inválido.")
                candidate = get_json(SEC + "CIK" + cik + ".json")
                tickers = candidate.get("tickers")
                if not isinstance(tickers, list) or not isinstance(candidate.get("name"), str):
                    raise SourceProblem("invalid_response", "La ficha SEC no contiene nombre y lista de tickers válidos.")
                if str(candidate.get("cik", "")).zfill(10) != cik or ticker not in tickers:
                    msg = "CIK o ticker no coinciden con la ficha."
                    record("SEC", step, "no_match", msg, query=cik)
                    errors.append("SEC: " + msg)
                else:
                    sec = candidate
                    record("SEC", step, "ok", "Identidad contrastada por CIK y ticker.", query=cik)
        except (RuntimeError, KeyError, TypeError, AttributeError, ValueError, IndexError) as exc:
            problem("SEC", step, exc, query)
    else:
        record("SEC", "Identidad", "skipped", "Sin equivalente estadounidense registrado; no corresponde consultar.")

    # Búsqueda de Wikidata por el emisor, no por el texto del instrumento (CEDEAR/ADR).
    # Los alias y ticker son únicamente vías de búsqueda; nunca prueba para fusionar.
    step, query = "Identidad", None
    try:
        def validated(candidates):
            def ciks(e):
                return {v.zfill(10) for v, *_ in values(e, "P5531") if re.fullmatch(r"\d{1,10}", v)}
            if sec:
                expected = str(sec["cik"]).zfill(10)
                return [(q, e) for q, e in candidates.items() if ciks(e) == {expected}]
            if known:
                return [(q, e) for q, e in candidates.items() if q == known[1]
                        and any(compatible(name, n) for n in entity_names(e))
                        and (not known[0] or not ciks(e) or ciks(e) == {known[0]})]
            return [(q, e) for q, e in candidates.items()
                    if any(normalized(name) == normalized(n) for n in entity_names(e))
                    and (values(e, "P452") or values(e, "P1056"))]

        if known and known[1]:
            query = known[1]
            candidates = wikidata([query])
            matches = validated(candidates)
        else:
            matches = []
            mapped = ARGENTINAS.get(symbol)
            aliases = mapped[1] if mapped and any(compatible(name, alias) for alias in mapped[1]) else ()
            # Búsqueda acotada: nombre limpio, alias documentado o nombre SEC, ticker como último recurso.
            primary = normalized(name)
            foreign = kind.upper() == "CEDEAR" or symbol not in ARGENTINAS
            alternatives = [normalized(sec.get("name")) if sec else "", *(normalized(a) for a in aliases)]
            alternate = next((a for a in alternatives if a and a != primary and a != (ticker or "").lower()), "")
            terms = [(primary, "en" if foreign else "es"), (alternate, "en" if foreign else "es"), ((ticker or "").lower(), "en")]
            queries = list(dict.fromkeys((term, lang) for term, lang in terms if term))
            for query, lang in queries:
                step = "Búsqueda de emisor"
                found = get_json(WD, {"action": "wbsearchentities", "search": query, "language": lang, "format": "json", "limit": 8})
                ids = [x["id"] for x in found["search"] if re.fullmatch(r"Q\d+", x.get("id", ""))]
                record("Wikidata", step, "ok" if ids else "no_match",
                       f"{len(ids)} resultados candidatos." if ids else "Búsqueda sin resultados.", query=query)
                step = "Validación de candidatos"
                matches = validated(wikidata(ids))
                if matches:
                    break
        step = "Identidad"
        if len(matches) == 1:
            qid, entity = matches[0]
            record("Wikidata", step, "ok" if sec or known else "candidate",
                   "Identidad QID contrastada con el catálogo o SEC." if sec or known else "Coincidencia nominal candidata; sin contraste independiente.", query=qid)
        else:
            msg = "Varias identidades compatibles; no se fusionaron." if matches else "No se encontró una identidad compatible con el emisor."
            record("Wikidata", step, "ambiguous" if matches else "no_match", msg, query=query)
            errors.append("Wikidata: " + msg)
    except (RuntimeError, KeyError, TypeError, AttributeError, ValueError, IndexError) as exc:
        problem("Wikidata", step, exc, query)
    # Conocimiento de referencia requiere identidad contrastada por catálogo y coincidencia de símbolo/nombre.
    cik = str(sec["cik"]).zfill(10) if sec else known[0] if known else None
    verified = bool(sec or known)
    root = "cik:" + cik if cik else "wikidata:" + known[1] if known else "candidate:byma:" + symbol
    try:
        company_name = (sec.get("name") if sec else None) or (label(entity, name) if entity else name)
    except (KeyError, TypeError, AttributeError, ValueError, IndexError) as exc:
        problem("Wikidata", "Etiqueta del emisor", exc, qid)
        company_name = name
    nodes, edges = {}, []
    def node(id, text, typ):
        if id not in nodes:
            nodes[id] = {"id": id, "label": text, "kind": typ}
        return id
    def edge(src, typ, dst, text, kind_, source, detail, status="candidate", start=None, end=None):
        node(dst, text, kind_)
        edges.append({"from": src, "to": dst, "type": typ, "evidence": [evidence(source, detail, status, observed)], "validFrom": start, "validTo": end})
    instrument = node("instrument:BYMA:" + symbol, symbol + " · " + kind, "instrumento")
    node(root, company_name, "empresa")
    identity_source = SEC + "CIK" + cik + ".json" if sec else None
    identity_detail = ("Coincidencia de ticker y CIK con la ficha SEC." if sec else
                       "Referencia de identidad contrastada previamente." if known else "Identidad por verificar.")
    edge(instrument, "represents", root, company_name, "empresa", identity_source, identity_detail, "verified" if verified else "candidate")
    filings = []
    if sec:
        try:
            url = SEC + "CIK" + cik + ".json"
            if sec.get("sic") and sec.get("sicDescription"):
                edge(root, "classified_as", "sic:" + sec["sic"], sec["sicDescription"], "sector", url, "Clasificación SIC del registro SEC.", "verified")
            recent = sec.get("filings", {}).get("recent", {})
            for i, form in enumerate(recent.get("form", [])):
                if form in ("10-K", "20-F", "40-F"):
                    accession, doc = recent["accessionNumber"][i], recent["primaryDocument"][i]
                    if re.fullmatch(r"[\d-]+", accession) and re.fullmatch(r"[\w.-]+", doc):
                        filings.append({"form": form, "date": recent["filingDate"][i], "url": f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession.replace('-', '')}/{doc}"})
                    break
        except (KeyError, TypeError, AttributeError, ValueError, IndexError) as exc:
            problem("SEC", "Clasificación e informes", exc, cik)
    if known:
        for typ, id, text, kind_, url, detail in known[3]:
            edge(root, typ, id, text, kind_, url, detail, "documented")
    if entity:
        try:
            props = {"P452": ("classified_as", "sector"), "P1056": ("offers", "producto_servicio"), "P17": ("country", "país"), "P2541": ("operates_in", "mercado"), "P749": ("parent", "empresa"), "P355": ("subsidiary", "empresa")}
            claims = [(p, v, referenced, start, end) for p in props for v, referenced, start, end in values(entity, p) if re.fullmatch(r"Q\d+", v)]
            # Límite por perfil para no expandir sin control.
            claims = claims[:60]
            ids = list(dict.fromkeys(v for _, v, *_ in claims))
            labels = {}
            try:
                for i in range(0, len(ids), 40):
                    labels.update(wikidata(ids[i:i+40], "labels|claims"))
            except (RuntimeError, KeyError, TypeError, AttributeError, ValueError, IndexError) as exc:
                problem("Wikidata", "Relaciones y etiquetas", exc)
            else:
                absent = sum(not labels.get(v) or "missing" in labels[v] for v in ids)
                msg = f"{len(ids)-absent}/{len(ids)} entidades vinculadas recuperadas."
                record("Wikidata", "Relaciones y etiquetas", "no_match" if absent else "ok", msg)
                if absent:
                    errors.append("Wikidata: " + msg)
            for p, v, referenced, start, end in claims:
                if not labels.get(v) or "missing" in labels[v]:
                    continue
                typ, kind_ = props[p]
                # CIK de entidades vinculadas se usa solo como identificador candidato, no como prueba de relación.
                dst = CANONICAL_WD.get(v, "wikidata:" + v)
                if kind_ == "empresa":
                    matches = values(labels[v], "P5531")
                    if len(matches) == 1 and re.fullmatch(r"\d{10}", matches[0][0]):
                        dst = "cik:" + matches[0][0]
                edge(root, typ, dst, label(labels[v], v), kind_, "https://www.wikidata.org/wiki/" + qid,
                     "Wikidata " + p + (" con referencia; requiere contraste." if referenced else " sin referencia; requiere contraste."), "candidate", start, end)
        except (KeyError, TypeError, AttributeError, ValueError, IndexError) as exc:
            problem("Wikidata", "Construcción de relaciones", exc, qid)
    # Aristas idénticas se consolidan sin borrar fuentes; misma entidad canónica en los perfiles.
    merged = {}
    for e in edges:
        key = (e["from"], e["type"], e["to"], e["validFrom"], e["validTo"])
        if key in merged:
            merged[key]["evidence"].extend(e["evidence"])
        else:
            merged[key] = e
    if not verified and not entity:
        errors.append("Identidad sin verificar; no se inventaron relaciones.")
    # Alias del emisor contrastado, con procedencia, en la misma versión persistida.
    # No usar nombres históricos como alias vigentes, ni extraerlos de las noticias.
    alias_evidence = []
    if verified:
        def add_alias(value, source, url=None):
            if isinstance(value, str) and value.strip():
                item = {"name": value.strip(), "source": source, **({"url": url} if url else {})}
                if item not in alias_evidence:
                    alias_evidence.append(item)
        if known:
            for alias in known[2]:
                add_alias(alias, "Referencia contrastada")
        if sec:
            add_alias(sec.get("name"), "SEC EDGAR", identity_source)
        if entity and qid:
            for lang in ("es", "en"):
                add_alias(entity.get("labels", {}).get(lang, {}).get("value"), "Wikidata", "https://www.wikidata.org/wiki/" + qid)
                for alias in entity.get("aliases", {}).get(lang, []):
                    add_alias(alias.get("value"), "Wikidata", "https://www.wikidata.org/wiki/" + qid)
    return {"schema": 1, "instrument": instrument, "entity": root, "identityVerified": verified,
            "identifiers": {"cik": cik, "wikidata": qid or (known[1] if known else None)}, "aliases": list(known[2]) if known else [name], "identityAliases": alias_evidence,
            "nodes": list(nodes.values()), "edges": list(merged.values()), "filings": filings,
            "coverage": "partial", "observedAt": observed, "warnings": errors, "diagnostics": diagnostics,
            "detail": "Perfil inicial parcial: relaciones documentadas y candidatas; falta validar cobertura económica completa."}
