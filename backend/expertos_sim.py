"""La simulación en curso según cada estrategia, corte a corte (decisión 156): lo mismo que se ve en Real (decisión 144).

Recorre la misma curva inventada, con el mismo capital y las mismas comisiones, siempre con el motor mecánico y en una base en
memoria. No toca lo que decidió la simulación ni la frena (decisión 273): si no da abasto queda atrás y termina después. Si Broker se reinicia, retoma desde los últimos días simulados, no desde el principio."""

from datetime import datetime

import sqlalchemy as sa

from . import empresas_sim, news, reposo, ritmo, simulation, strategies
from .iol import comparadas, repaso
from .iol.cuentas import elegibles
from .nivel1.ejecutor import RECORDADAS
from .nivel3.tendencia_noticias import leer_de
from .store import sim_active, sim_cuts, sim_runs, sim_strategy_cuts, state

RUEDAS = 3  # días simulados que se vuelven a recorrer al empezar


def elegida(c, vistas=()):
    """La simulación que alguien está mirando y hay que comparar, o None. En Real no se calcula: ahí la computadora es para los precios
    reales. En pausa tampoco (decisión 270). La que terminó se completa si este Broker la vio andar (`vistas`) o si se pidió."""
    miradas = [dict(r) for r in c.execute(sa.select(sim_runs).join(sim_active, sim_active.c.run_id == sim_runs.c.id).order_by(sim_runs.c.started_at.desc())).mappings()
               if news.selected_mode(c, r["account_id"]) == "simulation"]
    andando = next((r for r in miradas if reposo.simulando(c, r["account_id"])), None)
    return andando or next((r for r in miradas if r["id"] in reposo.pedidas(c, r["account_id"]) 
                            or (r["id"] in vistas or (r["started_at"] or 0) >= reposo.INICIADO.timestamp()) and simulation.dia_terminado(c, r)), None)


class Expertos:
    def __init__(self, db):
        self.db, self.memoria, self.firma, self.cola, self.empresas = db, None, None, iter(()), ({}, None)
        self.precios = (None, None)  # (corte, sus precios), en días reales
        self.cierres = {}  # el último corte del día anterior de cada estrategia, para saber lo ganado hoy
        self.pedida = None  # (cuenta, simulación) si se está haciendo a pedido
        self.vistas = set()  # las simulaciones que anduvieron desde que se abrió Broker

    def _empezar(self, run, objetivo):
        if self.memoria is not None:
            self.memoria.dispose()
        self.memoria = repaso.base_aparte(self.db, [], run["account_id"])
        with self.db.connect() as c:
            self.relojes = {}  # {día: (cada cuánto hay precio, {autor: cada cuánto decide})}
            guardados = set(c.scalars(sa.select(sim_cuts.c.stamp).where(sim_cuts.c.run_id == run["id"])))
            dias = simulation.dias_recorridos(c, run, simulation.primer_dia(run), objetivo[:10])
            cortes = [x for d in dias[-RUEDAS:] for x in self._cortes(c, run, d, guardados)]
        self.dias = len(dias[-RUEDAS:])
        self.ruedas = {}
        with self.memoria.begin() as c:
            for i in elegibles():
                rueda = repaso.nueva_rueda(c, i, simulation.primer_dia(run)) | {"curve": run["curve"], "source": "simulado", "replay": run["replay"]}
                c.execute(sim_runs.update().where(sim_runs.c.id == rueda["id"]).values(curve=run["curve"], source="simulado", replay=run["replay"]))
                self.ruedas[i] = (strategies.load(i), rueda)
        self.cierres = {}
        primero = min((s for s in guardados if s[:10] == dias[-1]), default="") if len(dias) == 1 else ""
        self.cola = iter([x for x in cortes if primero <= x[1] <= objetivo])
        self.hasta = objetivo

    def _cortes(self, c, run, dia, guardados):
        """Los de la frecuencia de cada autor ese día (decisión 268) y los que hizo la simulación fuera de la suya (el primero, a la hora en
        que empezó)."""
        precios = simulation.precios_cada(c, run, dia)
        cadas = {i: ritmo.cada_simulada(c, None, strategies.load(i), precios) for i in elegibles()}
        propia = ritmo.cada_simulada(c, run["account_id"], precios=precios)
        self.relojes[dia] = precios, cadas
        return comparadas.por_autor(dia, cadas, {s for s in guardados if s[:10] == dia} - set(comparadas.cortes(dia, propia)))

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

    def _paso(self):
        self.pedida = None
        with self.db.connect() as c:
            self.vistas |= {*c.scalars(sa.select(sim_active.c.run_id).join(state, state.c.account_id == sim_active.c.account_id).where(state.c.paused.is_(False)))}
            run = elegida(c, self.vistas)
            anda = bool(run) and reposo.simulando(c, run["account_id"])
            if run and not anda and run["id"] in reposo.pedidas(c, run["account_id"]):
                self.pedida = run["account_id"], run["id"]
                self.vistas.add(run["id"])
            objetivo = c.scalar(sa.select(sa.func.max(sim_cuts.c.stamp)).where(sim_cuts.c.run_id == run["id"])) if run else None
            if not objetivo:
                return False
            if self.memoria is None and self._completas(c, run, objetivo):  # al abrir Broker: si ya está todo guardado, no se recorre de nuevo
                return False
            # terminada, cambiar un parámetro no la hace recorrer de nuevo
            firma = self.firma if not anda and self.firma and self.firma[0] == run["id"] else (run["id"], comparadas.parametros_de(c, run["account_id"]))
        if firma != self.firma:
            self._empezar(run, objetivo)
            self.firma = firma
        siguiente = next(self.cola, None)
        if siguiente is None and objetivo > self.hasta:
            with self.db.connect() as c:
                guardados = set(c.scalars(sa.select(sim_cuts.c.stamp).where(sim_cuts.c.run_id == run["id"], sim_cuts.c.stamp > self.hasta)))
                dias = simulation.dias_recorridos(c, run, self.hasta[:10], objetivo[:10])
                cortes = [x for d in dias for x in self._cortes(c, run, d, guardados)]
            self.dias += len(dias) - 1
            self.cola = iter([x for x in cortes if self.hasta < x[1] <= objetivo])
            self.hasta = objetivo
            siguiente = next(self.cola, None)
        if siguiente is None:
            return False
        ident, stamp = siguiente
        estrategia, rueda = self.ruedas[ident]
        if run["random_from"] != rueda.get("random_from"):  # siguió al azar después del último día real (decisión 209)
            rueda["random_from"] = run["random_from"]
            with self.memoria.begin() as c:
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
            with leer_de(self.db, run["account_id"]), self.memoria.begin() as c:
                if not simulation.store_cut(c, rueda, datetime.strptime(stamp, "%Y-%m-%d %H:%M"), data=data, estrategia=estrategia, empresas=empresas,
                                            relojes=(cadas[ident], precios)):
                    return True
                vista = c.scalar(sa.select(sim_cuts.c.data).where(sim_cuts.c.run_id == rueda["id"], sim_cuts.c.stamp == stamp))
                c.execute(sim_cuts.delete().where(sim_cuts.c.run_id == rueda["id"], sim_cuts.c.stamp < stamp))
        finally:
            RECORDADAS.reset(token)
        medida = {"estrategia": ident, **repaso.medir(vista, stamp[:10], self.cierres.get(ident))}
        with self.db.begin() as c:
            if c.scalar(sa.select(sim_active.c.run_id).where(sim_active.c.run_id == run["id"])):  # pudo empezar otra mientras tanto
                comparadas.guardar(c, ident, stamp, vista, medida, run["id"], ruedas=self.dias,
                                   companies=repaso.por_empresa(vista, stamp[:10], self.cierres.get(ident)))
        if stamp[11:] == simulation.HORA_CIERRE:
            self.cierres[ident] = repaso.al_cierre(vista)
        return True

    @staticmethod
    def _completas(c, run, objetivo):
        precios = simulation.precios_cada(c, run, objetivo[:10])
        hechas = [(comparadas.ultima(c, i, objetivo[:10], run["id"]), ritmo.cada_simulada(c, None, strategies.load(i), precios)) for i in elegibles()]
        # lo guardado antes de la decisión 158 no tiene el resultado de cada empresa: se rehace
        return all(f and f.stamp >= comparadas.ultimo_corte(objetivo, cada) and "companies" in f.data for f, cada in hechas)


