"""Agenda independiente del navegador. El calendario y los precios son de prueba."""

import logging
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import date, datetime
from zoneinfo import ZoneInfo

import sqlalchemy as sa

from . import company_graphs, historial, login_priority, news_free, reposo
from .iol import comparadas, jornada, repaso, vivo
from .news import manual_cut, politica, run_due, selected_mode, startup_authorized
from .nivel2.proyector import PRECALCULADAS
from .simulation import (
    active_run,
    advance,
    corte_pendiente,
    pausar_al_abrir,
    precalcular,
)
from .simulation_inputs import APERTURA, CIERRE
from .store import accounts, connect, database_problem, exclusive, sim_active, sim_runs, state

logger = logging.getLogger(__name__)
ZONE = ZoneInfo("America/Argentina/Buenos_Aires")


def slot(now):
    local = now.astimezone(ZONE)
    holidays = {
        date.fromisoformat(s.strip())
        for s in os.getenv("BROKER_DEMO_HOLIDAYS", "").split(",")
        if s.strip()
    }
    if local.weekday() >= 5 or local.date() in holidays:
        return None
    minute = local.hour * 60 + local.minute
    if not APERTURA <= minute < CIERRE:
        return None
    return local.replace(minute=local.minute // 10 * 10).strftime("%Y-%m-%d %H:%M")


def latido(db, account_id):
    with db.begin() as c:
        c.execute(state.update().where(state.c.account_id == account_id).values(heartbeat=int(time.time())))


@contextmanager
def latiendo(db, account_id, cada=15):
    """Mantiene el «Habilitado» del panel mientras Ollama piensa (minutos): sin esto el panel decía
    «Sin señal» aunque el motor estuviera trabajando (decisión 77)."""
    fin = threading.Event()

    def latir():
        while not fin.wait(cada):
            try:
                latido(db, account_id)
            except Exception as exc:  # noqa: BLE001 - un latido perdido no debe cortar el corte
                logger.warning("Latido no registrado (%s: %s)", type(exc).__name__, database_problem(exc) if isinstance(exc, sa.exc.SQLAlchemyError) else "error_interno")
    hilo = threading.Thread(target=latir, daemon=True)
    hilo.start()
    try:
        yield
    finally:
        fin.set()
        hilo.join()


def preparar(db, now, account_id, news_gate=None):
    """Antes de bloquear la base: si toca un corte, interpreta con Ollama sus proyecciones (decisión 77)."""
    if news_gate is False:
        return {}
    with db.connect() as c:
        run = active_run(c, account_id)
        paused = c.scalar(sa.select(state.c.paused).where(state.c.account_id == account_id))
        stamp = corte_pendiente(c, run, now) if run and not paused else None
    if not stamp:
        return {}
    latido(db, account_id)
    inicio = time.monotonic()
    with latiendo(db, account_id):
        resultado = precalcular(db, account_id, stamp, run["id"])
    if resultado:
        print(f"IA: corte {stamp[11:]} preparado, {len(resultado)} consultas en "
              f"{time.monotonic() - inicio:.0f} s.", flush=True)
    return resultado


OCUPA = 0.5  # segundos: pasado esto no se empieza otro corte sin soltar la base
CEDE = 0.15  # lo que queda libre entre tandas; SQLite reintenta como mucho cada 0,1 s
TURNO = 5  # lo que puede ocupar una simulación atrasada antes de volver a mirar los precios reales


def tick(db, now, account_id, news_gate=None, turno=None):
    """Avanza la simulación de esa cuenta. Si se atrasó, hace los cortes de a tandas y suelta la base entre una y otra: así entra lo que
    pide la pantalla, como la pausa o el cambio de estrategia (decisión 264). Con `turno`, lo que falte a esos segundos queda para el ciclo
    siguiente."""
    inicio = time.monotonic()
    while not login_priority.waiting(db):
        hecho = _tanda(db, now, account_id, news_gate)
        if hecho is not None:
            return hecho
        if login_priority.waiting(db):
            break
        time.sleep(CEDE)
        if turno is not None and time.monotonic() - inicio >= turno:
            return True
    # No cambia la pausa ni el reloj; los cortes pendientes se retoman en la próxima vuelta.
    return False


def _tanda(db, now, account_id, news_gate):
    with exclusive(db, account_id) as (c, row):
        if login_priority.waiting(db):
            return False
        c.execute(
            state.update()
            .where(state.c.account_id == account_id)
            .values(heartbeat=int(time.time()))
        )
        run = active_run(c, account_id)
        if row["paused"] or not run:
            return False
        if news_gate is False:
            return False  # I-040: sin noticias del día anterior confirmadas no avanza
        return advance(c, run, now, time.monotonic() + OCUPA)


def latir_siempre(db, cada=15):
    """Latido de todas las cuentas desde un hilo propio: el ciclo recorre las cuentas de a una y, con
    Ollama, preparar el corte de una puede tardar minutos; sin esto las demás quedaban en «Sin señal»."""
    def latir():
        while True:
            try:
                with db.begin() as c:
                    c.execute(state.update().values(heartbeat=int(time.time())))
            except Exception as exc:  # noqa: BLE001 - un latido perdido no debe frenar el motor
                logger.warning("Latido no registrado (%s: %s)", type(exc).__name__, database_problem(exc) if isinstance(exc, sa.exc.SQLAlchemyError) else "error_interno")
            time.sleep(cada)
    hilo = threading.Thread(target=latir, daemon=True, name="latido")
    hilo.start()
    return hilo


def run():
    db = connect()
    try:
        pausar_al_abrir(db)  # decisión 271; antes del primer latido, que dice cuándo se cerró
    except Exception as exc:  # noqa: BLE001 - Real no depende de la simulación
        logger.error("La simulación que estaba en marcha no quedó en pausa (%s)", type(exc).__name__)
    latir_siempre(db)
    reposo.olvidar_pedidas(db)
    reposo.mirar(db)  # decisión 270: fuera de la línea de tiempo de Real y sin una simulación andando, descansa
    comparadas.mirar(db)  # decisión 144: la jornada según cada estrategia, solo para mirarla
    jornada.mirar_mercado(db)  # decisión 135: precios de IOL cada minuto, si alguna cuenta está conectada
    repaso.mirar(db)  # decisión 270: la calibración, a las 18:10 o cuando se pide
    vivo.mirar(db)  # decisión 174: y cada operación, en el momento
    jornada.mirar_pendientes(db)  # vigilancia separada de órdenes simuladas con datos confirmados
    company_graphs.mirar(db)  # I-095: fuera de la rueda y del motor de decisiones
    news_free.mirar(db)  # decisión 255: las fuentes gratuitas de noticias, en horario y sin IA
    historial.mirar(db)  # decisión 195: el último mes de cada empresa nueva
    pool = ThreadPoolExecutor(max_workers=4)
    jobs = {}
    while True:
        try:
            with db.connect() as c:
                ids = c.scalars(
                    accounts.select().with_only_columns(accounts.c.id)
                ).all()
            now = datetime.now(ZONE)
            for account_id in ids:
                try:  # primero los precios reales: no esperan a la simulación
                    corte = jornada.avanzar(db, account_id, datetime.now(ZONE))
                    if corte:
                        print(f"IOL: corte {corte[11:]} analizado con precios reales. No se envió ninguna orden.", flush=True)
                except Exception as exc:  # noqa: BLE001 - la simulación y las otras cuentas siguen
                    logger.error("Corte con precios de IOL interrumpido (%s)", type(exc).__name__)
                try:
                    with db.connect() as c:
                        gate = startup_authorized(c, account_id, now)
                        noticias = busca_noticias(c, account_id, now, gate)
                    token = PRECALCULADAS.set(preparar(db, now, account_id, news_gate=gate))
                    try:
                        tick(db, now, account_id, news_gate=gate, turno=TURNO)
                    finally:
                        PRECALCULADAS.reset(token)
                    if noticias and (account_id not in jobs or jobs[account_id].done()):
                        if account_id in jobs:
                            jobs[account_id].result()
                        jobs[account_id] = pool.submit(run_due, db, account_id)
                except Exception as exc:  # noqa: BLE001 - aislamos fallos de una cuenta
                    logger.error(
                        "Ciclo de cuenta interrumpido (%s)", type(exc).__name__
                    )
        except Exception as exc:  # noqa: BLE001 - keep the scheduler alive on failure
            logger.error("Ciclo interrumpido (%s)", type(exc).__name__)
        reposo.dormir(1 if acelerada(db) else 5)


def busca_noticias(c, account_id, now, gate):
    """Las noticias con IA se buscan en la línea de tiempo de Real o con la simulación andando (decisión 270). También si una simulación
    iniciada desde que se abrió Broker no puede andar porque faltan las del día anterior (I-040)."""
    if manual_cut(c, account_id) is not None or reposo.real(c, now) or reposo.simulando(c, account_id):
        return True
    run = active_run(c, account_id) if not gate and selected_mode(c, account_id) == "simulation" and politica(c, account_id) != "operar" else None
    return bool(run) and (run.get("started_at") or 0) >= reposo.INICIADO.timestamp()


def acelerada(db):
    """Decisión 122: con una rueda acelerada (1 s = varios minutos) el ciclo mira cada segundo."""
    try:
        with db.connect() as c:
            return bool(c.scalar(sa.select(sim_runs.c.id).join(sim_active, sim_active.c.run_id == sim_runs.c.id)
                                 .where(sim_runs.c.speed > 1, sim_runs.c.paused_at.is_(None)).limit(1)))
    except Exception:  # noqa: BLE001 - ante la duda, el ritmo de siempre
        return False


if __name__ == "__main__":
    run()
