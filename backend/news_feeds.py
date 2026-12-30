"""Fuentes gratuitas de noticias, sin IA: GNews, Ámbito y Yahoo (decisiones 249 y 255). Solo consulta y ordena; no usa la base.

Una nota cuenta para una empresa si la nombra en el título o en el resumen. No se interpreta si es buena o mala."""

import html
import re
import unicodedata
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit
from xml.etree import ElementTree

import requests

CANALES = ("economia", "finanzas", "energia", "negocios")
MAX_XML = 3_000_000
MOTIVOS = {400: "pedido rechazado", 401: "clave incorrecta", 402: "cupo del día agotado", 403: "clave rechazada o cupo del día agotado",
           429: "demasiados pedidos seguidos o cupo agotado"}
# símbolo de Buenos Aires: (símbolo en Estados Unidos o None, nombres con que la llaman las notas)
ARGENTINAS = {
    "ALUA": (None, ("Aluar",)), "BBAR": ("BBAR", ("BBVA Argentina",)), "BMA": ("BMA", ("Banco Macro",)),
    "BYMA": (None, ("BYMA", "Bolsas y Mercados Argentinos")), "CEPU": ("CEPU", ("Central Puerto",)),
    "COME": (None, ("Sociedad Comercial del Plata",)), "CRES": ("CRESY", ("Cresud",)), "EDN": ("EDN", ("Edenor",)),
    "GGAL": ("GGAL", ("Banco Galicia", "Grupo Galicia", "Grupo Financiero Galicia")), "IRSA": ("IRS", ("IRSA",)),
    "LOMA": ("LOMA", ("Loma Negra",)), "METR": (None, ("MetroGAS",)), "MIRG": (None, ("Mirgor",)), "PAMP": ("PAM", ("Pampa Energía",)),
    "SUPV": ("SUPV", ("Grupo Supervielle", "Banco Supervielle")), "TECO2": ("TEO", ("Telecom Argentina",)),
    "TGNO4": (None, ("Transportadora de Gas del Norte", "TGN")), "TGSU2": ("TGS", ("Transportadora de Gas del Sur", "TGS")),
    "TRAN": (None, ("Transener",)), "TXAR": (None, ("Ternium Argentina",)), "VALO": (None, ("Grupo Financiero Valores", "Banco de Valores")),
    "YPFD": ("YPF", ("YPF",)),
}
DE_AFUERA = {
    "AAPL": ("Apple",), "AMAT": ("Applied Materials",), "AMD": ("AMD", "Advanced Micro Devices"), "AMZN": ("Amazon",), "AVGO": ("Broadcom",),
    "BABA": ("Alibaba",), "CSCO": ("Cisco",), "DIS": ("Disney",), "FCX": ("Freeport",), "GOOGL": ("Alphabet", "Google"),
    "INTC": ("Intel",), "JPM": ("JPMorgan", "JP Morgan"), "KO": ("Coca-Cola",), "MELI": ("MercadoLibre", "Mercado Libre"), "META": ("Meta",),
    "MRVL": ("Marvell",), "MSFT": ("Microsoft",), "NVDA": ("Nvidia",), "PBR": ("Petrobras",), "QCOM": ("Qualcomm",), "TSLA": ("Tesla",),
    "TSM": ("TSMC", "Taiwan Semiconductor"), "UAL": ("United Airlines",), "V": ("Visa",), "VIST": ("Vista Energy",), "WMT": ("Walmart",),
}
RELLENO = re.compile(r"\b(cedears?|s\.? ?a\.? ?u?\.?|inc\.?|corp(oration)?\.?|co\.?|plc|ltd\.?|n\.?v\.?|adr|ordinarias?|acci[oó]n(es)?)(?=\s|$|,)", re.IGNORECASE)


class Falla(Exception):
    """Con un texto propio: el error de la conexión trae la dirección completa, y ahí va la clave."""


class Bloqueo(Falla):
    """Contestó la red y no la fuente: repetir el pedido no sirve."""


def pedir(url, params=None):
    try:
        r = requests.get(url, params=params, timeout=(5, 20), headers={"User-Agent": "Mozilla/5.0"})
    except requests.exceptions.SSLError:
        raise Falla("la red no deja verificar el sitio (certificado)") from None
    except requests.RequestException:
        raise Falla("no hubo conexión con el sitio") from None
    pagina = "html" in r.headers.get("Content-Type", "").lower()
    if pagina and r.status_code not in MOTIVOS or pagina and r.status_code == 403:
        # estas fuentes contestan con datos, también al rechazar: una página web la puso otro, casi siempre el filtro de la red
        titulo = re.search(r"<title[^>]*>(.*?)</title>", r.text, re.IGNORECASE | re.DOTALL)
        titulo = " ".join(html.unescape(titulo.group(1)).split())[:80] if titulo else ""
        raise Bloqueo(f"contestó una página web en lugar de los datos{f' («{titulo}»)' if titulo else ''}: parece que la red donde está esta PC "
                      f"bloquea el sitio (HTTP {r.status_code})")
    if r.status_code != 200:
        raise Falla(MOTIVOS.get(r.status_code, "el sitio respondió con un error") + f" (HTTP {r.status_code})" + explicacion(r, params))
    return r


