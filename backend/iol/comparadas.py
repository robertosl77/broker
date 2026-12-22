"""La jornada de hoy según cada estrategia, corte a corte, para mirarla en el gráfico (decisión 144).

Es el mismo recorrido del repaso de cierre, pero mientras la rueda está en marcha: con los precios guardados, el motor mecánico y una
base en memoria. Cada corte ve solo lo que se sabía a esa hora. No opera, no consulta a IOL ni a una IA, y trabaja en un hilo propio
después del corte en vivo, sin ocupar más de la mitad del tiempo, para no demorarlo."""

import logging
import threading
import time

import sqlalchemy as sa

from .. import central_log as log
from .. import store, strategies
from ..simulation_inputs import APERTURA, CIERRE
from ..store import market_daily, market_ticks, sim_cuts, sim_runs, strategy_cuts
from . import mercado, repaso
from .cuentas import elegibles

logger = logging.getLogger(__name__)
ESPERA = 5  # segundos entre dos miradas cuando no hay nada que hacer
DE_LA_EMPRESA = ("symbol", "lots", "realized", "openResult")


class Comparadas:
    def __init__(self, db):
        self.db, self.memoria, self.firma, self.cola = db, None, None, iter(())
        self.saldos = []  # el de IOL en cada corte en vivo
        self.cierres = {}  # el último corte del día anterior de cada estrategia, para saber lo ganado hoy

    def _objetivo(self, c):
        """El último corte en vivo con precios reales, de cualquier cuenta."""
        return c.scalar(sa.select(sa.func.max(sim_cuts.c.stamp)).join(sim_runs, sim_runs.c.id == sim_cuts.c.run_id).where(sim_runs.c.source == "iol"))

    def _firma(self, c, dia):
        """Lo que obliga a recorrer todo de nuevo: otro día, otras empresas, otros parámetros u otra historia."""
        parametros = sorted((r.key, str(r.value)) for r in c.execute(sa.select(store.settings.c.key, store.settings.c.value)) if not r.key.startswith("iol."))
        historia = sorted(tuple(r) for r in c.execute(sa.select(market_daily.c.symbol, sa.func.max(market_daily.c.fetched)).group_by(market_daily.c.symbol)))
        return dia, mercado.seguidas(c), parametros, historia

    def _empezar(self, dia, hasta):
        if self.memoria is not None:
            self.memoria.dispose()
        with self.db.connect() as c:
            dias, self.saldos = mercado.dias_guardados(c, dia, repaso.RUEDAS), repaso.saldos_de_iol(c)
        self.memoria = repaso.base_aparte(self.db, dias)
        with self.memoria.begin() as c:
            self.ruedas = {i: (strategies.load(i), repaso.nueva_rueda(c, i, dias[0])) for i in elegibles()}
        self.cierres = {}
        self.cola = iter([(i, s) for d in dias for s in _cortes(d) if s <= hasta for i in self.ruedas])
        self.hasta = hasta

    def paso(self):
        """Recorre un corte con una estrategia. Devuelve False si no hay nada pendiente."""
        with self.db.connect() as c:
            objetivo = self._objetivo(c)
            if not objetivo:
                return False
            if self.memoria is None:  # al abrir Broker: si ya está todo guardado, no se recorre de nuevo
                hechos = {i: leer(c, i, objetivo[:10]) for i in elegibles()}
                # lo guardado antes de la decisión 153 no tiene la proyección de cada autor: se rehace
                if all((h["stamp"] or "") >= _ultimo_corte(objetivo) and h["projections"] for h in hechos.values()):
                    return False
            firma = self._firma(c, objetivo[:10])
        if firma != self.firma:
            self._empezar(objetivo[:10], objetivo)
            self.firma = firma
        siguiente = next(self.cola, None)
        if siguiente is None and objetivo > self.hasta:
            self._traer_precios(objetivo[:10])
            self.cola = iter([(i, s) for s in _cortes(objetivo[:10]) if self.hasta < s <= objetivo for i in self.ruedas])
            self.hasta = objetivo
            siguiente = next(self.cola, None)
        if siguiente is None:
            return False
        ident, stamp = siguiente
        estrategia, run = self.ruedas[ident]
        with self.memoria.begin() as c:
            if not repaso.un_corte(c, run, stamp, estrategia, repaso.saldo_en(self.saldos, stamp)):
                return True
            vista = c.scalar(sa.select(sim_cuts.c.data).where(sim_cuts.c.run_id == run["id"], sim_cuts.c.stamp == stamp))
            # de los días anteriores solo importan los lotes, que están en sus tablas
            c.execute(sim_cuts.delete().where(sim_cuts.c.run_id == run["id"], sim_cuts.c.stamp < stamp))
        if stamp[:10] == objetivo[:10]:
            self._guardar(ident, stamp, vista)
        else:
            self.cierres[ident] = {k: vista[k] for k in ("realized", "openResult")}
        return True

    def _traer_precios(self, dia):
        with self.memoria.begin() as m, self.db.connect() as c:
            self.saldos = repaso.saldos_de_iol(c)
            desde = m.scalar(sa.select(sa.func.max(market_ticks.c.second)).where(market_ticks.c.day == dia)) or 0
            filas = [dict(r) for r in c.execute(sa.select(market_ticks).where(market_ticks.c.day == dia, market_ticks.c.second > desde)).mappings()]
            if filas:
                m.execute(market_ticks.insert(), filas)

    def _guardar(self, ident, stamp, vista):
        hoy = repaso.medir(vista, stamp[:10], self.cierres.get(ident))
        datos = {"result": hoy["del_dia"], "buys": hoy["compras"], "sells": hoy["ventas"], "decisions": vista["decisions"], "orders": vista["orders"],
                 "projections": vista["dayProjections"],
                 "assets": [{k: a.get(k) for k in DE_LA_EMPRESA} for a in vista["assets"]]}
        with self.db.begin() as c:
            c.execute(strategy_cuts.delete().where(sa.or_(
                sa.func.substr(strategy_cuts.c.stamp, 1, 10) != stamp[:10],
                sa.and_(strategy_cuts.c.strategy_id == ident, strategy_cuts.c.stamp == stamp))))
            # las proyecciones de todo el día van solo en el último corte
            previa = c.execute(sa.select(strategy_cuts).where(strategy_cuts.c.strategy_id == ident).order_by(strategy_cuts.c.stamp.desc()).limit(1)).first()
            if previa and previa.data.get("projections") and previa.stamp < stamp:
                c.execute(strategy_cuts.update().where(strategy_cuts.c.strategy_id == ident, strategy_cuts.c.stamp == previa.stamp).values(
                    data={k: v for k, v in previa.data.items() if k != "projections"}))
            c.execute(strategy_cuts.insert().values(strategy_id=ident, stamp=stamp, data=datos))


