"""Decisión 270: Real trabaja en su línea de tiempo, una simulación entre play y el final, y fuera de eso Broker descansa."""

import threading
import time
from datetime import datetime, timedelta

import pytest
import sqlalchemy as sa
from test_broker import login
from test_simulacion_igual import (  # noqa: F401
    INICIO,
    api,
    avanzar,
    comparar,
    db,
    simular,
)

from backend import (
    expertos_sim,
    historial,
    news,
    news_free,
    reposo,
    settings,
    simulation,
    worker,
)
from backend.iol import comparadas, jornada, repaso
from backend.store import (
    account_reviews,
    calibration_requests,
    history_imports,
    iol_accounts,
    market_ticks,
    sim_cuts,
    sim_runs,
    sim_strategy_cuts,
    state,
)

NOCHE = datetime(2026, 12, 29, 23, 0, tzinfo=simulation.ZONE)  # martes
HOY, AYER = "2026-12-29", "2026-12-28"


@pytest.fixture(autouse=True)
def despierto(monkeypatch):
    monkeypatch.setattr(reposo, "INICIADO", NOCHE - timedelta(days=5))  # Broker abierto desde hace días
    reposo.DESPIERTO.set()
    yield
    reposo.DESPIERTO.set()


def a_las(hora, dia=HOY):
    return datetime.strptime(f"{dia} {hora}", "%Y-%m-%d %H:%M").replace(tzinfo=simulation.ZONE)


def conectar(db, *dias, cuenta="a"):  # noqa: F811
    """Esa cuenta conectada a IOL, con precios guardados de esos días."""
    with db.begin() as c:
        c.execute(iol_accounts.insert().values(account_id=cuenta, secret="x", paused=False, status="ok", detail="", revision=0))
        for d in dias:
            c.execute(market_ticks.insert().values(symbol="GGAL", day=d, second=11 * 3600, price=100, volume=1))


def pausar(db, si=True):  # noqa: F811
    with db.begin() as c:
        c.execute(state.update().values(paused=si))


def circulo(db, now):  # noqa: F811
    with db.connect() as c:
        return next(p for p in jornada.agenda(c, "a", now, {}) if p.get("key") == "calibration")


# --- cuándo trabaja --------------------------------------------------------------------------------------
@pytest.mark.parametrize("hora, dia, trabaja", [("07:59", HOY, False), ("08:00", HOY, True), ("14:00", HOY, True), ("18:29", HOY, True),
                                                ("18:30", HOY, False), ("23:00", HOY, False), ("12:00", "2026-12-27", False)])
def test_real_trabaja_de_las_8_a_la_calibracion_de_un_dia_de_bolsa(db, hora, dia, trabaja):  # noqa: F811
    pausar(db)
    with db.connect() as c:
        assert reposo.real(c, a_las(hora, dia)) is trabaja and reposo.hay_que_hacer(c, a_las(hora, dia)) is trabaja
        for run in (None, "x"):
            assert reposo.trabajando(c, a_las(hora, dia), "a", "real", run) is trabaja
            assert not reposo.trabajando(c, a_las(hora, dia), "a", "simulation", run)


def test_el_primer_paso_de_la_linea_de_tiempo_es_el_que_despierta():
    assert reposo.DESPIERTA == min(horas[0] for _, horas in news_free.FUENTES.values())
    assert reposo.CALIBRACION == simulation.CALIBRATION


def test_un_feriado_se_descansa_y_sin_respuesta_de_iol_no(db):  # noqa: F811
    conectar(db)
    with db.begin() as c:
        assert reposo.real(c, a_las("10:44")) and not reposo.real(c, a_las("10:45"))
        c.execute(iol_accounts.update().values(status="RED"))
        assert reposo.real(c, a_las("10:45"))
        c.execute(iol_accounts.update().values(status="ok"))
        c.execute(market_ticks.insert().values(symbol="GGAL", day=HOY, second=40000, price=100, volume=1))
        assert reposo.real(c, a_las("10:45"))  # abrió tarde


