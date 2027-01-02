"""La simulación en curso según cada estrategia, corte a corte (decisión 156): lo mismo que se ve en Real (decisión 144).

Recorre la misma curva inventada, con el mismo capital y las mismas comisiones, siempre con el motor mecánico y en una base en
memoria. No toca lo que decidió la simulación ni la frena (decisión 273): si no da abasto queda atrás y termina después. Si Broker se reinicia,
retoma donde quedó. Los pasos los reparte `comparar_sim` en procesos aparte (decisión 281)."""

import json
import logging
import time
import zlib
from datetime import datetime

import sqlalchemy as sa

from . import empresas_sim, login_priority, news, rapido, reposo, ritmo, simulation, store, strategies
from .iol import comparadas, repaso
from .iol.cuentas import elegibles
from .nivel1.ejecutor import RECORDADAS
from .nivel3.tendencia_noticias import leer_de
from .store import (
    sim_active,
    sim_cuts,
    sim_runs,
    sim_strategy_cuts,
    sim_strategy_states,
    state,
)

ANOTA = 3  # segundos entre dos pasadas de resultados a la base de Broker
TANDA_ESCRITURA = .5  # como el motor: no empezar otra escritura larga sin ceder la base
logger = logging.getLogger(__name__)
RUEDAS = 3  # días simulados que se vuelven a recorrer si cambió un parámetro


def andando(c):
    """Las simulaciones en marcha."""
    return {*c.scalars(sa.select(sim_active.c.run_id).join(state, state.c.account_id == sim_active.c.account_id).where(state.c.paused.is_(False)))}


def elegida(c, vistas=()):
    """La simulación que alguien está mirando y hay que comparar, o None. En Real no se calcula: ahí la computadora es para los precios
    reales. En pausa tampoco (decisión 270). La que terminó se completa si este Broker la vio andar (`vistas`) o si se pidió."""
    miradas = [dict(r) for r in c.execute(sa.select(sim_runs).join(sim_active, sim_active.c.run_id == sim_runs.c.id).order_by(sim_runs.c.started_at.desc())).mappings()
               if news.selected_mode(c, r["account_id"]) == "simulation"]
    en_marcha = next((r for r in miradas if reposo.simulando(c, r["account_id"])), None)
    return en_marcha or next((r for r in miradas if r["id"] in reposo.pedidas(c, r["account_id"]) 
                            or (r["id"] in vistas or (r["started_at"] or 0) >= reposo.INICIADO.timestamp()) and simulation.dia_terminado(c, r)), None)


class _Recorrido:
    """Una estrategia recorriendo la simulación, con su propia base en memoria."""

    def __init__(self, ident, memoria, rueda, dias=0, hasta="", hecho="", cierre=None):
        self.ident, self.estrategia, self.memoria, self.rueda = ident, strategies.load(ident), memoria, rueda
        self.dias, self.hasta = dias, hasta  # cuántos días lleva y hasta qué corte se armó la cola
        self.hecho, self.guardado = hecho, hecho  # el último corte recorrido y el último guardado para retomar
        self.cierre = cierre  # el último corte del día anterior, para saber lo ganado hoy
        self.cola, self.proximo = iter(()), None

    def sumar(self, cortes, objetivo):
        self.cola, self.hasta = iter([s for _, s in cortes]), objetivo
        self.proximo = next(self.cola, None)


