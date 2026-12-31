"""Conexión con IOL y jornada con precios reales sin órdenes (decisiones 135 y 136). IOL es ficticio: nunca sale a la red."""

import json
import math
import re
from datetime import date, datetime, timedelta

import pytest
import sqlalchemy as sa

from backend import central_log, costos, news, settings, store, strategies
from backend.intermediario import simulado
from backend.iol import (
    cliente,
    comparadas,
    conciliacion,
    cuentas,
    empresas,
    enlaces,
    jornada,
    mercado,
    porcion,
    repaso,
)
from backend.iol.cliente import Cliente, IolError
from backend.nivel1.contrato import Omitida
from backend.nivel1.tecnicas import accion_en_juego, tendencia
from backend.scenario import ASSETS, snapshot
from backend.simulation_inputs import datos_nivel1
from backend.store import (
    accounts,
    market_ticks,
    sim_cuts,
    sim_orders,
    sim_runs,
    sim_strategy_cuts,
    state,
    watchlist,
)
from backend.store import central_log as registro

DIA = "2026-12-22"  # martes
CLAVE = "clave-ficticia-123"


def art(hora, dia=DIA):
    return datetime.fromisoformat(f"{dia} {hora}").replace(tzinfo=mercado.ZONA)


class Respuesta:
    def __init__(self, data=None, codigo=200):
        self.status_code, self._data = codigo, data

    def json(self):
        return {"meta": {}, "data": self._data, "error": None}


class IolFicticio:
    """Contesta como la API de IOL con la curva simulada de Broker. Guarda todo lo que se le pidió."""

    def __init__(self):
        self.pedidos, self.ahora, self.feriado, self.caido = [], art("10:30:05"), False, None
        self.operaciones, self.posiciones, self.renueva = [], [], True
        self.listas = []
        self.ars = {"currency": "ARS", "available": {"t0": 100_000, "t1": 100_000}}
        self.otras, self.rotas = {"BMA": {"asset_type": "acciones"}, "KO": {"asset_type": "cedears"}, "AL30": {"asset_type": "bonos"}}, set()

    def post(self, url, json=None, **_):
        self.pedidos.append(("POST", url))
        if json["grant_type"] == "refresh_token" and not self.renueva:
            return Respuesta(codigo=401)
        if json["grant_type"] == "password" and json["password"] != CLAVE:
            return Respuesta(codigo=401)
        return Respuesta({"access_token": "t", "refresh_token": "r", "expires_in": 900})

    def get(self, url, params=None, **_):
        self.pedidos.append(("GET", url))
        if self.caido:
            return Respuesta(codigo=self.caido)
        if url.endswith("/positions"):
            return Respuesta({"positions": self.posiciones})
        if url.endswith("/watchlists"):
            return Respuesta(self.listas)
        if url.endswith("/balances"):
            return Respuesta({"ars": self.ars}) if self.ars else Respuesta(codigo=403)
        if url.endswith("/operations"):
            return Respuesta(self.operaciones)
        simbolo = re.search(r"(?:market-data|assets)/(\w+)", url).group(1)
        if simbolo in self.rotas or simbolo not in (*(x[0] for x in ASSETS), *self.otras):
            return Respuesta(codigo=404)
        if "/assets/" in url:
            return Respuesta({"symbol": simbolo, "name": f"Empresa {simbolo}", "currency": "ARS", **self.otras.get(simbolo, {})})
        simbolo = "GGAL" if simbolo in self.otras else simbolo  # las agregadas copian una curva conocida
        a = next(x for x in snapshot(self.ahora.strftime("%Y-%m-%d %H:%M"), scripted=False, curva=30)["assets"] if x["symbol"] == simbolo)
        if url.endswith("/bars"):
            dias, d = [], self.ahora.date()
            while len(dias) < len(a["annual"]) - 1:
                d -= timedelta(days=1)
                if d.weekday() < 5:
                    dias.insert(0, d)
            return Respuesta({"bars": [{"timestamp": int(art("17:00:00", x.isoformat()).timestamp()), "datetime": "", "close": p / 100, "volume": 1_000_000}
                                       for x, p in zip(dias, a["annual"], strict=False)]})
        dia = "2026-12-21" if self.feriado else self.ahora.date().isoformat()
        return Respuesta({"prices": {"current": a["prices"][-1] / 100, "open": a["prices"][0] / 100},
                          "volume": {"shares": sum(a["volume"]) + 1}, "last_updated": f"{dia}T{self.ahora:%H:%M:%S}-03:00"})


@pytest.fixture
def iol(monkeypatch):
    falso = IolFicticio()
    monkeypatch.setattr(cliente.requests, "Session", lambda: falso)
    cuentas._clientes.clear()
    return falso


@pytest.fixture
def base(db, monkeypatch, tmp_path):
    store.initialize(db)
    monkeypatch.delenv("BROKER_SECRETS_KEY", raising=False)
    monkeypatch.setattr(news, "KEY_FILE", tmp_path / "llave")
    monkeypatch.setattr(settings, "values", lambda c, account_id=None, _v=settings.values: {
        **_v(c, account_id), "nivel2.interprete": "mecanico", "nivel3.proponente": "mecanico"})
    with db.begin() as c:
        for cuenta in ("acc1", "acc2"):
            c.execute(accounts.insert().values(id=cuenta, google_sub=cuenta, email=f"{cuenta}@example.test"))
            c.execute(state.insert().values(account_id=cuenta, paused=True, revision=0))
    return db


def minuto(iol, db, now, cuentas_=("acc1",)):
    iol.ahora = now
    jornada.recolectar(db, now)
    return [jornada.avanzar(db, x, now) for x in cuentas_]


def jornada_hasta(iol, db, hasta, cuentas_=("acc1",), desde="10:30:05", dia=DIA):
    now, fin, hechos = art(desde, dia), art(hasta, dia), []
    while now <= fin:
        hechos += [x for x in minuto(iol, db, now, cuentas_) if x]
        now += timedelta(minutes=1)
    return hechos


def _maximo(base, n):
    settings.save(base, "acc1", "iol.empresas_maximo", n, lambda *_: True)


def operacion(n, tipo, cantidad, precio, hora, simbolo="GGAL", dia=DIA):
    return {"order_id": n, "type": tipo, "status": "completed", "symbol": simbolo, "currency": "ARS", "order_date": f"{dia}T{hora}",
            "execution_date": f"{dia}T{hora}", "executed": {"qty": cantidad, "price": precio}}


def posicion(cantidad, costo, simbolo="GGAL", tipo="Acciones"):
    return {"instrument": {"symbol": simbolo, "name": "Empresa", "type": tipo, "currency": "ARS"}, "quantity": cantidad,
            "cost_basis": {"average_entry_price": costo}}


# --- cliente: solo lectura ---------------------------------------------------------------------------
def test_el_cliente_no_puede_enviar_ordenes(iol):
    c = Cliente("usuario", CLAVE)
    for ruta in ("/broker/orders", "/broker/accounts/AR/positions/../../orders", "/broker/market-data/GGAL/quote/x", "/auth/token"):
        with pytest.raises(PermissionError):
            c._get(ruta)
    assert iol.pedidos == []  # se rechaza antes de salir a la red
    publicos = {n for n in vars(Cliente) if not n.startswith("_")}
    assert publicos == {"cotizacion", "empresa", "historia", "tenencias", "saldos", "favoritos", "operaciones"}


def test_errores_claros_y_sin_la_clave(iol):
    with pytest.raises(IolError) as e:
        Cliente("usuario", "otra-clave").tenencias()
    assert e.value.codigo == "CREDENCIALES" and "otra-clave" not in str(e.value)
    c = Cliente("usuario", CLAVE)
    for codigo, esperado in ((429, "LIMITE"), (403, "SIN_PERMISO"), (500, "RED")):
        iol.caido = codigo
        with pytest.raises(IolError) as e:
            c.tenencias()
        assert e.value.codigo == esperado
    assert CLAVE not in repr(vars(e.value))


def test_vencido_el_token_vuelve_a_entrar_con_la_clave(iol):
    c = Cliente("usuario", CLAVE)
    c.tenencias()
    c._vence, iol.renueva = 0, False
    assert c.tenencias() == [] and [m for m, _ in iol.pedidos].count("POST") == 3  # entrada, renovación rechazada, entrada


# --- conexión por cuenta -----------------------------------------------------------------------------
def test_cada_cuenta_guarda_su_conexion_cifrada(base, iol):
    with pytest.raises(IolError):
        cuentas.conectar(base, "acc1", "usuario", "mala", art("10:00:00"))
    with base.connect() as c:
        assert cuentas.publico(c, "acc1")["connected"] is False  # lo que IOL rechaza no se guarda
    cuentas.conectar(base, "acc1", "usuario", CLAVE, art("10:00:00"))
    with base.connect() as c:
        guardado = cuentas.fila(c, "acc1")
        assert CLAVE not in guardado["secret"] and "usuario" not in guardado["secret"]
        assert CLAVE not in json.dumps(cuentas.publico(c, "acc1")) and cuentas.publico(c, "acc2")["connected"] is False
    cuentas.desconectar(base, "acc1")
    with base.connect() as c:
        assert cuentas.fila(c, "acc1")["secret"] == "" and cuentas.publico(c, "acc1")["positions"] == []


def elegir(db, estrategia):
    strategies.activate(db, "acc1", estrategia)


def test_dos_cuentas_con_la_misma_de_iol_y_cada_una_con_su_estrategia(base, iol):
    elegir(base, "aziz")  # solo la de acc1 (decisión 168)
    for cuenta in ("acc1", "acc2"):
        cuentas.conectar(base, cuenta, "usuario", CLAVE, art("10:00:00"))
    hechos = jornada_hasta(iol, base, "10:52:05", ("acc1", "acc2"))
    # cada una con la frecuencia de su autor (decisión 261): Aziz cada minuto, Murphy cada 10
    assert sorted(hechos) == sorted([f"{DIA} 10:{m}" for m in range(30, 52)] + [f"{DIA} {h}" for h in ("10:30", "10:40", "10:50")])
    with base.connect() as c:
        usadas = {r.account_id: r.data["strategy"] for r in c.execute(sa.select(sim_runs.c.account_id, sim_cuts.c.data)
                  .join(sim_cuts, sim_cuts.c.run_id == sim_runs.c.id))}
        # los precios son del mercado: una sola copia para las dos cuentas
        assert c.scalar(sa.select(sa.func.count()).select_from(market_ticks)) == 23 * len(ASSETS)
    assert usadas == {"acc1": "aziz", "acc2": "murphy"}


