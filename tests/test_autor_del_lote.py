"""Cada compra la sigue cuidando el autor que la compró; al cambiar de estrategia se cancela lo no comprado (decisión 269)."""

import pytest
import sqlalchemy as sa
from test_iol import (  # noqa: F401
    CLAVE,
    DIA,
    art,
    base,
    iol,
    jornada_hasta,
    operacion,
    posicion,
)

from backend import cycle, settings, simulation, store, strategies
from backend.intermediario import simulado
from backend.iol import cuentas, enlaces, jornada
from backend.nivel2 import proyector
from backend.nivel3 import decisor


@pytest.fixture
def cuenta(db):
    store.initialize(db)
    with db.begin() as c:
        c.execute(store.accounts.insert().values(id="acc1", google_sub="acc1", email="a@example.test"))
        c.execute(store.sim_runs.insert().values(id="r", account_id="acc1", real_anchor=0, virtual_anchor=0, first_day=DIA))
        c.execute(store.sim_active.insert().values(account_id="acc1", run_id="r"))
    strategies.activate(db, "acc1", "elder")
    return db


def empresa(precios, minimos=None, simbolo="CSCO"):
    n = len(precios)
    return {"symbol": simbolo, "name": simbolo, "kind": "CEDEAR", "prices": precios, "lows": minimos or precios, "highs": precios, "volume": [100_000] * n,
            "annual": [precios[0]] * 60 + [precios[-1]], "annual_dates": [], "annual_volume": [100_000] * 61}


def comprar(c, autor, simbolo="CSCO", precio=41_680, stop=41_200, stamp=f"{DIA} 10:40", **cambios):
    """Una compra ya hecha por ese autor."""
    config = settings.values(c, "acc1")
    orden = simulado.enviar(c, "acc1", "r", {"symbol": simbolo, "side": "COMPRA", "kind": "INMEDIATA", "limit_price": None, "qty": 1, "stamp": stamp,
                                              "precio_referencia": precio, "stop": stop, "autor": autor, **cambios}, config)
    fila = dict(c.execute(sa.select(store.sim_orders).where(store.sim_orders.c.id == orden)).mappings().one())
    simulado._ejecutar(c, "acc1", "r", fila, f"{DIA} 10:45", 3, 1, precio, config)
    return fila["lot_id"]


def espera(c, autor, simbolo="YPFD", limite=6_700):
    return simulado.enviar(c, "acc1", "r", {"symbol": simbolo, "side": "COMPRA", "kind": simulado.AL_SUBIR, "limit_price": limite, "qty": 1, "stop": 6_600,
                                            "stamp": f"{DIA} 11:20", "precio_referencia": limite, "autor": autor}, settings.values(c, "acc1"))


def con_perdida(monkeypatch):
    """Límite de pérdida amplio y sin ganancia mínima: acá se mira quién decide, no el dinero."""
    antes = settings.values
    monkeypatch.setattr(settings, "values", lambda *a, **k: {**antes(*a, **k), simulado.limites.CLAVE_PERDIDA: 10_000_000, "nivel3.ganancia_minima_operacion": 0})


def test_el_ejemplo_de_roberto(cuenta, monkeypatch):
    """Con Elder: 1 CSCO con stop y una compra de YPFD que espera. A las 11:30 pasa a Murphy."""
    con_perdida(monkeypatch)
    with cuenta.begin() as c:
        reemplazada = espera(c, "elder")
        simulado.cancelar(c, "acc1", "r", reemplazada, f"{DIA} 11:25", "La reemplaza otra.")
        lote, orden = comprar(c, "elder"), espera(c, "elder")
        c.execute(store.sim_cuts.insert().values(run_id="r", stamp=f"{DIA} 11:30", data={
            "orders": [{"orderId": orden, "state": "PENDIENTE"}], "reserved": 7_000, "available": 1_000}))
    strategies.activate(cuenta, "acc1", "murphy")
    with cuenta.begin() as c:
        assert dict(c.execute(sa.select(store.sim_orders.c.id, store.sim_orders.c.state)).all())[orden] == "CANCELADA"
        assert c.scalars(sa.select(store.sim_orders.c.id).where(store.sim_orders.c.switched == 1)).all() == [orden]  # no la que ya había reemplazado Elder
        visto = c.scalar(sa.select(store.sim_cuts.c.data))  # se ve sin esperar el corte siguiente
        assert visto["orders"][0]["state"] == "CANCELADA" and visto["available"] > 1_000
        murphy, config = strategies.active(c, "acc1"), settings.values(c, "acc1")
        # 11:35: YPFD llega a su precio y no se compra; CSCO toca el stop de Elder y se vende, aunque ya rige Murphy
        csco = empresa([41_680] * 13 + [41_300, 41_300], [41_680] * 13 + [41_150, 41_300])
        ypfd = empresa([6_650] * 13 + [6_750, 6_750], simbolo="YPFD")
        cycle.vigilar_stops(c, "acc1", f"{DIA} 11:40", [csco, ypfd], murphy, config, "simulacion", "r")
        cycle.simulado.procesar(c, "acc1", "r", f"{DIA} 11:40", {"CSCO": csco, "YPFD": ypfd}, config)
        venta = c.execute(sa.select(store.sim_orders).where(store.sim_orders.c.side == "VENTA")).mappings().one()
        assert (venta["lot_id"], venta["strategy"], venta["state"]) == (lote, "elder", "EJECUTADA")
        assert c.scalars(sa.select(store.sim_lots.c.symbol)).all() == ["CSCO"]


