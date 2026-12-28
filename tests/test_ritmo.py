"""Frecuencia de los cortes configurable (decisión 185)."""

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

import pytest
import sqlalchemy as sa

from backend import cycle, ritmo, settings, simulation, store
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
        assert ritmo.cada(c) == 10
    for malo in (0, 7, 1, 45, "15", True):
        with pytest.raises(ValueError):
            poner(db, acc, malo)
    poner(db, acc, 15)
    with db.connect() as c:
        assert ritmo.cada(c) == 15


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
    monkeypatch.setattr(cycle, "_stops_en", lambda c, acc, stamp, barra, *_: vistas.append(barra))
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
