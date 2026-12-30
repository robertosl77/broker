"""Los tres errores que mostró la primera simulación con Elder (decisiones 278 a 280, #136). Datos ficticios."""

from functools import partial
from itertools import pairwise

import pytest
import sqlalchemy as sa
from test_autor_del_lote import DIA, comprar, cuenta, empresa  # noqa: F401

from backend import cycle, settings, store, strategies
from backend.iol import mercado
from backend.nivel3 import decisor, proponente_elder
from backend.nivel4 import autorizador, limites
from backend.nivel4.horario import CLAVE_ESPERA, primer_precio, se_puede_operar

GANANCIA = "nivel3.ganancia_minima_operacion"
OTRO_DIA = "nivel3.ganancia_minima_otro_dia"


# --- 278: el volumen de un día mezclado
def filas(datos, **marca):
    return [f | marca for f in mercado.como_filas([[*x, None, None, None, None] for x in datos])]


def por_minuto_(juntas, hasta="13:00"):
    n = int(hasta[:2]) * 60 + int(hasta[3:]) - 630
    return mercado.minutos_de(juntas, (), n)["volume"]


def test_el_hueco_lleva_todo_lo_que_vio_yahoo_aunque_iol_cuente_mucho_menos():
    # IOL cuenta operaciones: 338 en todo el día. Yahoo, acciones: 200 por minuto. Broker no tomó precios de 11:21 a 12:29
    propias = filas([[60 * m, 1000, 100 + m - 660] for m in [*range(660, 681), *range(750, 781)]])
    traidas = filas([[60 * m, 1000, 200 * (m - 660)] for m in range(660, 1021)], yahoo=True)
    juntas = mercado.completar(propias, traidas)
    assert all(a["volume"] <= b["volume"] for a, b in pairwise(juntas))
    volumen = por_minuto_(juntas)
    hueco = [v for m, v in enumerate(volumen, 630) if 685 < m <= 740]
    assert len(hueco) == 55 and set(hueco) == {200}
    despues = [v for m, v in enumerate(volumen, 630) if 750 <= m < 780]
    assert set(despues) == {1}  # lo grabado sigue sumando lo suyo, sin quedar en cero


def test_al_volver_iol_no_se_le_carga_lo_de_todo_el_hueco():
    propias = filas([[60 * 660, 1000, 100], [60 * 720, 1000, 1300]])  # 12 barras después
    traidas = filas([[60 * m, 1000, 10 * (m - 660)] for m in range(660, 1021)], yahoo=True)
    juntas = mercado.completar(propias, traidas)
    k = next(i for i, f in enumerate(juntas) if i and "yahoo" not in f)
    assert juntas[k]["volume"] - juntas[k - 1]["volume"] == 100
    assert [f["price"] for f in juntas if "yahoo" not in f] == [1000, 1000]


# --- 279: el lote chico que tapa al grande
@pytest.fixture
def eden(cuenta, monkeypatch):  # noqa: F811
    """El caso de EDN del 23/12: 2 acciones baratas que dejan poco, 44 más caras que sí llegan al mínimo, y otra suelta."""
    for clave, valor in ((GANANCIA, 50_000), (OTRO_DIA, None), (limites.CLAVE_PERDIDA, 0), ("nivel3.comision_compra_pct", .6655), ("nivel3.comision_venta_pct", .6655)):
        settings.save(cuenta, "acc1", clave, valor, lambda *_: True)
    with cuenta.begin() as c:
        for i, (cantidad, costo) in enumerate(((2, 125_200), (44, 135_800), (1, 134_500)), 1):
            lote_de(c, i, cantidad, costo)
    return cuenta


def lote_de(c, ident, cantidad, precio):
    total = round(cantidad * precio * 1.006655)
    lote = comprar(c, "elder", "EDN", precio, precio - 1_000, stamp=f"{DIA} 10:40")
    c.execute(store.sim_lots.update().where(store.sim_lots.c.id == lote).values(
        qty=cantidad, qty_remaining=cantidad, cost_remaining=total, opened_stamp="2026-12-01 12:00"))
    return lote