def test_la_simulacion_trabaja_entre_play_y_pausa_y_real_sigue_aparte(db):  # noqa: F811
    with db.begin() as c:
        assert not reposo.hay_que_hacer(c, NOCHE)  # sin iniciar ninguna
        simulation.start(c, "a", NOCHE.time(), NOCHE)
        assert reposo.hay_que_hacer(c, NOCHE) and reposo.trabajando(c, NOCHE, "a", "simulation")
        assert not reposo.trabajando(c, NOCHE, "a", "real") and not reposo.trabajando(c, NOCHE, "otra", "simulation")
        c.execute(state.update().values(paused=True))
        assert not reposo.hay_que_hacer(c, NOCHE) and not reposo.trabajando(c, NOCHE, "a", "simulation")
        assert reposo.hay_que_hacer(c, a_las("11:00"))  # Real sigue aunque se mire una simulación en pausa


def test_duerme_y_despierta_con_lo_que_se_pide(db):  # noqa: F811
    reposo.revisar(db, NOCHE)
    assert not reposo.DESPIERTO.is_set()
    with db.begin() as c:
        historial.pedir(c, "GGAL")
    reposo.revisar(db, NOCHE)
    assert reposo.DESPIERTO.is_set()
    with db.begin() as c:
        c.execute(history_imports.delete())
    reposo.revisar(db, NOCHE)
    assert not reposo.DESPIERTO.is_set()
    reposo.revisar(db, a_las("08:00", "2026-12-30"))
    assert reposo.DESPIERTO.is_set()


def test_si_no_se_puede_saber_queda_despierto(monkeypatch, db):  # noqa: F811
    reposo.DESPIERTO.clear()
    monkeypatch.setattr(reposo, "hay_que_hacer", lambda *_: 1 / 0)
    reposo.revisar(db, NOCHE)
    assert reposo.DESPIERTO.is_set()


def test_dormir_se_corta_al_despertar():
    reposo.DESPIERTO.clear()
    inicio = time.monotonic()
    threading.Timer(0.1, reposo.DESPIERTO.set).start()
    reposo.dormir(5)
    assert time.monotonic() - inicio < 3


def test_lo_que_falta_traer_no_espera_al_reposo(monkeypatch, db):  # noqa: F811
    """Con empresas por traer, el hilo sigue de a una aunque esté en reposo."""
    reposo.DESPIERTO.clear()
    hechas, listo = [], threading.Event()
    monkeypatch.setattr(historial, "PAUSA", 0.01)
    monkeypatch.setattr(historial, "pendientes", lambda *_: [] if len(hechas) == 3 else ["GGAL"])
    monkeypatch.setattr(historial, "una", lambda *_: hechas.append(1) or (len(hechas) == 3 and listo.set()) or True)
    historial.mirar(db)
    assert listo.wait(5)


def test_las_noticias_con_ia_van_con_la_linea_de_tiempo_o_con_la_simulacion(monkeypatch, db):  # noqa: F811
    def busca(now, gate=True):
        with db.connect() as c:
            return worker.busca_noticias(c, "a", now, gate)
    assert busca(a_las("08:00")) and not busca(NOCHE)
    with db.begin() as c:
        simulation.start(c, "a", NOCHE.time(), NOCHE)
        news.select_mode(c, "a", "simulation")
    assert busca(NOCHE)
    pausar(db)
    assert not busca(NOCHE)
    assert busca(NOCHE, gate=False)  # iniciada recién y sin poder andar: espera las del día anterior (I-040)
    monkeypatch.setattr(reposo, "INICIADO", NOCHE + timedelta(minutes=1))
    assert not busca(NOCHE, gate=False)  # quedó de antes: al abrir Broker no arranca nada


# --- la calibración de Real ------------------------------------------------------------------------------
@pytest.fixture
def comparaciones(monkeypatch):
    hechas = []
    monkeypatch.setattr(repaso, "comparar", lambda db, cuenta, dia, respiro=False: hechas.append((dia, respiro)) or {"dia": dia})  # noqa: F811
    return hechas


def test_la_calibracion_se_hace_sola_a_las_18_10_si_broker_estaba_abierto(db, comparaciones):  # noqa: F811
    conectar(db, AYER, HOY)
    assert repaso.pendientes(db, a_las("18:09")) is None and repaso.pendientes(db, NOCHE) is None  # la de ayer tampoco arranca sola
    assert repaso.pendientes(db, a_las("18:10")) == HOY and repaso.pendientes(db, a_las("18:11")) is None
    assert comparaciones == [(HOY, True)]
    assert circulo(db, a_las("18:12"))["status"] == "ok"


