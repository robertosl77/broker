"""Frecuencia de los cortes configurable (decisión 185)."""

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest
import sqlalchemy as sa

from backend import cycle, ritmo, settings, simulation, store, strategies
from backend.iol import comparadas, jornada

ZONE = ZoneInfo("America/Argentina/Buenos_Aires")
DIA = datetime(2026, 12, 18).date()


@pytest.fixture
def acc(db):
    store.initialize(db)
    with db.begin() as c:
        c.execute(store.accounts.insert().values(id="acc1", google_sub="acc1", email="a@example.test"))
    return "acc1"


def poner(db, acc, minutos):
    settings.save(db, acc, ritmo.CLAVE, minutos, lambda *_: True)


def horas(db, run):
    with db.connect() as c:
        return [s[11:] for s in c.scalars(sa.select(store.sim_cuts.c.stamp).where(store.sim_cuts.c.run_id == run["id"]).order_by(store.sim_cuts.c.stamp))]


def test_empieza_en_10_y_solo_admite_las_opciones(db, acc):
    with db.connect() as c:
        assert ritmo.cada(c, acc) == 10
    for malo in (0, 3, 7, 45, "15", True):
        with pytest.raises(ValueError):
            poner(db, acc, malo)
    poner(db, acc, 15)
    with db.connect() as c:
        assert ritmo.cada(c, acc) == 15


def test_se_cuenta_desde_la_apertura_y_el_cierre_siempre_esta():
    assert [ritmo.corte(m, 10) for m in (630, 639, 640, 1079, 1080, 1100)] == [630, 630, 640, 1070, 1080, 1080]
    assert ritmo.corte(691, 20) == 690 and ritmo.siguiente(691, 60) == 750
    assert ritmo.siguiente(1050, 60) == 1080  # 17:30: el que sigue es el del cierre
    for f in (5, 10, 15, 20, 30, 60):
        dia = comparadas.cortes("2026-12-18", f)
        assert dia[0].endswith("10:30") and dia[-1].endswith("18:00") and len(dia) == len(set(dia))


@pytest.mark.parametrize("frecuencia", [5, 15, 60])
@pytest.mark.parametrize("velocidad", [1, 600])
def test_un_dia_simulado_hace_todos_los_cortes(db, acc, frecuencia, velocidad):
    poner(db, acc, frecuencia)
    settings.save(db, acc, "nivel4.espera_apertura_min", 450, lambda *_: True)  # sin decidir: acá se mira solo la hora
    real = datetime(2026, 12, 18, 10, 30, tzinfo=ZONE)
    with db.begin() as c:
        run = simulation.start(c, acc, time(10, 30), real, day=DIA, speed=velocidad, one_day=True)
    paso = timedelta(minutes=5) / velocidad if velocidad == 1 else timedelta(seconds=3)
    for n in range(1, 95 if velocidad == 1 else 18):
        with db.begin() as c:
            simulation.advance(c, simulation.active_run(c, acc), real + paso * n)
    assert horas(db, run) == [s[11:] for s in comparadas.cortes("2026-12-18", frecuencia)]


def test_con_ia_acelerada_el_reloj_espera_el_corte_que_sigue(db, acc):
    poner(db, acc, 60)
    settings.save(db, acc, "nivel2.interprete", "ollama", lambda *_: True)
    with db.begin() as c:
        run = simulation.start(c, acc, time(10, 30), datetime(2026, 12, 18, 10, 30, tzinfo=ZONE), day=DIA, speed=600)
        for hecho, sigue in (("10:30", "11:40"), ("17:30", "18:00")):  # decisión 217: con Ollama y 20 empresas no baja de 70 minutos
            c.execute(store.sim_cuts.delete())
            c.execute(store.sim_cuts.insert().values(run_id=run["id"], stamp=f"2026-12-18 {hecho}", data={}))
            assert simulation.espera_de_ia(c, run).strftime("%H:%M") == sigue