def vender(db, monkeypatch, precio, nombre="mecanico"):
    """La decisión de venta de EDN con la señal de Elder encendida."""
    pide = partial(proponente_elder.vender, escenario={"tomar_ganancia": "Estocástico en 90", "fundamentos": []})
    monkeypatch.setitem(decisor.PROPONENTES, nombre, (pide, "prueba"))
    monkeypatch.setattr(autorizador.autor, "proyectar", lambda *a, **k: {
        "estado": "VALIDO", "interprete": {"nombre": "x"}, "escenarios": [{"principal": True, "objetivo_precio": precio}], "motivo": None})
    monkeypatch.setattr(autorizador, "salida_del_autor", lambda *a: (None, None))
    with db.begin() as c:
        settings_ = {**settings.values(c, "acc1"), "nivel3.proponente": nombre}
        cartera = cycle.simulado.cartera(c, "r", "EDN", settings_, True)
        return autorizador.autorizar(c, "acc1", intencion="VENTA", instrumento={"simbolo": "EDN", "moneda": "ARS"}, corte=f"{DIA}T12:00:00-03:00",
                                     datos={"ultimo": {"precio": precio}}, cartera=cartera, estrategia=strategies.load("elder"), config=settings_,
                                     day=DIA, mode="simulacion", intermediario=cycle._Simulado, run_id="r"), cartera["lotes"]


@pytest.mark.parametrize("motor", ["mecanico", "ollama"])
def test_el_lote_chico_no_tapa_al_grande(eden, monkeypatch, motor):
    d, lotes = vender(eden, monkeypatch, 139_000, motor)
    assert {x["propuesta_original"]["lote"] for x in (d, *d["otras"])} == {x["id"] for x in lotes}  # decisión 284: salen las tres juntas


@pytest.mark.parametrize("motor", ["mecanico", "ollama"])
def test_si_juntas_no_llegan_sale_la_que_llega_sola(eden, monkeypatch, motor):
    settings.save(eden, "acc1", OTRO_DIA, 500_000, lambda *_: True)
    with eden.begin() as c:  # la grande es de hoy y pasa los $ 500; con las otras, de otro día, harían falta $ 5.000
        c.execute(store.sim_lots.update().where(store.sim_lots.c.qty_remaining == 44).values(opened_stamp=f"{DIA} 10:45"))
    d, lotes = vender(eden, monkeypatch, 139_000, motor)
    chico, grande = (next(x["id"] for x in lotes if x["cantidad"] == n) for n in (2, 44))
    assert (d["accion"], d["cantidad_validada"], d["propuesta_original"]["lote"]) == ("VENDER", 44, grande) and "otras" not in d
    assert d["lotes_frenados"][0] == {"lote": chico, "codigo": limites.GANA_POCO} and d["orden_id"]


def test_si_ninguno_llega_se_espera_y_se_cuenta_del_primero(eden, monkeypatch):
    d, lotes = vender(eden, monkeypatch, 138_000)
    assert (d["accion"], d["vetos"][0]["codigo"]) == ("ESPERAR", limites.GANA_POCO) and "lotes_frenados" not in d
    assert d["propuesta_original"]["lote"] == next(x["id"] for x in lotes if x["cantidad"] == 2)


def test_con_el_limite_en_cero_nunca_se_ofrece_uno_que_pierde(eden, monkeypatch):
    with eden.begin() as c:
        c.execute(store.sim_lots.update().where(store.sim_lots.c.qty_remaining == 44).values(cost_remaining=sa.literal(9_000_000)))
    assert vender(eden, monkeypatch, 139_000)[0]["accion"] == "ESPERAR"


# --- 280: la espera desde el primer precio del día
def con_precio_desde(barra, n=30, **extra):
    a = empresa([1000] * n)
    return {**a, "lows": [None] * barra + [1000] * (n - barra), **extra}


def test_la_espera_se_cuenta_desde_el_primer_precio_del_dia():
    a, b = con_precio_desde(6), con_precio_desde(9)
    assert primer_precio([b, a]) == 660  # 11:00: el de la empresa que empezó antes
    assert primer_precio([{**a, "minutes": {"prices": [None] * 31 + [1000]}}]) == 661
    assert primer_precio([{**a, "preopen": True}]) is None and primer_precio([empresa([1000] * 3)]) == 630
    hora = lambda desde, h: se_puede_operar(f"{DIA} {h}", {CLAVE_ESPERA: 30}, desde)
    assert not hora(660, "11:28") and hora(660, "11:30") and hora(630, "11:00") and not hora(None, "12:00")


@pytest.mark.parametrize("mode,mira", [("simulacion", False), ("real", True)])
def test_solo_en_simulacion(cuenta, monkeypatch, mode, mira):  # noqa: F811
    settings.save(cuenta, "acc1", CLAVE_ESPERA, 30, lambda *_: True)
    vistas = []
    monkeypatch.setattr(cycle, "pasos_del_corte", lambda *a: vistas.append(1) or [])
    with cuenta.begin() as c:
        cycle.run_cut(c, "acc1", f"{DIA} 11:10", {"assets": [con_precio_desde(6, 9)], "available": 0}, strategies.load("elder"), mode=mode, run_id="r")
    assert bool(vistas) == mira
