"""Cada operación de IOL en el momento en que ocurre, y los picos que deja en cada barra (decisión 174)."""

import json
from datetime import datetime, timedelta

import pytest
import sqlalchemy as sa
import websocket
from test_iol import CLAVE, DIA, art, base, iol, minuto  # noqa: F401

from backend import dia_real, scenario, store
from backend.iol import cuentas, jornada, mercado, vivo
from backend.simulation_inputs import datos_nivel1
from backend.store import central_log, market_ticks, market_trades


def mensaje(hora, precio, acumulado, simbolo="GGAL", **cambios):
    return {"type": "T", "code": 200, "msg": {"S": simbolo, "M": "BCBA", "T": "T1", "P": precio, "X": 5, "TS": acumulado, "TP": 1.0, "V": 0.1,
                                              "D": f"{DIA}T{hora}-03:00", **cambios}}


def operar(c, *filas, simbolo="GGAL"):
    vivo.guardar(c, [{"symbol": simbolo, "day": DIA, "second": mercado.segundo(art(h)), "price": p, "volume": v} for h, p, v in filas])


def cotizar(c, hora, precio, volumen=1000, **mas):
    mercado.guardar(c, "GGAL", {"day": DIA, "second": mercado.segundo(art(hora)), "price": precio, "volume": volumen, "open_price": None,
                                "high_price": None, "low_price": None, **mas})


def test_solo_se_guardan_operaciones_de_hoy_en_pesos_y_al_plazo_de_broker():
    hoy = art("11:00:00").date()
    assert vivo.operacion(mensaje("11:00:03", 57.1, 900), hoy) == {"symbol": "GGAL", "day": DIA, "volume": 900, "second": 39603, "price": 5710}
    for otra in ({"M": "NYSE"}, {"T": "T0"}, {"P": 0}, {"P": None}, {"TS": None}, {"D": "2026-12-01T11:00:00-03:00"}, {"D": "?"}, {"S": None}):
        assert vivo.operacion(mensaje("11:00:03", 57.1, 900, **otra), hoy) is None
    for raro in ({"type": "Pong"}, {"type": "Q", "msg": {}}, {"type": "T"}, [], None, "x"):
        assert vivo.operacion(raro, hoy) is None


class Transmision:
    def __init__(self, *textos):
        self.textos, self.enviados = list(textos), []

    def send(self, texto):
        self.enviados.append(json.loads(texto))

    def settimeout(self, _):
        pass

    def recv(self):
        x = self.textos.pop(0) if self.textos else ""
        if x is None:
            raise websocket.WebSocketTimeoutException
        return x if isinstance(x, str) else json.dumps(x)


def test_la_conexion_se_identifica_pide_las_empresas_y_avisa_que_sigue(monkeypatch):
    class Hoy(datetime):
        @classmethod
        def now(cls, tz=None):
            return art("11:00:05")
    monkeypatch.setattr(vivo, "datetime", Hoy)
    ws, recibidas, reloj = Transmision(None, mensaje("11:00:03", 57.1, 900), "no es json", None, None), [], iter(range(0, 1000, 8))
    with pytest.raises(vivo.Corte):
        vivo.escuchar(ws, "tok", ("GGAL", "YPFD"), recibidas.append, lambda: True, reloj=lambda: next(reloj))
    assert ws.enviados[:2] == [{"action": "auth_token", "token": "tok"},
                               {"action": "subscribe", "trades": ["GGAL|BCBA|T1", "YPFD|BCBA|T1"], "quotes": [], "order_book": []}]
    assert {"action": "ping"} in ws.enviados and {x["action"] for x in ws.enviados} == {"auth_token", "subscribe", "ping"}  # nunca una orden
    assert [x["price"] for x in recibidas] == [5710]
    with pytest.raises(vivo.Corte) as e:
        vivo.escuchar(Transmision({"type": "Error", "code": 401, "msg": "Authentication Error"}), "tok", ("GGAL",), recibidas.append, lambda: True)
    assert e.value.codigo == 401 and "tok" not in str(e.value)
    reloj = iter(range(0, 1000, 30))
    vivo.escuchar(Transmision(*[None] * 9), "tok", ("GGAL",), recibidas.append, lambda: False, reloj=lambda: next(reloj))  # cambió la lista: termina


def test_una_operacion_repetida_se_guarda_una_vez(base):  # noqa: F811
    with base.begin() as c:
        operar(c, ("11:00:03", 5710, 900), ("11:00:03", 5720, 950))
        operar(c, ("11:00:03", 5710, 900))
        assert c.scalar(sa.select(sa.func.count()).select_from(market_trades)) == 2
        assert vivo.llegan(c, art("11:02:00")) and not vivo.llegan(c, art("11:10:00"))


def test_los_picos_entre_dos_cotizaciones_quedan_en_su_barra(base):  # noqa: F811
    with base.begin() as c:
        cotizar(c, "10:36:05", 5700)
        operar(c, ("10:36:20", 5690, 1100), ("10:36:30", 5650, 1200), ("10:36:45", 5760, 1300), ("10:36:50", 1, 1350), ("10:37:03", 5600, 1400))
        cotizar(c, "10:37:05", 5710, 1400)
        assert c.scalar(sa.select(market_ticks.c.path).where(market_ticks.c.price == 5710)) == [[38190, 5650], [38205, 5760]]
        cotizar(c, "10:38:05", 5705, 1500)  # la de 10:37:03 recién se estaba guardando: entra en la siguiente
        curva, minimos, maximos = mercado.recorrido(c, "GGAL", f"{DIA} 10:40")
        assert [p for _, p in curva] == [5700, 5650, 5760, 5710, 5600, 5705] and [i for i, _ in curva] == sorted(i for i, _ in curva)
        assert minimos == [None, None, 5600] and maximos == [None, None, 5760]
        # las técnicas siguen viendo un solo precio por barra
        assert mercado.barras(c, "GGAL", f"{DIA} 10:40")[0][-1] == 5705