def test_la_estrategia_que_una_cuenta_habia_elegido_aparte_ya_no_rige(base, iol):
    """Bases con la columna de las decisiones 135 y 137: queda guardada, pero nadie la lee."""
    cuentas.conectar(base, "acc1", "usuario", CLAVE, art("10:00:00"))
    with base.begin() as c:
        c.execute(sa.text("ALTER TABLE broker_iol_accounts ADD COLUMN strategy_id VARCHAR(64)"))
        c.execute(sa.text("UPDATE broker_iol_accounts SET strategy_id = 'aziz'"))
    assert jornada_hasta(iol, base, "10:31:05") == [f"{DIA} 10:30"]
    with base.connect() as c:
        assert c.scalar(sa.select(sim_cuts.c.data))["strategy"] == "murphy"


# --- precios -----------------------------------------------------------------------------------------
def test_barras_reales_con_faltantes(base):
    with base.begin() as c:
        for hora, precio, volumen in (("10:31:10", 100, 10), ("10:34:50", 101, 30), ("10:35:30", 102, 35), ("10:46:00", 105, 90)):
            c.execute(market_ticks.insert().values(symbol="GGAL", day=DIA, second=mercado.segundo(art(hora)), price=precio, volume=volumen, open_price=99))
        precios, volumen, acumulados, faltan, al_dia = mercado.barras(c, "GGAL", f"{DIA} 10:50")
    # 10:30 sin muestra a tiempo → la apertura que informa IOL; 10:40 y 10:50 sin dato: se arrastra, sin volumen; lo operado en el hueco no
    # se le carga entero a la barra de las 10:45 (decisión 144)
    assert precios == [99, 102, 102, 105, 105] and volumen == [0, 35, 0, 28, 0] and acumulados == [0, 35, 35, 90, 90] and faltan == [2, 4] and not al_dia
    with base.connect() as c:  # un corte anterior no ve lo que vino después
        assert mercado.barras(c, "GGAL", f"{DIA} 10:35")[0] == [99, 102]


def test_el_minimo_de_iol_ejecuta_una_compra_que_ninguna_cotizacion_mostro(base):
    """Decisión 139: IOL informa el mínimo y el máximo del día; si cambian entre dos cotizaciones, ese precio se tocó ahí."""
    with base.begin() as c:
        for hora, precio, minimo, maximo in (("10:30:05", 5705, 5705, 5705), ("10:34:05", 5640, 5600, 5705), ("10:36:05", 5650, 5600, 5705),
                                             ("10:38:05", 5645, 5575, 5705), ("10:40:05", 5650, 5575, 5710)):
            c.execute(market_ticks.insert().values(symbol="GGAL", day=DIA, second=mercado.segundo(art(hora)), price=precio,
                                                   volume=100 * len(hora), open_price=5705, low_price=minimo, high_price=maximo))
        curva, minimos, maximos = mercado.recorrido(c, "GGAL", f"{DIA} 10:40")
        assert minimos == [5705, 5600, 5575] and maximos == [5705, 5640, 5710]
        assert mercado.recorrido(c, "GGAL", f"{DIA} 10:35")[1] == [5705, 5600]  # no ve lo que vino después
        assert [p for _, p in curva] == [5705, 5705, 5600, 5640, 5650, 5575, 5645, 5710, 5650]
        assert [i for i, _ in curva] == sorted(i for i, _ in curva) and curva[-1][0] == 2
        c.execute(sim_runs.insert().values(id="r", account_id="acc1", real_anchor=0, virtual_anchor=0, speed=1, curve=0, first_day=DIA))
        orden = {"run_id": "r", "account_id": "acc1", "symbol": "GGAL", "kind": "PROGRAMADA", "qty": 1, "filled_qty": 0, "reserved": 0,
                 "state": "PENDIENTE", "created_stamp": f"{DIA} 10:30", "created_index": 0, "processed_index": 0}
        c.execute(sim_orders.insert().values(side="COMPRA", limit_price=5580, **orden))
        c.execute(sim_orders.insert().values(side="COMPRA", limit_price=5570, **orden))
        a = {"prices": [5705, 5640, 5650], "volume": [0, 100, 100], "lows": minimos, "highs": maximos}
        simulado.procesar(c, "acc1", "r", f"{DIA} 10:40", {"GGAL": a}, settings.values(c, "acc1"))
        assert dict(c.execute(sa.select(sim_orders.c.limit_price, sim_orders.c.state)).all()) == {5580: "EJECUTADA", 5570: "PENDIENTE"}


def test_historia_dudosa_se_recorta():
    barras = [{"datetime": f"2026-12-{d} 17:00:00", "close": p, "volume": 1} for d, p in ((14, 300), (15, 310), (16, 31), (17, 32), (22, 33))]
    serie, desde = mercado.cierres(barras, art("12:00:00").date())
    assert [x[1] for x in serie] == [3100, 3200] and desde == "2026-12-16"  # posible split; hoy no entra


@pytest.mark.parametrize("antes, espera", [((81400, 83000), [814000, 830000]), ((8140, 8300), [814000, 830000])])
def test_split_comprobado_no_corta_la_historia(antes, espera):
    """Decisión 177: lo anterior se pasa a acciones de hoy. Si IOL ya lo trae ajustado, no se divide otra vez."""
    dias = ("2026-07-30", "2026-07-31", "2026-08-03", "2026-08-04")
    barras = [{"datetime": f"{d} 17:00:00", "close": p, "volume": 5} for d, p in zip(dias, (*antes, 8105, 7855))]
    serie, desde = mercado.cierres(barras, art("12:00:00").date(), "YPFD")
    assert [x[1] for x in serie] == [*espera, 810500, 785500] and desde is None
    if antes[0] > 10000:  # el mismo salto en otra empresa, sin fuente que lo confirme, se sigue recortando
        assert mercado.cierres(barras, art("12:00:00").date(), "GGAL")[1] == "2026-08-03"


def _diarias(precios, hasta="2026-12-22"):
    """Barras de lunes a viernes que terminan ese día."""
    dias, d = [], date.fromisoformat(hasta)
    while len(dias) < len(precios):
        if d.weekday() < 5:
            dias.insert(0, d.isoformat())
        d -= timedelta(days=1)
    return [{"datetime": f"{d} 17:00:00", "close": p, "volume": 5} for d, p in zip(dias, precios)]


def test_una_suba_fuerte_o_un_dato_suelto_no_cortan_la_historia():
    """Decisión 179: +40 % en un día fue real en 2023; un día a mitad de precio que se recupera es un dato roto y se saltea."""
    serie, desde = mercado.cierres(_diarias([100, 101, 141, 140, 70, 142, 143], "2026-12-21"), art("12:00:00").date())
    assert [x[1] for x in serie] == [10000, 10100, 14100, 14000, 14200, 14300] and desde is None


def test_cinco_anios_solo_cambian_la_tendencia_semanal_y_la_mensual(base):
    """Decisión 179: el año que ven las demás técnicas es el mismo; lo anterior viaja resumido y agrupa igual que la historia entera."""
    precios = [round(1000 + i * .5 + 150 * math.sin(i / 60) + 25 * math.sin(i / 7), 2) for i in range(1200)]
    with base.begin() as c:
        mercado.guardar_historia(c, "GGAL", _diarias(precios), date(2026, 12, 23))
        diarias = mercado.historia(c, "GGAL", "2026-12-23")
    curva = mercado.curva_anual(diarias, 160000)
    assert len(diarias) == 1200 and len(curva["annual_dates"]) == mercado.RUEDAS and 200 < len(curva["older_closes"]) < 260
    datos = datos_nivel1({**curva, "annual_volume": [1] * 249, "prices": [160000], "volume": [1]}, "2026-12-23 10:30")
    corte, p = "2026-12-23T10:30:00-03:00", {"ventana": 5, "cantidad": 2, "tolerancia_pct": 1.0}
    entera = {"anual": {"marco": "1D", "barras": [{"t": d["day"], "c": d["close"]} for d in diarias]}}
    for marco in ("1W", "1M"):
        assert tendencia.calcular(p, datos, corte, marco) == tendencia.calcular(p, entera, corte, marco)
    un_anio = {k: v for k, v in datos.items() if k != "larga"}
    assert tendencia.calcular(p, datos, corte, "1D") == tendencia.calcular(p, un_anio, corte, "1D")
    with pytest.raises(Omitida):
        tendencia.calcular(p, un_anio, corte, "1M")


@pytest.mark.parametrize("falla", ["rechaza", "corta", None])
def test_si_iol_no_da_cinco_anios_se_pide_uno(falla):
    pedidos = []

    class Cli:
        def historia(self, simbolo, desde, hasta):
            pedidos.append(desde[:4])
            if len(pedidos) == 1 and falla == "rechaza":
                raise IolError("NO_EXISTE", "x")
            return _diarias([100, 101], "2023-01-10" if len(pedidos) == 1 and falla == "corta" else "2026-12-22")
    assert mercado.pedir_historia(Cli(), "GGAL", date(2026, 12, 23)) == _diarias([100, 101])
    assert pedidos == (["2021", "2025"] if falla else ["2021"])


def test_feriado_no_analiza_nada(base, iol):
    cuentas.conectar(base, "acc1", "usuario", CLAVE, art("10:00:00"))
    iol.feriado = True
    assert jornada_hasta(iol, base, "10:55:05") == []
    with base.connect() as c:
        assert jornada.estado(c, "acc1", art("10:55:05"))["phase"] == "warning"


def test_iol_caido_omite_el_corte_y_lo_registra_una_vez(base, iol):
    cuentas.conectar(base, "acc1", "usuario", CLAVE, art("10:00:00"))
    assert jornada_hasta(iol, base, "10:33:05") == [f"{DIA} 10:30"]
    iol.caido = 500
    assert jornada_hasta(iol, base, "10:45:05", desde="10:34:05") == []
    with base.connect() as c:
        filas = central_log.query(c, "acc1", code="IOL_SIN_DATOS")
        assert len(filas) == 1 and filas[0]["severity"] == "CRITICA"
        assert jornada.estado(c, "acc1", art("10:45:05"))["phase"] == "error"
    iol.caido = None
    assert jornada_hasta(iol, base, "10:52:05", desde="10:46:05") == [f"{DIA} 10:50"]


