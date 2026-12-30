"""Murphy en su plazo, de semanas a meses, solo en Simulación (decisión 285): lo que lee, cuándo compra, su stop que sube, cuándo vende y que
Real no cambia."""

import re
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest
import sqlalchemy as sa
from test_news_cycle import setup as news_setup  # noqa: F401

from backend import ritmo, settings, simulation, strategies
from backend.iol import cuentas, jornada, mercado
from backend.nivel1.ejecutor import ejecutar
from backend.nivel2 import contrato
from backend.nivel2.proyector import calcular
from backend.nivel3 import proponente_python, salidas
from backend.nivel4 import autorizador
from backend.store import account_settings, market_daily

MURPHY = strategies.load("murphy_plazo")
CONFIG = {d[0]: d[4] for d in settings.DEFINITIONS} | {"nivel2.interprete": "mecanico", "nivel3.proponente": "mecanico", "nivel3.cantidad_maxima_compra": 1000,
                                                      "nivel3.ganancia_minima_operacion": None, "nivel3.ganancia_minima_otro_dia": None}
DIA = "2026-12-21"  # lunes


def habiles(n):
    d, salida = date.fromisoformat(DIA), []
    while len(salida) < n:
        d -= timedelta(days=1)
        if d.weekday() < 5:
            salida.append(d.isoformat())
    return salida[::-1]


def sube(n=150, final=()):
    """Dos semanas y media de suba y media de baja, cada ola más alta que la anterior. `final` reemplaza las últimas ruedas."""
    olas = [10_000 + 90 * i + (60 * (i % 20) if i % 20 <= 13 else 60 * 13 - 200 * (i % 20 - 13)) for i in range(n)]
    return olas[:n - len(final)] + list(final)


def datos(precio, cierres, hoy=None, extremos=None, hora="12:00"):
    t, dias = f"{DIA}T{hora}:00-03:00", habiles(len(cierres))
    rango = extremos or [[c - 50, c + 50] for c in cierres]
    vistos = hoy or [precio]
    return {"ultimo": {"precio": precio, "hora": t}, "intradiaria": {"marco": "5min", "barras": [{"t": t, "c": precio, "v": 100}]},
            "anual": {"marco": "1D", "barras": [{"t": d, "c": c, "v": 9000} for d, c in zip(dias, cierres, strict=True)]},
            "extremos": dict(zip(dias, rango, strict=True)),
            "velas": {"previas": {"10min": [], "60min": []}, "precios": vistos, "minimos": vistos, "maximos": vistos}}


def tecnica(nombre, d):
    t = next(t for t in MURPHY["nivel_1"]["tecnicas"] if t["id"] == nombre)
    r = ejecutar({"tecnica": nombre, "parametros": t["parametros"], "corte": f"{DIA}T12:00:00-03:00", "datos": d}, "1D")
    return r["resultado"] or r["codigo"]


def decidir(d, intencion="COMPRA", lotes=(), pendientes=(), revision=None, **cartera):
    corte = d["ultimo"]["hora"]
    sol = {"intencion": intencion, "horizonte": "INTRADIA", "corte": corte, "instrumento": {"simbolo": "X"}, "datos": d, "estrategia": MURPHY}
    salida, motivo, _ = calcular(sol, CONFIG)
    assert motivo is None and contrato.validar_salida(salida, sol) is None
    return proponente_python.proponer({
        "intencion": intencion, "ultimo": d["ultimo"]["precio"], "corte": corte, "proyeccion": salida, "lotes": list(lotes), "datos": d,
        "cartera": {"saldo_disponible": 100_000_000, "patrimonio": 100_000_000, "lotes": list(lotes), "ordenes_pendientes": list(pendientes)} | cartera,
        "config": CONFIG, "estrategia": MURPHY, "revision": revision})


def lote(**k):
    return {"id": 1, "cantidad": 10, "comprada": 10, "restante": 10, "costo": 150_000, "entrada": 15_000, "stop": 14_000, "meta": 17_000, "jugada": None,
            "abierto": f"{habiles(20)[0]} 11:00", **k}


SUBE = sube(154)  # termina en el pico: ayer cerró arriba del máximo de cuatro semanas
RETROCEDE = sube(157)  # tres ruedas después del pico