def olvidar_otras(c, account):
    """Al empezar una simulación nueva, lo comparado en las anteriores de esa cuenta ya no se mira."""
    c.execute(sim_strategy_cuts.delete().where(sim_strategy_cuts.c.run_id.in_(
        sa.select(sim_runs.c.id).where(sim_runs.c.account_id == account, sim_runs.c.id.not_in(sa.select(sim_active.c.run_id))))))


def comparacion(c, run_id, dia):
    """Las medidas de cada estrategia al último corte, en el formato del repaso de cierre de Real. None hasta que estén todas."""
    filas = [comparadas.ultima(c, i, dia, run_id) for i in elegibles()]
    if not all(filas):
        return None
    return {"dia": dia, "cierre": min(f.stamp for f in filas)[11:], "ruedas": list(range(min(f.data["ruedas"] for f in filas))),
            "estrategias": [f.data["measure"] for f in filas], "faltantes": {}}



def falta(c, account):
    """La simulación de esa cuenta que terminó sin que se compararan todas las estrategias, o None."""
    run = simulation.active_run(c, account)
    return run["id"] if run and simulation.dia_terminado(c, run) and not _al_dia(c, run) else None


def _al_dia(c, run):
    """Si cada estrategia llegó al último corte. Solo mira las horas: la pantalla lo pregunta seguido."""
    objetivo = c.scalar(sa.select(sa.func.max(sim_cuts.c.stamp)).where(sim_cuts.c.run_id == run["id"]))
    t = sim_strategy_cuts.c
    hechas = dict(c.execute(sa.select(t.strategy_id, sa.func.max(t.stamp)).where(t.run_id == run["id"]).group_by(t.strategy_id)).all())
    if not objetivo:
        return True
    precios = simulation.precios_cada(c, run, objetivo[:10])
    return all((hechas.get(i) or "") >= comparadas.ultimo_corte(objetivo, ritmo.cada_simulada(c, None, strategies.load(i), precios)) for i in elegibles())


def paso(c, run, previsto):
    """El círculo «Calibración» de la simulación. `previsto`: como lo deja `simulation.agenda`, hecho cuando el reloj pasa las 18:10."""
    if not run or previsto["status"] != "ok" or _al_dia(c, run):
        return previsto
    if reposo.simulando(c, run["account_id"]) or run["id"] in reposo.pedidas(c, run["account_id"]) or reposo.comparando(c, run["id"]):
        return {**previsto, "status": "running", "detail": "Comparando las estrategias."}
    if not simulation.dia_terminado(c, run):
        return {**previsto, "status": "pending", "detail": "En pausa: se completa al reanudar."}
    return {**previsto, "status": "warning", "detail": "Faltó terminar de comparar las estrategias. Tarda unos minutos.", "note": "Falta comparar", "action": True}