class Expertos:
    """Las estrategias `idents` de una simulación, de a un corte por vez y siempre la que va más atrás. `run_id`: solo esa simulación, la
    pide `comparar_sim`; sin él, la que diga `elegida`."""

    def __init__(self, db, idents=None, run_id=None):
        self.db, self.idents, self.run_id = db, list(idents or elegibles(simulacion=True)), run_id
        self.recorridos, self.firma, self.empresas = None, None, ({}, None)
        self.precios = (None, None)  # (corte, sus precios), en días reales
        self.relojes = {}  # {día: (cada cuánto hay precio, {autor: cada cuánto decide})}
        self.sin_anotar, self.anotado = [], 0.0  # resultados que todavía no pasaron a la base, y cuándo pasaron los últimos
        self.pedida = None  # (cuenta, simulación) si se está haciendo a pedido
        self.vistas = set()  # las simulaciones que anduvieron desde que se abrió Broker

    # --- empezar, guardar y retomar ---------------------------------------------------------------------
    def _empezar(self, run, objetivo, parametros, anda):
        self.cerrar()
        self.relojes = {}
        self.recorridos = [self._retomar(run, i, parametros, anda) or self._desde_cero(run, i, objetivo) for i in self.idents]

    def _desde_cero(self, run, ident, objetivo):
        memoria = repaso.base_aparte(self.db, [], run["account_id"])
        with self.db.connect() as c:
            guardados = set(c.scalars(sa.select(sim_cuts.c.stamp).where(sim_cuts.c.run_id == run["id"])))
            dias = simulation.dias_recorridos(c, run, simulation.primer_dia(run), objetivo[:10])
            t = sim_strategy_cuts.c
            empezada = c.scalar(sa.select(t.stamp).where(t.run_id == run["id"], t.strategy_id == ident).limit(1))
            if empezada or not run["replay"]:  # los días reales tienen final: la primera vez van todos (decisión 281)
                dias = dias[-RUEDAS:]
            cortes = [x for d in dias for x in self._cortes(c, run, d, guardados, ident)]
        with memoria.begin() as c:
            rueda = repaso.nueva_rueda(c, ident, simulation.primer_dia(run)) | {"curve": run["curve"], "source": "simulado", "replay": run["replay"]}
            c.execute(sim_runs.update().where(sim_runs.c.id == rueda["id"]).values(curve=run["curve"], source="simulado", replay=run["replay"]))
        r = _Recorrido(ident, memoria, rueda, len(dias))
        primero = min((s for s in guardados if s[:10] == dias[-1]), default="") if len(dias) == 1 else ""
        r.sumar([x for x in cortes if primero <= x[1] <= objetivo], objetivo)
        return r

    def _retomar(self, run, ident, parametros, anda):
        """Donde quedó al cerrar Broker (decisión 281). None si no hay nada guardado, o si en una que sigue andando cambió un parámetro."""
        t = sim_strategy_states
        with self.db.connect() as c:
            fila = c.execute(sa.select(t).where(t.c.run_id == run["id"], t.c.strategy_id == ident)).mappings().first()
        if not fila or anda and fila["data"]["parametros"] != json.dumps(parametros):
            return None
        try:
            memoria = sa.create_engine("sqlite://", poolclass=sa.pool.StaticPool, connect_args={"check_same_thread": False}, **rapido.MOTOR)
            with memoria.connect() as c:
                c.connection.driver_connection.deserialize(zlib.decompress(fila["memory"]))
            store.initialize(memoria)  # pudo guardarla una versión anterior de Broker
        except Exception as exc:  # noqa: BLE001 - sin lo guardado se recorre de nuevo
            logger.warning("La comparación de %s no se pudo retomar (%s)", ident, type(exc).__name__)
            return None
        d = fila["data"]
        return _Recorrido(ident, memoria, d["rueda"], d["dias"], fila["stamp"], fila["stamp"], d["cierre"])

    def _guardar_estado(self, r):
        if not self.firma or not r.hecho or r.hecho == r.guardado:
            return
        run_id, parametros = self.firma
        with r.memoria.connect() as c:
            base = zlib.compress(c.connection.driver_connection.serialize(), 1)
        t = sim_strategy_states
        with login_priority.comparison_transaction(self.db) as c:
            c.execute(t.delete().where(t.c.run_id == run_id, t.c.strategy_id == r.ident))
            if c.scalar(sa.select(sim_active.c.run_id).where(sim_active.c.run_id == run_id)):
                c.execute(t.insert().values(run_id=run_id, strategy_id=r.ident, stamp=r.hecho, memory=base, data={
                    "parametros": json.dumps(parametros), "rueda": r.rueda, "dias": r.dias, "cierre": r.cierre}))
        r.guardado = r.hecho

    def cerrar(self):
        """Guarda por dónde va cada una y suelta sus bases."""
        self._anotar()
        for r in self.recorridos or ():
            self._guardar_estado(r)
            r.memoria.dispose()
        self.recorridos = None

    def _anotar(self):
        """Publicar por tandas, cediendo la base entre resultados si se pide acceso.

        Los resultados solo salen de la cola tras confirmar su transacción; el
        checkpoint no se adelanta a resultados pendientes de guardar.
        """
        while self.sin_anotar:
            guardados, inicio = 0, time.monotonic()
            with login_priority.comparison_transaction(self.db) as c:
                limite = time.monotonic() + TANDA_ESCRITURA
                activas = set(c.scalars(sa.select(sim_active.c.run_id)))
                for run_id, datos, mas in self.sin_anotar:
                    if run_id in activas:
                        comparadas.guardar(c, *datos, **mas)
                    guardados += 1
                    if time.monotonic() >= limite or login_priority.waiting(self.db):
                        break
            del self.sin_anotar[:guardados]
            if self.sin_anotar and login_priority.directory(self.db):  # que entre el motor: SQLite no reparte turnos
                time.sleep(max(.15, time.monotonic() - inicio))
        self.anotado = time.monotonic()

    # --- recorrer ---------------------------------------------------------------------------------------
    def _cortes(self, c, run, dia, guardados, ident):
        """Los de la frecuencia de ese autor ese día (decisión 268) y los que hizo la simulación fuera de la suya (el primero, a la hora en
        que empezó)."""
        if dia not in self.relojes:
            precios = simulation.precios_cada(c, run, dia)
            self.relojes[dia] = precios, {i: ritmo.cada_simulada(c, None, strategies.load(i), precios) for i in self.idents}
        precios, cadas = self.relojes[dia]
        propia = ritmo.cada_simulada(c, run["account_id"], precios=precios)
        return comparadas.por_autor(dia, {ident: cadas[ident]}, {s for s in guardados if s[:10] == dia} - set(comparadas.cortes(dia, propia)))

    def _que_seguia(self, c, run, stamp):
        """Las empresas que seguía la simulación en ese corte (o en el siguiente que se conserve), sin las archivadas que solo está cerrando."""
        if self.empresas[1] != (run["id"], stamp):
            data = c.scalar(sa.select(sim_cuts.c.data).where(sim_cuts.c.run_id == run["id"], sim_cuts.c.stamp >= stamp).order_by(sim_cuts.c.stamp).limit(1))
            self.empresas = (empresas_sim.de_simbolos(c, [a["symbol"] for a in data["assets"] if not a.get("archived")]) if data else empresas_sim.seguidas(c, run["account_id"]), (run["id"], stamp))
        return self.empresas[0]

    def paso(self):
        """Recorre un corte con una estrategia. Devuelve False si no hay nada pendiente."""
        hubo = self._paso()
        if not hubo and self.pedida:  # «Hacer ahora» ya terminó
            reposo.hecha(self.db, *self.pedida)
        return hubo

    def _elegir(self, c):
        """(la simulación a comparar o None, si está andando)"""
        if self.run_id:  # cuándo trabajar lo decide `comparar_sim`
            run = c.execute(sa.select(sim_runs).join(sim_active, sim_active.c.run_id == sim_runs.c.id).where(sim_runs.c.id == self.run_id)).mappings().first()
            return (dict(run), reposo.simulando(c, run["account_id"])) if run else (None, False)
        self.vistas |= andando(c)
        run = elegida(c, self.vistas)
        anda = bool(run) and reposo.simulando(c, run["account_id"])
        if run and not anda and run["id"] in reposo.pedidas(c, run["account_id"]):
            self.pedida = run["account_id"], run["id"]
            self.vistas.add(run["id"])
        return run, anda

    def _paso(self):
        self.pedida = None
        with self.db.connect() as c:
            run, anda = self._elegir(c)
            objetivo = c.scalar(sa.select(sa.func.max(sim_cuts.c.stamp)).where(sim_cuts.c.run_id == run["id"])) if run else None
            if not objetivo:
                return False
            if self.recorridos is None and self._completas(c, run, objetivo, self.idents):  # al abrir Broker: si ya está todo guardado, no se recorre de nuevo
                return False
            # terminada, cambiar un parámetro no la hace recorrer de nuevo
            firma = self.firma if not anda and self.firma and self.firma[0] == run["id"] else (run["id"], comparadas.parametros_de(c, run["account_id"]))
        if firma != self.firma or self.recorridos is None:
            self._empezar(run, objetivo, firma[1], anda)
            self.firma = firma
        for r in self.recorridos:
            if r.proximo is None and objetivo > r.hasta:
                self._seguir(run, r, objetivo)
        r = min((r for r in self.recorridos if r.proximo), key=lambda r: r.proximo, default=None)
        if r is None:
            self._anotar()
            return False
        stamp = r.proximo
        self._recorrer(run, r, stamp)
        r.hecho, r.proximo = stamp, next(r.cola, None)
        if stamp[11:] == simulation.HORA_CIERRE:
            self._anotar()
            self._guardar_estado(r)
        return True

    def _seguir(self, run, r, objetivo):
        with self.db.connect() as c:
            guardados = set(c.scalars(sa.select(sim_cuts.c.stamp).where(sim_cuts.c.run_id == run["id"], sim_cuts.c.stamp > r.hasta)))
            dias = simulation.dias_recorridos(c, run, r.hasta[:10], objetivo[:10])
            cortes = [x for d in dias for x in self._cortes(c, run, d, guardados, r.ident)]
        r.dias += len(dias) - 1
        r.sumar([x for x in cortes if r.hasta < x[1] <= objetivo], objetivo)

    def _recorrer(self, run, r, stamp):
        ident, rueda = r.ident, r.rueda
        if run["random_from"] != rueda.get("random_from"):  # siguió al azar después del último día real (decisión 209)
            rueda["random_from"] = run["random_from"]
            with r.memoria.begin() as c:
                c.execute(sim_runs.update().where(sim_runs.c.id == rueda["id"]).values(random_from=run["random_from"]))
        with self.db.connect() as c:
            empresas = self._que_seguia(c, run, stamp)
            # los días reales grabados están en la base de Broker, no en la que se usa para comparar (decisión 173)
            if run.get("replay") and self.precios[0] != (run["id"], stamp, run["random_from"], empresas):  # los mismos para todas en ese corte
                self.precios = (run["id"], stamp, run["random_from"], empresas), simulation.datos_del_corte(c, run, stamp, empresas)
            data = {**self.precios[1], "assets": [dict(a) for a in self.precios[1]["assets"]]} if run.get("replay") else None
        precios, cadas = self.relojes[stamp[:10]]
        if getattr(self, "corte", None) != stamp:
            self.corte, self.tecnicas = stamp, {}
        token = RECORDADAS.set(self.tecnicas)
        try:
            with leer_de(self.db, run["account_id"]), r.memoria.begin() as c:
                if not simulation.store_cut(c, rueda, datetime.strptime(stamp, "%Y-%m-%d %H:%M"), data=data, estrategia=r.estrategia, empresas=empresas,
                                            relojes=(cadas[ident], precios)):
                    return
                vista = c.scalar(sa.select(sim_cuts.c.data).where(sim_cuts.c.run_id == rueda["id"], sim_cuts.c.stamp == stamp))
                c.execute(sim_cuts.delete().where(sim_cuts.c.run_id == rueda["id"], sim_cuts.c.stamp < stamp))
        finally:
            RECORDADAS.reset(token)
        medida = {"estrategia": ident, **repaso.medir(vista, stamp[:10], r.cierre)}
        # decisión 310: las proyecciones acumuladas van solo en el último del día de cada estrategia; `guardar` las borraba en el siguiente
        for n, (corrida, (autor, hora, v, *resto), mas) in enumerate(self.sin_anotar):
            if autor == ident and hora[:10] == stamp[:10] and "dayProjections" in v:
                self.sin_anotar[n] = corrida, (autor, hora, {k: x for k, x in v.items() if k != "dayProjections"}, *resto), mas
        self.sin_anotar.append((run["id"], (ident, stamp, vista, medida, run["id"]), {"ruedas": r.dias, "companies": repaso.por_empresa(vista, stamp[:10], r.cierre)}))
        if time.monotonic() - self.anotado >= ANOTA:
            self._anotar()
        if stamp[11:] == simulation.HORA_CIERRE:
            r.cierre = repaso.al_cierre(vista)

    @staticmethod
    def _completas(c, run, objetivo, idents):
        precios = simulation.precios_cada(c, run, objetivo[:10])
        hechas = [(comparadas.ultima(c, i, objetivo[:10], run["id"]), ritmo.cada_simulada(c, None, strategies.load(i), precios)) for i in idents]
        # lo guardado antes de la decisión 158 no tiene el resultado de cada empresa: se rehace
        return all(f and f.stamp >= comparadas.ultimo_corte(objetivo, cada) and "companies" in f.data for f, cada in hechas)