def test_la_calibracion_usa_lo_del_dia_y_espera_lo_que_falta(monkeypatch, db, comparaciones):  # noqa: F811
    """Decisión 282: solo recorre todo de nuevo si la comparación de la rueda no se va a completar."""
    conectar(db, HOY)
    autores, esperas = repaso.elegibles(), []
    with db.begin() as c:
        simulation.start(c, "a", NOCHE.time(), NOCHE)
        run = c.scalar(sa.select(sim_runs.c.id))
        c.execute(sim_cuts.delete())
        c.execute(iol_accounts.update().values(run_id=run))
        c.execute(sim_cuts.insert().values(run_id=run, stamp=f"{HOY} 18:00", data={}))

    def termina(ident):
        with db.begin() as c:
            c.execute(sim_strategy_cuts.insert().values(run_id=run, strategy_id=ident, stamp=f"{HOY} 18:00", data={"measure": {"estrategia": ident}}, made_at=0))
    for ident in autores[1:]:
        termina(ident)
    assert repaso.del_dia(db, "a", HOY) is None  # falta uno y nadie lo está haciendo
    monkeypatch.setattr(comparadas, "andando", lambda: True)
    monkeypatch.setattr(repaso, "sleep", lambda s: esperas.append(s) or (termina(autores[0]) if len(esperas) == 3 else None))
    assert repaso.pendientes(db, a_las("18:10")) == HOY and len(esperas) == 3 and not comparaciones
    with db.connect() as c:
        assert [f["estrategia"] for f in repaso.leer(c, "a", HOY)["estrategias"]] == list(autores)


def test_si_broker_se_abrio_despues_se_ofrece_y_no_arranca_sola(monkeypatch, db, comparaciones):  # noqa: F811
    conectar(db, HOY)
    monkeypatch.setattr(reposo, "INICIADO", a_las("18:15"))
    assert repaso.pendientes(db, a_las("18:16")) is None and not repaso.pedidas(db) and not comparaciones
    p = circulo(db, a_las("18:16"))
    assert (p["status"], p["note"], p["action"]) == ("warning", "Falta la del 29/12", True)


def test_una_calibracion_que_falla_no_insiste_y_se_ofrece(monkeypatch, db):  # noqa: F811
    conectar(db, HOY)
    monkeypatch.setattr(repaso, "comparar", lambda *a, **k: 1 / 0)
    intentadas = set()
    with pytest.raises(ZeroDivisionError):
        repaso.pendientes(db, a_las("18:10"), intentadas)
    assert repaso.pendientes(db, a_las("18:11"), intentadas) is None
    assert circulo(db, a_las("18:12"))["action"]


@pytest.mark.parametrize("ahora, dia", [("2026-12-29 09:00", "28/12"), ("2026-12-27 12:00", "25/12"), ("2026-12-28 11:00", "25/12")])
def test_antes_de_las_18_10_se_mira_la_del_dia_de_bolsa_anterior(db, ahora, dia):  # noqa: F811
    conectar(db, "2026-12-25", AYER)
    assert circulo(db, a_las(ahora[11:], ahora[:10]))["note"] == f"Falta la del {dia}"


def test_sin_precios_de_ese_dia_lo_dice_y_no_ofrece_el_boton(db):  # noqa: F811
    conectar(db)
    p = circulo(db, a_las("09:00"))
    assert p["status"] == "pending" and "28/12 no se puede hacer: esta PC no tiene precios" in p["detail"] and "action" not in p


def test_hacer_ahora(monkeypatch, api, db, comparaciones):  # noqa: F811
    login(api)
    quien = api.get("/api/status").json()["accountContext"]
    api.headers["X-Broker-Account"] = quien
    with db.begin() as c:
        news.select_mode(c, quien, "real")
    assert api.post("/api/calibration/now", json={}).status_code == 409  # no falta ninguna
    hoy = repaso.ultimo_dia(datetime.now(simulation.ZONE))
    conectar(db, hoy, cuenta=quien)
    for _ in range(2):  # dos toques valen por uno
        assert api.post("/api/calibration/now", json={}).status_code == 200
    s = api.get("/api/status").json()
    assert s["working"] and next(p for p in s["realAgenda"] if p["key"] == "calibration")["status"] == "running"
    assert repaso.pedidas(db) and not repaso.pedidas(db) and comparaciones == [(hoy, True)]
    with db.connect() as c:
        assert c.scalar(sa.select(account_reviews.c.day)) == hoy and not reposo.pedidas(c)