def test_cada_autor_calcula_su_propia_proyeccion(iol, tmp_path, monkeypatch, cada_10):
    """Decisión 153: el nivel 2 proyecta con las reglas del autor; el mínimo y el máximo son los suyos."""
    monkeypatch.setattr(settings, "values", lambda c, account_id=None, _v=settings.values: {
        **_v(c, account_id), "nivel2.interprete": "mecanico", "nivel3.proponente": "mecanico"})
    lineas, decisiones = {}, {}
    for ident, plazo in (("murphy", "INTRADIA"), ("aziz", "INTRADIA"), ("connors", "CORTO")):
        cuentas._clientes.clear()
        otra = sa.create_engine(f"sqlite:///{tmp_path}/{ident}.db")
        store.initialize(otra)
        with otra.begin() as c:
            c.execute(accounts.insert().values(id="acc1", google_sub="a", email="a@example.test"))
            c.execute(state.insert().values(account_id="acc1", paused=True, revision=0))
        if ident != "murphy":
            strategies.activate(otra, "acc1", ident, plazo)
        cuentas.conectar(otra, "acc1", "usuario", CLAVE, art("10:00:00"))
        jornada_hasta(iol, otra, "11:55:05")
        with otra.connect() as c:
            vista = c.scalar(sa.select(sim_cuts.c.data).where(sim_cuts.c.stamp == f"{DIA} 11:50"))
        lineas[ident], decisiones[ident] = vista["dayProjections"], [d["motivo"] for d in vista["dayDecisions"]]
        # las que ya cumplieron la hora: 10:30, 10:40 y 10:50. Connors no proyecta y no se mide
        assert repaso.medir(vista, DIA)["proyecciones"] == (0 if ident == "connors" else 3 * len(ASSETS))
    for ident, ps in lineas.items():
        assert len(ps) == 9 * len(ASSETS) and {p["autor"] for p in ps} == {ident}
    precios = {i: [(p["minimo"], p["maximo"]) for p in ps] for i, ps in lineas.items()}
    assert precios["murphy"] != precios["aziz"]
    assert set(precios["connors"]) == {(None, None)} and all(not p["linea"] and "no calcula" in p["falta"] for p in lineas["connors"])
    assert all(p["rango"] and not p["puntos"] and (p["minimo"] and p["maximo"] or p["falta"]) for i in ("murphy", "aziz") for p in lineas[i])  # decisiones 183 y 211
    assert decisiones["murphy"] != decisiones["aziz"] != decisiones["connors"]


def test_sin_niveles_no_se_inventa_ni_se_pide_prestada_otra_proyeccion(base, iol, monkeypatch, cada_10):
    """Decisión 153: con Aziz y el precio en su mínimo del año no hay soporte debajo: queda el máximo y se dice qué falta."""
    elegir(base, "aziz")
    cuentas.conectar(base, "acc1", "usuario", CLAVE, art("10:00:00"))
    original = mercado.snapshot

    def en_el_minimo(c, stamp, account=None, run_id=None, fino=False):
        data = original(c, stamp, account, run_id)  # sin minutos: la curva de esta prueba es de barras
        for a in data["assets"]:
            piso = min(a["annual"][:-1])
            a["prices"] = [round(piso * 0.95) - 50 * i for i in range(len(a["prices"]))]
        return data
    monkeypatch.setattr(mercado, "snapshot", en_el_minimo)
    jornada_hasta(iol, base, "10:52:05")
    with base.connect() as c:
        vista = c.scalar(sa.select(sim_cuts.c.data).where(sim_cuts.c.stamp == f"{DIA} 10:50"))
    assert len({(p["stamp"], p["symbol"]) for p in vista["dayProjections"]}) == 3 * len(ASSETS)
    assert all(p["autor"] == "aziz" and (p["minimo"] and p["maximo"] or p["falta"]) for p in vista["dayProjections"])
    assert not [d for d in vista["dayDecisions"] if d["accion"] == "COMPRAR"]  # la línea no decide


# --- jornada completa --------------------------------------------------------------------------------
def test_jornada_completa_sin_enviar_nada_y_repaso(base, iol, cada_10):
    cuentas.conectar(base, "acc1", "usuario", CLAVE, art("10:00:00"))
    elegir(base, "aziz")
    hechos = jornada_hasta(iol, base, "18:06:05")
    assert len(hechos) == 46 and hechos[-1] == f"{DIA} 18:00"
    with base.connect() as c:
        run = jornada.rueda(c, "acc1")
        cierre = c.scalar(sa.select(sim_cuts.c.data).where(sim_cuts.c.stamp == f"{DIA} 18:00"))
        ordenes = c.execute(sa.select(sim_orders)).mappings().all()
        assert set(c.scalars(sa.select(registro.c.mode).distinct())) == {"real"}
        assert run["source"] == "iol" and all(o["run_id"] == run["id"] for o in ordenes)
    assert all(p["extremos"]["completa"] for p in cierre["dayProjections"] if p["stamp"] < "18:00" and p["minimo"])  # decisión 211: el rango se mide
    assert not [o for o in ordenes if o["state"] in ("PENDIENTE", "PARCIAL")]
    # a IOL solo le llegaron el acceso y consultas
    assert {u.rsplit("/", 1)[1] for m, u in iol.pedidos if m == "POST"} == {"token"}
    assert all(any(p.fullmatch(u.removeprefix(cliente.BASE)) for p in cliente.PERMITIDAS) for m, u in iol.pedidos if m == "GET")

    assert repaso.pendientes(base, art("18:09:00")) is None  # todavía no
    assert repaso.pendientes(base, art("18:10:05")) == DIA and repaso.pendientes(base, art("18:11:05")) is None
    with base.connect() as c:
        r, vivo = repaso.leer(c, "acc1", DIA), repaso.en_vivo(c, run, DIA)
        datos = repaso.archivo(c, "acc1", run, DIA)
    assert {f["estrategia"] for f in r["estrategias"]} == set(cuentas.elegibles()) and r["faltantes"] == {}
    aziz = next(f for f in r["estrategias"] if f["estrategia"] == "aziz")
    assert {k: vivo[k] for k in aziz} == aziz  # misma estrategia, mismo motor y mismos precios: mismo resultado
    assert aziz["proyecciones"] and aziz["error_minimo_pct"] is not None
    assert datos["noticias_gratuitas"] == {"busquedas": [], "notas": []}  # decisión 258
    texto = json.dumps(datos)
    assert not any(x in texto for x in ("holdings", "saldo", "available", "example.test", CLAVE)) and datos["comparacion"] == r
    # decisión 176: «Copiar», una sola empresa según la estrategia que se mira, en texto. La que solo se compara necesita su recorrido (#124)
    with base.connect() as c:
        assert porcion.texto(c, "acc1", run, DIA, "AAPL", "murphy", real=True) is None and porcion.todas(c, "acc1", run, DIA, "murphy", real=True) is None
    mirador = comparadas.Comparadas(base, "acc1")
    assert repaso.del_dia(base, "acc1", DIA) is None  # la jornada no se recorrió: la calibración fue la entera
    while mirador.paso():
        pass
    assert json.loads(json.dumps(repaso.del_dia(base, "acc1", DIA))) == r  # decisión 282: con lo hecho en la rueda da las mismas medidas
    for estrategia in ("aziz", "murphy"):
        with base.connect() as c:
            copia = porcion.texto(c, "acc1", run, DIA, "AAPL", estrategia, real=True)
        # decisión 182: alcanza para explicar un caso: reglas con su cita y lo que dio cada técnica, también en los cortes anteriores
        assert ("- G1 (M:16): " in copia) == (estrategia == "murphy") and "LO QUE DIO CADA TÉCNICA A LAS 18:00" in copia
        assert "- soporte resistencia 1D: " in copia and copia.count("  En 5 minutos: ") > 20
        assert "CIERRES POR SEMANA" in copia and "CIERRES POR MES" in copia and copia.count("\nTendencia: ") == 2
        assert "(AAPL)" in copia and f"Estrategia: {estrategia}" in copia and "precios reales de IOL" in copia and len(copia) < 60_000
        assert ("Broker opera con aziz" in copia) == (estrategia == "murphy")
        assert not any(x in copia for x in ("(GGAL)", "(EDN)", "example.test", CLAVE, "Capital inicial")) and copia.count("Previsto:") > 20
    with base.connect() as c:
        assert porcion.texto(c, "acc1", run, DIA, "ZZZ", "aziz", real=True) is None
        # decisión 188: todas juntas, con lo de cada una igual que al copiarla sola y lo común una sola vez
        junto, cuantas = porcion.todas(c, "acc1", run, DIA, "murphy", real=True)
        sola = porcion.texto(c, "acc1", run, DIA, "AAPL", "murphy", real=True)
    assert cuantas == len(ASSETS) == junto.count("========== EMPRESA ") and junto.count("\nPARÁMETROS Y LÍMITES") == junto.count("\nREGLAS DE LA ESTRATEGIA") == junto.count("\nNOTICIAS GRATUITAS") == 1
    # decisión 282: la técnica de cada decisión y orden, y lo que hizo cada autor
    assert junto.count("Técnica: ") + junto.count("Regla: ") > 20 * len(ASSETS) and "no informada por el motor" not in junto
    assert junto.count("\nTODOS LOS AUTORES, POR TÉCNICA") == 1 and junto.count("\nLO QUE HIZO CADA AUTOR HOY") == len(ASSETS)
    assert all(junto.count(f"\n- {strategies.load(i)['identificacion']['autor']} (") == 1 + len(ASSETS) for i in cuentas.elegibles())
    assert sola[sola.index("\nCIERRES ANTERIORES"):] in junto and not any(x in junto for x in ("example.test", CLAVE, "Capital inicial"))


