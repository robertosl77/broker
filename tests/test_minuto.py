"""Decisión 261: con precios reales se decide y se cumple minuto a minuto, sin tocar las barras de 5 ni mirar el futuro."""

import pytest
import sqlalchemy as sa
from test_broker import api, db, login  # noqa: F401
from test_elder import CONFIG
from test_iol import CLAVE, DIA, art, base, elegir, iol, jornada_hasta  # noqa: F401
from test_vivo import cotizar

from backend import grafico_tecnicas, store, strategies, velas
from backend.intermediario import simulado
from backend.iol import cuentas, jornada, mercado
from backend.nivel1.ejecutor import ejecutar_estrategia
from backend.nivel2 import aziz
from backend.nivel3 import salidas, stop_elder
from backend.simulation_inputs import datos_nivel1
from backend.store import sim_cuts, sim_runs


def fila(hora, precio, volumen):
    return {"second": mercado.segundo(art(hora)), "price": precio, "volume": volumen, "open_price": None, "high_price": None, "low_price": None, "path": None}


def test_cada_minuto_tiene_lo_suyo_y_uno_sin_precio_queda_vacio():
    m = mercado.minutos_de([fila("10:30:30", 1000, 50), fila("10:31:50", 1010, 80), fila("10:34:10", 990, 100)],
                           [(mercado.segundo(art("10:31:20")), 1030)], 4)
    # el minuto de las 10:31 llega hasta las 10:32:00, que es cuando se decide con él
    assert m["prices"] == [1000, 1010, None, None, 990] and m["highs"][1] == 1030 and m["lows"][1] == 1010
    assert m["volume"] == [50, 30, 0, 0, 7]  # lo de un hueco se reparte: no se junta en el minuto en que volvió el precio


def test_en_un_corte_entre_dos_barras_las_barras_no_cambian_y_no_se_ve_el_futuro(base):  # noqa: F811
    with base.begin() as c:
        c.execute(store.market_daily.insert(), [{"symbol": "GGAL", "day": f"2026-12-{d}", "close": 1000 + d, "volume": 900, "fetched": "2026-12-21"} for d in range(14, 22)])
        for n in range(30, 50):
            cotizar(c, f"10:{n}:30", 1000 + n, 100 * n)
        justo, medio = (next(a for a in mercado.snapshot(c, f"{DIA} {h}", fino=True)["assets"] if a["symbol"] == "GGAL") for h in ("10:40", "10:43"))
        grueso = next(a for a in mercado.snapshot(c, f"{DIA} 10:43")["assets"] if a["symbol"] == "GGAL")
    assert medio["prices"] == justo["prices"] == grueso["prices"] and medio["volume"] == justo["volume"]
    assert "last" not in justo and medio["last"] == 1043 and max(p for p in medio["minutes"]["prices"] if p) == 1043
    datos = datos_nivel1(medio, f"{DIA} 10:43")
    assert datos["ultimo"]["precio"] == 1043 and datos["intradiaria"]["barras"][-1]["t"][11:16] == "10:40"


@pytest.fixture
def cuenta(base):  # noqa: F811
    with base.begin() as c:
        c.execute(sim_runs.insert().values(id="r", account_id="acc1", real_anchor=0, virtual_anchor=0))
    return base


def empresa(precios, volumen=1000):
    n = len(precios)
    barras = precios[::5]
    return {"symbol": "X", "prices": barras, "volume": [volumen * 5] * len(barras),
            "minutes": {"prices": precios, "lows": precios, "highs": precios, "volume": [volumen] * n, "unseen": [None] * n}}


def orden(c, limite, cantidad=1, hora="10:32"):
    return simulado.enviar(c, "acc1", "r", {"symbol": "X", "side": "COMPRA", "kind": "PROGRAMADA", "limit_price": limite, "qty": cantidad,
                                            "stamp": f"{DIA} {hora}", "precio_referencia": limite, "stop": None}, CONFIG)


def cumplidas(c):
    return [tuple(x) for x in c.execute(sa.select(store.sim_fills.c.stamp, store.sim_fills.c.price, store.sim_fills.c.qty).order_by(store.sim_fills.c.id))]


def test_la_orden_se_cumple_en_el_minuto_en_que_el_precio_llega(cuenta):
    # a las 10:31 el precio ya había tocado 980, pero la orden salió a las 10:32: no cuenta
    precios = [1000, 980, 1000, 1000, 1000, 1000, 1000, 980, 1000]
    with cuenta.begin() as c:
        orden(c, 985)
        for n in (3, 5, 6):
            simulado.procesar(c, "acc1", "r", f"{DIA} 10:{30 + n}", {"X": empresa(precios[:n + 1])}, CONFIG)
        assert cumplidas(c) == []
        simulado.procesar(c, "acc1", "r", f"{DIA} 10:37", {"X": empresa(precios[:8])}, CONFIG)
        simulado.procesar(c, "acc1", "r", f"{DIA} 10:38", {"X": empresa(precios)}, CONFIG)
        assert cumplidas(c) == [(f"{DIA} 10:37", 985, 1)]


