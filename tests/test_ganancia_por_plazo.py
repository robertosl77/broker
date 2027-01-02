"""Decisión 284: una ganancia mínima para lo que se vende en el día y otra para lo que pasó de día, y compras vendidas juntas. Datos ficticios."""

import pytest
import sqlalchemy as sa
from test_autor_del_lote import DIA, comprar, cuenta, empresa  # noqa: F401
from test_errores_primera_simulacion import GANANCIA, OTRO_DIA, vender

from backend import costos, cycle, settings, store, strategies
from backend.nivel4 import autorizador, controles, juntas, limites

CONFIG = {GANANCIA: 50_000, OTRO_DIA: 500_000, limites.CLAVE_PERDIDA: 0, "nivel3.comision_compra_pct": .6655, "nivel3.comision_venta_pct": .6655,
          "nivel3.comision_venta_intradia_pct": .0605}
HOY, ANTES = f"{DIA} 10:40", "2026-12-01 12:00"


def lote(ident, neto, abierto=HOY, cantidad=10, precio=100_000):
    """Un lote que, vendido a ese precio, deja ese neto."""
    pct = .0605 if abierto == HOY else .6655
    return {"id": ident, "cantidad": cantidad, "costo": precio * cantidad - costos.costo(precio * cantidad, pct) - neto, "abierto": abierto}


def pedidos(lotes, precio=100_000, modalidad="INMEDIATA"):
    return [{"evaluable": True, "accion": "VENDER", "modalidad": modalidad, "precio": precio, "cantidad": x["cantidad"], "lote": x["id"], "motivo": ""} for x in lotes]


def elegidas(*lotes, config=CONFIG, **k):
    return [p["lote"] for p, _ in juntas.elegir(pedidos(lotes, **k), list(lotes), config, DIA)]


@pytest.mark.parametrize("abierto,minimo", [(HOY, 50_000), (ANTES, 500_000)])
def test_cada_plazo_tiene_su_minimo(abierto, minimo):
    def controlar(neto):
        x = lote(1, neto, abierto)
        return controles.controlar(pedidos([x])[0], {"lotes": [x], "dia": DIA, "perdido_empresa_dia": 0}, CONFIG)
    assert controlar(minimo)["validacion"] == "APROBADA" and controlar(minimo)["calculos"]["delta_minimo"] == minimo
    veto = controlar(minimo - 1)["vetos"][0]
    assert veto["codigo"] == limites.GANA_POCO and ("otro día" in veto["motivo"]) == (abierto == ANTES)
    x = lote(1, minimo, abierto)
    assert costos.franjas([x], CONFIG, DIA)["minGain"] == minimo


def test_sin_el_segundo_rige_el_primero():
    assert costos.ganancia_minima({GANANCIA: 700}, de_hoy=False) == 700 == costos.ganancia_minima({GANANCIA: 700, OTRO_DIA: None}, de_hoy=False)
    assert costos.ganancia_minima({GANANCIA: 700, OTRO_DIA: 0}, de_hoy=False) == 0


def test_al_autor_que_trae_su_minimo_por_accion_no_se_le_exige_el_de_otro_dia():
    viejo, delta = lote(1, 50_000, ANTES, 1, 1_000_000), strategies.delta_minimo(strategies.load("roberto_ia"))
    contexto = {"lotes": [viejo], "dia": DIA, "perdido_empresa_dia": 0, "delta_por_unidad": delta}
    assert delta == 5000 and strategies.delta_minimo(strategies.load("elder")) is None
    assert controles.controlar(pedidos([viejo], 1_000_000)[0], contexto, CONFIG)["validacion"] == "APROBADA"
    assert costos.franjas([{**viejo, "delta_unidad": delta}], CONFIG, DIA)["minGain"] == 50_000
    assert costos.ganancia_minima(CONFIG, delta, 20, de_hoy=False) == 100_000  # 20 acciones a $ 50


def test_la_salida_obligada_tambien_mira_de_que_dia_es(monkeypatch):
    viejo = lote(1, 60_000, ANTES)
    monkeypatch.setattr(autorizador.salidas, "pedidas", lambda *a: [{**pedidos([viejo])[0], "salida_obligada": "STOP"}])
    sale, retenida = autorizador.salida_del_autor({}, [viejo], 100_000, f"{DIA}T12:00:00-03:00", config=CONFIG, perdido=0)
    assert sale is None and "$ 5.000,00 por venta para lo comprado otro día" in retenida["motivo"]


