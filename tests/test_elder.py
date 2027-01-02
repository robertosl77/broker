"""Estrategia de Alexander Elder (decisión 191): las tres pantallas, la orden que espera la suba, el stop que solo sube y las salidas."""

from datetime import date, datetime, time, timedelta

import pytest
import sqlalchemy as sa
from test_broker import login

from backend import (  # noqa: F401
    central_log,
    news,
    scenario,
    settings,
    simulation,
    store,
    strategies,
    velas,
)
from backend.intermediario import simulado
from backend.iol import mercado, repaso
from backend.nivel1 import registro
from backend.nivel1.ejecutor import ejecutar, ejecutar_estrategia
from backend.nivel2 import contrato
from backend.nivel2.proyector import calcular
from backend.nivel3 import decisor, proponente_python, stop_elder
from backend.nivel4 import autorizador, limites
from backend.simulation_inputs import datos_nivel1

ELDER = strategies.load("elder")
CONFIG = {d[0]: d[4] for d in settings.DEFINITIONS} | {"nivel2.interprete": "mecanico", "nivel3.proponente": "mecanico", limites.CLAVE_PERDIDA: None}
DIA = "2026-12-21"
SUBE, BAJA = [9000 + 20 * i for i in range(40)], [11000 - 20 * i for i in range(40)]  # cierres de una hora


def velas_10(ultimas, base=10000, ancho=20):
    """60 barras quietas con las últimas dadas."""
    return [*([base, base - ancho, base + ancho] for _ in range(60 - len(ultimas))), *ultimas]


CAIDA = velas_10([[9960, 9950, 10010], [9900, 9890, 9970], [9850, 9840, 9910], [9800, 9790, 9860]])


def asset(precios=(9800, 9800, 9800), horas=SUBE, diez=CAIDA, bajos=None, altos=None):
    return {"symbol": "X", "prices": list(precios), "volume": [1000] * len(precios), "lows": list(bajos or precios), "highs": list(altos or precios),
            "annual": [10000 + 40 * (i % 5) for i in range(60)] + [precios[-1]], "previas": {"60min": list(horas), "10min": [list(b) for b in diez]}}


def corte(barra):
    return f"{DIA}T{(630 + 5 * barra) // 60:02d}:{(630 + 5 * barra) % 60:02d}:00-03:00"


def datos_de(a):
    c = corte(len(a["prices"]) - 1)
    return datos_nivel1(a, f"{c[:10]} {c[11:16]}"), c


def leer(a, intencion="COMPRA"):
    datos, c = datos_de(a)
    sol = {"intencion": intencion, "horizonte": "INTRADIA", "corte": c, "instrumento": {"simbolo": "X"}, "datos": datos, "estrategia": ELDER}
    salida, motivo, _ = calcular(sol, CONFIG)
    assert motivo is None and contrato.validar_salida(salida, sol) is None
    return salida


def decidir(a, intencion="COMPRA", lotes=(), pendientes=(), saldo=10_000_000, revision=None, config=None, hora=None):
    datos, c = datos_de(a)
    return proponente_python.proponer({
        "intencion": intencion, "ultimo": a["prices"][-1], "corte": hora or c, "proyeccion": leer(a, intencion), "lotes": list(lotes), "datos": datos,
        "cartera": {"saldo_disponible": saldo, "lotes": list(lotes), "ordenes_pendientes": list(pendientes)},
        "config": config or CONFIG, "estrategia": ELDER, "revision": revision})


def lote(entrada=9800, stop=9700, barra=2, cantidad=1, **k):
    return {"id": 1, "cantidad": cantidad, "costo": round(entrada * cantidad * 1.006655), "abierto": corte(barra)[:16].replace("T", " "),
            "entrada": entrada, "stop": stop, "comprada": cantidad, "restante": cantidad, "meta": None, "jugada": None, **k}


# --- barras de 10 minutos y de una hora

