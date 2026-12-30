"""La bolsa cierra antes de hora (decisión 194, #106): Broker lo reconoce porque dejan de llegar operaciones. IOL es ficticio."""

import json
from datetime import date, timedelta

import pytest
import sqlalchemy as sa
from test_iol import (  # noqa: F401 - `base` e `iol` son fixtures
    CLAVE,
    DIA,
    IolFicticio,
    art,
    base,
    iol,
    jornada_hasta,
)

from backend import dia_real, settings, velas
from backend.intermediario import simulado
from backend.iol import cierre, cuentas, jornada, mercado, repaso
from backend.store import central_log as registro
from backend.store import market_ticks, replay_days, sim_cuts, sim_orders

ESPERA = 15 * 60


def filas(desde="10:31", hasta="15:31", ultima="15:00", cada=1, sin=()):
    """Una cotización por minuto; el volumen crece cada `cada` minutos hasta `ultima`. `sin`: tramo sin cotizaciones."""
    a, b, fin = (mercado.segundo(art(x + ":00")) for x in (desde, hasta, ultima))
    corte = [mercado.segundo(art(x + ":00")) for x in sin]
    return [{"second": s, "volume": 1 + (min(s, fin) - a) // (60 * cada), "path": None} for s in range(a, b + 1, 60)
            if not corte or not corte[0] <= s < corte[1]]


def mira(empresas, hora="15:31"):
    return cierre.sin_operaciones_desde(empresas, mercado.segundo(art(hora + ":00")), ESPERA)


def test_reconoce_el_cierre_a_los_quince_minutos_sin_operaciones():
    assert mira([filas()] * 5) == mercado.segundo(art("15:00:00"))
    # una que casi no opera no molesta, y tampoco alcanza para completar las cinco
    assert mira([*[filas()] * 5, filas(cada=120)]) is not None
    assert mira([*[filas()] * 4, filas(cada=120)]) is None


@pytest.mark.parametrize("empresas", [
    [filas()] * 4,  # pocas empresas
    [*[filas()] * 9, filas(ultima="15:20")],  # una sola que opere alcanza para seguir
    [filas(ultima="15:20")] * 9,  # pausa de once minutos
    [filas(hasta="15:10", ultima="15:10")] * 9,  # internet o IOL caídos: no llegan cotizaciones
    [filas(hasta="15:10")] * 9,  # ídem, con diez minutos de silencio antes
    [filas(sin=("15:05", "15:25"))] * 9,  # caídos en el medio
    [filas(desde="15:10", ultima="15:10")] * 9,  # Broker recién abierto
    [filas(desde="14:50")] * 9,  # abierto hace poco: no se sabe cuánto operaban
    [*[filas()] * 9, filas(desde="15:25", ultima="15:25")],  # una que recién aparece
    [], [[]] * 9,
])
def test_no_confunde_otra_cosa_con_un_cierre(empresas):
    assert mira(empresas) is None


def test_reconocido_el_cierre_una_falla_no_lo_deshace():
    hora = mercado.segundo(art("15:00:00"))
    assert mira([filas(sin=("15:20", "16:28"), hasta="16:31")] * 5, "16:31") == hora  # Broker cerrado y abierto de nuevo
    assert mira([filas(hasta="15:20")] * 5, "16:31") == hora  # IOL dejó de contestar después
    # en ese rato alguien operó: ya no es un cierre
    assert mira([*[filas(sin=("15:20", "16:28"), hasta="16:31")] * 5, filas(sin=("15:20", "16:28"), hasta="16:31", ultima="16:25")], "16:31") is None


def test_lo_recibido_en_vivo_vale_aunque_la_consulta_por_minuto_este_congelada():
    en_vivo = [dict(f) for f in filas()]
    en_vivo[-3]["path"] = [[1, 100], [2, 110]]
    assert mira([*[filas()] * 9, en_vivo]) is None


class BolsaQueCierra(IolFicticio):
    """Desde `cierra` IOL contesta siempre lo mismo, con la hora de ahora; desde `vuelve`, opera de nuevo."""

    cierra, vuelve = art("13:00:00"), None

    def get(self, url, **k):
        ahora = self.ahora
        if ahora > self.cierra and not (self.vuelve and ahora >= self.vuelve) and url.endswith("/quote"):
            self.ahora = self.cierra
        try:
            return super().get(url, **k)
        finally:
            self.ahora = ahora


@pytest.fixture
def cierra(iol, monkeypatch):  # noqa: F811
    falsa = BolsaQueCierra()
    monkeypatch.setattr("backend.iol.cliente.requests.Session", lambda: falsa)
    jornada._SIN_OPERACIONES.clear()
    return falsa


def pendiente_de_prueba(db):
    """Una compra propuesta que nunca se ejecutaría."""
    with db.begin() as c:
        run = jornada.rueda(c, "acc1")
        c.execute(sim_orders.insert().values(run_id=run["id"], account_id="acc1", symbol="GGAL", side="COMPRA", kind="PROGRAMADA", limit_price=1,
                  qty=1, filled_qty=0, reserved=1, state="PENDIENTE", created_stamp=f"{DIA} 13:10", created_index=32, processed_index=32))
    return run


def test_deja_de_analizar_vence_lo_pendiente_y_avisa(base, cierra):  # noqa: F811
    cuentas.conectar(base, "acc1", "usuario", CLAVE, art("10:00:00"))
    antes = jornada_hasta(cierra, base, "13:12:05")
    run = pendiente_de_prueba(base)
    assert antes[-1] == f"{DIA} 13:10" and jornada_hasta(cierra, base, "14:30:05", desde="13:13:05") == [f"{DIA} 13:20"]
    with base.connect() as c:
        vista = c.scalar(sa.select(sim_cuts.c.data).where(sim_cuts.c.run_id == run["id"], sim_cuts.c.stamp == f"{DIA} 13:20"))
        assert vista["closed_early"] == "13:00" and vista["decisions"] == [] and "cerró antes" in vista["alerts"][-1]
        assert not [p for p in vista["dayProjections"] if p.get("corte", p.get("stamp")) == "13:20"]
        assert simulado.pendientes(c, run["id"]) == []
        assert c.scalar(sa.select(sim_orders.c.state).where(sim_orders.c.limit_price == 1)) == "VENCIDA"
        e = jornada.estado(c, "acc1", art("14:30:05"))
        assert e["phase"] == "warning" and "13:00" in e["text"]
        pasos = {p["key"]: p for p in jornada.agenda(c, "acc1", art("14:30:05"), {"key": "news"})}
        assert pasos["close"]["status"] == pasos["cycle"]["status"] == "ok" and pasos["cycle"]["next"] is None
    # a las 18:00 se hace el corte del cierre, como todos los días, sin anotar los del medio como salteados
    assert jornada_hasta(cierra, base, "18:01:05", desde="17:40:05") == [f"{DIA} 18:00"]
    with base.connect() as c:
        assert not c.scalar(sa.select(sa.func.count()).select_from(registro).where(registro.c.code == "CORTES_OMITIDOS"))
        assert jornada.estado(c, "acc1", art("18:03:00"))["text"] == "Rueda terminada."


def test_si_vuelven_las_operaciones_sigue(base, cierra):  # noqa: F811
    cuentas.conectar(base, "acc1", "usuario", CLAVE, art("10:00:00"))
    cierra.vuelve = art("14:00:00")
    hechos = jornada_hasta(cierra, base, "14:21:05")
    assert [h[11:] for h in hechos][-4:] == ["13:20", "14:00", "14:10", "14:20"]
    with base.connect() as c:
        run = jornada.rueda(c, "acc1")
        vista = c.scalar(sa.select(sim_cuts.c.data).where(sim_cuts.c.run_id == run["id"], sim_cuts.c.stamp == f"{DIA} 14:10"))
        assert "closed_early" not in vista and vista["decisions"]
        assert jornada.estado(c, "acc1", art("14:12:00"))["phase"] == "running"


def test_el_plazo_se_cambia_en_parametros(base, cierra):  # noqa: F811
    settings.save(base, "acc1", cierre.CLAVE, 60, lambda *_: True)
    cuentas.conectar(base, "acc1", "usuario", CLAVE, art("10:00:00"))
    hechos = jornada_hasta(cierra, base, "14:20:05")
    assert hechos[-1] == f"{DIA} 14:00"  # el primero con una hora sin operaciones
    with pytest.raises(ValueError):
        settings.save(base, "acc1", cierre.CLAVE, 5, lambda *_: True)


def test_el_repaso_y_la_simulacion_de_ese_dia_tampoco_deciden_despues(base, cierra):  # noqa: F811
    cuentas.conectar(base, "acc1", "usuario", CLAVE, art("10:00:00"))
    cuentas.pausar(base, "acc1", True)
    jornada_hasta(cierra, base, "14:00:05")
    with base.connect() as c:
        empresas = [(s, n, k) for s, n, k in mercado.seguidas(c, "acc1")]
        for hora, cerrada in (("13:10", False), ("13:20", True), ("13:50", True)):
            assert ("closed_early" in dia_real.snapshot(c, "acc1", f"{DIA} {hora}", empresas)) is cerrada
    memoria = repaso.base_aparte(base, [DIA], "acc1")
    ultimo = repaso.recorrer(memoria, "murphy", [DIA])[DIA]
    assert max(d["stamp"] for d in ultimo["dayDecisions"]) == "13:10"


def test_una_rueda_completa_queda_igual(base, iol, monkeypatch):  # noqa: F811
    """Con la rueda entera, las decisiones, las proyecciones y las órdenes son las mismas que sin mirar el cierre."""
    cuentas.conectar(base, "acc1", "usuario", CLAVE, art("10:00:00"))
    cuentas.pausar(base, "acc1", True)
    jornada_hasta(iol, base, "18:01:05")

    def recorrido():
        return json.dumps(repaso.recorrer(repaso.base_aparte(base, [DIA], "acc1"), "murphy", [DIA]), sort_keys=True, default=str)
    con = recorrido()
    monkeypatch.setattr(cierre, "marcar", lambda c, data, *_: data)
    assert con == recorrido() and '"closed_early"' not in con


@pytest.mark.parametrize("ultima, barras, horas", [("15:00", 55, 5), ("18:00", 91, 8)])
def test_una_rueda_corta_ya_terminada_no_repite_el_ultimo_precio_hasta_las_18(base, ultima, barras, horas):  # noqa: F811
    with base.begin() as c:
        for s in "ABCDEF":
            c.execute(market_ticks.insert(), [{**f, "symbol": s, "day": DIA, "price": 1000 + f["volume"], "open_price": 1000} for f in filas(hasta="18:00", ultima=ultima)])
        guardadas = c.scalar(sa.select(sa.func.count()).select_from(market_ticks))
        precios, minimos, maximos = mercado.ruedas_de(c, "A", (date.fromisoformat(DIA) + timedelta(days=1)).isoformat(), 1)[0]
        for serie in (precios, minimos, maximos):
            assert len(serie) == 91 and None not in serie[1:barras] and set(serie[barras:]) <= {None}
        assert len(velas.previas([(precios, minimos, maximos)])["60min"]) == horas
        assert c.scalar(sa.select(sa.func.count()).select_from(market_ticks)) == guardadas  # lo grabado no se toca


def test_las_ruedas_anteriores_usan_tambien_un_dia_traido_de_otra_pc(base):  # noqa: F811
    with base.begin() as c:
        c.execute(replay_days.insert().values(account_id="acc1", day=DIA, symbol="ZZZ", daily=[["2026-01-02", 1000, 5]],
                                              ticks=[[(630 + 5 * i) * 60, 1000 + i, i, 1000, 1000 + i, 1000] for i in range(91)]))
        precios = dia_real._ruedas(c, "acc1", "ZZZ", (date.fromisoformat(DIA) + timedelta(days=1)).isoformat(), None, 1)[0][0]
    assert precios == [1000 + i for i in range(91)]