def test_un_minimo_que_ya_llego_en_vivo_no_se_dibuja_dos_veces(base):  # noqa: F811
    with base.begin() as c:
        cotizar(c, "10:36:05", 5700, low_price=5690, high_price=5710)
        operar(c, ("10:36:30", 5650, 1200))
        cotizar(c, "10:37:05", 5700, 1300, low_price=5650, high_price=5740)
        curva, minimos, maximos = mercado.recorrido(c, "GGAL", f"{DIA} 10:40")
    assert [p for _, p in curva] == [5700, 5650, 5740, 5700] and minimos[2] == 5650 and maximos[2] == 5740


def test_un_corte_no_ve_los_picos_posteriores(base):  # noqa: F811
    with base.begin() as c:
        cotizar(c, "10:40:05", 5700)
        operar(c, ("10:41:10", 5000, 1200))
        antes = mercado.recorrido(c, "GGAL", f"{DIA} 10:40")
        cotizar(c, "10:42:05", 5700, 1300)
        assert mercado.recorrido(c, "GGAL", f"{DIA} 10:40") == antes and 5000 in mercado.recorrido(c, "GGAL", f"{DIA} 10:45")[1]


def test_si_falla_la_consulta_la_cotizacion_sale_de_lo_operado(base, iol):  # noqa: F811
    cuentas.conectar(base, "acc1", "usuario", CLAVE, art("10:00:00"))
    minuto(iol, base, art("10:31:05"))
    with base.begin() as c:
        operar(c, ("10:31:30", 5400, 10**9), ("10:31:40", 5450, 10**9 + 5))
        previo = c.scalar(sa.select(market_ticks.c.volume).where(market_ticks.c.symbol == "GGAL"))
    iol.caido = 500
    jornada.recolectar(base, art("10:32:05"))
    with base.connect() as c:
        filas = c.execute(sa.select(market_ticks).where(market_ticks.c.second == mercado.segundo(art("10:32:05")))).mappings().all()
    assert [(f["symbol"], f["price"], f["volume"]) for f in filas] == [("GGAL", 5450, previo)]


def test_se_sabe_que_escuchar_y_el_aviso_no_se_repite(base, iol, monkeypatch):  # noqa: F811
    ahora = [art("11:00:00")]
    monkeypatch.setattr(vivo, "datetime", type("R", (datetime,), {"now": classmethod(lambda cls, tz=None: ahora[0])}))
    assert vivo._que_seguir(base) == (None, ())
    cuentas.conectar(base, "acc1", "usuario", CLAVE, art("10:00:00"))
    row, simbolos = vivo._que_seguir(base)
    assert row["account_id"] == "acc1" and "GGAL" in simbolos
    for _ in range(2):
        vivo._anotar(base, row, "Sin transmisión.")
    with base.connect() as c:
        assert c.scalar(sa.select(sa.func.count()).select_from(central_log).where(central_log.c.code == "IOL_VIVO")) == 1
    ahora[0] += timedelta(hours=9)
    assert vivo._que_seguir(base) == (None, ())


def test_la_simulacion_tiene_los_mismos_picos_sin_cambiar_lo_que_ven_las_tecnicas():
    for a, corto in zip(*(scenario.snapshot(f"2026-12-21 {h}", scripted=False, curva=7)["assets"] for h in ("18:00", "12:00")), strict=True):
        n = len(corto["prices"])
        assert a["curve"][:len(corto["curve"])] == corto["curve"] and a["lows"][:n] == corto["lows"] and a["highs"][:n] == corto["highs"]
        assert [p for i, p in a["curve"] if i == int(i)] == a["prices"] and len(a["lows"]) == len(a["highs"]) == len(a["prices"])
        assert all(lo <= p <= hi for lo, p, hi in zip(a["lows"], a["prices"], a["highs"], strict=True)) and any(lo < p for lo, p in zip(a["lows"], a["prices"]))
        barras = datos_nivel1(a, "2026-12-21 18:00")["intradiaria"]["barras"]
        assert [b["c"] for b in barras] == a["prices"] and not {"h", "l"} & set(barras[0])


def test_una_base_anterior_se_actualiza_sola(tmp_path):
    db = sa.create_engine(f"sqlite:///{tmp_path / 'vieja.db'}")
    store.initialize(db)
    with db.begin() as c:
        c.execute(sa.text("ALTER TABLE broker_market_ticks DROP COLUMN path"))
        c.execute(sa.text("DROP TABLE broker_market_trades"))
        c.execute(sa.text("INSERT INTO broker_market_ticks (symbol, day, second, price, volume) VALUES ('GGAL', :d, 38165, 5700, 10)"), {"d": DIA})
    store.initialize(db)
    with db.connect() as c:
        assert mercado.recorrido(c, "GGAL", f"{DIA} 10:40")[0] == [[1.22, 5700]]


def test_los_picos_viajan_en_el_archivo_de_otra_pc():
    muestra = [38165, 5700, 10, None, None, None]
    p = {"muestras": [muestra, [38225, 5710, 20, None, 5760, 5650, [[38190, 5650], [38205, 5760]]]]}
    assert dia_real._muestras(p) == [[*muestra, None], p["muestras"][1]]  # y uno de antes, sin ellos, sigue sirviendo
    for roto in ([[1, 2, 3]], [[1, 0]], [[1, 5], [2, 5], [3, 5]], 7):
        with pytest.raises((ValueError, TypeError)):
            dia_real._muestras({"muestras": [[*muestra, roto]]})