def test_las_barras_se_cierran_solas_y_no_inventan_lo_que_falta():
    precios = [100, 101, 102, 103, None, 105]
    assert velas.agrupar(precios, [99, 100, 101, 102, None, 104], [101, 103, 104, 105, None, 106], 2) == [[102, 99, 104], [103, 102, 105]]
    assert velas.agrupar(precios, precios, precios, 2, completa=True)[-1] == [105, 105, 105]
    assert velas.agrupar([100, None, None], [], [], 2) == [[100, 100, 100]]


def test_una_rueda_entera_da_45_barras_de_10_minutos_y_8_de_una_hora():
    p = list(range(1000, 1091))
    previas = velas.previas([(p, p, p)])
    assert len(previas["10min"]) == 45 and previas["60min"] == [1012, 1024, 1036, 1048, 1060, 1072, 1084, 1090]


def test_un_cambio_de_escala_descarta_lo_anterior():
    vieja, nueva = [10000] * 91, [1000] * 91
    assert velas.previas([(vieja, vieja, vieja), (nueva, nueva, nueva)])["60min"] == [1000] * 8
    bloque = velas.de_empresa({"prices": nueva, "previas": velas.previas([(vieja, vieja, vieja)])})
    assert len(velas.barras(bloque, "10min")) == 45 and len(velas.barras(bloque, "60min")) == 7


def test_el_corte_solo_ve_barras_cerradas():
    a = asset([9800, 9810, 9820, 9999])
    assert velas.barras(velas.de_empresa(a), "10min")[-1] == [9820, 9800, 9820]


def test_la_simulacion_inventa_las_ruedas_anteriores_sin_cambiar_las_curvas():
    uno, otro = (scenario.snapshot("2026-12-14 12:00", scripted=False, curva=7)["assets"] for _ in range(2))
    for a, b in zip(uno, otro):
        assert a["previas"] == b["previas"] and len(a["previas"]["10min"]) == 60 and len(a["previas"]["60min"]) == 40
        assert a["previas"]["60min"][-1] == pytest.approx(a["annual"][-2], abs=2)  # termina en el cierre de ayer
    ayer = scenario.snapshot("2026-12-14 18:00", scripted=False, curva=7, desde="2026-12-14")["assets"][0]
    hoy = scenario.snapshot("2026-12-15 11:00", scripted=False, curva=7, desde="2026-12-14")["assets"][0]
    assert hoy["previas"]["10min"][-45:] == velas.agrupar(ayer["prices"], ayer["lows"], ayer["highs"], 2, True)


def test_con_precios_reales_salen_de_las_ruedas_guardadas():
    db = sa.create_engine("sqlite://", poolclass=sa.pool.StaticPool, connect_args={"check_same_thread": False})
    store.initialize(db)
    with db.begin() as c:
        def guardar(dia, precio, barras=91):
            c.execute(store.market_ticks.insert(), [{"symbol": "X", "day": dia, "second": (630 + 5 * i) * 60, "price": precio + i, "volume": i, "open_price": precio,
                                                    "high_price": precio + i, "low_price": precio} for i in range(barras)])
        guardar("2026-12-17", 1000)
        guardar("2026-12-18", 1100, 50)
        assert velas.previas(mercado.ruedas_de(c, "X", "2026-12-17", velas.RUEDAS)) == {"10min": [], "60min": []}
        assert len(velas.previas(mercado.ruedas_de(c, "X", "2026-12-18", velas.RUEDAS))["60min"]) == 8
        assert velas.previas(mercado.ruedas_de(c, "X", DIA, velas.RUEDAS))["60min"][8:] == [1112, 1124, 1136, 1148, 1149]
        c.execute(store.market_ticks.insert().values(symbol="X", day="2026-12-18", second=64800, price=1500, volume=99))
        assert velas.previas(mercado.ruedas_de(c, "X", DIA, velas.RUEDAS))["60min"][-1] == 1500  # llegó una cotización más: se vuelve a leer


# --- las pantallas

def tecnica(nombre, marco, a, **parametros):
    propia = next(t for t in ELDER["nivel_1"]["tecnicas"] if t["id"] == nombre)
    datos, c = datos_de(a)
    r = ejecutar({"tecnica": nombre, "parametros": propia["parametros"] | parametros, "corte": c, "datos": datos}, marco)
    return r["resultado"] or r["codigo"]


