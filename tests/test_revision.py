"""Revisión de órdenes pendientes (I-029, decisión 106): mantener, modificar (cancelación + orden nueva por el
remanente) o cancelar, con los controles de Python. Simulador real, nivel 2 de prueba. Datos ficticios."""

import pytest
import sqlalchemy as sa
from test_nivel1 import CORTE, INSTRUMENTO, datos
from test_nivel3 import nivel2

from backend import cycle, ollama_cliente, panel_simulado, settings, store, strategies
from backend.intermediario import simulado as sim
from backend.nivel2.interprete import INTERPRETES
from backend.nivel4 import autorizador
from backend.store import accounts, sim_replacements, sim_runs

RUN = "run1"
PRECIOS = [1000, 1000, 990, 980, 1010, 1020, 1030]
VOLUMENES = [2] * 7  # 50 % de 2 = 1 unidad por barra: permite parciales


@pytest.fixture
def ctx(db):
    store.initialize(db)
    with db.begin() as c:
        c.execute(accounts.insert().values(id="acc1", google_sub="acc1", email="a@example.test"))
        c.execute(sim_runs.insert().values(id=RUN, account_id="acc1", real_anchor=0, virtual_anchor=0))
    return db


def cfg(c, **extra):
    return {**settings.values(c), "nivel3.comision_compra_pct": 1.0, "nivel3.comision_venta_pct": 1.0,
            "nivel3.cantidad_maxima_compra": 5, "nivel3.proponente": "prueba",
            "simulador.capital_inicial": 1_000_000, "simulador.participacion_volumen_pct": 50, **extra}


def hora(i):
    m = 630 + 5 * i
    return f"2026-12-18 {m // 60:02d}:{m % 60:02d}"


def enviar(c, config, side="COMPRA", kind="PROGRAMADA", limite=995, qty=2, lot_id=None):
    return sim.enviar(c, "acc1", RUN, {"symbol": "EDN", "side": side, "kind": kind, "limit_price": limite, "qty": qty,
                                       "lot_id": lot_id, "decision_id": None, "stamp": hora(0), "precio_referencia": 1000}, config)


def procesar(c, i, config):
    sim.procesar(c, "acc1", RUN, hora(i), {"EDN": {"prices": PRECIOS, "volume": VOLUMENES}}, config)


def revisar(c, config, intencion="COMPRA"):
    cartera = sim.cartera(c, RUN, "EDN", config, True)
    lado = "COMPRA" if intencion == "COMPRA" else "VENTA"
    (orden,) = [o for o in cartera["ordenes_pendientes"] if o["lado"] == lado]
    return autorizador.autorizar(c, "acc1", intencion=intencion, instrumento=INSTRUMENTO, corte=CORTE,
                           datos=datos([100 + i for i in range(60)], ultimo=1000), cartera=cartera,
                           estrategia=strategies.load("murphy"), config=config, day="2026-12-18", mode="simulacion",
                           intermediario=cycle._Simulado, run_id=RUN, revision=orden)


def ordenes(c):
    return sim.resumen(c, RUN, cfg(c))["ordenes"]


def test_modificar_cancela_y_envia_otra_solo_por_el_remanente(ctx, monkeypatch):
    nivel2(monkeypatch, objetivo=980, salida=1100)  # el nivel 2 ahora prevé el mínimo en 980
    with ctx.begin() as c:
        config = cfg(c)
        vieja = enviar(c, config)  # compra programada de 2 a 995
        procesar(c, 2, config)  # la barra 2 (990) ejecuta 1 de 2
        r = revisar(c, config)
        assert (r["accion"], r["orden_cancelada"], r["precio_limite"], r["cantidad_validada"]) == ("MODIFICAR", vieja, 980, 1)
        o_vieja, o_nueva = ordenes(c)
        assert (o_vieja["state"], o_vieja["filled_qty"], o_vieja["reserved"]) == ("CANCELADA", 1, 0)
        assert (o_nueva["state"], o_nueva["qty"], o_nueva["limit_price"]) == ("PENDIENTE", 1, 980)  # nunca más cantidad
        link = c.execute(sa.select(sim_replacements)).mappings().one()
        assert (link["order_id"], link["replaces_id"]) == (o_nueva["id"], vieja) and r["orden_id"] == o_nueva["id"]
        assert sim.saldo(c, RUN, config)[1] == 980 + 10  # solo reserva la orden nueva
        v = panel_simulado.vista(c, RUN, config, {"assets": [{"symbol": "EDN", "prices": PRECIOS, "lots": []}]}, [])
        f_vieja, f_nueva = v["orders"]
        assert f_vieja["state"] == "CANCELADA" and f_nueva["pair"] == f_vieja["pair"] == 1  # mismo objetivo: C1
        assert f_nueva["replaces"] == "10:30" and f_vieja["replaces"] is None


