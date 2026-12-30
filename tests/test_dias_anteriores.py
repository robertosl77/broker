"""Decisión 234: los días anteriores viajan en un archivo a una PC que no llega a Yahoo."""

import pytest
import requests
import sqlalchemy as sa
from test_dia_real import AHORA
from test_historial import DIAS, yahoo  # noqa: F401
from test_iol import base  # noqa: F401

from backend import empresas_sim, historial
from backend.store import history_imports, imported_days, market_daily, market_ticks
from scripts import dias_anteriores


@pytest.fixture
def archivo(tmp_path, yahoo, monkeypatch):  # noqa: F811
    monkeypatch.setattr(historial, "PAUSA", 0)
    monkeypatch.setattr(dias_anteriores.time, "time", lambda: AHORA.timestamp())
    ruta = tmp_path / "dias.json.gz"
    assert dias_anteriores.bajar(ruta, ["BMA"]) == []
    yahoo["5m"] = yahoo["1d"] = requests.ConnectionError()  # desde acá, Yahoo no responde
    return ruta


def test_carga_sin_yahoo_lo_mismo_que_la_descarga_y_se_puede_repetir(base, archivo):  # noqa: F811
    empresas_sim.agregar(base, "acc1", "BMA")
    historial.una(base, "BMA", AHORA)
    with base.connect() as c:
        assert historial.resumen(c, ["BMA"], AHORA)["BMA"]["status"] == "error"
        iol = c.execute(sa.select(market_ticks)).all()
    for _ in range(2):
        assert dias_anteriores.cargar(base, archivo) == {"BMA": len([d for d in DIAS if d < AHORA.date().isoformat()])}
    with base.connect() as c:
        r = historial.resumen(c, ["BMA"], AHORA)["BMA"]
        assert r["status"] == "ok" and r["days"] == c.scalar(sa.select(sa.func.count()).select_from(imported_days).where(imported_days.c.symbol == "BMA"))
        assert c.scalar(sa.select(sa.func.count()).select_from(market_daily).where(market_daily.c.symbol == "BMA")) > 100
        assert c.execute(sa.select(market_ticks)).all() == iol
        assert "BMA" not in historial.pendientes(c, AHORA.timestamp())


def test_un_archivo_viejo_no_retrocede_el_ultimo_pedido(base, archivo):  # noqa: F811
    with base.begin() as c:
        historial._anotar(c, "BMA", "ok", "", int(AHORA.timestamp()) + 999)
    dias_anteriores.cargar(base, archivo)
    with base.connect() as c:
        assert c.scalar(sa.select(history_imports.c.at).where(history_imports.c.symbol == "BMA")) == int(AHORA.timestamp()) + 999


def test_archivo_ajeno_o_cortado_se_rechaza(base, archivo, tmp_path):  # noqa: F811
    cortado, ajeno = tmp_path / "a", tmp_path / "b"
    cortado.write_bytes(archivo.read_bytes()[:200])
    ajeno.write_text("hola")
    for malo in (cortado, ajeno, tmp_path / "no-existe"):
        with pytest.raises(SystemExit):
            dias_anteriores.cargar(base, malo)