def olvidar_otras(c, account):
    """Al empezar una simulación nueva se conserva lo comparado en la anterior (decisión 281) y se borra lo de las más viejas. Lo que
    hacía falta para seguir comparándola, no."""
    propias = sa.select(sim_runs.c.id).where(sim_runs.c.account_id == account, sim_runs.c.id.not_in(sa.select(sim_active.c.run_id)))
    viejas = c.scalars(propias.where(sim_runs.c.source != "iol").order_by(sim_runs.c.started_at.desc()).offset(1)).all()
    c.execute(sim_strategy_cuts.delete().where(sim_strategy_cuts.c.run_id.in_(viejas)))
    c.execute(sim_strategy_states.delete().where(sim_strategy_states.c.run_id.in_(propias)))


def comparacion(c, run_id, dia):
    """Las medidas de cada estrategia al último corte, en el formato del repaso de cierre de Real. None hasta que estén todas."""
    filas = [comparadas.ultima(c, i, dia, run_id) for i in elegibles(simulacion=True)]
    if not all(filas):
        return None
    return {"dia": dia, "cierre": min(f.stamp for f in filas)[11:], "ruedas": list(range(min(f.data["ruedas"] for f in filas))),
            "estrategias": [f.data["measure"] for f in filas], "faltantes": {}}