def explicacion(r, params):
    """El motivo que manda el propio servicio, sin la clave."""
    try:
        datos = r.json()
        error = datos.get("error") or datos.get("errors") or datos.get("message") or ""
    except (ValueError, AttributeError):
        return ""
    if isinstance(error, dict):
        error = error.get("message") or " ".join(map(str, error.values()))
    if isinstance(error, list):
        error = " ".join(map(str, error))
    error = " ".join(str(error).split())
    for campo in ("apikey", "api_token"):
        if (params or {}).get(campo):
            error = error.replace(params[campo], "***")
    return f": «{error[:160]}»" if error else ""


def definitiva(falla):
    """La clave, el cupo o la red: con otra empresa pasaría lo mismo."""
    return "bloquea el sitio" in falla or any(f"HTTP {c}" in falla for c in (401, 402, 403, 429))


def plano(texto):
    texto = unicodedata.normalize("NFKD", (texto or "").casefold())
    return "".join(ch for ch in texto if not unicodedata.combining(ch))


def nombra(nombres, texto):
    texto = plano(texto)
    # el guion, el espacio o nada son lo mismo: «Freeport-McMoRan» y «Freeport McMoRan»
    return any(re.search(r"\b" + r"[\s\-‐‑–]*".join(map(re.escape, re.split(r"[\s\-]+", plano(n)))) + r"\b", texto) for n in nombres)


def empresa(simbolo, nombre="", tipo=""):
    """(símbolo en Estados Unidos o None, nombres con que buscarla, si es argentina)."""
    if simbolo in ARGENTINAS:
        return (*ARGENTINAS[simbolo], True)
    argentina = simbolo not in DE_AFUERA and tipo != "CEDEAR"
    limpio = " ".join(RELLENO.sub(" ", nombre or "").replace(",", " ").split())
    # sin un nombre conocido se busca por el que figura en la lista; por el símbolo solo si no se confunde con una palabra
    if simbolo in DE_AFUERA:  # muchos títulos dicen solo el símbolo; los de hasta tres letras se confunden con palabras
        return simbolo, DE_AFUERA[simbolo] + ((simbolo,) if len(simbolo) > 3 else ()), False
    nombres = ((limpio,) if len(limpio) > 3 and limpio != simbolo else (simbolo,) if len(simbolo) > 3 else ())
    return None if argentina else simbolo.replace(".", "-"), nombres, argentina


def nota(titulo, fecha, medio, url, resumen=""):
    """None si le falta el título o un enlace https: sin eso no se puede mostrar ni comprobar."""
    titulo, resumen = (" ".join(html.unescape(re.sub(r"<[^>]*>", " ", t or "")).split()) for t in (titulo, resumen))
    url = (url or "").strip()
    try:
        partes = urlsplit(url)
        valido = partes.scheme == "https" and partes.hostname and not partes.username
    except ValueError:
        valido = False
    if not titulo or not valido or len(url) > 1000:
        return None
    return {"titulo": titulo[:300], "fecha": fecha, "medio": " ".join((medio or "").split())[:80], "url": url, "resumen": resumen[:600]}


def fecha_iso(texto):
    fecha = datetime.fromisoformat(texto)
    return fecha if fecha.tzinfo else fecha.replace(tzinfo=UTC)


def _propias(notas, nombres, desde):
    return [n for n in notas if n and n["fecha"] >= desde and nombra(nombres, n["titulo"] + " " + n["resumen"])]


def _leer(funcion):
    try:
        return funcion()
    except (ValueError, KeyError, TypeError, AttributeError, OSError, OverflowError):
        raise Falla("la respuesta no tiene el formato esperado") from None


def gnews(clave, nombres, desde):
    """Una empresa argentina en los medios en español. El plan gratis entrega con 12 horas de atraso."""
    r = pedir("https://gnews.io/api/v4/search", {
        "q": " OR ".join(f'"{n}"' for n in nombres), "lang": "es", "max": 10, "sortby": "publishedAt", "apikey": clave,
        "from": desde.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")})
    return _leer(lambda: _propias([nota(a["title"], fecha_iso(a["publishedAt"]), (a.get("source") or {}).get("name"), a["url"], a.get("description"))
                                   for a in r.json()["articles"]], nombres, desde))


def yahoo(simbolo, nombres, desde):
    """Una empresa por su símbolo de Estados Unidos. Yahoo da título, medio, fecha y enlace, sin resumen."""
    r = pedir("https://query1.finance.yahoo.com/v1/finance/search", {"q": simbolo, "newsCount": 20, "quotesCount": 0})
    return _leer(lambda: _propias([nota(a["title"], datetime.fromtimestamp(a["providerPublishTime"], UTC), a.get("publisher"), a["link"])
                                   for a in r.json().get("news") or () if simbolo in (a.get("relatedTickers") or ())], nombres, desde))


def ambito(canal):
    """Las últimas notas de un canal público, de cualquier tema; después se reparten entre las empresas que nombran."""
    contenido = pedir(f"https://www.ambito.com/rss/pages/{canal}.xml").content
    if len(contenido) > MAX_XML or b"<!ENTITY" in contenido:
        raise Falla("la respuesta no tiene el formato esperado")
    try:
        raiz = ElementTree.fromstring(contenido)
    except ElementTree.ParseError:
        raise Falla("la respuesta no tiene el formato esperado") from None
    return _leer(lambda: [n for i in raiz.iter("item") if (n := nota(i.findtext("title"), parsedate_to_datetime(i.findtext("pubDate")), "Ámbito",
                                                                    i.findtext("link"), i.findtext("description")))])
