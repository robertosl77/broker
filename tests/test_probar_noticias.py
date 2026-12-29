"""Prueba de fuentes gratuitas (#20): qué cuenta como noticia de la empresa y que la clave no se escape."""

from datetime import UTC, datetime

import pytest
import requests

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

    monkeypatch.setattr(p.requests, "get", cae)
    with pytest.raises(p.Falla) as e:
        p.gnews("SECRETA", "TRAN", AHORA)
    assert "SECRETA" not in str(e.value) and e.value.__suppress_context__


def test_con_la_clave_rechazada_no_gasta_mas_pedidos(monkeypatch):
    pedidos = []
    monkeypatch.setattr(p.requests, "get", lambda *a, **k: pedidos.append(1) or Respuesta({}, 401))
    r = p.consultar("Marketaux", lambda s, a: p.marketaux("x", s, a), AHORA)
    assert len(pedidos) == 1 and all("clave incorrecta" in falla for *_, falla in r.values())


def test_marketaux_pide_los_dos_simbolos_y_lee_el_puntaje(monkeypatch):
    vistos = {}

    def get(url, params, **_):
        vistos.update(params)
        return Respuesta({"meta": {"found": 8}, "data": [{"title": "YPF sube", "url": "https://x/1", "published_at": "2026-12-29T12:00:00.000000Z",
                          "source": "x", "description": "", "entities": [{"symbol": "YPF", "sentiment_score": 0.5}, {"symbol": "OTRA", "sentiment_score": -1}]}]})

    monkeypatch.setattr(p.requests, "get", get)
    notas, total = p.marketaux("x", "YPFD", AHORA)
    assert vistos["symbols"] == "YPF,YPFD.BA" and total == 8 and notas[0]["puntaje"] == 0.5
    texto = p.informe({"Marketaux": {s: (notas if s == "YPFD" else [], None, None) for s in p.EMPRESAS}}, AHORA)
    assert "1/1 29/12 09:00" in texto and "[puntaje +0.50]" in texto


def test_distingue_el_bloqueo_de_la_red_de_una_falla_del_sitio(monkeypatch):
    pedidos = []
    filtro = Respuesta(None, 503, "text/html; charset=utf-8", "<html><title>Acceso\n restringido</title></html>")
    monkeypatch.setattr(p.requests, "get", lambda *a, **k: pedidos.append(1) or filtro)
    r = p.consultar("Yahoo", p.yahoo, AHORA)
    assert len(pedidos) == 1 and "«Acceso restringido»" in r["AAPL"][2] and "la red" in r["AAPL"][2]
    monkeypatch.setattr(p.requests, "get", lambda *a, **k: Respuesta({}, 503))
    with pytest.raises(p.Falla) as e:
        p.pedir("https://x")
    assert not isinstance(e.value, p.Bloqueo)


def test_la_busqueda_de_gnews_entra_en_el_limite(monkeypatch):
    vistas = []
    monkeypatch.setattr(p.requests, "get", lambda url, params, **k: vistas.append(params["q"]) or Respuesta({"articles": []}))
    for s in p.EMPRESAS:
        p.gnews("x", s, AHORA)
    assert max(map(len, vistas)) <= 200 and "stock" in vistas[-1] and "stock" not in vistas[0]