def test_al_abrir_broker_no_sigue_la_que_quedo_a_medias(db):  # noqa: F811
    with db.begin() as c:
        reposo.pedir(c, "a", HOY)
    reposo.olvidar_pedidas(db)
    with db.connect() as c:
        assert not c.scalar(sa.select(sa.func.count()).select_from(calibration_requests))


def test_la_comparacion_en_vivo_no_empieza_fuera_de_hora_y_termina_la_empezada(monkeypatch, db):  # noqa: F811
    conectar(db, HOY)
    pasos = []
    monkeypatch.setattr(comparadas.Comparadas, "paso", lambda self, empezar=True: pasos.append(empezar))
    for cuando in ("14:00", "18:10", "23:00"):
        comparadas.una_vuelta(db, {}, a_las(cuando))
    with db.begin() as c:
        reposo.pedir(c, "a", HOY)
    comparadas.una_vuelta(db, {}, NOCHE)
    assert pasos == [True, False, False, True]
    monkeypatch.undo()
    assert comparadas.Comparadas(db, "a").paso(empezar=False) is False


# --- la calibración de una simulación --------------------------------------------------------------------
def terminar(db):  # noqa: F811
    """Una simulación de un solo día que ya terminó."""
    with db.begin() as c:
        run = simulation.start(c, "a", datetime(2026, 1, 1, 17, 40).time(), INICIO, speed=600, curve=7, one_day=True)
        news.select_mode(c, "a", "simulation")
    avanzar(db, {**run, "speed": 60}, INICIO + timedelta(hours=2))
    with db.connect() as c:
        assert simulation.dia_terminado(c, simulation.active_run(c, "a"))
    return run


def paso_simulado(db):  # noqa: F811
    with db.connect() as c:
        run = simulation.active_run(c, "a")
        return expertos_sim.paso(c, run, simulation.agenda(c, run, simulation.reloj(c, run, INICIO))[-1])


def test_en_pausa_no_se_compara_y_al_reanudar_si(db):  # noqa: F811
    simular(db, INICIO.replace(hour=11, minute=5))
    pausar(db)
    assert comparar(db)[1] == 0
    pausar(db, False)
    assert comparar(db)[1] > 0


def test_al_terminar_se_completa_la_comparacion(monkeypatch, db):  # noqa: F811
    run = terminar(db)
    monkeypatch.setattr(reposo, "INICIADO", INICIO - timedelta(minutes=1))
    assert comparar(db)[1] > 0 and paso_simulado(db)["status"] == "ok"
    e = expertos_sim.Expertos(db)  # cambiar un parámetro después no la recorre de nuevo
    e.recorridos, e.firma = [], (run["id"], "otros")
    assert not e.paso()


def test_la_que_quedo_sin_comparar_se_ofrece_y_se_hace_a_pedido(monkeypatch, db):  # noqa: F811
    run = terminar(db)
    monkeypatch.setattr(reposo, "INICIADO", INICIO + timedelta(days=1))  # Broker se cerró y se abrió después
    assert comparar(db)[1] == 0
    p = paso_simulado(db)
    assert (p["status"], p["action"]) == ("warning", True)
    with db.begin() as c:
        assert expertos_sim.falta(c, "a") == run["id"]
        reposo.pedir(c, "a", run["id"])
    assert paso_simulado(db)["status"] == "running" and comparar(db)[1] > 0
    assert paso_simulado(db)["status"] == "ok"
    with db.connect() as c:
        assert not reposo.pedidas(c) and expertos_sim.falta(c, "a") is None


def test_el_tiempo_sin_tocar_la_pantalla_ya_no_se_configura():
    assert "nivel4.reposo_min" not in settings.BY_KEY


# --- la simulación que quedó en marcha al cerrar Broker (decisión 271) -----------------------------------
def abrir(db, cerrado):  # noqa: F811
    """Broker se cerró en ese momento (su último latido) y se abre ahora. Devuelve la simulación."""
    with db.begin() as c:
        c.execute(state.update().values(heartbeat=int(cerrado.timestamp())))
    simulation.pausar_al_abrir(db)
    with db.connect() as c:
        return simulation.active_run(c, "a"), c.execute(sa.select(state)).mappings().first()


