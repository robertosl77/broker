"""Prueba aislada: ¿qué trae cada fuente gratuita de noticias para las empresas de Roberto? (#20)

NO cambia nada de Broker: no lee ni escribe la base, no toca el grafo de noticias y no usa ninguna IA. Consulta GNews y
Marketaux con las claves que se escriben al empezar (no se guardan ni salen en el reporte) y, sin clave, Yahoo y los
canales públicos de Ámbito. Deja el resultado en reportes/noticias-AAAA-MM-DD-HHMM.txt.

Uso (desde la raíz):  .venv\\Scripts\\python.exe -m scripts.probar_noticias
Gasta 17 de los 25 pedidos diarios de Marketaux y 17 de los 100 de GNews: conviene correrla una sola vez por día."""

import getpass
import html
import re
import time
import unicodedata
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path
from xml.etree import ElementTree
from zoneinfo import ZoneInfo

import requests

import backend  # noqa: F401 - en Windows usa los certificados de Windows (decisión 231)

DIAS = 7
ZONA = ZoneInfo("America/Argentina/Buenos_Aires")
# símbolo de Broker: (símbolo en Estados Unidos o None, nombres con que la llaman las notas, es argentina)
EMPRESAS = {
    "GGAL": ("GGAL", ("Banco Galicia", "Grupo Galicia", "Grupo Financiero Galicia"), True),
    "YPFD": ("YPF", ("YPF",), True),
    "PAMP": ("PAM", ("Pampa Energía",), True),
    "TGSU2": ("TGS", ("Transportadora de Gas del Sur", "TGS"), True),
    "TRAN": (None, ("Transener",), True),
    "TECO2": ("TEO", ("Telecom Argentina",), True),
    "AAPL": ("AAPL", ("Apple",), False),
    "UAL": ("UAL", ("United Airlines",), False),
    "NVDA": ("NVDA", ("Nvidia",), False),
    "AMAT": ("AMAT", ("Applied Materials",), False),
    "AVGO": ("AVGO", ("Broadcom",), False),
    "CSCO": ("CSCO", ("Cisco",), False),
    "FCX": ("FCX", ("Freeport-McMoRan",), False),
    "MRVL": ("MRVL", ("Marvell",), False),
    "MSFT": ("MSFT", ("Microsoft",), False),
    "QCOM": ("QCOM", ("Qualcomm",), False),
    "TSM": ("TSM", ("TSMC", "Taiwan Semiconductor"), False),
}
CANALES = ("economia", "finanzas", "energia", "negocios")
NEGOCIO = "stock OR shares OR earnings OR revenue OR analyst OR deal OR lawsuit OR regulators"
MOTIVOS = {400: "pedido rechazado", 401: "clave incorrecta", 402: "cupo del día agotado", 403: "clave rechazada o cupo del día agotado",
           429: "demasiados pedidos seguidos o cupo agotado"}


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
        raise Falla(MOTIVOS.get(r.status_code, "el sitio respondió con un error") + f" (HTTP {r.status_code})")
    return r


def plano(texto):
    texto = unicodedata.normalize("NFKD", (texto or "").casefold())
    return "".join(ch for ch in texto if not unicodedata.combining(ch))


def nombra(simbolo, texto):
    return any(re.search(rf"\b{re.escape(plano(n))}\b", plano(texto)) for n in EMPRESAS[simbolo][1])


def nota(titulo, fecha, medio, url, resumen="", puntaje=None):
    return {"titulo": titulo or "(sin título)", "fecha": fecha, "medio": medio or "", "url": url or "", "resumen": resumen or "", "puntaje": puntaje}


def fecha_iso(texto):
    fecha = datetime.fromisoformat(texto)
    return fecha if fecha.tzinfo else fecha.replace(tzinfo=UTC)