def test_sigue_al_dia_siguiente_y_vence_lo_que_quedo(base, iol):
    cuentas.conectar(base, "acc1", "usuario", CLAVE, art("10:00:00"))
    jornada_hasta(iol, base, "10:41:05")
    with base.begin() as c:
        run = jornada.rueda(c, "acc1")
        c.execute(sim_orders.insert().values(run_id=run["id"], account_id="acc1", symbol="GGAL", side="COMPRA", kind="PROGRAMADA", limit_price=1,
                  qty=1, filled_qty=0, reserved=1, state="PENDIENTE", created_stamp=f"{DIA} 10:40", created_index=2, processed_index=2))
    assert jornada_hasta(iol, base, "10:31:05", dia="2026-12-23") == ["2026-12-23 10:30"]
    with base.connect() as c:
        assert c.scalars(sa.select(sim_orders.c.state).where(sim_orders.c.limit_price == 1)).all() == ["VENCIDA"]
        assert jornada.rueda(c, "acc1")["id"] == run["id"]
        assert jornada.estado(c, "acc1", art("10:32:00", "2026-12-23"))["stamps"] == ["2026-12-23 10:30"]


def test_desde_las_doce_el_dia_nuevo_empieza_vacio(base, iol):
    """Decisión 241: a las 00:00 de un día de semana se prepara el gráfico de hoy; sin rueda sigue la última jornada."""
    cuentas.conectar(base, "acc1", "usuario", CLAVE, art("10:00:00"))
    with base.connect() as c:
        assert jornada.estado(c, "acc1", art("10:05:00"))["preparing"] is None  # nunca hubo una jornada
    jornada_hasta(iol, base, "10:41:05")
    ver = lambda c, hora, dia: jornada.estado(c, "acc1", art(hora, dia))["preparing"]
    with base.connect() as c:
        assert ver(c, "23:59:59", DIA) is None and ver(c, "00:00:00", "2026-12-23") == "2026-12-23"
        assert ver(c, "10:44:00", "2026-12-23") == "2026-12-23"
        assert ver(c, "10:46:00", "2026-12-23") is None  # sin precios de IOL: feriado
        assert ver(c, "00:00:00", "2026-12-26") is None and ver(c, "12:00:00", "2026-12-27") is None  # fin de semana
        assert ver(c, "00:00:00", "2026-12-28") == "2026-12-28"
        run = jornada.rueda(c, "acc1")
        antes = c.scalar(sa.select(sim_cuts.c.data).where(sim_cuts.c.run_id == run["id"], sim_cuts.c.stamp == f"{DIA} 10:40"))
        hoy = jornada.vista_preparada(c, run, "2026-12-23")
        assert jornada.vista_preparada(c, run, DIA) is None
        assert {s[:10] for s in c.scalars(sa.select(sim_cuts.c.stamp).where(sim_cuts.c.run_id == run["id"]))} == {DIA}  # no se guarda
    assert hoy["orders"] == antes["orders"] and not (hoy["dayCuts"] or hoy["dayDecisions"] or hoy["dayProjections"] or hoy["alerts"])
    for a, b in zip(hoy["assets"], antes["assets"], strict=True):
        assert a["prices"] == [b["prices"][-1]] and a["waiting"] == DIA and a["lots"] == b["lots"]
        assert not a.get("curve") and not a["stale"]
        assert a["annual"][-2:] == [b["prices"][-1]] * 2 and a["annual_dates"][-1] == DIA
        assert len(a["annual"]) == len(a["annual_dates"]) + 1 == len(a["annual_volume"]) + 1
    with base.begin() as c:
        c.execute(market_ticks.insert().values(symbol="GGAL", day="2026-12-23", second=11 * 3600, price=100, volume=1))
        assert ver(c, "11:00:30", "2026-12-23") == "2026-12-23"  # hay precios y todavía no salió el primer corte
        assert ver(c, "18:30:00", "2026-12-23") is None  # terminó sin nada guardado: no es un día con datos
    assert jornada_hasta(iol, base, "10:31:05", dia="2026-12-23") == ["2026-12-23 10:30"]
    with base.connect() as c:
        assert ver(c, "10:32:00", "2026-12-23") is None


def test_el_dia_preparado_se_ve_por_la_api_y_no_figura_en_el_calendario(api, db, iol, monkeypatch, tmp_path):
    from test_broker import login

    import backend.api as modulo
    monkeypatch.delenv("BROKER_SECRETS_KEY", raising=False)
    monkeypatch.setattr(news, "KEY_FILE", tmp_path / "llave")
    login(api)
    api.post("/api/iol/connect", json={"user": "usuario", "password": CLAVE})
    jornada_hasta(iol, db, "10:31:05", (api.headers["X-Broker-Account"],))

    class Reloj(modulo.datetime):
        @classmethod
        def now(cls, tz=None):
            return art("00:00:30", "2026-12-23")
    monkeypatch.setattr(modulo, "datetime", Reloj)
    real = api.get("/api/status").json()["real"]
    assert real["preparing"] == "2026-12-23" and real["stamps"] == [f"{DIA} 10:30"]
    pedido = {"stamp": "2026-12-23 00:00", "runId": real["runId"]}
    corte = api.get("/api/cut", params=pedido).json()
    assert all(a["waiting"] == DIA and a["weekly"] for a in corte["assets"])
    assert api.get("/api/cut", params={**pedido, "stamp": "2026-12-24 00:00"}).status_code == 404
    tecnicas = api.get("/api/iol/chart-techniques", params={"symbol": "GGAL", "strategy": "murphy", "day": "2026-12-23", "stamp": "2026-12-23 00:00"}).json()
    assert tecnicas["techniques"] and not tecnicas["overlays"]
    assert [x["day"] for x in api.get("/api/iol/journeys").json()] == [DIA]


def test_en_pausa_no_analiza_pero_guarda_precios(base, iol):
    cuentas.conectar(base, "acc1", "usuario", CLAVE, art("10:00:00"))
    cuentas.pausar(base, "acc1", True)
    assert jornada_hasta(iol, base, "10:45:05") == []
    with base.connect() as c:
        assert mercado.hay_rueda(c, DIA)


# --- sincronización (I-027, I-028) -------------------------------------------------------------------
CONFIG = {"nivel3.comision_compra_pct": 0, "nivel3.comision_venta_pct": 0}


def lotes(ops, cantidad, costo=100):
    p = conciliacion.conciliar(ops, [posicion(cantidad, costo)], CONFIG)["positions"][0]
    return p["state"], [(x["id"], x["cantidad"], x["costo"]) for x in p["lots"]]


def test_cada_compra_a_mano_es_un_lote_y_no_se_duplica():
    ops = [operacion(1, "Compra", 2, 100, "11:00:00"), operacion(2, "Compra", 1, 90, "12:00:00")]
    assert lotes(ops + ops, 3) == ("OK", [("IOL-1", 2, 20000), ("IOL-2", 1, 9000)])
    sin_ejecutar = {**operacion(3, "Compra", 0, 80, "12:30:00"), "status": "cancelled"}
    assert lotes([*ops, sin_ejecutar], 3)[1] == lotes(ops, 3)[1]


def test_la_venta_a_mano_sale_del_lote_que_menos_gana_sin_perder():
    ops = [operacion(1, "Compra", 1, 80, "11:00:00"), operacion(2, "Compra", 1, 95, "11:10:00"), operacion(3, "Compra", 1, 120, "11:20:00")]
    assert [x[0] for x in lotes([*ops, operacion(4, "Venta", 1, 100, "12:00:00")], 2)[1]] == ["IOL-1", "IOL-3"]
    # si todos pierden, el que menos pierde; si empatan, el más antiguo
    assert [x[0] for x in lotes([*ops, operacion(4, "Venta", 1, 70, "12:00:00")], 2)[1]] == ["IOL-2", "IOL-3"]
    iguales = [operacion(1, "Compra", 1, 80, "11:00:00"), operacion(2, "Compra", 1, 80, "11:10:00")]
    assert [x[0] for x in lotes([*iguales, operacion(4, "Venta", 1, 70, "12:00:00")], 1)[1]] == ["IOL-2"]


def test_cada_lote_lleva_el_precio_que_se_pago():
    """Decisión 244: el gráfico muestra el precio de compra, sin las comisiones, y no cambia al vender una parte."""
    ops = [operacion(1, "Compra", 3, 100, "11:00:00"), operacion(2, "Venta", 1, 110, "12:00:00")]
    p = conciliacion.conciliar(ops, [posicion(5, 50)], {**CONFIG, "nivel3.comision_compra_pct": 1, "nivel3.comision_venta_pct": 1})["positions"][0]
    assert [(x["cantidad"], x["precio"], x["costo"]) for x in p["lots"]] == [(3, 5000, 15000), (2, 10000, 20200)]


def test_desde_que_precio_se_gana_con_lo_que_hay_en_iol(base, iol):
    """Decisión 250: con las dos comisiones; lo comprado hoy tiene la venta bonificada y mañana deja de tenerla."""
    hoy = datetime.now(mercado.ZONA).date()
    ayer = (hoy - timedelta(days=1)).isoformat()
    iol.operaciones = [operacion(1, "Compra", 2, 6565, "11:00:00", dia=ayer), operacion(2, "Compra", 2, 6565, "00:00:00", "EDN", hoy.isoformat()),
                       operacion(3, "Compra", 1, 100, "11:00:00", "PAMP", ayer), operacion(4, "Compra", 3, 200, "11:30:00", "PAMP", ayer)]
    iol.posiciones = [posicion(2, 6565), posicion(2, 6565, "EDN"), posicion(4, 175, "PAMP"), posicion(1, None, "BMA")]
    cuentas.conectar(base, "acc1", "usuario", CLAVE, datetime.now(mercado.ZONA))
    with base.connect() as c:
        p = {x["symbol"]: x for x in cuentas.publico(c, "acc1")["positions"]}
    assert p["GGAL"]["gainFrom"] == 665297  # YPFD el 29/12/2026: comprada a $ 6.565, gana desde $ 6.652,97
    assert p["EDN"]["gainFrom"] == 661270  # 6.565 × 1,006655 / (1 − 0,000605)
    # varias compras: el precio desde el que gana el conjunto, y el de cada una aparte
    assert [x["gainFrom"] for x in p["PAMP"]["lots"]] == [10135, 20268] and p["PAMP"]["gainFrom"] == 17735
    assert (p["BMA"]["state"], p["BMA"]["gainFrom"]) == ("SIN_CONCILIAR", None)
    # decisión 252: desde dónde se llega a la ganancia mínima, que sigue lo que diga Parámetros
    def con(minimo):
        settings.save(base, "acc1", "nivel3.ganancia_minima_operacion", minimo, lambda *_: True)
        with base.connect() as c:
            return {x["symbol"]: x for x in cuentas.publico(c, "acc1")["positions"]}
    assert con(30000)["GGAL"]["minGain"] == 500000 and con(30000)["EDN"]["minGain"] == 30000  # decisión 284: comprada otro día y comprada hoy
    settings.save(base, "acc1", "nivel3.ganancia_minima_otro_dia", None, lambda *_: True)
    p = con(30000)
    assert (p["GGAL"]["targetFrom"], p["GGAL"]["minGain"], p["GGAL"]["gainFrom"]) == (680398, 30000, 665297)
    lote = p["GGAL"]["lots"][0]
    assert lote["targetFrom"] == costos.precio_minimo(lote, {"nivel3.comision_venta_pct": 0.6655}, hoy.isoformat(), 30000)  # 2 acciones: 300 en total; el que exige el nivel 4
    assert p["PAMP"]["targetFrom"] == 25285 and p["BMA"]["targetFrom"] is None
    assert con(0)["GGAL"]["targetFrom"] is None  # sin mínimo, una sola franja