def test_al_abrir_broker_la_simulacion_espera_en_pausa_donde_quedo(db):  # noqa: F811
    run, cerrado = simular(db, INICIO.replace(hour=12, minute=7), speed=1)
    run, control = abrir(db, cerrado)
    assert control["paused"]
    with db.connect() as c:  # tres días después, la misma hora: el tiempo apagado no cuenta
        assert simulation.reloj(c, run, cerrado + timedelta(days=3)) == INICIO.replace(hour=12, minute=7)
        assert not reposo.simulando(c, "a")
        assert simulation.al_reanudar(c, run, cerrado + timedelta(days=3)) == INICIO.replace(hour=12, minute=7)


def test_al_abrir_broker_nunca_vuelve_antes_del_ultimo_corte(db):  # noqa: F811
    run, cerrado = simular(db, INICIO.replace(hour=12, minute=0))
    with db.connect() as c:
        ultimo = c.scalar(sa.select(sa.func.max(simulation.sim_cuts.c.stamp)))
    run, _ = abrir(db, cerrado - timedelta(seconds=15))
    assert datetime.fromtimestamp(run["paused_at"], simulation.ZONE) == datetime.strptime(ultimo, "%Y-%m-%d %H:%M").replace(tzinfo=simulation.ZONE)


def test_al_abrir_broker_no_toca_la_que_ya_estaba_en_pausa_ni_real(db):  # noqa: F811
    conectar(db, HOY)
    _, cerrado = simular(db, INICIO.replace(hour=11, minute=0))
    pausar(db)
    antes = abrir(db, cerrado)
    assert abrir(db, cerrado + timedelta(hours=1))[0] == antes[0] and antes[1]["paused"]
    with db.connect() as c:
        assert not c.scalar(sa.select(iol_accounts.c.paused))


def test_al_abrir_broker_sin_simulacion_no_cambia_nada(db):  # noqa: F811
    revision = abrir(db, NOCHE)[1]["revision"]
    assert abrir(db, NOCHE)[1]["revision"] == revision


def test_espera_y_reconsulta_sin_rueda_son_parametros_globales(db):
    conectar(db)
    settings.save(db, "a", reposo.ESPERA_SIN_RUEDA, 7, lambda *_: True)
    settings.save(db, "a", reposo.RECONSULTA_SIN_RUEDA, 12, lambda *_: True)
    with db.begin() as c:
        assert reposo.real(c, a_las("10:36")) and not reposo.real(c, a_las("10:37"))
        row = c.execute(iol_accounts.select()).mappings().one()
        assert jornada.preparado(c, row, AYER+" 18:00", a_las("10:36")) == HOY
        assert jornada.preparado(c, row, AYER+" 18:00", a_las("10:37")) is None
        assert jornada._situacion(c, row, [], a_las("10:36"))[0] == "running"
        assert jornada._situacion(c, row, [], a_las("10:37"))[0] == "warning"
        intervalo = reposo.reconsulta_segundos(c)
        assert intervalo == 720
        assert not jornada.toca_consultar(False, 2, 1, 719, intervalo)
        assert jornada.toca_consultar(False, 2, 1, 720, intervalo)
        assert jornada.toca_consultar(True, 2, 1, 1, intervalo)
        assert not jornada.toca_consultar(True, 1, 1, 720, intervalo)
        c.execute(iol_accounts.update().values(status="RED"))
        assert reposo.real(c, a_las("10:37"))
        c.execute(iol_accounts.update().values(status="ok"))
        c.execute(market_ticks.insert().values(symbol="GGAL", day=HOY, second=40000, price=100, volume=1))
        assert reposo.real(c, a_las("10:37"))
    for key in (reposo.ESPERA_SIN_RUEDA, reposo.RECONSULTA_SIN_RUEDA):
        assert settings.scope(key) == "sistema"
        for invalid in (None, 0, 121, True):
            with pytest.raises(ValueError):
                settings.save(db, "a", key, invalid, lambda *_: True)
        with pytest.raises(PermissionError):
            settings.save(db, "a", key, 15, lambda *_: False)