def test_un_lote_de_murphy_no_pasa_a_las_reglas_de_elder(cuenta, monkeypatch):
    """Elder vende todo al final de la rueda; lo que compró Murphy sigue esperando."""
    con_perdida(monkeypatch)
    with cuenta.begin() as c:
        de_murphy, de_elder = comprar(c, "murphy", stop=None), comprar(c, "elder", simbolo="GGAL", stop=30_000)
        a = [empresa([41_680] * 87), empresa([41_680] * 87, simbolo="GGAL")]
        ds = cycle.run_cut(c, "acc1", f"{DIA} 17:40", {"assets": a, "available": 0}, strategies.load("elder"), run_id="r")
        ventas = {d["instrumento"]: d for d in ds if d["intencion"] == "VENTA"}
        assert ventas["CSCO"]["estrategia"]["id"] == "murphy" and ventas["GGAL"]["estrategia"]["id"] == "elder"
        assert ventas["GGAL"]["propuesta_original"]["salida_obligada"] == "FIN_DE_RUEDA"
        assert (ventas["CSCO"].get("propuesta_original") or {}).get("salida_obligada") is None
        assert {d["estrategia"]["id"] for d in ds if d["intencion"] == "COMPRA"} == {"elder"}  # comprar, solo el vigente
        assert c.scalars(sa.select(store.sim_orders.c.lot_id).where(store.sim_orders.c.side == "VENTA", store.sim_orders.c.strategy == "elder")).all() == [de_elder]
        assert de_murphy != de_elder


def test_dos_autores_en_la_misma_empresa_deciden_cada_uno_lo_suyo(cuenta, monkeypatch):
    con_perdida(monkeypatch)
    with cuenta.begin() as c:
        comprar(c, "murphy", stop=None)
        comprar(c, "elder", stop=30_000)
        ds = cycle.run_cut(c, "acc1", f"{DIA} 12:00", {"assets": [empresa([41_680] * 19)], "available": 0}, strategies.load("murphy"), run_id="r")
        assert [d["estrategia"]["id"] for d in ds if d["intencion"] == "VENTA"] == ["murphy", "elder"]


def test_de_quien_es_una_compra_de_antes_y_que_se_hace_sin_saberlo(cuenta):
    with cuenta.begin() as c:
        registro = store.central_log.insert().values(account_id="acc1", at=1, day=DIA, mode="simulacion", level="4", component="nivel4", kind="DECISION", strategy="aziz")
        decision = c.execute(registro).inserted_primary_key[0]
        anterior, sin_dato = espera(c, None), espera(c, None, "GGAL")
        c.execute(store.sim_orders.update().where(store.sim_orders.c.id == anterior).values(decision_id=decision))
        assert simulado.autores(c, [anterior, sin_dato]) == {anterior: "aziz"}
        assert list(simulado.retirar_compras(c, "acc1", "r", f"{DIA} 11:30", "elder", "")) == [anterior]
    elder = strategies.load("elder")
    assert strategies.quien_cuida(None, elder) == (elder, None) == strategies.quien_cuida("ya_no_esta", elder)


