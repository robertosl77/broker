"""Reparte la comparación de la simulación entre procesos (decisión 281), para que cada estrategia use otro núcleo de la computadora.

El motor (`iol/comparadas.mirar`) llama a `Equipo.revisar` cada segundo: abre los procesos cuando hay algo que comparar y los cierra al
terminar o en pausa. Cada proceso recorre sus estrategias con `expertos_sim.Expertos`, guarda por dónde va y sigue desde ahí la próxima
vez. Van con menos prioridad que el motor y, si Broker se cierra, se cierran solos."""

import logging
import multiprocessing
import os
import signal
import time

from . import central_log as log
from . import expertos_sim, reposo, ritmo, strategies
from .iol.cuentas import elegibles
from .store import connect

logger = logging.getLogger(__name__)
REINTENTO = 30  # segundos antes de volver a abrir un proceso que se cortó
SALIDA = 20  # segundos para que un proceso guarde por dónde va antes de cortarlo


def repartir(cuantos=None, andando=False):
    """Las estrategias en grupos parejos según cuántas veces por hora decide cada una: la mitad de los núcleos, uno por estrategia como
    mucho. Con la simulación andando, la mitad de esos: los demás son para el motor y la pantalla (decisión 310)."""
    cuantos = max(1, min(len(elegibles(simulacion=True)), cuantos or (os.cpu_count() or 2) // (4 if andando else 2)))
    carga = {i: 60 / ((ritmo.del_autor(strategies.load(i)) or {}).get("decidir_min") or 10) for i in elegibles(simulacion=True)}
    grupos = [[] for _ in range(cuantos)]
    for i in sorted(carga, key=carga.get, reverse=True):
        min(grupos, key=lambda g: sum(carga[x] for x in g)).append(i)
    return grupos


def _ceder_el_paso():
    """Menos prioridad que el motor y la pantalla."""
    try:
        if os.name == "nt":
            import ctypes
            nucleo = ctypes.windll.kernel32
            nucleo.GetCurrentProcess.restype = ctypes.c_void_p
            nucleo.SetPriorityClass(ctypes.c_void_p(nucleo.GetCurrentProcess()), 0x4000)  # BELOW_NORMAL
        else:
            os.nice(5)
    except (OSError, AttributeError):
        pass


def recorrer(run_id, idents, parar):
    """Lo que hace cada proceso, hasta que se lo pidan o Broker se cierre."""
    signal.signal(signal.SIGINT, signal.SIG_IGN)  # Ctrl+C le llega también a Broker, que avisa
    _ceder_el_paso()
    log.EN_SILENCIO.set(True)
    broker, db = multiprocessing.parent_process(), connect()
    e = expertos_sim.Expertos(db, idents, run_id)
    while not parar.is_set() and broker.is_alive():
        try:
            if not e.paso():
                parar.wait(1)
        except Exception as exc:  # noqa: BLE001 - la simulación sigue sin la comparación
            logger.error("Comparación de %s interrumpida (%s)", ", ".join(idents), type(exc).__name__)
            e = expertos_sim.Expertos(db, idents, run_id)  # desde lo último guardado
            parar.wait(10)
    e.cerrar()
    db.dispose()


class Equipo:
    def __init__(self, db, cuantos=None):
        self.db, self.cuantos, self.run_id, self.procesos, self.parar = db, cuantos, None, [], None
        self.andando = False  # si se abrieron con la simulación en marcha
        self.vistas = set()  # las simulaciones que anduvieron desde que se abrió Broker
        self.ctx = multiprocessing.get_context("spawn")

    def revisar(self):
        """Abre o cierra los procesos según lo que haya que comparar. Devuelve si están trabajando."""
        with self.db.connect() as c:
            self.vistas |= expertos_sim.andando(c)
            run = expertos_sim.elegida(c, self.vistas)
            andando = bool(run) and reposo.simulando(c, run["account_id"])
            if run and not andando:
                pedida = run["id"] in reposo.pedidas(c, run["account_id"])
                if pedida:
                    self.vistas.add(run["id"])
                if expertos_sim.al_dia(c, run):
                    if pedida:  # «Hacer ahora» ya terminó
                        reposo.hecha(self.db, run["account_id"], run["id"])
                    run = None
        if self.procesos and (not run or run["id"] != self.run_id or self.andando != andando and not self.cuantos):
            self.cerrar()
        if run and not self.procesos:
            self.run_id, self.andando, self.parar = run["id"], andando, self.ctx.Event()
            self.procesos = [self._abrir(g) for g in repartir(self.cuantos, andando)]
        for n, (grupo, p, desde) in enumerate(self.procesos):
            if not p.is_alive() and time.monotonic() - desde > REINTENTO:
                logger.error("Comparación de %s: el proceso se cortó y se vuelve a abrir", ", ".join(grupo))
                self.procesos[n] = self._abrir(grupo)
        return bool(self.procesos)

    def _abrir(self, grupo):
        p = self.ctx.Process(target=recorrer, args=(self.run_id, grupo, self.parar), daemon=True, name="comparar-" + "-".join(grupo))
        p.start()
        return grupo, p, time.monotonic()

    def cerrar(self):
        if self.parar:
            self.parar.set()
        limite = time.monotonic() + SALIDA
        for _, p, _ in self.procesos:
            p.join(max(0, limite - time.monotonic()))
            if p.is_alive():
                p.terminate()
        self.procesos, self.run_id, self.parar = [], None, None