def _cortes(dia):
    return [f"{dia} {m // 60:02d}:{m % 60:02d}" for m in range(APERTURA, CIERRE + 1, 10)]


def _ultimo_corte(objetivo):
    return max((s for s in _cortes(objetivo[:10]) if s <= objetivo), default="")


def leer(c, ident, dia):
    """Lo que esa estrategia lleva hecho en `dia`: sus decisiones y proyecciones de cada corte, sus órdenes simuladas y sus lotes."""
    filas = c.execute(sa.select(strategy_cuts.c.stamp, strategy_cuts.c.data).where(
        strategy_cuts.c.strategy_id == ident, strategy_cuts.c.stamp.startswith(dia)).order_by(strategy_cuts.c.stamp)).all()
    if not filas:
        return {"stamp": None, "result": None, "buys": 0, "sells": 0, "decisions": [], "orders": [], "assets": [], "projections": []}
    ultima = filas[-1].data
    return {"stamp": filas[-1].stamp, **{k: ultima[k] for k in ("result", "buys", "sells")}, "orders": ultima["orders"], "assets": ultima["assets"],
            "projections": ultima.get("projections") or [],
            "decisions": [{**d, "stamp": f.stamp[11:]} for f in filas for d in f.data["decisions"]]}


def resumen(c, run, dia, en_uso):
    """El resultado de hoy de cada estrategia, para compararlas de un vistazo. La que opera muestra lo que Broker hizo en vivo."""
    ultimos = sa.select(strategy_cuts.c.strategy_id, sa.func.max(strategy_cuts.c.stamp).label("stamp")).where(
        strategy_cuts.c.stamp.startswith(dia)).group_by(strategy_cuts.c.strategy_id).subquery()
    filas = {r.strategy_id: r for r in c.execute(sa.select(strategy_cuts).join(ultimos, sa.and_(
        ultimos.c.strategy_id == strategy_cuts.c.strategy_id, ultimos.c.stamp == strategy_cuts.c.stamp)))}
    vivo = repaso.en_vivo(c, run, dia)
    salida = []
    for ident in elegibles():
        fila = filas.get(ident)
        if ident == en_uso and vivo:
            salida.append({"id": ident, "stamp": vivo["hasta"], "result": vivo["del_dia"], "buys": vivo["compras"], "sells": vivo["ventas"]})
        else:
            salida.append({"id": ident, "stamp": fila.stamp if fila else None, **{k: fila.data[k] if fila else None for k in ("result", "buys", "sells")}})
    return salida


def mirar(db):
    """Hilo propio: después de cada corte en vivo, lo recorre con cada estrategia."""
    def ciclo():
        log.EN_SILENCIO.set(True)
        comparadas = Comparadas(db)
        while True:
            inicio, hubo = time.monotonic(), False
            try:
                hubo = comparadas.paso()
            except Exception as exc:  # noqa: BLE001 - es solo para mirar: nunca detiene la jornada
                logger.error("Comparación en vivo: pasada interrumpida (%s)", type(exc).__name__)
                comparadas = Comparadas(db)
                time.sleep(60)
            time.sleep(time.monotonic() - inicio if hubo else ESPERA)
    hilo = threading.Thread(target=ciclo, daemon=True, name="comparadas")
    hilo.start()
    return hilo