def test_una_compra_a_medias_conserva_lo_comprado_y_otro_plazo_no_cancela(cuenta, monkeypatch):
    with cuenta.begin() as c:
        orden = simulado.enviar(c, "acc1", "r", {"symbol": "YPFD", "side": "COMPRA", "kind": "PROGRAMADA", "limit_price": 6_700, "qty": 10, "autor": "elder",
                                                 "stamp": f"{DIA} 11:00", "precio_referencia": 6_700}, settings.values(c, "acc1"))
        fila = dict(c.execute(sa.select(store.sim_orders).where(store.sim_orders.c.id == orden)).mappings().one())
        simulado._ejecutar(c, "acc1", "r", fila, f"{DIA} 11:05", 7, 4, 6_700, settings.values(c, "acc1"))
        assert not simulado.retirar_compras(c, "acc1", "r", f"{DIA} 11:10", "elder", "")
    strategies.activate(cuenta, "acc1", "murphy")
    with cuenta.connect() as c:
        o = c.execute(sa.select(store.sim_orders)).mappings().one()
        assert (o["state"], o["filled_qty"], o["reserved"]) == ("CANCELADA", 4, 0)
        assert c.scalar(sa.select(store.sim_lots.c.qty_remaining)) == 4 and simulado.autores_de_lotes(c, "r") == {("YPFD", "elder")}


def test_en_real_se_cancela_y_la_opinion_es_del_que_compro(base, iol, monkeypatch):  # noqa: F811
    monkeypatch.setattr("backend.cycle.se_puede_operar", lambda *_: False)
    strategies.activate(base, "acc1", "elder")
    cuentas.conectar(base, "acc1", "usuario", CLAVE, art("10:00:00"))
    jornada_hasta(iol, base, "10:41:05")
    comun = {"account_id": "acc1", "side": "COMPRA", "kind": "PROGRAMADA", "limit_price": 1, "qty": 1, "filled_qty": 0, "reserved": 600_000, "state": "PENDIENTE",
             "created_stamp": f"{DIA} 10:40", "created_index": 2, "processed_index": 2, "strategy": "elder"}
    with base.begin() as c:
        run = jornada.rueda(c, "acc1")
        for s in ("GGAL", "PAMP"):
            c.execute(store.sim_orders.insert().values(run_id=run["id"], symbol=s, stop_price=1, **comun))
    # GGAL la compró a mano por la propuesta de Elder; EDN, por su cuenta
    iol.operaciones = [operacion(1, "Compra", 1, 5000, "10:42:00"), operacion(2, "Compra", 1, 5000, "10:42:00", "EDN")]
    iol.posiciones = [posicion(1, 5000), posicion(1, 5000, "EDN")]
    cuentas.sincronizar(base, "acc1", art("10:43:00"))
    jornada_hasta(iol, base, "10:51:05", desde="10:44:05")
    strategies.activate(base, "acc1", "murphy")
    with base.connect() as c:
        run = jornada.rueda(c, "acc1")
        assert dict(c.execute(sa.select(store.sim_orders.c.symbol, store.sim_orders.c.state)).all()) == {"GGAL": "EJECUTADA", "PAMP": "CANCELADA"}
        assert enlaces.autores(c, run) == {"IOL-1": "elder"}
    vistos = []
    original = jornada.autorizar
    monkeypatch.setattr(jornada, "autorizar", lambda *a, **k: vistos.append((k["instrumento"]["simbolo"], strategies.label(k["estrategia"])[0])) or original(*a, **k))
    jornada_hasta(iol, base, "11:01:05", desde="10:52:05")
    assert set(vistos) == {("GGAL", "elder"), ("EDN", "murphy")}


def test_con_ia_la_venta_heredada_se_prepara_con_su_autor(cuenta, monkeypatch):
    con_perdida(monkeypatch)
    pedidas = []
    monkeypatch.setattr(proyector, "calcular", lambda s, *_: pedidas.append((s["intencion"], strategies.label(s["estrategia"])[0], proyector.clave(s))) or (None, "x", "x"))
    valores = settings.values
    monkeypatch.setattr(settings, "values", lambda *a, **k: {**valores(*a, **k), "nivel2.interprete": "ollama_express"})
    with cuenta.begin() as c:
        comprar(c, "elder")
    strategies.activate(cuenta, "acc1", "murphy")
    cache = simulation.precalcular(cuenta, "acc1", f"{DIA} 12:00", "r", data={"assets": [empresa([41_680] * 19)]})
    assert [(i, a) for i, a, _ in pedidas] == [("VENTA", "elder"), ("COMPRA", "murphy")]
    corte = f"{DIA}T12:00:00-03:00"
    assert set(cache) == {k for _, _, k in pedidas}
    assert all(k[:3] == ("CSCO", i, corte) and k[4] == a for i, a, k in pedidas)
    assert pedidas[0][2][-1] == ("autor", "elder")
    assert decisor.clave("CSCO", "VENTA", corte, None, "elder")[-1] == ("autor", "elder")