def falta(c, account):
    """La simulación de esa cuenta que terminó sin que se compararan todas las estrategias, o None."""
    run = simulation.active_run(c, account)
    return run["id"] if run and simulation.dia_terminado(c, run) and not al_dia(c, run) else None


def al_dia(c, run):
    """Si cada estrategia llegó al último corte. Solo mira las horas: la pantalla lo pregunta seguido."""
    objetivo = c.scalar(sa.select(sa.func.max(sim_cuts.c.stamp)).where(sim_cuts.c.run_id == run["id"]))
    t = sim_strategy_cuts.c
    hechas = dict(c.execute(sa.select(t.strategy_id, sa.func.max(t.stamp)).where(t.run_id == run["id"]).group_by(t.strategy_id)).all())
    if not objetivo:
        return True
    precios = simulation.precios_cada(c, run, objetivo[:10])
    return all((hechas.get(i) or "") >= comparadas.ultimo_corte(objetivo, ritmo.cada_simulada(c, None, strategies.load(i), precios)) for i in elegibles(simulacion=True))


def paso(c, run, previsto):
    """El círculo «Calibración» de la simulación. `previsto`: como lo deja `simulation.agenda`, hecho cuando el reloj pasa las 18:10."""
    if not run or previsto["status"] != "ok" or al_dia(c, run):
        return previsto
    if reposo.simulando(c, run["account_id"]) or run["id"] in reposo.pedidas(c, run["account_id"]) or reposo.comparando(c, run["id"]):
        return {**previsto, "status": "running", "detail": "Comparando las estrategias."}
    if not simulation.dia_terminado(c, run):
        return {**previsto, "status": "pending", "detail": "En pausa: se completa al reanudar."}
    return {**previsto, "status": "warning", "detail": "Faltó terminar de comparar las estrategias. Tarda unos minutos.", "note": "Falta comparar", "action": True}