def gnews(clave, simbolo, ahora):
    _, nombres, argentina = EMPRESAS[simbolo]
    # las argentinas, en cualquier medio en español; de las otras, solo lo que habla de la acción o del negocio
    busca = " OR ".join(f'"{n}"' for n in nombres)
    busca, idioma = (busca, "es") if argentina else (f"({busca}) AND ({NEGOCIO})", "en")
    r = pedir("https://gnews.io/api/v4/search", {
        "q": busca, "lang": idioma, "max": 10, "sortby": "publishedAt", "apikey": clave,
        "from": (ahora - timedelta(days=DIAS)).astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")}).json()
    return [nota(a["title"], fecha_iso(a["publishedAt"]), (a.get("source") or {}).get("name"), a["url"], a.get("description"))
            for a in r["articles"]], r.get("totalArticles")


def marketaux(clave, simbolo, ahora):
    afuera, _, argentina = EMPRESAS[simbolo]
    simbolos = [s for s in (afuera, simbolo + ".BA" if argentina else None) if s]
    r = pedir("https://api.marketaux.com/v1/news/all", {
        "api_token": clave, "symbols": ",".join(simbolos), "filter_entities": "true", "limit": 3,
        "published_after": (ahora - timedelta(days=DIAS)).astimezone(UTC).strftime("%Y-%m-%dT%H:%M")}).json()
    notas = []
    for a in r["data"]:
        puntajes = [e["sentiment_score"] for e in a.get("entities") or () if e.get("symbol") in simbolos and e.get("sentiment_score") is not None]
        notas.append(nota(a["title"], fecha_iso(a["published_at"]), a.get("source"), a["url"], a.get("description") or a.get("snippet"),
                          sum(puntajes) / len(puntajes) if puntajes else None))
    return notas, (r.get("meta") or {}).get("found")


def yahoo(simbolo, ahora):
    afuera = EMPRESAS[simbolo][0]
    if not afuera:
        return [], None
    r = pedir("https://query1.finance.yahoo.com/v1/finance/search", {"q": afuera, "newsCount": 20, "quotesCount": 0}).json()
    notas = [nota(a["title"], datetime.fromtimestamp(a["providerPublishTime"], UTC), a.get("publisher"), a["link"])
             for a in r.get("news") or () if afuera in (a.get("relatedTickers") or ())]
    return [n for n in notas if n["fecha"] >= ahora - timedelta(days=DIAS)], None


def ambito():
    """Las notas de los cuatro canales, sin repetir; después se reparten entre las empresas que nombran."""
    notas = {}
    for canal in CANALES:
        try:
            raiz = ElementTree.fromstring(pedir(f"https://www.ambito.com/rss/pages/{canal}.xml").content)
        except ElementTree.ParseError:
            raise Falla("el canal no se pudo leer") from None
        for i in raiz.iter("item"):
            url = (i.findtext("link") or "").strip()
            notas[url] = nota((i.findtext("title") or "").strip(), parsedate_to_datetime(i.findtext("pubDate")), "Ámbito", url,
                              (i.findtext("description") or "").strip())
    return list(notas.values())


def consultar(fuente, funcion, ahora, espera=0.0):
    """{símbolo: (notas, total, falla)}. Si la clave o el cupo fallan, no se siguen gastando pedidos."""
    salida, corte = {}, None
    for simbolo in EMPRESAS:
        print(f"\r  {fuente}: {len(salida) + 1} de {len(EMPRESAS)} ", end="", flush=True)
        if corte:
            salida[simbolo] = ([], None, corte)
            continue
        try:
            salida[simbolo] = (*funcion(simbolo, ahora), None)
        except Falla as e:
            salida[simbolo] = ([], None, str(e))
            if isinstance(e, Bloqueo) or any(f"HTTP {c}" in str(e) for c in (401, 402, 403, 429)):
                corte = str(e)
        except (ValueError, KeyError, TypeError):
            salida[simbolo] = ([], None, "la respuesta no tiene el formato esperado")
        time.sleep(espera)
    print()
    return salida


def informe(resultados, ahora):
    """Solo cuenta como propia la nota que nombra a la empresa en el título o el resumen."""
    fuentes = list(resultados)
    lineas = [f"NOTICIAS GRATIS, PRUEBA DEL {ahora.astimezone(ZONA):%d/%m/%Y %H:%M}", f"Últimos {DIAS} días.", "",
              "Cada casillero: notas que la nombran / notas recibidas, y la fecha de la más nueva que la nombra.", "",
              "EMPRESA  " + "".join(f"{f:<22}" for f in fuentes)]
    fallas, detalle = {}, []
    for simbolo in EMPRESAS:
        fila = f"{simbolo:<9}"
        for f in fuentes:
            notas, total, falla = resultados[f][simbolo]
            if falla:
                fallas.setdefault((f, falla), []).append(simbolo)
                fila += f"{'falló':<22}"
                continue
            propias = [n for n in notas if nombra(simbolo, n["titulo"] + " " + n["resumen"])]
            nueva = max((n["fecha"] for n in propias), default=None)
            fila += f"{f'{len(propias)}/{len(notas)}' + (f' {nueva.astimezone(ZONA):%d/%m %H:%M}' if nueva else ''):<22}"
            detalle.append(f"\n{simbolo} · {f}: {len(notas)} recibidas" + (f", {total} encontradas en total" if total is not None else ""))
            for n in sorted(notas, key=lambda x: x["fecha"], reverse=True):
                puntaje = "" if n["puntaje"] is None else f" [puntaje {n['puntaje']:+.2f}]"
                marca = " " if n in propias else "?"
                detalle.append(f" {marca} {n['fecha'].astimezone(ZONA):%d/%m %H:%M} · {n['medio']} · {n['titulo']}{puntaje}\n     {n['url']}")
        lineas.append(fila.rstrip())
    if fallas:
        lineas += ["", "FALLAS"] + [f"- {f}: {motivo}. Empresas: {', '.join(s)}." for (f, motivo), s in fallas.items()]
    return "\n".join(lineas + ["", "DETALLE («?» = no nombra a la empresa en el título ni en el resumen)"] + detalle) + "\n"


def main():
    print("Prueba de noticias gratis. No cambia nada de Broker.\n")
    print("Pegá cada clave y apretá Enter. No se ve mientras la pegás y no se guarda.")
    print("Si todavía no tenés una, apretá Enter y esa fuente se saltea.\n")
    claves = {f: getpass.getpass(f"Clave de {f}: ").strip() for f in ("GNews", "Marketaux")}
    ahora = datetime.now(UTC)
    print()
    resultados = {}
    if claves["GNews"]:
        resultados["GNews"] = consultar("GNews", lambda s, a: gnews(claves["GNews"], s, a), ahora, 1.2)
    if claves["Marketaux"]:
        resultados["Marketaux"] = consultar("Marketaux", lambda s, a: marketaux(claves["Marketaux"], s, a), ahora, 1.0)
    resultados["Yahoo"] = consultar("Yahoo", yahoo, ahora, 0.3)
    try:
        notas, falla = ambito(), None
    except Falla as e:
        notas, falla = [], str(e)
    resultados["Ámbito"] = {s: ([n for n in notas if n["fecha"] >= ahora - timedelta(days=DIAS) and nombra(s, n["titulo"] + " " + n["resumen"])], None, falla) for s in EMPRESAS}
    texto = informe(resultados, ahora)
    destino = Path("reportes") / f"noticias-{ahora.astimezone(ZONA):%Y-%m-%d-%H%M}.txt"
    destino.parent.mkdir(exist_ok=True)
    destino.write_text(texto, encoding="utf-8-sig")
    print("\n" + texto.split("\nDETALLE")[0])
    print(f"Reporte completo: {destino.resolve()}")


if __name__ == "__main__":
    main()