def test_mirar_mas_seguido_no_consigue_mas_volumen(cuenta):
    precios = [1000] * 11  # 10 por minuto y se puede tomar el 10 %: 5 en una barra entera de 50
    config = CONFIG | {"simulador.participacion_volumen_pct": 10}
    with cuenta.begin() as c:
        orden(c, 1000, 100, "10:30")
        for n in range(1, 11):
            simulado.procesar(c, "acc1", "r", f"{DIA} 10:{30 + n}", {"X": empresa(precios[:n + 1], 10)}, config)
        assert sum(q for *_, q in cumplidas(c)) == 10  # dos barras


def test_el_stop_de_aziz_sigue_siendo_el_cierre_de_una_barra():
    lote = {"stop": 1000, "abierto": f"{DIA} 10:36"}

    def datos(hora, barras):
        return {"ultimo": {"hora": f"{DIA}T{hora}:00-03:00"}, "intradiaria": {"barras": [{"t": f"{DIA}T{h}:00-03:00", "c": p} for h, p in barras]}}
    assert salidas._cierre_de_barra(lote, 990, datos("10:43", [("10:40", 1010)])) == 1010  # el minuto suelto no alcanza
    assert salidas._cierre_de_barra(lote, 990, datos("10:45", [("10:45", 990)])) == 990
    assert salidas._cierre_de_barra(lote, 990, datos("10:38", [("10:35", 1010)])) is None  # esa barra terminó antes de comprar


def test_en_real_cada_minuto_y_lo_acumulado_queda_solo_en_el_ultimo_corte(base, iol):  # noqa: F811
    elegir(base, "elder")
    cuentas.conectar(base, "acc1", "usuario", CLAVE, art("10:00:00"))
    hechos = jornada_hasta(iol, base, "10:47:05")
    assert hechos == [f"{DIA} 10:{m}" for m in range(30, 47, 2)]
    with base.connect() as c:
        vistas = c.scalars(sa.select(sim_cuts.c.data).order_by(sim_cuts.c.stamp)).all()
        tenencias = sum(u.endswith("/positions") for _, u in iol.pedidos)
        assert jornada.rueda(c, "acc1")
    assert not any("dayDecisions" in v or "dayProjections" in v for v in vistas[:-1])
    assert [x["stamp"] for x in vistas[-1]["dayCuts"]] == [h[11:] for h in hechos]
    assert not any("minutes" in a for v in vistas for a in v["assets"])
    assert vistas[-1]["dayConfig"][0]["values"]["ritmo_efectivo"] == 2 and vistas[-1]["dayConfig"][0]["values"]["ritmo_ordenes_efectivo"] == 1
    assert tenencias < len(hechos)  # las tenencias no se piden en cada corte


@pytest.mark.parametrize(("autor", "mirados"), [("murphy", [41, 42, 43, 44, 45, 46]), ("roberto_ia", [46])])
def test_con_cada_precio_se_miran_ordenes_y_stops_sea_quien_sea_el_autor(base, iol, autor, mirados):  # noqa: F811
    """Decisión 266: Murphy decide cada 10 minutos, pero una orden suya no espera 10 minutos para cumplirse."""
    if autor != "murphy":
        elegir(base, autor)
    cuentas.conectar(base, "acc1", "usuario", CLAVE, art("10:00:00"))
    jornada_hasta(iol, base, "10:47:05")
    with base.begin() as c:  # sin nada pendiente no hay qué mirar
        simulado.enviar(c, "acc1", jornada.rueda(c, "acc1")["id"], {"symbol": "GGAL", "side": "COMPRA", "kind": "PROGRAMADA", "limit_price": 1, "qty": 1,
                        "stamp": f"{DIA} 10:40", "precio_referencia": 1, "stop": None}, CONFIG)
    vistos = []
    while visto := jornada.vigilar(base, "acc1", art("10:47:05")):
        vistos.append(int(visto[-2:]))
    assert vistos == mirados


# --- decisión 262: cada autor entra con la barra que pide su libro

def con_minutos(precios, **extra):
    """Una empresa con ruedas anteriores suficientes para Elder y esos precios de hoy, uno por minuto."""
    a = empresa(precios)
    return a | {"symbol": "X", "annual": [9000] * 30, "lows": a["prices"], "highs": a["prices"],
                "previas": {"10min": [[10000, 9900, 10100]] * 50, "60min": [10000] * 30}, **extra}


def barra_previa(asset, autor, hora):
    r = ejecutar_estrategia(strategies.load(autor), f"{DIA}T{hora}:00-03:00", {"simbolo": "X"}, datos_nivel1(asset, f"{DIA} {hora}"), CONFIG)
    return next(x["resultado"] for x in r if x["tecnica"] == "barra_previa")