def test_posicion_previa_y_diferencia_sin_explicar():
    ops = [operacion(1, "Compra", 1, 100, "11:00:00")]
    assert lotes(ops, 5, costo=50) == ("OK", [("IOL-PREVIO-GGAL", 4, 20000), ("IOL-1", 1, 10000)])
    assert lotes(ops, 5, costo=None) == ("SIN_CONCILIAR", [])
    assert lotes([operacion(1, "Compra", 3, 100, "11:00:00")], 2) == ("SIN_CONCILIAR", [])  # IOL tiene menos: no se adivina
    assert conciliacion.conciliar([], [posicion(10, 1, "BONO", "Títulos públicos")], CONFIG) == {"positions": []}


def test_lo_comprado_a_mano_aparece_en_el_corte_siguiente_sin_mezclarse(base, iol):
    cuentas.conectar(base, "acc1", "usuario", CLAVE, art("10:00:00"))
    jornada_hasta(iol, base, "10:42:05")
    iol.operaciones, iol.posiciones = [operacion(7, "Compra", 3, 100, "10:45:00")], [posicion(3, 100)]
    assert jornada_hasta(iol, base, "10:52:05", desde="10:43:05") == [f"{DIA} 10:50"]
    with base.connect() as c:
        cortes = dict(c.execute(sa.select(sim_cuts.c.stamp, sim_cuts.c.data)).all())
        assert c.scalar(sa.select(sa.func.count()).select_from(sim_orders).where(sim_orders.c.side == "VENTA")) == 0
    assert cortes[f"{DIA} 10:40"]["holdings"] == []
    h = cortes[f"{DIA} 10:50"]["holdings"][0]
    assert h["symbol"] == "GGAL" and h["qty"] == 3 and h["lots"][0]["origen"] == "MANUAL" and h["opinion"]["accion"] in ("VENDER", "ESPERAR")
    assert all(not a["lots"] for a in cortes[f"{DIA} 10:50"]["assets"] if a["symbol"] == "GGAL")  # los simulados van aparte


def test_con_ia_todo_se_consulta_antes_de_bloquear_la_base(base, iol, monkeypatch):
    """Las propuestas para los lotes de IOL también se preparan afuera: Ollama tarda y la base no puede esperar."""
    from backend.nivel2 import proyector, python
    from backend.nivel3 import proponente, proponente_python
    dentro, llamadas = [], []
    monkeypatch.setitem(proyector.INTERPRETES, "ollama", (lambda *a, **k: (llamadas.append(bool(dentro)), python.interpretar(*a, **k))[1], "x"))
    monkeypatch.setitem(proponente.PROPONENTES, "ollama", (lambda e: (llamadas.append(bool(dentro)), proponente_python.proponer(e))[1], "x"))
    previo = settings.values
    monkeypatch.setattr(settings, "values", lambda c, a=None: {**previo(c, a), "nivel2.interprete": "ollama", "nivel3.proponente": "ollama",
                                                                        "iol.empresas_maximo": 2})  # con más, Ollama no llega en 10 minutos (decisión 217)
    original = jornada.simulation.store_cut
    monkeypatch.setattr(jornada.simulation, "store_cut", lambda *a, **k: (dentro.append(1), original(*a, **k))[1])
    iol.operaciones, iol.posiciones = [operacion(7, "Compra", 3, 100, "10:20:00")], [posicion(3, 100)]
    cuentas.conectar(base, "acc1", "usuario", CLAVE, art("10:00:00"))
    for h in ("10:30:05", "10:35:05", "10:40:05"):
        iol.ahora = art(h)
        jornada.recolectar(base, art(h))
    assert jornada.avanzar(base, "acc1", art("10:41:10")) == f"{DIA} 10:40"
    assert llamadas and not any(llamadas)
    with base.connect() as c:
        vista = c.scalar(sa.select(sim_cuts.c.data))
    assert vista["holdings"][0]["opinion"] and any("noticias" in a for a in vista["alerts"])


