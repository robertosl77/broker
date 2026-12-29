"""Reposo: con la bolsa cerrada, ninguna simulación andando y nadie usando la pantalla, Broker mira cada tanto (decisión 238).

No es la pausa de Broker, que es del usuario y no se levanta sola (fichas/orquestador.md). El reposo no guarda nada en el control de la
cuenta ni cancela trabajo: solo espacia las pasadas en las que no había nada que hacer. Un trabajo pendiente termina igual, y si hay
actividad se despierta en segundos."""

import logging
import threading
import time
from datetime import datetime

import sqlalchemy as sa

from .iol import mercado
from .simulation_inputs import APERTURA, CIERRE
from .store import activity, connect_insert, sim_active, state

logger = logging.getLogger(__name__)
CLAVE = "nivel4.reposo_min"
ANTES, DESPUES = 10, 30  # minutos que la rueda cuenta antes de abrir y después de cerrar: preparación, corte del cierre y vencimientos
PRESENTE = 60  # segundos: la pantalla en uso pregunta cada 5
ANOTAR_CADA = 20  # segundos entre dos anotaciones de que alguien está usando la pantalla
REVISAR_CADA = 3  # segundos en darse cuenta de que hay actividad
PASADA = 60  # segundos entre pasadas en reposo; es también el ritmo mínimo entre dos consultas de noticias
DESPIERTO = threading.Event()  # del motor: los hilos esperan acá cuando no hay nada que hacer
DESPIERTO.set()


def bolsa_en_marcha(now):
    return now.weekday() < 5 and APERTURA - ANTES <= now.hour * 60 + now.minute < CIERRE + DESPUES


def trabajando(c, now, account=None):
    """Si hay bolsa o una simulación andando: de esa cuenta o, sin `account`, de cualquiera."""
    if bolsa_en_marcha(now):
        return True
    q = sa.select(state.c.account_id).join(sim_active, sim_active.c.account_id == state.c.account_id).where(state.c.paused.is_(False))
    return c.scalar((q.where(state.c.account_id == account) if account else q).limit(1)) is not None


def anotar(db, account):
    """Alguien está usando la pantalla de esa cuenta."""
    ahora = int(time.time())
    try:
        with db.connect() as c:
            if ahora - (c.scalar(sa.select(activity.c.at).where(activity.c.account_id == account)) or 0) < ANOTAR_CADA:
                return
        with db.begin() as c:
            c.execute(connect_insert(c)(activity).values(account_id=account, at=ahora).on_conflict_do_update(
                index_elements=[activity.c.account_id], set_={"at": ahora}))
    except sa.exc.SQLAlchemyError as exc:  # la pantalla no depende de esto
        logger.warning("Actividad no registrada (%s)", type(exc).__name__)


def toca(c, now):
    """Si corresponde el reposo."""
    if trabajando(c, now):
        return False
    ultima = c.scalar(sa.select(sa.func.max(activity.c.at)))
    return not ultima or now.timestamp() - ultima >= PRESENTE


def revisar(db, now):
    """Entra en reposo o sale de él. Ante la duda, despierto."""
    try:
        with db.connect() as c:
            reposo = toca(c, now)
    except Exception as exc:  # noqa: BLE001 - un reposo mal decidido no puede frenar una jornada
        logger.warning("Reposo sin revisar (%s)", type(exc).__name__)
        reposo = False
    if reposo and DESPIERTO.is_set():
        DESPIERTO.clear()
        print("Broker en reposo: bolsa cerrada, sin simulación y sin nadie usando la pantalla. Se reactiva solo.", flush=True)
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
    def ciclo():
        while True:
            revisar(db, datetime.now(mercado.ZONA))
            time.sleep(REVISAR_CADA)
    hilo = threading.Thread(target=ciclo, daemon=True, name="reposo")
    hilo.start()
    return hilo
