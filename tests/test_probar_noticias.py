"""Prueba de fuentes gratuitas (#20): qué cuenta como noticia de la empresa y que la clave no se escape."""

from datetime import UTC, datetime

import pytest
import requests

from backend import news_feeds
from scripts import probar_noticias as p

AHORA = datetime(2026, 12, 29, 15, tzinfo=UTC)


class Respuesta:
    def __init__(self, datos, codigo=200, tipo="application/json", texto=""):
        self.datos, self.status_code, self.headers, self.text = datos, codigo, {"Content-Type": tipo}, texto

    def json(self):
        return self.datos


def test_nombra_a_la_empresa_y_no_a_otra_parecida():
    assert p.nombra("PAMP", "PAMPA ENERGIA anunció una inversión")
    assert not p.nombra("TRAN", "Transocean sube en Wall Street")
    assert not p.nombra("GGAL", "Incendios en Galicia, España")


def test_la_clave_no_sale_en_el_error(monkeypatch):
    def cae(url, params, **_):
        raise requests.ConnectionError(f"{url}?apikey={params['apikey']}")

    monkeypatch.setattr(requests, "get", cae)
    with pytest.raises(p.Falla) as e:
        p.gnews("SECRETA", "TRAN", AHORA)
    assert "SECRETA" not in str(e.value) and e.value.__suppress_context__


def test_con_la_clave_rechazada_no_gasta_mas_pedidos(monkeypatch):
    pedidos = []
    monkeypatch.setattr(requests, "get", lambda *a, **k: pedidos.append(1) or Respuesta({}, 401))
    r = p.consultar("Marketaux", lambda s, a: p.marketaux("x", s, a), AHORA)
    assert len(pedidos) == 1 and all("clave incorrecta" in falla for *_, falla in r.values())


def test_marketaux_pide_los_dos_simbolos_y_lee_el_puntaje(monkeypatch):
    vistos = {}

    def get(url, params, **_):
        vistos.update(params)
        return Respuesta({"meta": {"found": 8}, "data": [{"title": "YPF sube", "url": "https://x/1", "published_at": "2026-12-29T12:00:00.000000Z",
                          "source": "x", "description": "", "entities": [{"symbol": "YPF", "sentiment_score": 0.5}, {"symbol": "OTRA", "sentiment_score": -1}]}]})

    monkeypatch.setattr(requests, "get", get)
    notas, total = p.marketaux("x", "YPFD", AHORA)
    assert vistos["symbols"] == "YPF,YPFD.BA" and total == 8 and notas[0]["puntaje"] == 0.5
    texto = p.informe({"Marketaux": {s: (notas if s == "YPFD" else [], None, None) for s in p.EMPRESAS}}, AHORA)
    assert "1/1 29/12 09:00" in texto and "[puntaje +0.50]" in texto


def test_distingue_el_bloqueo_de_la_red_de_una_falla_del_sitio(monkeypatch):
    pedidos = []
    filtro = Respuesta(None, 503, "text/html; charset=utf-8", "<html><title>Acceso\n restringido</title></html>")
    monkeypatch.setattr(requests, "get", lambda *a, **k: pedidos.append(1) or filtro)
    r = p.consultar("Yahoo", p.yahoo, AHORA)
    assert len(pedidos) == 1 and "«Acceso restringido»" in r["AAPL"][2] and "la red" in r["AAPL"][2]
    monkeypatch.setattr(requests, "get", lambda *a, **k: Respuesta({}, 503))
    with pytest.raises(p.Falla) as e:
        p.pedir("https://x")
    assert not isinstance(e.value, news_feeds.Bloqueo)


def test_la_busqueda_de_gnews_entra_en_el_limite(monkeypatch):
    vistas = []
    monkeypatch.setattr(requests, "get", lambda url, params, **k: vistas.append(params["q"]) or Respuesta({"articles": []}))
    for s in p.EMPRESAS:
        p.gnews("x", s, AHORA)
    assert max(map(len, vistas)) <= 200 and "stock" in vistas[-1] and "stock" not in vistas[0]


def test_una_clave_mal_pegada_se_vuelve_a_pedir_sin_gastar_la_corrida(monkeypatch, capsys):
    buena, pedidos = "b" * 32, []

    def get(url, params, **_):
        pedidos.append(params["apikey"])
        return Respuesta({"articles": [], "totalArticles": 0}) if params["apikey"] == buena else Respuesta({"errors": [f"Clave {params['apikey']} inválida"]}, 400)

    monkeypatch.setattr(requests, "get", get)
    pegadas = iter(["\x16", "m" * 32, "o" * 32, f' "{buena}" '])
    clave, primera = p.pedir_clave("GNews", p.gnews, AHORA, otra="o" * 32, leer=lambda _: next(pegadas))
    assert clave == buena and primera == ([], 0, None) and pedidos == ["m" * 32, buena]  # la vacía de Ctrl+V y la repetida ni se consultan
    salida = capsys.readouterr().out
    assert "llegaron 1 caracteres" in salida and "Clave *** inválida" in salida and "m" * 32 not in salida
    r = p.consultar("GNews", p.partial(p.gnews, buena), AHORA, primera=primera)
    assert len(r) == 17 and len(pedidos) == 18  # la primera empresa no se pide dos veces


def test_ctrl_v_en_la_consola_clasica_toma_el_portapapeles(monkeypatch):
    teclas = iter("\x16\r")
    monkeypatch.setitem(p.sys.modules, "msvcrt", type("M", (), {"getwch": staticmethod(lambda: next(teclas))}))
    monkeypatch.setattr(p.sys, "platform", "win32")
    monkeypatch.setattr(p, "portapapeles", lambda: "a" * 32)
    assert p.leer_clave("Clave: ") == "a" * 32


def test_si_gnews_rechaza_la_busqueda_afinada_usa_la_simple(monkeypatch):
    monkeypatch.setattr(p.time, "sleep", lambda _: None)
    monkeypatch.setattr(requests, "get", lambda url, params, **k: Respuesta({}, 400) if "AND" in params["q"] else Respuesta({"articles": []}))
    assert p.gnews("x", "AAPL", AHORA) == ([], None)