def test_no_se_cancela_por_la_plata_que_la_propia_orden_reservo(ctx, monkeypatch):
    """Decisión 175: la orden ocupa casi todo el saldo. En los cortes siguientes, con todo igual, se mantiene."""
    nivel2(monkeypatch, objetivo=980, salida=1100)
    base, _ = INTERPRETES["prueba"]

    def con_stop(entrada):
        r = base(entrada)
        r["escenarios"][0]["precio_invalidacion"] = 970
        return r
    monkeypatch.setitem(INTERPRETES, "prueba", (con_stop, "t"))
    with ctx.begin() as c:
        config = cfg(c, **{"nivel3.proponente": "mecanico", "simulador.capital_inicial": 4000})
        orden = enviar(c, config, limite=980, qty=4)  # 4 x 980 más la comisión: no queda ni para una más
        assert sim.saldo(c, RUN, config)[2] < 980
        for _ in range(2):
            r = revisar(c, config)
            assert r["accion"] == "MANTENER", r["motivo"]
        assert [(o["id"], o["state"], o["qty"]) for o in ordenes(c)] == [(orden, "PENDIENTE", 4)]


def test_cancelar_libera_lo_reservado_y_no_envia_nada(ctx, monkeypatch):
    nivel2(monkeypatch, objetivo=980, salida=970)  # después del mínimo ya no sube: no hay con qué ganar
    with ctx.begin() as c:
        config = cfg(c)
        enviar(c, config)
        r = revisar(c, config)
        assert r["accion"] == "CANCELAR" and not r.get("orden_id") and r["motivo"].startswith("Ya no conviene")
        (o,) = ordenes(c)
        assert (o["state"], o["reserved"]) == ("CANCELADA", 0) and sim.saldo(c, RUN, config)[1] == 0
        procesar(c, 6, config)  # una orden cancelada no se ejecuta aunque el precio llegue
        assert ordenes(c)[0]["filled_qty"] == 0


def test_mantener_si_el_nivel_2_prevé_el_mismo_precio(ctx, monkeypatch):
    nivel2(monkeypatch, objetivo=995, salida=1100)
    with ctx.begin() as c:
        config = cfg(c)
        enviar(c, config)
        r = revisar(c, config)
        assert r["accion"] == "MANTENER" and not r.get("orden_cancelada")
        assert [o["state"] for o in ordenes(c)] == ["PENDIENTE"]


def test_cambio_que_no_pasa_los_controles_mantiene_la_orden_original(ctx, monkeypatch):
    nivel2(monkeypatch, objetivo=1001)  # VENTA: el máximo previsto baja a 1001, sin ganancia
    with ctx.begin() as c:
        config = cfg(c)
        enviar(c, config, kind="INMEDIATA", limite=None, qty=1)
        procesar(c, 1, config)  # se compra a 1000
        lote = sim.resumen(c, RUN, config)["lotes"][0]["id"]
        enviar(c, config, side="VENTA", limite=1100, qty=1, lot_id=lote)
        r = revisar(c, config, "VENTA")
        assert (r["accion"], r["validacion"], r["vetos"][0]["codigo"]) == ("MANTENER", "VETADA", "DELTA_PERDIDA_DIARIA")
        assert r["motivo"].startswith("Se mantiene la orden") and [o["state"] for o in ordenes(c)] == ["EJECUTADA", "PENDIENTE"]


def test_el_modelo_recibe_la_orden_pendiente_sin_dinero_y_no_puede_aumentar_la_cantidad(ctx, monkeypatch):
    nivel2(monkeypatch, objetivo=980, salida=1100)
    llamadas = []

    def chat(config, sistema, usuario, esquema):
        llamadas.append((sistema, usuario, esquema))
        return ({"accion": "MODIFICAR", "modalidad": "PROGRAMADA", "precio": 9.8, "cantidad": 9, "lote": None,
                 "motivo": "baja el mínimo", "fundamentos": []}, {"modelo": "m", "segundos": 1, "tokens": {}})
    monkeypatch.setattr(ollama_cliente, "chat", chat)
    with ctx.begin() as c:
        config = cfg(c, **{"nivel3.proponente": "ollama", "ollama.modelo": "m"})
        enviar(c, config)
        r = revisar(c, config)
    sistema, usuario, esquema = llamadas[0]
    assert usuario["orden_pendiente"] == {"lado": "COMPRA", "tipo": "PROGRAMADA", "cantidad_pendiente": 2,
                                          "limite": 9.95, "enviada": hora(0)}
    assert "reservado" not in str(usuario) and "saldo" not in str(usuario)  # decisión 89
    assert "MANTENER" in sistema and esquema["properties"]["accion"]["enum"] == ["MANTENER", "MODIFICAR", "CANCELAR"]
    assert (r["accion"], r["cantidad_validada"], r["precio_limite"]) == ("MODIFICAR", 2, 980)


def test_el_corte_revisa_lo_pendiente_antes_de_operar_de_nuevo():
    venta = {"id": 1, "lado": "VENTA", "lote": {"id": 7}}
    compra = {"id": 2, "lado": "COMPRA"}
    a, b = {"symbol": "A"}, {"symbol": "B"}
    carteras = {"A": {"lotes": [{"id": 8}], "ordenes_pendientes": [venta, compra]}, "B": {"lotes": [], "ordenes_pendientes": []}}
    pasos = [(i, x["symbol"], o and o["id"]) for i, x, o in cycle.pasos_del_corte([a, b], carteras)]
    # ventas primero (revisión y después lote libre), compras después; con compra pendiente no hay compra nueva
    assert pasos == [("VENTA", "A", 1), ("VENTA", "A", None), ("COMPRA", "A", 2), ("COMPRA", "B", None)]