def test_primera_pantalla_la_pendiente_de_la_media_de_la_hora():
    assert tecnica("marea", "60min", asset())["marea"] == "SUBE"
    assert tecnica("marea", "60min", asset(horas=BAJA))["marea"] == "BAJA"
    assert tecnica("marea", "60min", asset(horas=[10000] * 20))["marea"] == "PLANA"
    assert tecnica("marea", "60min", asset(horas=SUBE[:10])) == "COBERTURA_INSUFICIENTE"


def test_segunda_pantalla_estocastico_a_mano():
    diez = [[10, 8, 12], [10, 8, 12], [10, 8, 12], [11, 9, 13], [12, 10, 14], [11, 9, 13], [10, 8, 12], [9, 7, 11], [8, 6, 10], [8, 7, 10]]
    # tres últimas: cierres 9, 8, 8; pisos 7, 6, 6; techos 14, 14, 13
    r = tecnica("estocastico", "10min", asset([8], diez=diez))
    assert r["k"] == round(100 * 6 / 22, 2)
    assert r["d"] == round(100 * (7 / 19 + 6 / 21 + 6 / 22) / 3, 2)
    assert r["valor"] == r["d"] and r["zona"] == "MEDIA"  # las dos líneas deben caer bajo 30


def test_tercera_pantalla_un_escalon_sobre_el_maximo_y_el_stop_bajo_el_minimo():
    r = tecnica("barra_previa", "10min", asset())
    assert (r["gatillo"], r["stop"]) == (9801, 9799)  # la barra de hoy: 9.800 quieto
    r = tecnica("barra_previa", "10min", asset([9800]))
    assert (r["gatillo"], r["stop"]) == (9861, 9789)  # todavía no cerró ninguna hoy: la última de ayer


def test_el_canal_contiene_el_porcentaje_pedido():
    r = tecnica("canal", "10min", asset(diez=velas_10([]), precios=[10000]))
    assert (r["abajo"], r["media"], r["arriba"]) == (9980, 10000, 10020)


# --- nivel 2

def test_con_la_hora_subiendo_y_una_caida_hay_compra_y_proyecta_el_canal():
    e = leer(asset())["escenarios"][0]
    assert e["direccion"] == "ALCISTA" and e["activa"] and "espera" not in e and e["gatillo"] == 9801
    assert [p["tipo"] for p in e["recorrido_temporal"]] == ["CORTE", "MINIMO", "SALIDA"]
    assert e["recorrido_temporal"][1]["precio"] <= 9800 < e["recorrido_temporal"][2]["precio"]


@pytest.mark.parametrize("cambio, falta", [
    ({"horas": BAJA}, "baja"), ({"horas": SUBE[:5]}, "Faltan ruedas anteriores"), ({"diez": velas_10([]), "precios": [10000] * 3}, "Falta una caída")])
def test_si_falta_una_pantalla_dice_cual(cambio, falta):
    e = leer(asset(**cambio))["escenarios"][0]
    assert falta in e["espera"] and decidir(asset(**cambio))["accion"] == "ESPERAR"


def test_sin_ruedas_anteriores_no_inventa_nada():
    salida = leer(asset(diez=[], horas=[]))
    assert salida["estado"] == "INDETERMINADO" and "Faltan ruedas anteriores" in salida["motivo"]


# --- nivel 3