@pytest.mark.parametrize("en_pesos", [True, False])
def test_volumen_relativo_con_la_historia_en_pesos_o_en_acciones(base, en_pesos):
    """Decisión 143: IOL no dice la unidad del volumen diario; la regla 7 de Aziz tiene que dar lo mismo."""
    with base.begin() as c:
        for s, precio in (("AAPL", 3_024_000), ("EDN", 134_200)):
            c.execute(market_ticks.insert().values(symbol=s, day=DIA, second=mercado.segundo(art("11:30:05")), price=precio, volume=3000, open_price=precio))
            c.execute(store.market_daily.insert(), [{"symbol": s, "day": f"2026-12-{d:02d}", "close": precio, "fetched": DIA,
                                                    "volume": 10_000 * (precio // 100 if en_pesos else 1)} for d in range(1, 21)])
        data = mercado.snapshot(c, f"{DIA} 11:30")
    assert [set(a["annual_volume"]) for a in data["assets"]] == [{10_000}, {10_000}]
    assert {a["annual_volume_source"] for a in data["assets"]} == {"pesos" if en_pesos else "acciones"}
    salida, _ = accion_en_juego.calcular({"brecha_pct": 2, "volumen_relativo": 1.5, "dias": 20}, datos_nivel1(data["assets"][0], f"{DIA} 11:30"),
                                         f"{DIA}T11:30:00-03:00", "5min")
    assert salida["volumen_relativo"] == pytest.approx(3000 / (10_000 * 13 / 90), abs=0.01)


def test_la_unidad_del_volumen_se_deduce_para_cada_empresa(base):
    """Decisión 152: si IOL da los CEDEARs en pesos y las acciones locales en cantidad, la mayoría no decide por todas."""
    with base.begin() as c:
        for s, precio, factor in (("AAPL", 3_006_000, 30_060), ("EDN", 134_100, 1), ("GGAL", 568_500, 1), ("PAMP", 514_000, 1)):
            c.execute(market_ticks.insert().values(symbol=s, day=DIA, second=mercado.segundo(art("11:30:05")), price=precio, volume=3000, open_price=precio))
            c.execute(store.market_daily.insert(), [{"symbol": s, "day": f"2026-12-{d:02d}", "close": precio, "fetched": DIA, "volume": 10_000 * factor} for d in range(1, 21)])
        data = mercado.snapshot(c, f"{DIA} 11:30")
    assert {a["symbol"]: a["annual_volume_source"] for a in data["assets"]} == {"AAPL": "pesos", "EDN": "acciones", "GGAL": "acciones", "PAMP": "acciones"}
    assert all(set(a["annual_volume"]) == {10_000} for a in data["assets"])


# --- la cuenta de IOL a la vista (decisión 145) ------------------------------------------------------
def test_la_cuenta_muestra_saldo_y_operaciones_y_no_oculta_nada(base, iol):
    iol.ars = {"available": {"t0": 1234.5, "t1": 2000}}
    iol.operaciones = [operacion(1, "Compra", 3, 100, "10:45:00"), operacion(2, "sale", 3, 120, "11:00:00"),  # comprada y vendida: no queda tenencia
                       {**operacion(3, "purchase", None, None, "11:05:00", "ZZZ"), "status": "pending", "order": {"qty": 5, "price": 90}},
                       operacion(4, "dividend_payment", 1, 10, "11:06:00")]
    iol.posiciones = [{**posicion(4, 900, "BMA", "stocks"), "market_value": {"current_price": 1000}}, posicion(10, 1, "AL30", "government_bonds")]
    cuentas.conectar(base, "acc1", "usuario", CLAVE, art("11:10:00"))
    with base.connect() as c:
        vista = cuentas.publico(c, "acc1")
    assert (vista["cash"], vista["cash_t1"], vista["value"], vista["notice"]) == (123450, 200000, 400000, "")
    assert [(o["symbol"], o["side"], o["qty"], o["price"], o["state"], o["done"]) for o in vista["operations"]] == [
        ("ZZZ", "Compra", 5, 9000, "Pendiente", False), ("GGAL", "Venta", 3, 12000, "Ejecutada", True), ("GGAL", "Compra", 3, 10000, "Ejecutada", True)]
    assert vista["aside"] == {"movimientos «dividend_payment»": 1, "tenencias «government_bonds» en ARS": 1}
    assert [p["symbol"] for p in vista["positions"]] == ["BMA"]
    iol.ars = None  # sin permiso para el saldo: lo demás sigue y se avisa
    assert cuentas.sincronizar(base, "acc1", art("11:20:00")) is None
    with base.connect() as c:
        vista = cuentas.publico(c, "acc1")
        # decisión 147: queda el último saldo conocido, con la hora en que se leyó
        assert vista["cash"] == 123450 and vista["cash_at"] and "saldo" in vista["notice"] and len(vista["operations"]) == 3
    assert vista["positions"][0]["price"] == 100000
    iol.caido = 500  # IOL cortado: no se pierde nada de lo último leído
    assert cuentas.sincronizar(base, "acc1", art("11:25:00")).codigo == "RED"
    with base.connect() as c:
        cortada = cuentas.publico(c, "acc1")
    assert cortada["status"] == "RED" and all(cortada[k] == vista[k] for k in ("cash", "cash_at", "syncedAt", "value", "operations", "positions"))
    iol.caido = None
    # el archivo para compartir no lleva nada de esto
    jornada_hasta(iol, base, "11:32:05")
    with base.connect() as c:
        archivo = json.dumps(repaso.archivo(c, "acc1", jornada.rueda(c, "acc1"), DIA))
    assert not any(x in archivo for x in ("ZZZ", "123450", "holdings", "operations", '"cash"', "iol_cash", "saldo_disponible"))


# --- la jornada según cada estrategia (decisión 144) -------------------------------------------------
def test_la_jornada_segun_cada_estrategia_coincide_con_el_repaso(base, iol):
    cuentas.conectar(base, "acc1", "usuario", CLAVE, art("10:00:00"))
    jornada_hasta(iol, base, "11:02:05")
    mirador, dia = comparadas.Comparadas(base, "acc1"), {}
    while mirador.paso():
        pass
    jornada_hasta(iol, base, "11:32:05", desde="11:03:05")
    with base.connect() as c:
        vivos = c.execute(sa.select(sim_cuts.c.stamp, sim_cuts.c.data)).all()
    while mirador.paso():
        pass
    with base.connect() as c:
        assert c.execute(sa.select(sim_cuts.c.stamp, sim_cuts.c.data)).all() == vivos  # no toca lo que Broker hizo en vivo
        for ident in cuentas.elegibles():
            dia[ident] = comparadas.leer(c, ident, DIA, jornada.rueda(c, "acc1")["id"])
            copia = porcion.texto(c, "acc1", jornada.rueda(c, "acc1"), DIA, "AAPL", ident, real=True)  # decisión 176
            assert copia.count("Previsto:") == len([p for p in dia[ident]["projections"] if p["symbol"] == "AAPL"])
            assert "\n11:30\n- COMPRA: " in copia
            assert dia[ident]["stamp"] == f"{DIA} 11:30" and {d["stamp"] for d in dia[ident]["decisions"]} >= {"10:40", "11:00", "11:10", "11:30"}
        # corte a corte da lo mismo que recorrerla de una vez
        memoria = repaso.base_aparte(base, [DIA], "acc1")
    for ident, visto in dia.items():
        with memoria.begin() as c:
            run, estrategia = repaso.nueva_rueda(c, ident, DIA), strategies.load(ident)
            for m in range(630, 691, 10 if ident == "murphy" else 5):  # la frecuencia de cada autor
                repaso.un_corte(c, run, f"{DIA} {m // 60}:{m % 60:02d}", estrategia, 10_000_000)
            entera = c.scalar(sa.select(sim_cuts.c.data).where(sim_cuts.c.run_id == run["id"], sim_cuts.c.stamp == f"{DIA} 11:30"))
        assert [(d["stamp"], d["symbol"], d["motivo"]) for d in visto["decisions"]] == [(d["stamp"], d["symbol"], d["motivo"]) for d in entera["dayDecisions"]]
        assert visto["projections"] == entera["dayProjections"] and {p["autor"] for p in visto["projections"]} == {ident}
        assert (visto["result"], visto["buys"], visto["sells"]) == tuple(repaso.medir(entera, DIA)[k] for k in ("del_dia", "compras", "ventas"))
        # decisión 158: el resultado de cada empresa; sumados dan el total
        assert visto["companies"] == repaso.por_empresa(entera, DIA) and set(visto["companies"]) == {a["symbol"] for a in entera["assets"]}
        assert [sum(x[k] for x in visto["companies"].values()) for k in ("result", "buys", "sells")] == [visto[k] for k in ("result", "buys", "sells")]
    assert not comparadas.Comparadas(base, "acc1").paso()  # al reabrir Broker no se recorre de nuevo lo que ya está
    with base.connect() as c:
        filas = c.execute(sa.select(sim_strategy_cuts)).all()
    for falta in ("projections", "companies"):  # guardado por una versión anterior, sin ese dato: se rehace
        with base.begin() as c:
            for f in filas:
                c.execute(sim_strategy_cuts.update().where(sim_strategy_cuts.c.strategy_id == f.strategy_id, sim_strategy_cuts.c.stamp == f.stamp).values(
                    data={k: v for k, v in f.data.items() if k != falta}))
        assert comparadas.Comparadas(base, "acc1").paso()


def test_el_resultado_de_cada_empresa_es_solo_el_del_dia():
    def vista(edn, ggal, ordenes=()):
        return {"realized": edn[0] + ggal[0], "openResult": edn[1] + ggal[1], "orders": list(ordenes), "assets": [
            {"symbol": s, "realized": r, "openResult": o, "prices": []} for s, (r, o) in (("EDN", edn), ("GGAL", ggal))]}
    def orden(symbol, side, day, fills=1):
        return {"symbol": symbol, "side": side, "day": day, "fills": [{"price": 1, "qty": 1}] * fills}
    ayer = repaso.al_cierre(vista((300, -100), (0, 0)))
    hoy = vista((300, 50), (700, 0), [orden("GGAL", "Compra", "2026-12-22"), orden("GGAL", "Venta", "2026-12-22"),
                                      orden("EDN", "Compra", "2026-12-21"), orden("EDN", "Compra", "2026-12-22", fills=0)])
    assert repaso.por_empresa(hoy, "2026-12-22", ayer) == {
        "EDN": {"result": 150, "buys": 0, "sells": 0}, "GGAL": {"result": 700, "buys": 1, "sells": 1}}


# --- empresas en seguimiento (decisión 142) ----------------------------------------------------------
def test_una_empresa_agregada_a_mitad_de_la_rueda_entra_en_el_corte_siguiente(base, iol):
    cuentas.conectar(base, "acc1", "usuario", CLAVE, art("10:00:00"))
    jornada_hasta(iol, base, "11:02:05")
    with base.connect() as c:
        cli = cuentas.cliente(cuentas.fila(c, "acc1"))
    empresas.agregar(base, "acc1", " bma ", cli, art("11:03:00"))
    from backend import company_graphs
    with base.connect() as c:
        assert company_graphs.publico(c, "BMA")["status"] == "pending"
    assert jornada_hasta(iol, base, "11:12:05", desde="11:03:05") == [f"{DIA} 11:10"]
    with base.connect() as c:
        cortes = dict(c.execute(sa.select(sim_cuts.c.stamp, sim_cuts.c.data)).all())
        assert repaso.comparar(base, "acc1", DIA)["ruedas"] == [DIA]
    assert len(cortes[f"{DIA} 11:00"]["assets"]) == 5
    vista = cortes[f"{DIA} 11:10"]
    nueva = vista["assets"][-1]
    assert (nueva["symbol"], nueva["name"], nueva["kind"]) == ("BMA", "Empresa BMA", "Acción") and len(nueva["annual"]) > 200
    # lo anterior a las 11:03 queda en blanco: ni la curva ni las técnicas ven un precio inventado
    assert nueva["missing"] == [1, 2, 3, 4, 5, 6] and min(i for i, _ in nueva["curve"]) >= 6.6
    assert [p["stamp"] for p in vista["dayProjections"] if p["symbol"] == "BMA"] == ["11:10"]
    assert [d for d in vista["decisions"] if d["symbol"] == "BMA"]

    iol.rotas = {"BMA"}  # suspendida: las demás siguen
    assert jornada_hasta(iol, base, "11:22:05", desde="11:13:05") == [f"{DIA} 11:20"]
    with base.connect() as c:
        vista = c.scalar(sa.select(sim_cuts.c.data).where(sim_cuts.c.stamp == f"{DIA} 11:20"))
        assert cuentas.fila(c, "acc1")["status"] == "ok"
    assert [a["symbol"] for a in vista["assets"] if a["stale"]] == ["BMA"]


def test_que_empresas_se_pueden_agregar_y_archivar(base, iol, monkeypatch):
    cuentas.conectar(base, "acc1", "usuario", CLAVE, art("10:00:00"))
    with base.connect() as c:
        cli = cuentas.cliente(cuentas.fila(c, "acc1"))

    def lista():
        with base.connect() as c:
            return [s for s, *_ in mercado.seguidas(c, "acc1")]
    for simbolo, motivo in (("GGAL", "ya sigue"), ("NADA", "no encuentra"), ("AL30", "ni un CEDEAR"), ("../orders", "símbolo")):
        with pytest.raises(ValueError, match=motivo):
            empresas.agregar(base, "acc1", simbolo, cli, art("10:00:00"))
    empresas.agregar(base, "acc1", "KO", cli, art("10:00:00"))
    _maximo(base, 6)
    with pytest.raises(ValueError, match="hasta 6"):
        empresas.agregar(base, "acc1", "BMA", cli, art("10:00:00"))
    empresas.archivar(base, "acc1", "AAPL")
    store.initialize(base)  # al reiniciar Broker, la archivada no vuelve
    assert lista() == ["EDN", "GGAL", "YPFD", "PAMP", "KO"]
    with base.connect() as c:
        assert not mercado.falta_historia(c, ["KO"], date(2026, 12, 22)) and c.scalar(sa.select(watchlist.c.name).where(watchlist.c.symbol == "AAPL"))
    empresas.archivar(base, "acc1", "KO")
    empresas.agregar(base, "acc1", "AAPL", cli, art("10:00:00"))  # vuelve a seguirse
    assert lista() == ["EDN", "GGAL", "YPFD", "PAMP", "AAPL"]
    jornada_hasta(iol, base, "10:41:05")
    with base.begin() as c:
        run = jornada.rueda(c, "acc1")
        c.execute(sim_orders.insert().values(run_id=run["id"], account_id="acc1", symbol="GGAL", side="COMPRA", kind="PROGRAMADA", limit_price=1,
                  qty=1, filled_qty=0, reserved=1, state="PENDIENTE", created_stamp=f"{DIA} 10:40", created_index=2, processed_index=2))
    # decisión 159: lo que se tiene en IOL frena; una propuesta de Broker, de esta cuenta o de otra, no: se sigue hasta que se cierre
    iol.posiciones, iol.operaciones = [posicion(3, 100)], [operacion(7, "Compra", 3, 100, "10:20:00")]
    cuentas.sincronizar(base, "acc1", art("10:42:00"))
    with pytest.raises(ValueError, match="Tenés GGAL en IOL"):
        empresas.archivar(base, "acc1", "GGAL")
    iol.posiciones, iol.operaciones = [], []
    cuentas.sincronizar(base, "acc1", art("10:44:00"))
    empresas.archivar(base, "acc1", "GGAL")
    assert "GGAL" not in lista()
    with base.connect() as c:
        assert "GGAL" in mercado.con_precio(c)
        assert "GGAL" not in [a["symbol"] for a in mercado.snapshot(c, f"{DIA} 10:40", "acc1")["assets"]]
    assert jornada_hasta(iol, base, "10:51:05", desde="10:45:05") == [f"{DIA} 10:50"]
    with base.connect() as c:
        vista = c.scalar(sa.select(sim_cuts.c.data).where(sim_cuts.c.stamp == f"{DIA} 10:50"))
    assert [a["symbol"] for a in vista["assets"] if a.get("archived")] == ["GGAL"]
    with base.begin() as c:  # cerrada la propuesta, no se le pide más el precio a IOL
        c.execute(sim_orders.update().where(sim_orders.c.symbol == "GGAL").values(state="VENCIDA"))
        assert "GGAL" not in mercado.con_precio(c)


def test_cada_cuenta_sigue_sus_empresas(base, iol, monkeypatch):
    """Decisión 168: lo que agrega o archiva una cuenta no toca la lista, los cortes ni la comparación de la otra."""
    for cuenta in ("acc1", "acc2"):
        cuentas.conectar(base, cuenta, "usuario", CLAVE, art("10:00:00"))
    with base.connect() as c:
        cli = cuentas.cliente(cuentas.fila(c, "acc1"))
    empresas.agregar(base, "acc1", "BMA", cli, art("10:00:00"))
    empresas.archivar(base, "acc1", "AAPL")
    empresas.archivar(base, "acc2", "EDN")

    def lista(cuenta):
        with base.connect() as c:
            visto = empresas.publico(c, cuenta, {})
        return [x["symbol"] for x in visto["items"]], [x["symbol"] for x in visto["archived"]]
    suyas = {"acc1": (["EDN", "GGAL", "YPFD", "PAMP", "BMA"], ["AAPL"]), "acc2": (["GGAL", "YPFD", "PAMP", "AAPL"], ["EDN"])}
    assert {a: lista(a) for a in suyas} == suyas
    store.initialize(base)  # reiniciar Broker no las cambia
    assert {a: lista(a) for a in suyas} == suyas
    jornada_hasta(iol, base, "10:52:05", ("acc1", "acc2"))
    vivas = {}
    while comparadas.una_vuelta(base, vivas):
        pass
    with base.connect() as c:
        assert sorted(mercado.con_precio(c)) == ["AAPL", "BMA", "EDN", "GGAL", "PAMP", "YPFD"]  # a IOL se le pide cada una una sola vez
        assert c.scalar(sa.select(sa.func.count()).select_from(market_ticks)) == 23 * 6
        for cuenta, (siguen, _) in suyas.items():
            run = jornada.rueda(c, cuenta)
            vista = c.scalar(sa.select(sim_cuts.c.data).where(sim_cuts.c.run_id == run["id"], sim_cuts.c.stamp == f"{DIA} 10:50"))
            assert [a["symbol"] for a in vista["assets"]] == siguen
            for fila in comparadas.resumen(c, run, DIA, "murphy"):
                assert set(fila["companies"]) == set(siguen) and fila["stamp"][-5:] == "10:50"
    assert repaso.pendientes(base, art("18:10:05")) == DIA
    with base.connect() as c:
        assert all(repaso.leer(c, a, DIA)["dia"] == DIA for a in suyas)
    # la que no es dueña trae sus propios favoritos, y con la lista llena no se le habla de un parámetro que no ve
    monkeypatch.setattr(news, "is_admin", lambda c, a: a == "acc1")
    iol.listas = [{"id": 1, "name": "Mis favoritos", "items": [{"symbol": s, "market": "BCBA"} for s in ("EDN", "KO", "BMA")]}]
    _maximo(base, 5)
    empresas.usar_favoritos(base, "acc2", True)
    jornada.favoritos(base, art("11:00:00"))
    assert lista("acc2") == (["GGAL", "YPFD", "PAMP", "AAPL", "KO"], ["EDN"]) and lista("acc1") == suyas["acc1"]
    with base.connect() as c:
        assert empresas.publico(c, "acc2", {})["notice"].endswith("BMA. Archivá una para hacer lugar") and not empresas.publico(c, "acc1", {})["favorites"]


def test_bajar_el_maximo_no_archiva_ninguna(base, iol):
    """Decisión 151."""
    cuentas.conectar(base, "acc1", "usuario", CLAVE, art("10:00:00"))
    with base.connect() as c:
        cli = cuentas.cliente(cuentas.fila(c, "acc1"))
        assert empresas.maximo(c) == 20
    with pytest.raises(PermissionError):
        settings.save(base, "acc1", "iol.empresas_maximo", 30, lambda *_: False)
    _maximo(base, 3)
    with base.connect() as c:
        visto = empresas.publico(c, "acc1", settings.values(c, "acc1"))
    assert len(visto["items"]) == 5 and visto["max"] == 3
    empresas.archivar(base, "acc1", "AAPL")
    with pytest.raises(ValueError, match="hasta 3"):  # 4 de 3: todavía no hay lugar
        empresas.agregar(base, "acc1", "BMA", cli, art("10:00:00"))
    _maximo(base, 5)
    empresas.agregar(base, "acc1", "BMA", cli, art("10:00:00"))


def test_seguir_los_favoritos_de_iol_es_opcional(base, iol, monkeypatch):
    """Decisión 146."""
    cuentas.conectar(base, "acc1", "usuario", CLAVE, art("10:00:00"))
    iol.listas = [{"id": 1, "name": "Mis favoritos", "items": [{"symbol": s, "market": m} for s, m in (("AL30", "BCBA"), ("GGAL", "BCBA"), ("BMA", "BCBA"), ("TSLA", "NASDAQ"))]},
                  {"id": 2, "name": "Otra", "items": [{"symbol": "BMA", "market": "BCBA"}, {"symbol": "KO", "market": "BCBA"}]}]
    monkeypatch.setattr(news, "is_admin", lambda *_: True)

    def ver():
        with base.connect() as c:
            return empresas.publico(c, "acc1", settings.values(c, "acc1"))
    jornada.favoritos(base, art("10:00:00"))
    assert len(ver()["items"]) == 5 and not ver()["favorites"]  # apagada de entrada
    _maximo(base, 6)
    empresas.usar_favoritos(base, "acc1", True)
    jornada.favoritos(base, art("10:01:00"))
    assert [x["symbol"] for x in ver()["items"]][5:] == ["BMA"] and ver()["notice"] == "Broker sigue hasta 6 empresas y ya están completas. Quedaron sin seguir: KO. Archivá una o subí el máximo en Parámetros"  # ni el bono ni el de Nueva York
    _maximo(base, 10)
    empresas.archivar(base, "acc1", "BMA")
    antes = len(iol.pedidos)
    jornada.favoritos(base, art("10:05:00"))
    assert len(iol.pedidos) == antes  # no pasaron diez minutos
    jornada.favoritos(base, art("10:12:00"))
    assert [x["symbol"] for x in ver()["items"]][5:] == ["KO"] and ver()["notice"] == ""  # la archivada no vuelve sola
    iol.listas = []
    jornada.favoritos(base, art("10:23:00"))
    assert "KO" in [x["symbol"] for x in ver()["items"]]  # dejar de ser favorita no la archiva
    iol.listas = "otra cosa"
    jornada.favoritos(base, art("10:34:00"))
    assert "formato inesperado" in ver()["notice"]


def test_si_iol_pide_esperar_se_guarda_lo_leido_y_se_avisa(base, iol, monkeypatch):
    """Decisión 148: el límite de consultas no deja huecos callados."""
    cuentas.conectar(base, "acc1", "usuario", CLAVE, art("10:00:00"))
    iol.ahora = art("10:31:05")
    assert jornada.recolectar(base, iol.ahora) == 0
    original, cotizaciones = iol.get, []

    def limitado(url, params=None, **k):
        if url.endswith("/quote"):
            cotizaciones.append(url.split("/")[-2])
            if len(cotizaciones) > 3:
                return Respuesta(codigo=429)
        return original(url, params, **k)
    monkeypatch.setattr(iol, "get", limitado)
    iol.ahora = art("10:32:05")
    assert jornada.recolectar(base, iol.ahora) == 120
    sin_precio = [s for s in ("EDN", "GGAL", "YPFD", "PAMP", "AAPL") if s not in cotizaciones[:3]]
    with base.connect() as c:
        e = jornada.estado(c, "acc1", iol.ahora)
        assert e["phase"] == "error" and "esperar" in e["text"] and all(s in e["text"] for s in sin_precio)
        assert c.scalar(sa.select(sa.func.count()).select_from(store.central_log).where(store.central_log.c.code == "IOL_LIMITE")) == 1
    cotizaciones.clear()
    iol.ahora = art("10:34:05")
    jornada.recolectar(base, iol.ahora)
    assert set(cotizaciones[:2]) == set(sin_precio)  # la vuelta siguiente empieza por las que faltaron


def test_en_real_las_propuestas_usan_el_saldo_de_iol(base, iol):
    """Decisión 149: ni el capital de Parámetros ni la plata ya comprometida en otras propuestas."""
    iol.ars = {"available": {"t0": 50_000}}
    cuentas.conectar(base, "acc1", "usuario", CLAVE, art("10:00:00"))
    jornada_hasta(iol, base, "10:41:05")
    with base.begin() as c:
        run = jornada.rueda(c, "acc1")
        config = simulado.con_saldo_real(settings.values(c, "acc1"), c.scalar(sa.select(sim_cuts.c.data).where(sim_cuts.c.stamp == f"{DIA} 10:40")))
        assert simulado.saldo(c, run["id"], config)[2] == 5_000_000
        c.execute(sim_orders.insert().values(run_id=run["id"], account_id="acc1", symbol="GGAL", side="COMPRA", kind="PROGRAMADA", limit_price=1,
                  qty=1, filled_qty=0, reserved=1_000_000, state="PENDIENTE", created_stamp=f"{DIA} 10:40", created_index=2, processed_index=2))
        c.execute(store.sim_lots.insert().values(run_id=run["id"], symbol="EDN", qty=1, qty_remaining=1, cost_remaining=1_500_000, state="ABIERTO",
                  order_id=1, opened_stamp=f"{DIA} 10:40"))
        assert simulado.saldo(c, run["id"], config) == (3_500_000, 1_000_000, 2_500_000)
        assert simulado.saldo(c, run["id"], {**config, simulado.SALDO_REAL: 100})[2] == 0  # nunca negativo
        assert repaso.saldo_en(repaso.saldos_de_iol(c, "acc1"), f"{DIA} 10:30") == 5_000_000
        c.execute(store.sim_lots.delete())
        c.execute(sim_orders.delete())
    # el saldo que cambia en IOL rige en el corte siguiente; si IOL no lo da, el último conocido
    iol.ars = {"available": {"t0": 80_000}}
    jornada_hasta(iol, base, "10:51:05", desde="10:42:05")
    iol.ars = None
    jornada_hasta(iol, base, "11:01:05", desde="10:52:05")
    with base.connect() as c:
        vistos = [s for _, s in repaso.saldos_de_iol(c, "acc1")]
    assert vistos[-2:] == [8_000_000, 8_000_000]


def test_sin_saldo_de_iol_no_se_proponen_compras(base, iol):
    iol.ars = None
    cuentas.conectar(base, "acc1", "usuario", CLAVE, art("10:00:00"))
    jornada_hasta(iol, base, "10:41:05")
    with base.connect() as c:
        vista = c.scalar(sa.select(sim_cuts.c.data).where(sim_cuts.c.stamp == f"{DIA} 10:40"))
    assert vista["available"] == 0 and any("no se proponen compras" in a for a in vista["alerts"])


# --- lo propuesto que el titular hace a mano (decisión 150) -------------------------------------------
def _propuesta(base, simbolo="GGAL", **cambios):
    with base.begin() as c:
        run = jornada.rueda(c, "acc1")
        return c.execute(sim_orders.insert().values(**{
            "run_id": run["id"], "account_id": "acc1", "symbol": simbolo, "side": "COMPRA", "kind": "PROGRAMADA", "limit_price": 1, "qty": 1, "filled_qty": 0,
            "reserved": 600_000, "state": "PENDIENTE", "created_stamp": f"{DIA} 10:40", "created_index": 2, "processed_index": 2, **cambios})).inserted_primary_key[0]


def _corte(base, hora):
    with base.connect() as c:
        return c.scalar(sa.select(sim_cuts.c.data).where(sim_cuts.c.stamp == f"{DIA} {hora}"))


def _sin_propuestas_nuevas(monkeypatch):
    monkeypatch.setattr("backend.cycle.se_puede_operar", lambda *_: False)


def test_comprar_a_mano_lo_propuesto_no_descuenta_dos_veces(base, iol, monkeypatch):
    _sin_propuestas_nuevas(monkeypatch)
    iol.ars = {"available": {"t0": 50_000}}
    cuentas.conectar(base, "acc1", "usuario", CLAVE, art("10:00:00"))
    jornada_hasta(iol, base, "10:41:05")
    orden = _propuesta(base, stop_price=490_000, target_price=530_000, play="E5")
    # compra 3 (más de lo propuesto) antes de que llegue al precio: queda un lote a su precio real; IOL ya descontó la plata
    iol.operaciones, iol.posiciones, iol.ars = [operacion(1, "Compra", 3, 5000, "10:44:00")], [posicion(3, 5000)], {"available": {"t0": 35_000}}
    jornada_hasta(iol, base, "10:51:05", desde="10:42:05")
    vista = _corte(base, "10:50")
    compra = next(o for o in vista["orders"] if o["side"] == "Compra")
    assert (compra["state"], compra["iol"]) == ("EJECUTADA", {"qty": 1, "price": 500_000, "at": "10:44"})
    lote = next(a for a in vista["assets"] if a["symbol"] == "GGAL")["lots"][0]
    assert lote["price"] == 500_000 and lote["iol"]
    assert vista["available"] == 3_500_000 and vista["iol_cash_free"] == 3_500_000 + lote["cost"]
    with base.connect() as c:
        # decisión 254: las 2 que compró de más siguen siendo suyas, pero la ganancia mínima se mide sobre las 3
        config = simulado.con_saldo_real(settings.values(c, "acc1"), vista)
        propio = simulado.cartera(c, jornada.rueda(c, "acc1")["id"], "GGAL", config, True)["lotes"][0]
        assert propio["cantidad"] == 1 and propio["de_mas"]["cantidad"] == 2 and abs(propio["de_mas"]["costo"] - 2 * propio["costo"]) <= 2
        salidas = enlaces.salidas(c, jornada.rueda(c, "acc1"))
        assert salidas["IOL-1"]["stop"] == 490_000 and repaso.saldos_de_iol(c, "acc1")[-1][1] == vista["iol_cash_free"]
    jornada_hasta(iol, base, "11:01:05", desde="10:52:05")  # leerla otra vez no la duplica
    assert len(_corte(base, "11:00")["orders"]) == 1 and _corte(base, "11:00")["available"] == 3_500_000
    # vende todo a mano: se cierra también acá, al precio de IOL
    iol.operaciones.append(operacion(2, "Venta", 3, 5200, "11:04:00"))
    iol.posiciones, iol.ars = [], {"available": {"t0": 50_500}}
    jornada_hasta(iol, base, "11:21:05", desde="11:02:05")
    vista = _corte(base, "11:20")
    venta = [o for o in vista["orders"] if o["side"] == "Venta"]
    assert len(venta) == 1 and venta[0]["iol"] and venta[0]["fills"][0]["price"] == 520_000 and venta[0]["reason"] == "La vendiste a mano en IOL."
    assert vista["available"] == 5_050_000 and not any(a["lots"] for a in vista["assets"])
    with base.connect() as c:
        assert c.scalar(sa.select(sim_orders.c.state).where(sim_orders.c.id == orden)) == "EJECUTADA"
        archivo = json.dumps(repaso.archivo(c, "acc1", jornada.rueda(c, "acc1"), DIA)["ordenes_simuladas"])
        # «Copiar»: tampoco al día siguiente, cuando lo abierto antes se nombra
        copia = porcion.texto(c, "acc1", jornada.rueda(c, "acc1"), DIA, venta[0]["symbol"], strategies.label(strategies.active(c, "acc1"))[0], real=True)
    assert '"iol"' not in archivo and "a mano" not in archivo and "520000" not in archivo and "500000" not in archivo
    assert "PROPUESTAS DE HOY" in copia and "a mano" not in copia and " a 5.200" not in copia and "Venta" not in copia.split("PROPUESTAS DE HOY")[1]


def test_que_compras_a_mano_no_cumplen_una_propuesta(base, iol, monkeypatch):
    _sin_propuestas_nuevas(monkeypatch)
    cuentas.conectar(base, "acc1", "usuario", CLAVE, art("10:00:00"))
    jornada_hasta(iol, base, "10:41:05")
    _propuesta(base)
    _propuesta(base, "PAMP", state="CANCELADA", reserved=0)
    iol.operaciones = [operacion(1, "Compra", 1, 5000, "10:35:00"), operacion(2, "Compra", 1, 5000, "10:45:00", "EDN"),  # anterior; otra empresa
                       operacion(3, "Compra", 1, 3000, "10:45:00", "PAMP")]  # la propuesta ya no seguía
    iol.posiciones = [posicion(1, 5000), posicion(1, 5000, "EDN"), posicion(1, 3000, "PAMP")]
    jornada_hasta(iol, base, "10:51:05", desde="10:42:05")
    assert not any(o.get("iol") for o in _corte(base, "10:50")["orders"]) and _corte(base, "10:50")["reserved"] == 600_000


def test_la_plata_de_una_compra_que_espera_en_iol_no_se_aparta_dos_veces(base, iol, monkeypatch):
    _sin_propuestas_nuevas(monkeypatch)
    cuentas.conectar(base, "acc1", "usuario", CLAVE, art("10:00:00"))
    jornada_hasta(iol, base, "10:41:05")
    _propuesta(base)
    iol.operaciones = [{**operacion(9, "purchase", None, None, "10:44:00"), "status": "pending", "order": {"qty": 1, "price": 5900}}]
    iol.ars = {"available": {"t0": 94_000}}
    jornada_hasta(iol, base, "10:51:05", desde="10:42:05")
    assert (_corte(base, "10:50")["reserved"], _corte(base, "10:50")["available"]) == (0, 9_400_000)


# --- API ---------------------------------------------------------------------------------------------
def test_api_por_cuenta(api, db, iol, monkeypatch, tmp_path):
    from test_broker import login
    monkeypatch.delenv("BROKER_SECRETS_KEY", raising=False)
    monkeypatch.setattr(news, "KEY_FILE", tmp_path / "llave")
    login(api)
    assert api.get("/api/status").json()["real"]["connected"] is False
    assert api.post("/api/iol/pause", json={"paused": True}).status_code == 409
    mala = api.post("/api/iol/connect", json={"user": "usuario", "password": "mala"})
    assert mala.status_code == 400 and "mala" not in mala.text
    r = api.post("/api/iol/connect", json={"user": "usuario", "password": CLAVE})
    assert r.status_code == 200 and r.json()["connected"] and CLAVE not in r.text and r.json()["user"] == "usuario"
    assert api.get("/api/iol/export").status_code == 404
    cuenta = api.headers["X-Broker-Account"]
    jornada_hasta(iol, db, "10:31:05", (cuenta,))
    real = api.get("/api/status").json()["real"]
    assert real["stamps"] == [f"{DIA} 10:30"] and real["strategy"] == "murphy"
    corte = api.get("/api/cut", params={"stamp": real["stamps"][0], "runId": real["runId"]}).json()
    assert corte["strategy"] == "murphy" and corte["holdings"] == [] and len(corte["assets"]) == 5
    assert api.get("/api/iol/review").json()["live"]["cortes"] == 1 and "broker-jornada-" in api.get("/api/iol/export").headers["content-disposition"]
    assert [x["symbol"] for x in api.post("/api/companies/add", json={"symbol": "BMA"}).json()["items"]][-1] == "BMA"
    archivo = api.post("/api/companies/archive", json={"symbol": "BMA"}).json()
    assert archivo["archived"] == [{"symbol": "BMA", "name": "Empresa BMA"}] and "BMA" not in str(archivo["items"])
    api.headers["X-Broker-Account"] = "otra"
    assert api.get("/api/iol").status_code == 409


def test_una_base_vieja_se_actualiza(db):
    with db.begin() as c:
        c.execute(sa.text("ALTER TABLE broker_sim_runs DROP COLUMN source"))
    store.initialize(db)
    with db.connect() as c:
        assert "source" in {x["name"] for x in sa.inspect(c).get_columns("broker_sim_runs")}
