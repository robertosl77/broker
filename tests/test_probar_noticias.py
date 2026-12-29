"""Prueba de fuentes gratuitas (#20): qué cuenta como noticia de la empresa y que la clave no se escape."""

from datetime import UTC, datetime

import pytest
import requests

from scripts import probar_noticias as p

AHORA = datetime(2026, 12, 29, 15, tzinfo=UTC)


class Respuesta:
    def __init__(self, datos, codigo=200):
        self.datos, self.status_code = datos, codigo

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