# --- nivel 1
def test_tendencia_semanal():
    assert tecnica("tendencia_semanal", datos(16_000, SUBE))["tendencia"] == "ALCISTA"
    assert tecnica("tendencia_semanal", datos(16_000, SUBE[::-1]))["tendencia"] == "BAJISTA"
    assert tecnica("tendencia_semanal", datos(16_000, SUBE[:15])) == "COBERTURA_INSUFICIENTE"
    perforado = tecnica("tendencia_semanal", datos(11_000, sube(150, [11_000] * 5)))
    assert perforado["perforo_el_valle"] and perforado["tendencia"] != "ALCISTA"


def test_la_semana_en_curso_no_cuenta():
    d = datos(16_000, SUBE)
    antes = ejecutar({"tecnica": "tendencia_semanal", "parametros": {"semanas": 1}, "corte": f"{habiles(1)[0]}T12:00:00-03:00", "datos": d}, "1D")["resultado"]
    assert antes["cierre"] != tecnica("tendencia_semanal", d)["cierre"] == SUBE[-1]


def test_retroceso_y_ruptura_usan_el_minimo_y_el_maximo_del_dia():
    d = datos(16_000, RETROCEDE)
    r = tecnica("retroceso", d)
    assert r["minimo"] == min(RETROCEDE[-20:]) - 50 and r["maximo"] == max(RETROCEDE) + 50
    assert r["nivel"] == round(r["maximo"] - .4 * (r["maximo"] - r["minimo"])) and r["minimos"][-1][1] == r["minimo"]
    del d["extremos"]  # sin ellos, los cierres
    assert tecnica("retroceso", d)["maximo"] == max(RETROCEDE)
    u = tecnica("ruptura_semanas", datos(16_000, SUBE))
    assert u["rompio"] and u["maximo"] == max(SUBE[-21:-1]) + 50 and not tecnica("ruptura_semanas", datos(16_000, RETROCEDE))["rompio"]