def test_compra_si_sube_con_stop_y_sin_pasar_del_2_por_ciento():
    p = decidir(asset())
    assert (p["accion"], p["modalidad"], p["precio"], p["stop"], p["cantidad"]) == ("COMPRAR", "AL_SUBIR", 9801, 9799, 1)
    muchas = CONFIG | {"nivel3.cantidad_maxima_compra": 1000}
    # el riesgo por acción incluye las comisiones: cerca de $ 0,71 en una acción de $ 98
    q = decidir(asset(), saldo=100_000, config=muchas)["cantidad"]
    por_accion = 9801 * 1.006655 - 9799 * (1 - CONFIG["nivel3.comision_venta_intradia_pct"] / 100)
    assert q == min(int(100_000 // (9801 * 1.006655)), int(2000 // por_accion))
    assert decidir(asset(), saldo=9000)["accion"] == "ESPERAR"


def test_la_orden_baja_con_el_precio_nunca_sube_y_se_cancela_si_la_hora_se_da_vuelta():
    orden = {"id": 7, "lado": "COMPRA", "tipo": "AL_SUBIR", "cantidad": 1, "limite": 9861, "reservado": 9900, "lote": None, "ejecutada": 0}
    baja = decidir(asset(), revision=orden)
    assert (baja["accion"], baja["precio"], baja["stop"]) == ("MODIFICAR", 9801, 9799)
    assert decidir(asset(), revision={**orden, "limite": 9790})["accion"] == "MANTENER"
    assert decidir(asset(horas=BAJA), revision=orden)["accion"] == "CANCELAR"
    assert decidir(asset(horas=BAJA), revision={**orden, "ejecutada": 1})["accion"] == "MANTENER"
    assert decidir(asset(), revision={**orden, "tipo": "PROGRAMADA"})["accion"] == "CANCELAR"
    assert decidir(asset(), revision=orden, hora=f"{DIA}T17:30:00-03:00")["accion"] == "CANCELAR"


def test_al_bajar_la_orden_cuenta_la_plata_que_ya_tenia_reservada():
    orden = {"id": 7, "lado": "COMPRA", "tipo": "AL_SUBIR", "cantidad": 1, "limite": 9861, "reservado": 9927, "lote": None, "ejecutada": 0}
    baja = decidir(asset(), saldo=100, revision=orden)
    assert (baja["accion"], baja["precio"], baja["cantidad"]) == ("MODIFICAR", 9801, 1)
    assert decidir(asset(), saldo=100, revision={**orden, "reservado": 5000})["accion"] == "CANCELAR"  # ni con lo reservado alcanza


def test_agrega_solo_si_lo_que_tiene_ya_no_puede_perder():
    a = asset()
    assert "todavía pueden perder" in decidir(a, lotes=[lote(9800, 9700)])["motivo"]
    assert decidir(a, lotes=[lote(9700, 9700)])["accion"] == "COMPRAR"


def test_toma_la_ganancia_en_70_o_en_la_linea_de_arriba_y_si_no_conserva():
    sube = asset([10200] * 3, diez=velas_10([[10050, 10010, 10060], [10100, 10050, 10110], [10150, 10100, 10160], [10200, 10150, 10210]]))
    v = decidir(sube, "VENTA", lotes=[lote(9800, 9700)])
    assert v["accion"] == "VENDER" and "Estocástico" in v["motivo"] and v["modalidad"] == "INMEDIATA"
    assert "Se conserva" in decidir(asset(), "VENTA", lotes=[lote(9800, 9700)])["motivo"]


def test_sin_stop_guardado_no_dice_que_la_hora_sube_cuando_baja():
    sin_stop = [{**lote(9800, 9700), "stop": None}]
    assert "La hora baja" in decidir(asset(horas=BAJA), "VENTA", lotes=sin_stop)["motivo"]
    assert "mientras la hora siga subiendo" in decidir(asset(), "VENTA", lotes=sin_stop)["motivo"]


# --- el stop

def test_el_stop_va_bajo_la_barra_anterior_o_la_de_compra_la_mas_baja():
    datos, c = datos_de(asset([9800, 9800, 9800, 9800], bajos=[9800, 9800, 9650, 9790]))
    assert stop_elder.vigente(lote(9800, 9700, barra=2), datos, c, 45) == 9649
    assert stop_elder.vigente(lote(9800, 9600, barra=2), datos, c, 45) == 9600


def test_el_stop_solo_sube_y_protege_la_mitad_cuando_la_suba_pasa_el_recorrido_de_una_barra():
    precios, vistos = [9800, 9800, 9800, 9820, 9900, 10000, 9950, 9930], []
    for n in range(4, len(precios) + 1):
        datos, c = datos_de(asset(precios[:n]))
        vistos.append(stop_elder.vigente(lote(9800, 9750, barra=2), datos, c, 45))
    assert vistos == [9750, 9850, 9900, 9900, 9900]


def obligada(a, l, estrategia=ELDER, hora=None):
    datos, c = datos_de(a)
    return autorizador.salida_del_autor(estrategia, [l], a["prices"][-1], hora or c, datos, CONFIG)[0]


def test_vende_solo_si_el_precio_de_ahora_esta_en_el_stop():  # decisión 304
    recuperado = asset([9800, 9800, 9800, 9800, 9800], bajos=[9800, 9800, 9800, 9800, 9740])
    assert obligada(recuperado, lote(9800, 9750)) is None
    for precio in (9750, 9740):  # justo en el stop y por debajo
        assert obligada(asset([9800] * 4 + [precio]), lote(9800, 9750))["salida_obligada"] == "STOP"


def test_un_toque_entre_dos_barras_tampoco_vende_si_el_precio_volvio():  # decisión 304, caso TRAN del 16/12
    a = asset([9800] * 5)
    datos, c = datos_de(a)
    datos["velas"]["recientes"] = [[21, 9740]]
    assert stop_elder.alcanzado(lote(9800, 9750), datos, c, 45, 9800) is None
    assert stop_elder.alcanzado(lote(9800, 9750), datos, c, 45, 9750) == 9750


def test_con_limite_cero_conserva_la_accion_y_dice_por_que():  # decisión 216
    a, l, no = asset([9800] * 4 + [9700]), lote(9800, 9750), CONFIG | {limites.CLAVE_PERDIDA: 0}
    datos, c = datos_de(a)
    assert autorizador.salida_del_autor(ELDER, [l], 9700, c, datos, no)[0] is None
    margen = CONFIG | {limites.CLAVE_PERDIDA: 5}
    assert autorizador.salida_del_autor(ELDER, [l], 9700, c, datos, margen)[0]["salida_obligada"] == "STOP"
    justo = autorizador.salida_del_autor(ELDER, [l], 9700, c, datos, CONFIG | {limites.CLAVE_PERDIDA: .5})[1]["motivo"]  # decisión 301
    assert "de lo que costó" in justo and "máximo por lote es 0,5 %" in justo
    assert "tocó su stop" in autorizador.salida_del_autor(ELDER, [l], 9700, c, datos, no)[1]["motivo"]


def test_sale_si_la_hora_se_da_vuelta_o_termina_la_rueda():
    assert obligada(asset([9800] * 5, horas=BAJA), lote(9800, 9750))["salida_obligada"] == "TENDENCIA"
    assert obligada(asset([9800] * 5), lote(9800, 9750), hora=f"{DIA}T17:40:00-03:00")["salida_obligada"] == "FIN_DE_RUEDA"
    assert obligada(asset([9800] * 5, horas=BAJA), {**lote(), "stop": None}) is None  # comprado con otra estrategia, sin stop
    assert obligada(asset([9800] * 5, horas=BAJA), lote(9800, 9750), strategies.load("murphy")) is None


# --- el intermediario

@pytest.fixture
def base():
    db = sa.create_engine("sqlite://", poolclass=sa.pool.StaticPool, connect_args={"check_same_thread": False})
    store.initialize(db)
    with db.begin() as c:
        c.execute(store.accounts.insert().values(id="a", google_sub="a", email="a@example.test"))
        c.execute(store.sim_runs.insert().values(id="r", account_id="a", real_anchor=0, virtual_anchor=0))
    return db


def enviar(c, limite, cantidad=1, config=CONFIG):
    return simulado.enviar(c, "a", "r", {"symbol": "X", "side": "COMPRA", "kind": simulado.AL_SUBIR, "limit_price": limite, "qty": cantidad, "stamp": f"{DIA} 10:30",
                                         "precio_referencia": limite, "stop": limite - 100}, config)


@pytest.mark.parametrize("bajos, altos, precio", [([990, 990, 990], [995, 995, 999], None), ([990, 990, 990], [995, 1005, 1010], 1000),
                                                  ([990, 1010, 1020], [995, 1030, 1040], 1010)])
def test_la_compra_al_subir_espera_el_precio_y_si_lo_salta_paga_mas(base, bajos, altos, precio):
    with base.begin() as c:
        enviar(c, 1000)
        a = {"symbol": "X", "prices": bajos, "volume": [9000] * 3, "lows": bajos, "highs": altos}
        simulado.procesar(c, "a", "r", f"{DIA} 10:40", {"X": a}, CONFIG)
        assert c.execute(sa.select(store.sim_fills.c.price)).scalars().all() == ([precio] if precio else [])


def test_si_salta_el_precio_no_gasta_mas_que_el_saldo(base):
    config = CONFIG | {"simulador.capital_inicial": 10_100, "nivel4.suba_maxima_compra_pct": None}  # sin el máximo de la decisión 298
    with base.begin() as c:
        enviar(c, 1000, 10, config)
        a = {"symbol": "X", "prices": [990, 1100], "volume": [9000] * 2, "lows": [990, 1100], "highs": [990, 1100]}
        simulado.procesar(c, "a", "r", f"{DIA} 10:35", {"X": a}, config)
        assert c.scalar(sa.select(store.sim_fills.c.qty)) == 9 and simulado.saldo(c, "r", config)[0] >= 0


def test_con_6_por_ciento_perdido_en_el_mes_no_compra_mas(base):
    config = CONFIG | {"simulador.capital_inicial": 100_000}
    with base.begin() as c:
        def operar(dia, compra, venta):
            o = c.execute(store.sim_orders.insert().values(run_id="r", account_id="a", symbol="X", side="COMPRA", kind="INMEDIATA", qty=1, filled_qty=1, reserved=0,
                                                           state="EJECUTADA", created_stamp=dia, created_index=0, processed_index=0)).inserted_primary_key[0]
            n = c.execute(store.sim_lots.insert().values(run_id="r", symbol="X", qty=1, qty_remaining=0, cost_remaining=0, state="CERRADO", order_id=o,
                                                         opened_stamp=dia)).inserted_primary_key[0]
            v = c.execute(store.sim_orders.insert().values(run_id="r", account_id="a", symbol="X", side="VENTA", kind="INMEDIATA", qty=1, filled_qty=1, reserved=0, lot_id=n,
                                                           state="EJECUTADA", created_stamp=dia, created_index=0, processed_index=0)).inserted_primary_key[0]
            for orden, lado, precio in ((o, "COMPRA", compra), (v, "VENTA", venta)):
                c.execute(store.sim_fills.insert().values(run_id="r", order_id=orden, stamp=dia, bar=1, side=lado, qty=1, price=precio, fee=50))
        compra = {"accion": "COMPRAR", "motivo": "", "cantidad": 1}
        operar("2026-11-30 12:00", 50_000, 40_000)  # del mes pasado: no cuenta
        operar(f"{DIA} 12:00", 50_000, 45_000)
        assert simulado.resultado_del_mes(c, "r", DIA) == -5100
        assert decisor._mes_perdido(c, "r", DIA, 6, config, compra) is None
        operar(f"{DIA} 13:00", 50_000, 49_500)
        assert decisor._mes_perdido(c, "r", DIA, 6, config, compra)["accion"] == "ESPERAR"
        assert decisor._mes_perdido(c, "r", DIA, 6, config, compra | {"accion": "MODIFICAR"})["accion"] == "CANCELAR"
        assert decisor._mes_perdido(c, "r", "2027-01-04", 6, config, compra) is None


# --- jornada completa y elección

@pytest.fixture(scope="module")
def jornada():
    db = repaso.base_aparte(_vacia(), [], "x")
    token = central_log.EN_SILENCIO.set(True)
    with db.begin() as c:
        run = repaso.nueva_rueda(c, "elder", "2026-12-14") | {"curve": 3, "source": "simulado"}
        c.execute(store.sim_runs.update().where(store.sim_runs.c.id == run["id"]).values(curve=3, source="simulado"))
        settings_sin_limite(c, run["account_id"])
        for m in range(640, 1081, 5):  # la frecuencia de Elder en simulación
            simulation.store_cut(c, run, datetime.combine(date(2026, 12, 14), time(m // 60, m % 60), simulation.ZONE), estrategia=ELDER)
        vista = c.scalar(sa.select(store.sim_cuts.c.data).where(store.sim_cuts.c.stamp == "2026-12-14 18:00"))
        ordenes = [dict(r) for r in c.execute(sa.select(store.sim_orders)).mappings()]
        reemplazos = c.execute(sa.select(store.sim_replacements.c.order_id, store.sim_replacements.c.replaces_id)).all()
    central_log.EN_SILENCIO.reset(token)
    return vista, ordenes, reemplazos


def settings_sin_limite(c, cuenta):
    """El libro tal cual: sin el límite de pérdida diaria, que manda por encima (decisión 216)."""
    c.execute(store.account_settings.insert().values(account_id=cuenta, key=limites.CLAVE_PERDIDA, value=None, updated_at=0))


def _vacia():
    db = sa.create_engine("sqlite://", poolclass=sa.pool.StaticPool, connect_args={"check_same_thread": False})
    store.initialize(db)
    return db


def test_en_una_rueda_compra_vende_no_deja_nada_abierto_y_proyecta(jornada):
    vista, ordenes, _ = jornada
    compras = [o for o in ordenes if o["side"] == "COMPRA"]
    assert compras and {o["kind"] for o in compras} == {simulado.AL_SUBIR} and all(o["stop_price"] < o["limit_price"] for o in compras)
    assert any(o["state"] == "EJECUTADA" for o in compras) and not any(a["lots"] for a in vista["assets"])
    assert all(o.get("rising") for o in vista["orders"] if o["side"] == "Compra") and not any(o.get("rising") for o in vista["orders"] if o["side"] == "Venta")
    assert {p["autor"] for p in vista["dayProjections"]} == {"elder"} and all(p["minimo"] and p["maximo"] for p in vista["dayProjections"])


def test_una_orden_reemplazada_siempre_baja(jornada):
    _, ordenes, reemplazos = jornada
    limite = {o["id"]: o["limit_price"] for o in ordenes}
    assert reemplazos and all(limite[nueva] < limite[vieja] for nueva, vieja in reemplazos)


def test_se_puede_elegir_en_la_intradiaria_y_se_compara_con_las_demas(api):
    from backend.iol.cuentas import elegibles
    assert "elder" in elegibles()
    login(api)
    r = api.post("/api/strategies/activate", json={"id": "elder", "horizon": "INTRADIA"})
    assert r.status_code == 200 and r.json()["active"]["id"] == "elder"
    assert api.post("/api/strategies/activate", json={"id": "elder", "horizon": "CORTO"}).status_code == 400


def test_declara_tecnicas_registradas_y_nada_del_libro_sin_pagina():
    for t in ELDER["nivel_1"]["tecnicas"]:
        assert set(t["marcos"]) <= set(registro.TECNICAS[t["modulo_ref"]].MARCOS)
        assert t["parametros"] == {k.split(".")[2]: d[4] for k, d in settings.BY_KEY.items() if k.startswith(f"tecnica.{t['id']}.")}
    reglas = [*ELDER["principios"], *ELDER["nivel_2"]["reglas"], *ELDER["nivel_3"]["reglas"], *ELDER["nivel_3"]["gestion_posiciones"], *ELDER["riesgo"]["reglas"]]
    assert all(r["referencia"] and "pág" in r["referencia"] for r in reglas if r["origen"] == "AUTOR")
    datos, c = datos_de(asset())
    resultados = ejecutar_estrategia(ELDER, c, {"simbolo": "X"}, datos, CONFIG)
    assert all(r["estado"] == "VALIDO" for r in resultados if r["tecnica"] != "indice_fuerza")
    fuerza = next(r for r in resultados if r["tecnica"] == "indice_fuerza")
    assert (fuerza["estado"], fuerza["codigo"]) == ("OMITIDO", "VOLUMEN_NO_CONFIABLE")


def test_un_dia_anterior_no_entra_en_el_stop_de_hoy():
    datos, c = datos_de(asset([9800, 9850, 9900]))
    ayer = {**lote(9800, 9700), "abierto": f"{date.fromisoformat(DIA) - timedelta(days=3)} 15:00"}
    assert stop_elder.vigente(ayer, datos, c, 45) == 9850