def test_en_real_el_corte_vigente_sigue_la_frecuencia():
    a_las = datetime(2026, 12, 18, 11, 17, tzinfo=ZONE)
    assert [jornada.corte_vigente(a_las, f)[11:] for f in (5, 10, 15, 60)] == ["11:15", "11:10", "11:15", "10:30"]
    assert jornada.corte_vigente(a_las.replace(hour=18, minute=30), 60)[11:] == "18:00"


@pytest.mark.parametrize(("frecuencia", "anterior", "barras"), [(5, "11:25", []), (10, "11:20", [11]), (30, "11:00", [7, 8, 9, 10, 11]), (30, "11:20", [11])])
def test_el_stop_se_mira_en_todas_las_barras_del_medio(db, acc, monkeypatch, frecuencia, anterior, barras):
    poner(db, acc, frecuencia)
    vistas = []
    monkeypatch.setattr(cycle, "_stops_en", lambda c, acc, stamp, m, *_: vistas.append((m - 630) // 5))
    monkeypatch.setattr(cycle.salidas, "parametros", lambda _: {"salida_en_stop": True})
    with db.begin() as c:
        c.execute(store.sim_runs.insert().values(id="r", account_id=acc, real_anchor=0, virtual_anchor=0))
        c.execute(store.sim_cuts.insert().values(run_id="r", stamp=f"2026-12-18 {anterior}", data={}))
        cycle.vigilar_stops(c, acc, "2026-12-18 11:30", [], {}, {}, "simulacion", "r")
    assert vistas == barras


def test_avisa_cuando_las_empresas_no_entran_en_el_corte(db, acc):
    with db.connect() as c:
        base = settings.values(c)
    assert not ritmo.no_alcanza(base, 50)
    base[ritmo.CLAVE] = 10
    assert not ritmo.no_alcanza({**base, "nivel2.interprete": "ollama"}, 3)
    assert ritmo.no_alcanza({**base, "nivel2.interprete": "ollama"}, 5)
    assert ritmo.no_alcanza({**base, "nivel2.interprete": "ollama_express", ritmo.CLAVE: 5}, 24)


def test_ritmo_efectivo_respeta_datos_y_capacidad():
    base = {ritmo.CLAVE: 5, "nivel4.frecuencia_datos_iol": "10", "iol.empresas_maximo": 20,
            "nivel2.interprete": "mecanico", "nivel3.proponente": "mecanico"}
    assert ritmo.efectiva(base) == 10
    assert ritmo.efectiva({**base, "nivel4.frecuencia_datos_iol": "online"}) == 5
    assert ritmo.efectiva({**base, "nivel2.interprete": "ollama", "nivel4.frecuencia_datos_iol": "online"}) >= 70


def test_vigilancia_no_anticipa_corte_ni_repite_barra():
    from datetime import datetime
    from backend.iol.jornada import _barra_vigilable
    now = datetime.fromisoformat("2026-12-18T11:18:00-03:00")
    anterior = "2026-12-18 11:00"
    assert _barra_vigilable(now, anterior, None, 10) == "2026-12-18 11:05"
    assert _barra_vigilable(now, anterior, "2026-12-18 11:05", 10) is None
    assert _barra_vigilable(now, anterior, "2026-12-18 11:05", 30) == "2026-12-18 11:10"
    assert _barra_vigilable(now, "2026-12-17 11:00", None, 10) is None


# --- decisión 261: cada autor trae su frecuencia y ninguna capa va más rápido que los precios -----------
MECANICO = {ritmo.CLAVE: 10, ritmo.CLAVE_ORDENES: 5, "nivel4.frecuencia_datos_iol": "online", "iol.empresas_maximo": 20,
            "nivel2.interprete": "mecanico", "nivel3.proponente": "mecanico"}


@pytest.mark.parametrize(("datos", "decidir", "cumplir", "da"), [
    ("online", 1, 1, (1, 1)), ("online", 2, 1, (2, 1)), ("1", 2, 1, (2, 1)), ("5", 2, 1, (5, 5)), ("5", 1, 1, (5, 5)),
    ("10", 2, 1, (10, 10)), ("10", 15, 5, (20, 10)), ("online", 10, 5, (10, 5)), ("online", 1, 5, (1, 1))])
def test_ninguna_capa_va_mas_rapido_que_los_precios(datos, decidir, cumplir, da):
    config = {**MECANICO, "nivel4.frecuencia_datos_iol": datos, ritmo.CLAVE: decidir, ritmo.CLAVE_ORDENES: cumplir}
    assert (ritmo.efectiva(config), ritmo.ordenes(config)) == da
    assert ritmo.simulada(config) == max(5, da[0])
    assert (ritmo.motivo(config, ritmo.CLAVE) is None) == (da[0] == decidir)


def elegir(db, acc, autor):
    strategies.activate(db, acc, autor, next(p["id"] for s in strategies.available() if s["id"] == autor for p in s["plazos"] if p["disponible"]))


def en_pantalla(db, acc):
    """Lo que muestran las dos tarjetas de Parámetros y la de la estrategia."""
    with db.connect() as c:
        filas, activa = {x["key"]: x for x in settings.state(c, acc, True)}, strategies.state(c, acc)["active"]
        rige = ritmo.de(c, acc)
    vistas = filas[ritmo.CLAVE]["value"], filas[ritmo.CLAVE_ORDENES]["value"]
    assert vistas == (activa["decide"], activa["fulfil"]) == (ritmo.efectiva(rige), ritmo.ordenes(rige))
    return vistas


@pytest.mark.parametrize(("autor", "da"), [("elder", (2, 1)), ("aziz", (1, 1)), ("murphy", (10, 10)), ("connors", (5, 5)), ("roberto_ia", (5, 5))])
def test_al_elegir_el_autor_cambian_los_valores_de_parametros(db, acc, autor, da):
    """Decisión 265: no se avisa la frecuencia, se cambia. Aunque quede guardado un valor general de antes."""
    with db.begin() as c:
        c.execute(store.settings.insert().values(key=ritmo.CLAVE, value=20, updated_at=0, updated_by=acc))
    elegir(db, acc, "elder" if autor != "elder" else "aziz")
    elegir(db, acc, autor)
    assert en_pantalla(db, acc) == da
    with db.connect() as c:
        assert ritmo.cada_simulada(c, acc) == max(5, da[0])
        assert ritmo.cada(c, "otra") == 10  # cada cuenta, la de su autor


def test_lo_cambiado_a_mano_vale_hasta_elegir_otro_autor(db, acc):
    elegir(db, acc, "aziz")
    poner(db, acc, 15)
    assert en_pantalla(db, acc) == (15, 1)
    with db.connect() as c:
        assert ritmo.cada(c, "otra") == 10  # es de esa cuenta
        assert ritmo.cada_simulada(c, None, strategies.load("aziz")) == 5  # al comparar, la del autor
    elegir(db, acc, "elder")
    assert en_pantalla(db, acc) == (2, 1)
    with pytest.raises(PermissionError):
        settings.save(db, acc, ritmo.CLAVE, 10, lambda *_: False)


def test_los_datos_lentos_frenan_tambien_al_autor(db, acc):
    strategies.activate(db, acc, "elder")
    settings.save(db, acc, "nivel4.frecuencia_datos_iol", "5", lambda *_: True)
    with db.connect() as c:
        fila = next(x for x in settings.state(c, acc, True) if x["key"] == ritmo.CLAVE)
    assert fila["effective"] == 5 and "Los precios llegan cada 5 minutos" in fila["reason"]


def test_al_comparar_cada_autor_va_con_la_suya():
    hechos = comparadas.por_autor("2026-12-18", {"elder": 5, "murphy": 10})
    assert hechos[:4] == [("elder", "2026-12-18 10:30"), ("murphy", "2026-12-18 10:30"), ("elder", "2026-12-18 10:35"), ("elder", "2026-12-18 10:40")]
    assert [i for i, s in hechos if s.endswith("18:00")] == ["elder", "murphy"]