# --- compra
def test_compra_la_ruptura_apenas_puede():
    r = decidir(datos(SUBE[-1], SUBE))
    minimo = tecnica("retroceso", datos(SUBE[-1], SUBE))["minimo"]
    assert (r["accion"], r["modalidad"], r["precio"], r["stop"]) == ("COMPRAR", "INMEDIATA", SUBE[-1], round(minimo * .97)) and r["meta"] > r["precio"]
    # hasta el 10 % de la cuenta, con la comisión, y no más del 5 % en riesgo
    assert r["cantidad"] == int(10_000_000 // (r["precio"] * 1.006655)) and r["cantidad"] * (r["precio"] - r["stop"]) <= 5_000_000


def test_el_retroceso_espera_con_una_orden_y_la_cancela_si_ya_no_sirve():
    n = tecnica("retroceso", datos(16_000, RETROCEDE))
    arriba, abajo = n["nivel"] + 100, n["limite"] - 1
    r = decidir(datos(arriba, RETROCEDE))
    assert (r["accion"], r["modalidad"], r["precio"]) == ("COMPRAR", "PROGRAMADA", n["nivel"])
    assert decidir(datos(n["nivel"] - 5, RETROCEDE))["modalidad"] == "INMEDIATA"
    assert decidir(datos(abajo, RETROCEDE))["accion"] == "ESPERAR"
    orden = {"id": 7, "lado": "COMPRA", "tipo": "PROGRAMADA", "cantidad": 5, "limite": n["nivel"], "reservado": 0}
    assert decidir(datos(arriba, RETROCEDE), pendientes=[orden])["accion"] == "ESPERAR"
    assert decidir(datos(arriba, RETROCEDE), pendientes=[orden], revision=orden)["accion"] == "MANTENER"
    assert decidir(datos(abajo, RETROCEDE), pendientes=[orden], revision=orden)["accion"] == "CANCELAR"


@pytest.mark.parametrize(("d", "cartera", "dice"), [
    (datos(10_000, SUBE[::-1]), {}, "tendencia semanal no sube"),
    (datos(SUBE[-1], SUBE, hoy=[SUBE[-1], 9_000, SUBE[-1]]), {}, "ya tocó hoy el stop"),
    (datos(SUBE[-1], SUBE), {"vendio_hoy": True}, "Hoy ya se vendió"),
    (datos(SUBE[-1], SUBE), {"lotes": [lote()]}, "Ya hay una compra"),
    (datos(SUBE[-1], SUBE), {"patrimonio": 100_000}, "Una acción cuesta más"),
    (datos(60_000, SUBE), {}, "no promete 3 veces")])
def test_cuando_no_compra(d, cartera, dice):
    r = decidir(d, lotes=cartera.get("lotes") or (), **{k: v for k, v in cartera.items() if k != "lotes"})
    assert r["accion"] == "ESPERAR" and dice in r["motivo"]


# --- venta
def pedidas(d, *lotes):
    return [(x["salida_obligada"], x["cantidad"]) for x in salidas.pedidas(MURPHY, list(lotes), d["ultimo"]["precio"], d["ultimo"]["hora"], d, CONFIG)]


def test_el_stop_se_cumple_con_solo_tocarlo():
    assert pedidas(datos(30_000, SUBE), lote()) == []
    assert pedidas(datos(30_000, SUBE, hoy=[30_000, 14_000, 30_000]), lote(stop=14_000, abierto=f"{DIA} 10:30")) == [("STOP", 10)]
    # lo que pasó antes de comprar no cuenta
    assert pedidas(datos(30_000, SUBE, hoy=[14_000, 30_000, 30_000]), lote(stop=14_000, abierto=f"{DIA} 10:34")) == []


def test_el_stop_sube_con_cada_minimo_nuevo_y_nunca_baja():
    d = datos(16_000, SUBE)
    confirmados = tecnica("retroceso", d)["minimos"]
    dia, minimo = confirmados[-1]
    antes, despues = lote(stop=10_000, abierto=f"{dia} 11:00"), lote(stop=10_000, abierto=f"{DIA} 11:00")
    assert salidas.stop_de_murphy(MURPHY, antes, d["ultimo"]["hora"], d, CONFIG) == round(minimo * .97)
    assert salidas.stop_de_murphy(MURPHY, despues, d["ultimo"]["hora"], d, CONFIG) == 10_000
    assert salidas.stop_de_murphy(MURPHY, {**antes, "stop": 99_000}, d["ultimo"]["hora"], d, CONFIG) == 99_000


def test_vende_todo_cuando_termina_la_tendencia_y_la_mitad_en_la_meta():
    assert pedidas(datos(16_000, SUBE[::-1]), lote()) == [("TENDENCIA_SEMANAL", 10)] and "TENDENCIA_SEMANAL" in autorizador.CAUSA
    r = decidir(datos(17_000, SUBE), "VENTA", [lote()])
    assert (r["accion"], r["modalidad"], r["cantidad"]) == ("VENDER", "INMEDIATA", 5)
    assert decidir(datos(17_000, SUBE), "VENTA", [lote(cantidad=5, restante=5)])["accion"] == "ESPERAR"  # la mitad ya salió
    assert "Se conserva" in decidir(datos(16_000, SUBE), "VENTA", [lote()])["motivo"]


def test_el_limite_de_perdida_manda_sobre_el_stop():
    d = datos(13_900, SUBE, hoy=[13_900])
    pedido, retenida = autorizador.salida_del_autor(MURPHY, [lote()], 13_900, d["ultimo"]["hora"], d, CONFIG | {"nivel3.delta_perdida_diaria_empresa": 0}, 0)
    assert pedido is None and "tocó su stop" in retenida["motivo"] and "límite de pérdida diaria es $ 0" in retenida["motivo"]
    assert autorizador.salida_del_autor(MURPHY, [lote()], 13_900, d["ultimo"]["hora"], d, CONFIG | {"nivel3.delta_perdida_diaria_empresa": 10_000_000}, 0)[0]


# --- el mínimo y el máximo de cada día
def test_guarda_el_minimo_y_el_maximo_en_la_escala_del_cierre(news_setup):  # noqa: F811
    db = news_setup[0]
    barras = [{"datetime": "2026-07-30T17:00:00", "open": 1000, "high": 1050, "low": 990, "close": 1000, "volume": 5},
              {"datetime": "2026-07-31T17:00:00", "open": 1000, "high": 9000, "low": 1, "close": 1000, "volume": 5},
              {"datetime": "2026-08-03T17:00:00", "open": 100, "high": 104, "low": 98, "close": 100, "volume": 50},
              {"datetime": "2026-08-04T17:00:00", "close": 101, "volume": 50}]
    with db.begin() as c:
        mercado.guardar_historia(c, "YPFD", barras, date(2026, 8, 5))
        filas = [(r.close, r.low, r.high) for r in c.execute(sa.select(market_daily).where(market_daily.c.symbol == "YPFD").order_by(market_daily.c.day))]
        diarias = mercado.historia(c, "YPFD", "2026-08-05")
    # el cambio de 10 por 1 se ajusta igual que el cierre; un dato roto se recorta
    assert filas == [(10_000, 9_900, 10_500), (10_000, 8_500, 11_500), (10_000, 9_800, 10_400), (10_100, None, None)]
    assert mercado.rango_anual(diarias) == {"annual_range": [[9_900, 10_500], [8_500, 11_500], [9_800, 10_400], None]}


# --- solo en Simulación
def test_en_real_no_cambia_nada(news_setup):  # noqa: F811
    db, acc, *_ = news_setup
    ahora = datetime(2026, 12, 21, 12, tzinfo=simulation.ZONE)

    def real():
        with db.connect() as c:
            assert jornada.estado(c, acc, ahora)["strategy"] == strategies.label(strategies.active(c, acc, real=True))[0]
            return strategies.active(c, acc, real=True)["identificacion"]["id"], ritmo.cada(c, acc)

    def simulada():
        with db.connect() as c:
            return strategies.active(c, acc)["identificacion"]["id"], ritmo.de(c, acc)[ritmo.CLAVE]
    strategies.activate(db, acc, "elder")
    settings.save(db, acc, ritmo.CLAVE, 5, lambda *a: True)
    assert real() == simulada() == ("elder", 5)
    strategies.activate(db, acc, "murphy_plazo", "MEDIANO")
    assert real() == ("elder", 5) and simulada() == ("murphy_plazo", 10)  # Real conserva hasta la frecuencia puesta a mano
    with db.connect() as c:
        assert strategies.state(c, acc)["active"] | {"since": 0} == {"id": "murphy_plazo", "version": "0.1.0", "horizon": "MEDIANO", "since": 0, "default": False, "decide": 10, "real": "elder"}
        assert next(x for x in settings.state(c, acc, True) if x["key"] == ritmo.CLAVE)["locked"]
    with pytest.raises(ValueError):
        settings.save(db, acc, ritmo.CLAVE, 1, lambda *a: True)
    strategies.activate(db, acc, "elder")
    assert real() == simulada() == ("elder", 5)
    strategies.activate(db, acc, "murphy_plazo", "MEDIANO")
    strategies.activate(db, acc, "aziz")
    assert real() == simulada() == ("aziz", 1)
    with db.connect() as c:
        assert not c.scalar(sa.select(sa.func.count()).select_from(account_settings).where(account_settings.c.key == ritmo.CLAVE))


def test_real_sin_ninguna_eleccion_anterior_sigue_con_la_de_siempre(news_setup):  # noqa: F811
    db, acc, *_ = news_setup
    strategies.activate(db, acc, "murphy_plazo", "MEDIANO")
    with db.connect() as c:
        assert strategies.label(strategies.active(c, acc, real=True))[0] == strategies.POR_DEFECTO == strategies.state(c, acc)["active"]["real"]


def test_solo_se_compara_en_simulacion():
    assert "murphy_plazo" not in cuentas.elegibles() and set(cuentas.elegibles(simulacion=True)) == {*cuentas.elegibles(), "murphy_plazo"}


def test_nada_de_real_pregunta_por_la_estrategia_de_la_simulacion():
    for archivo in Path(cuentas.__file__).parent.glob("*.py"):
        for llamada in re.findall(r"strategies\.active\(.*", archivo.read_text(encoding="utf-8")):
            assert "real=" in llamada, archivo.name