def test_elder_pone_la_compra_y_el_stop_con_la_barra_de_2_minutos():
    a = con_minutos([10000, 10010, 10020, 10005, 10015, 10050, 10040, 10060])
    r = barra_previa(a, "elder", "10:36")  # la última cerrada: 10:35 y 10:36. El 10:37 todavía no se conoce
    assert (r["gatillo"], r["stop"], r["barra_min"], r["recorrido"]) == (10051, 10039, 2, 200)
    assert barra_previa(a, "elder", "10:37")["gatillo"] == 10051  # la barra de las 10:37 no cerró
    r = barra_previa({k: v for k, v in a.items() if k != "minutes"}, "elder", "10:36")
    assert (r["gatillo"], r["stop"]) == (10101, 9899) and "barra_min" not in r  # en Simulación, la de 10 minutos


def test_el_stop_de_elder_mira_la_barra_de_2_minutos_en_que_compro():
    a = con_minutos([10000, 9000, 9950, 9980, 9960, 10000, 10000, 10000, 10000, 10000, 10000])
    datos, lote = datos_nivel1(a, f"{DIA} 10:40"), {"stop": 9970, "entrada": 9980, "abierto": f"{DIA} 10:33"}
    assert stop_elder.vigente(lote, datos, f"{DIA}T10:40:00-03:00", 45, None, 2) == 9959  # la de 10:33 y 10:34; el 9.000 es de otra
    assert stop_elder.vigente(lote, datos, f"{DIA}T10:40:00-03:00", 45) == 9970  # sin barra fina, la de 5


def test_aziz_mira_en_las_barras_de_1_minuto_si_el_precio_freno():
    lento, finos = [10200, 10100, 10060], [10030, 10005, 10010]  # en el gráfico de 5 todavía baja; en el de 1 ya frenó en 10.000
    nivel = [(10000, "nivel del día de $ 100,00 (3 toques)")]
    assert not aziz._jugadas([], nivel, lento, 10010, .004, True)
    assert [j["id"] for j in aziz._jugadas([], nivel, lento, 10010, .004, True, finos)] == ["E7"]
    assert velas.del_autor(strategies.load("aziz")) == 1 and velas.del_autor(strategies.load("murphy")) is None


def test_las_lineas_del_grafico_son_las_de_la_barra_que_uso_y_no_miran_el_futuro():
    precios = [10000 + 7 * n % 90 for n in range(61)]
    a = con_minutos(precios, volume_day=[1] * 13)
    r = grafico_tecnicas.preparar(strategies.load("elder"), CONFIG, a, f"{DIA} 11:00")
    linea = next(x for x in r["overlays"] if "Gatillo" in x["label"])
    assert linea["label"].endswith("2min") and linea["points"][-1] == [6, max(precios[29:31]) + 1] and max(i for i, _ in linea["points"]) == 6
    del a["minutes"]
    assert any(x["label"].endswith("Gatillo barra previa · 10min") for x in grafico_tecnicas.preparar(strategies.load("elder"), CONFIG, a, f"{DIA} 11:00")["overlays"])


def test_antes_de_abrir_las_lineas_empiezan_en_el_comienzo_del_grafico():
    a = con_minutos([10000]) | {"minutes": {"prices": [], "lows": [], "highs": [], "volume": [], "unseen": []}}  # Simulación a las 7:00
    r = grafico_tecnicas.preparar(strategies.load("elder"), CONFIG, a, f"{DIA} 07:00")
    assert {x["label"].split(" barra")[0] for x in r["overlays"]} >= {"Gatillo", "Stop"}
    assert {i for x in r["overlays"] for i, _ in x["points"]} == {0}  # a la izquierda del 0 está la lista de empresas


def test_el_dibujo_sigue_el_precio_sin_esperar_a_la_proxima_decision(base):  # noqa: F811
    with base.begin() as c:
        for n in range(30, 46):
            cotizar(c, f"10:{n}:30", 1000 + n, 100 * n)
        c.execute(store.market_trades.insert(), [{"symbol": "GGAL", "day": DIA, "second": mercado.segundo(art(h)), "price": p, "volume": i + 1}
                                                 for i, (h, p) in enumerate([("10:40:30", 900), ("10:45:41", 1060), ("10:45:48", 1062), ("10:45:55", 9)])])
        ahora = mercado.despues_del_corte(c, "GGAL", f"{DIA} 10:40", art("10:45:58"))
        assert [p for _, p in ahora] == [1041, 1042, 1043, 1044, 1045, 1062]  # ni lo anterior al corte ni un precio roto
        assert ahora[-1][0] == round(15.8 / 5, 2) and [i for i, _ in ahora] == sorted(i for i, _ in ahora)
        assert mercado.despues_del_corte(c, "GGAL", "2026-12-01 10:40", art("10:45:58")) == []


def test_el_precio_de_ahora_es_solo_de_las_empresas_que_sigue(api):  # noqa: F811
    login(api)
    assert api.get("/api/iol/now", params={"symbol": "NADA", "after": f"{DIA} 10:40"}).status_code == 404
    assert api.get("/api/iol/now", params={"symbol": "GGAL", "after": "2026-01-02 10:40"}).json() == {"curve": []}