def test_se_comparan_todas_las_alternativas():
    assert elegidas(lote(1, 30_000), lote(2, 25_000)) == [1, 2]  # solas no llegan a $ 500; juntas sí
    assert elegidas(lote(1, 30_000), lote(2, 10_000)) == []
    assert elegidas(lote(1, 350_000), lote(2, 200_000, ANTES)) == [1, 2]  # $ 3.500 de hoy y $ 2.000 de otro día: pasan los $ 5.000
    assert elegidas(lote(1, 30_000), lote(2, 25_000), lote(3, 100_000, ANTES)) == [1, 2]  # todo junto no llega a $ 5.000; lo de hoy, a $ 500
    assert elegidas(lote(1, 60_000), lote(2, 100_000, ANTES)) == []  # la de hoy llega sola: sale como siempre


def test_ninguna_que_pierda_entra_aunque_otra_la_compense():
    assert elegidas(lote(1, 900_000), lote(2, -1)) == []
    assert elegidas(lote(1, 30_000), lote(2, 25_000), lote(3, -10_000)) == [1, 2]
    assert elegidas(lote(1, 30_000), lote(2, 25_000), config=CONFIG | {limites.CLAVE_PERDIDA: None}) == [1, 2]
    assert elegidas(lote(1, 30_000), lote(2, 25_000), modalidad="PROGRAMADA") == []


def test_si_el_precio_baja_ninguna_pasa_a_perder_ni_juntas_dejan_menos():
    lotes = [lote(1, 60_000), lote(2, 1_000)]
    piso = juntas.elegir(pedidos(lotes), lotes, CONFIG, DIA)[0][1]["piso"]
    netos = [costos.neto_venta(x, 10, piso, CONFIG, DIA)[0] for x in lotes]
    assert min(netos) >= 0 and sum(netos) >= 50_000


@pytest.fixture
def dos(cuenta):  # noqa: F811
    """Dos compras de EDN de otro día: a $ 1.390 dejan menos de $ 5.000 cada una y más entre las dos."""
    for clave, valor in CONFIG.items():
        settings.save(cuenta, "acc1", clave, valor, lambda *_: True)
    with cuenta.begin() as c:
        for costo in (125_000, 126_000):
            ident = comprar(c, "elder", "EDN", costo, costo - 1_000, stamp=f"{DIA} 10:40")
            c.execute(store.sim_lots.update().where(store.sim_lots.c.id == ident).values(
                qty=30, qty_remaining=30, cost_remaining=round(30 * costo * 1.006655), opened_stamp=ANTES))
    return cuenta


def test_salen_en_el_mismo_corte_con_una_orden_y_un_registro_cada_una(dos, monkeypatch):
    d, lotes = vender(dos, monkeypatch, 139_000)
    assert [x["cantidad"] for x in lotes] == [30, 30] and len(d["otras"]) == 1
    otra = d["otras"][0]
    assert d["accion"] == otra["accion"] == "VENDER" and d["calculos"]["neto_esperado"] < 500_000 > otra["calculos"]["neto_esperado"]
    assert d["orden_id"] != otra["orden_id"] and d["registro_id"] != otra["registro_id"] and "2 compras juntas" in d["motivo"]
    with dos.connect() as c:
        ordenes = c.execute(sa.select(store.sim_orders.c.lot_id, store.sim_orders.c.limit_price, store.sim_orders.c.decision_id).where(store.sim_orders.c.side == "VENTA")).all()
    assert {o.lot_id for o in ordenes} == {x["id"] for x in lotes} and len({o.limit_price for o in ordenes}) == 1
    assert {o.decision_id for o in ordenes} == {d["registro_id"], otra["registro_id"]}


def test_una_ia_que_eligio_una_que_puede_salir_sola_no_suma_otras(dos, monkeypatch):
    settings.save(dos, "acc1", OTRO_DIA, 100_000, lambda *_: True)
    assert "otras" not in vender(dos, monkeypatch, 139_000, "ollama")[0]
    with dos.begin() as c:
        c.execute(store.sim_orders.delete().where(store.sim_orders.c.side == "VENTA"))
    assert len(vender(dos, monkeypatch, 139_000)[0]["otras"]) == 1


def test_el_corte_cuenta_todas_las_decisiones(dos, monkeypatch):
    otra = {"estado": "DECIDIDA", "accion": "VENDER", "orden_id": 2}
    monkeypatch.setattr(cycle, "autorizar", lambda *a, **k: {**otra, "orden_id": 1, "propuesta_original": {}, "otras": [otra]} if k["intencion"] == "VENTA"
                        else {**otra, "accion": "ESPERAR", "orden_id": None})
    monkeypatch.setattr(cycle, "vigilar_stops", lambda *a: None)
    with dos.begin() as c:
        r = cycle.run_cut(c, "acc1", f"{DIA} 12:00", {"assets": [{**empresa([139_000] * 19), "symbol": "EDN"}], "available": 0}, strategies.load("elder"), run_id="r")
    assert sum(d["accion"] == "VENDER" for d in r) == 2 and not any("otras" in d for d in r)
