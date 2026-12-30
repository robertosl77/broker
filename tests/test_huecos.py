"""Los tramos de la rueda sin precio se completan con Yahoo, solo en el dibujo (decisión 237). Las pruebas no salen a internet."""

import pytest
import requests
import sqlalchemy as sa
from test_historial import barra, rueda
from test_iol import DIA, art, base  # noqa: F401

from backend import historial, huecos
from backend.iol import mercado
from backend.store import imported_days, market_ticks


@pytest.fixture
def yahoo(monkeypatch):
    estado = {"filas": rueda(DIA), "pedidos": []}

    def consultar(simbolo, intervalo, rango):
        estado["pedidos"].append((simbolo, intervalo, rango))
        if isinstance(estado["filas"], Exception):
            raise estado["filas"]
        return estado["filas"]
    monkeypatch.setattr(historial, "consultar", consultar)
    monkeypatch.setattr(mercado, "con_precio", lambda c, account=None: ["GGAL"])
    huecos._PEDIDOS.clear()
    huecos._ESPERAR["hasta"] = 0.0
    return estado


def grabar(db, *tramos, precio=100_000):
    """Una cotización de IOL cada 5 minutos entre esas horas."""
    filas = [{"symbol": "GGAL", "day": DIA, "second": s, "price": precio, "volume": s} for desde, hasta in tramos
             for s in range(mercado.segundo(art(desde)) + 5, mercado.segundo(art(hasta)) + 6, 300)]
    with db.begin() as c:
        c.execute(market_ticks.insert(), filas)
    return filas


def corte(db, hora):
    stamp = f"{DIA} {hora}"
    with db.connect() as c:
        filas = mercado.cotizaciones(c, "GGAL", stamp)
        precios, volumen, _, faltan, _ = mercado.barras_de(filas, stamp)
        data = {"assets": [{"symbol": "GGAL", "prices": precios, "volume": volumen, "missing": faltan, "curve": mercado.recorrido_de(filas, stamp)[0]}]}
        return data["assets"][0], huecos.para_el_dibujo(c, data, stamp)["assets"][0]


def test_la_manana_que_quedo_en_otra_pc_se_completa_solo_en_el_dibujo(base, yahoo):  # noqa: F811
    grabadas = grabar(base, ("15:00:00", "18:00:00"))
    assert huecos.uno(base, art("18:47:00")) == "GGAL" and yahoo["pedidos"] == [("GGAL", "1m", "1d")]
    antes, despues = corte(base, "18:00")
    assert despues["filled"]["bars"] == list(range(6, 54))  # de 11:00 a 14:55; antes de las 11:00 Yahoo no tiene
    assert all(5 < i <= 53.2 for i, _ in despues["filled"]["curve"])
    assert {k: v for k, v in despues.items() if k != "filled"} == antes  # lo que vio Broker queda igual
    with base.connect() as c:
        assert c.scalar(sa.select(sa.func.count()).select_from(market_ticks)) == len(grabadas)
    assert huecos.uno(base, art("18:48:00")) is None  # completo: no se vuelve a pedir


def test_broker_apagado_un_rato_y_nada_posterior_al_corte(base, yahoo):  # noqa: F811
    grabar(base, ("10:30:00", "12:00:00"), ("13:00:00", "14:00:00"))
    yahoo["filas"] = rueda(DIA, hasta=36)  # hasta las 14:00
    assert huecos.uno(base, art("14:00:00")) == "GGAL"
    assert corte(base, "14:00")[1]["filled"]["bars"] == list(range(19, 30))  # 12:05 a 12:55
    assert corte(base, "12:20")[1]["filled"]["bars"] == [19, 20, 21, 22]


def test_en_la_rueda_no_se_usa_lo_reciente_ni_se_inventa_lo_que_no_llego(base, yahoo):  # noqa: F811
    grabar(base, ("10:30:00", "12:00:00"))
    yahoo["filas"] = [*rueda(DIA, hasta=18), barra(DIA, "12:45", 1010.0)]  # 12:45 todavía puede estar incompleta
    huecos.uno(base, art("13:10:00"))
    with base.connect() as c:
        assert c.scalar(sa.select(imported_days.c.ticks))[-1][0] == mercado.segundo(art("12:26:00"))  # la última es la del minuto 12:25


def test_no_insiste_a_cada_rato_y_al_final_pide_una_vez_mas(base, yahoo):  # noqa: F811
    grabar(base, ("10:30:00", "12:00:00"), ("13:00:00", "18:00:00"))
    yahoo["filas"] = []
    assert huecos.uno(base, art("14:00:00")) == "GGAL"
    assert huecos.uno(base, art("14:01:00")) is None and huecos.uno(base, art("15:00:00")) is None
    assert huecos.uno(base, art("17:30:00")) == "GGAL" and huecos.uno(base, art("17:31:00")) is None


def test_sin_huecos_en_feriado_o_en_otra_escala_no_hace_nada(base, yahoo):  # noqa: F811
    assert huecos.uno(base, art("15:00:00")) is None  # ninguna cotización de hoy: feriado o Broker recién abierto
    grabar(base, ("10:30:00", "12:00:00"), ("13:00:00", "18:00:00"), precio=1_000_000)
    huecos.uno(base, art("18:30:00"))
    assert "filled" not in corte(base, "18:00")[1]  # diez veces menos: no es el mismo papel
    with base.begin() as c:
        c.execute(market_ticks.delete())
        c.execute(imported_days.delete())
    huecos._PEDIDOS.clear()
    grabar(base, ("10:30:00", "18:00:00"))
    assert huecos.uno(base, art("18:30:00")) is None


def test_si_yahoo_no_responde_espera(base, yahoo):  # noqa: F811
    grabar(base, ("15:00:00", "18:00:00"))
    yahoo["filas"] = requests.ConnectionError()
    assert huecos.uno(base, art("18:30:00")) is None and huecos.uno(base, art("18:31:00")) is None
    assert len(yahoo["pedidos"]) == 1
