"""La agenda de Broker: cuándo trabaja y cuándo descansa (decisión 270, reemplaza la 238).

Real sigue su línea de tiempo: el motor despierta a las 8:00 de un día de bolsa y, hecha la calibración de las 18:10, descansa hasta el
próximo, aunque se esté mirando Simulación. Una simulación trabaja entre que se le da play y que termina; en pausa o sin iniciar, nada.
Fuera de eso solo se hace lo que alguien pide desde la pantalla.

No es la pausa de Broker, que es del usuario y no se levanta sola (fichas/orquestador.md)."""

import logging
import threading
import time
from datetime import datetime

import sqlalchemy as sa

from . import settings
from .iol import mercado
from .simulation_inputs import APERTURA, CIERRE
from .store import (
    calibration_requests,
    company_graphs,
    history_imports,
    iol_accounts,
    sim_active,
    sim_strategy_cuts,
    state,
)

logger = logging.getLogger(__name__)
DESPIERTA = 8 * 60  # la primera búsqueda de noticias
CALIBRACION = CIERRE + 10
DUERME = CIERRE + 30  # desde ahí no empieza nada; lo que ya estaba en marcha termina
ESPERA_SIN_RUEDA = "nivel4.espera_sin_rueda_min"
RECONSULTA_SIN_RUEDA = "nivel4.reconsulta_sin_rueda_min"
RECIENTE = 60  # segundos desde el último corte comparado para decir que la comparación sigue en marcha
REVISAR_CADA = 3  # segundos en darse cuenta de que hay algo que hacer
PASADA = 60  # segundos entre pasadas en reposo
INICIADO = datetime.now(mercado.ZONA)  # cuándo se abrió este Broker: lo que faltaba de antes no arranca solo
DESPIERTO = threading.Event()  # del motor: los hilos esperan acá cuando no hay nada que hacer
DESPIERTO.set()


def minuto(now):
    return now.hour * 60 + now.minute


def limite_apertura(c):
    return APERTURA + settings.get(c, ESPERA_SIN_RUEDA)


def reconsulta_segundos(c):
    return settings.get(c, RECONSULTA_SIN_RUEDA) * 60


def feriado(c, now):
    """IOL contesta, pasó un rato desde la apertura y ninguna cotización es de hoy. Si IOL no contesta no se sabe: vale como día de bolsa."""
    return (minuto(now) >= limite_apertura(c) and not mercado.hay_rueda(c, now.date().isoformat())
            and c.scalar(sa.select(iol_accounts.c.account_id).where(iol_accounts.c.secret != "", iol_accounts.c.status == "ok").limit(1)) is not None)


def real(c, now):
    """Si Real está dentro de su línea de tiempo."""
    return now.weekday() < 5 and DESPIERTA <= minuto(now) < DUERME and not feriado(c, now)


def simulando(c, account=None):
    """Si hay una simulación andando: de esa cuenta o, sin `account`, de cualquiera."""
    q = sa.select(state.c.account_id).join(sim_active, sim_active.c.account_id == state.c.account_id).where(state.c.paused.is_(False))
    return c.scalar((q.where(state.c.account_id == account) if account else q).limit(1)) is not None


# --- calibraciones pedidas o en marcha ------------------------------------------------------------------
def pedir(c, account, que):
    """Anota que hay que hacer esa calibración: la de un día de Real o la de una simulación, por su número. La hace el motor."""
    if que not in pedidas(c, account):
        c.execute(calibration_requests.insert().values(account_id=account, target=que, at=int(time.time())))


def pedidas(c, account=None):
    t = calibration_requests.c
    q = sa.select(t.target).order_by(t.at)
    return c.scalars(q.where(t.account_id == account) if account else q).all()


def dias_pedidos(c, account):
    return [q for q in pedidas(c, account) if len(q) == 10]


def hecha(db, account, que):
    t = calibration_requests
    with db.begin() as c:
        c.execute(t.delete().where(t.c.account_id == account, t.c.target == que))


def olvidar_pedidas(db):
    """Al abrir Broker: una que quedó a medias no sigue sola, se vuelve a ofrecer."""
    with db.begin() as c:
        c.execute(calibration_requests.delete())


# --- qué se está haciendo -------------------------------------------------------------------------------
def comparando(c, run_id):
    """Si las estrategias de esa jornada se están recorriendo ahora."""
    hecho = c.scalar(sa.select(sa.func.max(sim_strategy_cuts.c.made_at)).where(sim_strategy_cuts.c.run_id == run_id))
    return hecho is not None and time.time() - hecho < RECIENTE


def trabajando(c, now, account, mode, run_id=None):
    """Si en lo que esa cuenta está mirando algo puede cambiar solo. Si no, la pantalla deja de preguntar a cada rato."""
    from .news import manual_cut
    if manual_cut(c, account) is not None:
        return True
    if (dias_pedidos(c, account) if mode == "real" else run_id in pedidas(c, account)):
        return True
    return real(c, now) if mode == "real" else simulando(c, account) or bool(run_id) and comparando(c, run_id)


def hay_que_hacer(c, now):
    """Si el motor tiene algo por delante."""
    from .news import MANUAL_KEY
    from .store import account_settings
    return (c.scalar(sa.select(account_settings.c.account_id).where(account_settings.c.key == MANUAL_KEY).limit(1)) is not None or real(c, now) or simulando(c) or bool(pedidas(c))
            or c.scalar(sa.select(company_graphs.c.symbol).where(company_graphs.c.status.in_(("pending", "running"))).limit(1)) is not None
            or c.scalar(sa.select(history_imports.c.symbol).where(history_imports.c.status == "pendiente").limit(1)) is not None)


# --- el motor -------------------------------------------------------------------------------------------
def revisar(db, now):
    """Entra en reposo o sale de él. Ante la duda, despierto."""
    try:
        with db.connect() as c:
            reposo = not hay_que_hacer(c, now)
    except Exception as exc:  # noqa: BLE001 - un reposo mal decidido no puede frenar una jornada
        logger.warning("Reposo sin revisar (%s)", type(exc).__name__)
        reposo = False
    if reposo and DESPIERTO.is_set():
        DESPIERTO.clear()
        print("Broker en reposo. Real vuelve a las 8:00 del próximo día de bolsa; una simulación, cuando le des play.", flush=True)
    elif not reposo and not DESPIERTO.is_set():
        DESPIERTO.set()
        print("Broker activo de nuevo.", flush=True)


def dormir(segundos):
    """La espera de un hilo que no tiene nada pendiente: la de siempre o, en reposo, una larga que se corta al despertar."""
    if DESPIERTO.is_set():
        time.sleep(segundos)
    else:
        DESPIERTO.wait(max(segundos, PASADA))


def mirar(db):
    revisar(db, datetime.now(mercado.ZONA))  # antes que los demás hilos: si no hay nada que hacer, no dan ni una pasada de más

    def ciclo():
        while True:
            time.sleep(REVISAR_CADA)
            revisar(db, datetime.now(mercado.ZONA))
    hilo = threading.Thread(target=ciclo, daemon=True, name="reposo")
    hilo.start()
    return hilo
