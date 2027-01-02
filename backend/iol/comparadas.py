"""La jornada de hoy de cada cuenta conectada según cada estrategia, corte a corte, para mirarla en el gráfico (decisión 144).

Es el mismo recorrido del repaso de cierre, pero mientras la rueda está en marcha: con los precios guardados, el motor mecánico y una
base en memoria. Cada corte ve solo lo que se sabía a esa hora. No opera, no consulta a IOL ni a una IA, y trabaja en un hilo propio
después del corte en vivo, sin ocupar más de la mitad del tiempo, para no demorarlo."""

import logging
import threading
import time
from datetime import datetime

import sqlalchemy as sa

from .. import central_log as log
from .. import reposo, ritmo, settings, store, strategies
from ..nivel3.tendencia_noticias import leer_de
from ..simulation_inputs import HORA_CIERRE
from ..store import (
    market_daily,
    market_ticks,
    sim_cuts,
    sim_strategy_cuts,
)
from . import cuentas, mercado, repaso
from .cuentas import elegibles

logger = logging.getLogger(__name__)
AVANCES = {}  # {cuenta: cuándo avanzó un paso su jornada de Real}, para que la calibración sepa si vale la pena esperarla
HILO = []
DE_LA_EMPRESA = ("symbol", "lots", "realized", "openResult")


class Comparadas:
    def __init__(self, db, account):
        self.db, self.account, self.run_id = db, account, None
        self.memoria, self.firma, self.cola = None, None, iter(())
        self.saldos = []  # el de IOL en cada corte en vivo
        self.cierres = {}  # el último corte del día anterior de cada estrategia, para saber lo ganado hoy

    def _objetivo(self, c):
        """El último corte en vivo con precios reales de la cuenta."""
        self.run_id = (cuentas.fila(c, self.account) or {}).get("run_id")
        return c.scalar(sa.select(sa.func.max(sim_cuts.c.stamp)).where(sim_cuts.c.run_id == self.run_id)) if self.run_id else None

    def _firma(self, c, dia):
        """Lo que obliga a recorrer todo de nuevo: otro día, otras empresas, otros parámetros u otra historia."""
        parametros = parametros_de(c, self.account)
        historia = sorted(tuple(r) for r in c.execute(sa.select(market_daily.c.symbol, sa.func.max(market_daily.c.fetched)).group_by(market_daily.c.symbol)))
        return dia, mercado.seguidas(c, self.account), parametros, historia

    def _empezar(self, dia, hasta):
        if self.memoria is not None:
            self.memoria.dispose()
        with self.db.connect() as c:
            self.cadas = {i: ritmo.cada_simulada(c, None, strategies.load(i)) for i in elegibles()}  # cada autor, a la suya
            dias, self.saldos = mercado.dias_guardados(c, dia, repaso.RUEDAS), repaso.saldos_de_iol(c, self.account)
        self.memoria = repaso.base_aparte(self.db, dias, self.account)
        with self.memoria.begin() as c:
            self.ruedas = {i: (strategies.load(i), repaso.nueva_rueda(c, i, dias[0])) for i in elegibles()}
        self.cierres = {}
        self.cola = iter([x for d in dias for x in por_autor(d, self.cadas) if x[1] <= hasta])
        self.hasta = hasta

    def paso(self, empezar=True):
        """Recorre un corte con una estrategia. Devuelve False si no hay nada pendiente. Sin `empezar`, solo termina lo que estaba en
        marcha: fuera de la línea de tiempo de Real no arranca un recorrido nuevo (decisión 270)."""
        if not empezar and self.memoria is None:
            return False
        with self.db.connect() as c:
            objetivo = self._objetivo(c)
            if not objetivo:
                return False
            if self.memoria is None:  # al abrir Broker: si ya está todo guardado, no se recorre de nuevo
                hechos = {i: leer(c, i, objetivo[:10], self.run_id) for i in elegibles()}
                # lo guardado antes de la decisión 153 no tiene la proyección de cada autor: se rehace; ídem el resultado por empresa (158)
                if all((h["stamp"] or "") >= ultimo_corte(objetivo, ritmo.cada_simulada(c, None, strategies.load(i))) and h["projections"] and h["companies"] is not None for i, h in hechos.items()):
                    return False
            firma = self._firma(c, objetivo[:10]) if empezar else self.firma
        if not empezar and objetivo[:10] != self.hasta[:10]:
            return False
        if firma != self.firma:
            self._empezar(objetivo[:10], objetivo)
            self.firma = firma
        siguiente = next(self.cola, None)
        if siguiente is None and objetivo > self.hasta:
            self._traer_precios(objetivo[:10])
            self.cola = iter([x for x in por_autor(objetivo[:10], self.cadas) if self.hasta < x[1] <= objetivo])
            self.hasta = objetivo
            siguiente = next(self.cola, None)
        if siguiente is None:
            return False
        ident, stamp = siguiente
        estrategia, run = self.ruedas[ident]
        with leer_de(self.db, self.account), self.memoria.begin() as c:
            if not repaso.un_corte(c, run, stamp, estrategia, repaso.saldo_en(self.saldos, stamp)):
                return True
            vista = c.scalar(sa.select(sim_cuts.c.data).where(sim_cuts.c.run_id == run["id"], sim_cuts.c.stamp == stamp))
            # de los días anteriores solo importan los lotes, que están en sus tablas
            c.execute(sim_cuts.delete().where(sim_cuts.c.run_id == run["id"], sim_cuts.c.stamp < stamp))
        if stamp[:10] == objetivo[:10]:
            self._guardar(ident, stamp, vista)
        else:
            self.cierres[ident] = repaso.al_cierre(vista)
        return True

    def _traer_precios(self, dia):
        with self.memoria.begin() as m, self.db.connect() as c:
            self.saldos = repaso.saldos_de_iol(c, self.account)
            desde = m.scalar(sa.select(sa.func.max(market_ticks.c.second)).where(market_ticks.c.day == dia)) or 0
            filas = [dict(r) for r in c.execute(sa.select(market_ticks).where(market_ticks.c.day == dia, market_ticks.c.second > desde)).mappings()]
            if filas:
                m.execute(market_ticks.insert(), filas)

    def _guardar(self, ident, stamp, vista):
        with self.db.begin() as c:
            previa = self.cierres.get(ident)
            guardar(c, ident, stamp, vista, {"estrategia": ident, **repaso.medir(vista, stamp[:10], previa)}, self.run_id,
                    companies=repaso.por_empresa(vista, stamp[:10], previa))


def parametros_de(c, account):
    """Los que cambian lo que decide una estrategia, del sistema y de esa cuenta."""
    filas = [(t.name, r.key, r.value) for t in (store.settings, store.account_settings)
             for r in c.execute(sa.select(t.c.key, t.c.value).where(t.c.account_id == account if t is store.account_settings else sa.true()))]
    return sorted((a, k, str(v)) for a, k, v in filas if not k.startswith(("grafico.", "iol.", "ollama.", "noticias.")) and k not in settings.DE_LA_ESTRATEGIA)


def guardar(c, ident, stamp, vista, medida, run_id, **mas):
    """Cada rueda, real o simulada, guarda lo suyo (decisiones 156 y 168), y compacta las jornadas anteriores sin borrarlas."""
    t, propias = sim_strategy_cuts, sim_strategy_cuts.c.run_id == run_id
    datos = {"result": medida["del_dia"], "buys": medida["compras"], "sells": medida["ventas"], "decisions": vista["decisions"], "orders": vista["orders"],
             **({"projections": vista["dayProjections"]} if "dayProjections" in vista else {}), "measure": medida, "graphConfig": vista.get("graphConfig"), "dayConfig": vista.get("dayConfig"), **mas,
             "assets": [{k: a.get(k) for k in DE_LA_EMPRESA} for a in vista["assets"]]}
    propias = sa.and_(propias, t.c.strategy_id == ident)
    ultima_fecha = c.scalar(sa.select(sa.func.max(t.c.stamp)).where(propias))
    # Un reinicio puede recorrer días anteriores para recuperar inventario: no reemplaza su evidencia.
    if ultima_fecha and ultima_fecha[:10] > stamp[:10]:
        return
    dia_col = sa.func.substr(t.c.stamp, 1, 10)
    por_compactar = sa.select(dia_col).where(propias, t.c.stamp < stamp[:10]).group_by(dia_col).having(sa.func.count() > 1)
    anteriores = c.execute(sa.select(t.c.stamp, t.c.data).where(propias, dia_col.in_(por_compactar)).order_by(t.c.stamp)).all()
    por_dia = {}
    for fila in anteriores:
        por_dia.setdefault(fila.stamp[:10], []).append(fila)
    for filas in por_dia.values():
        if len(filas) <= 1:
            continue
        cierre = filas[-1]
        decisiones = [d for f in filas for d in (f.data.get("dayDecisions") or
                       [{**d, "stamp": f.stamp[11:]} for d in f.data["decisions"]])]
        c.execute(t.update().where(propias, t.c.stamp == cierre.stamp).values(
            data={**cierre.data, "dayDecisions": decisiones}))
        c.execute(t.delete().where(propias, t.c.stamp.in_([f.stamp for f in filas[:-1]])))
    c.execute(t.delete().where(propias, t.c.stamp == stamp))
    # Las proyecciones acumuladas quedan en el último corte DE CADA DÍA.
    previa = c.execute(sa.select(t).where(propias, t.c.stamp.startswith(stamp[:10]))
                      .order_by(t.c.stamp.desc()).limit(1)).first()
    if previa and previa.data.get("projections") and previa.stamp < stamp:
        c.execute(t.update().where(propias, t.c.stamp == previa.stamp).values(
            data={k: v for k, v in previa.data.items() if k != "projections"}))
    c.execute(t.insert().values(run_id=run_id, strategy_id=ident, stamp=stamp, data=datos, made_at=int(time.time())))


def ultima(c, ident, dia, run_id):
    t, propias = sim_strategy_cuts, sim_strategy_cuts.c.run_id == run_id
    return c.execute(sa.select(t.c.stamp, t.c.data).where(propias, t.c.strategy_id == ident, t.c.stamp.startswith(dia))
                     .order_by(t.c.stamp.desc()).limit(1)).first()


def cortes(dia, frecuencia):
    return [f"{dia} {m // 60:02d}:{m % 60:02d}" for m in ritmo.cortes(frecuencia)] + [f"{dia} {HORA_CIERRE}"]


def por_autor(dia, cadas, tambien=()):
    """[(estrategia, corte)] de ese día por hora, cada autor con su frecuencia (decisión 261). `tambien`: cortes que se suman a todos."""
    suyos = {i: {*cortes(dia, f), *tambien} for i, f in cadas.items()}
    return [(i, s) for s in sorted(set().union(*suyos.values())) for i in cadas if s in suyos[i]]


def ultimo_corte(objetivo, frecuencia):
    return max((s for s in cortes(objetivo[:10], frecuencia) if s <= objetivo), default="")


def leer(c, ident, dia, run_id):
    """Lo que esa estrategia lleva hecho en `dia`: sus decisiones y proyecciones de cada corte, sus órdenes simuladas y sus lotes."""
    t, propias = sim_strategy_cuts, sim_strategy_cuts.c.run_id == run_id
    filas = c.execute(sa.select(t.c.stamp, t.c.data).where(propias, t.c.strategy_id == ident, t.c.stamp.startswith(dia)).order_by(t.c.stamp)).all()
    if not filas:
        return {"stamp": None, "result": None, "buys": 0, "sells": 0, "decisions": [], "orders": [], "assets": [], "projections": [], "companies": None}
    ultima = filas[-1].data
    return {"stamp": filas[-1].stamp, **{k: ultima[k] for k in ("result", "buys", "sells")}, "orders": ultima["orders"], "assets": ultima["assets"],
            "projections": ultima.get("projections") or [], "companies": ultima.get("companies"),
            "decisions": [d for f in filas for d in (f.data.get("dayDecisions") or [{**d, "stamp": f.stamp[11:]} for d in f.data["decisions"]])]}


def resumen(c, run, dia, en_uso):
    """El resultado de hoy de cada estrategia, para compararlas de un vistazo, en total y por empresa (`companies`, decisión 158). La que opera muestra lo que Broker hizo en vivo."""
    filas = {i: ultima(c, i, dia, run["id"]) for i in elegibles(run.get("source") != "iol")}
    vivo = repaso.en_vivo(c, run, dia)
    salida = []
    for ident in elegibles(run.get("source") != "iol"):
        fila = filas.get(ident)
        if ident == en_uso and vivo:
            salida.append({"id": ident, "stamp": vivo["hasta"], "result": vivo["del_dia"], "buys": vivo["compras"], "sells": vivo["ventas"],
                           "companies": repaso.en_vivo_por_empresa(c, run, dia)})
        else:
            salida.append({"id": ident, "stamp": fila.stamp if fila else None, **{k: fila.data[k] if fila else None for k in ("result", "buys", "sells")},
                           "companies": fila.data.get("companies") if fila else None})
    return salida


def puede_empezar(c, account, now):
    """En la rueda, hasta la calibración, o si esa cuenta pidió la que faltaba."""
    return reposo.real(c, now) and reposo.minuto(now) < reposo.CALIBRACION or bool(reposo.dias_pedidos(c, account))


def una_vuelta(db, vivas, now=None):
    """Un paso de cada cuenta conectada. `vivas`: {cuenta: Comparadas}. Devuelve si alguna tenía algo pendiente. Con `now` respeta la
    línea de tiempo de Real."""
    with db.connect() as c:
        conectadas = {f["account_id"]: now is None or puede_empezar(c, f["account_id"], now) for f in cuentas.conectadas(c)}
    for account in [a for a in vivas if a not in conectadas]:
        vivas.pop(account)
    hubo = False
    for account, empezar in conectadas.items():
        if vivas.setdefault(account, Comparadas(db, account)).paso(empezar):
            AVANCES[account], hubo = time.monotonic(), True
    return hubo


def andando():
    """Si el hilo que recorre la jornada está vivo en este programa."""
    return any(h.is_alive() for h in HILO)


def mirar(db):
    """Hilo propio: después de cada corte en vivo, lo recorre con cada estrategia, de a un paso por vez. La simulación que se esté mirando
    (decisión 156) va en procesos aparte y acá solo se los abre y se los cierra (decisión 281)."""
    from ..comparar_sim import Equipo

    def ciclo():
        log.EN_SILENCIO.set(True)
        vivas, equipo, revisado = {}, Equipo(db), 0
        while True:
            inicio, hubo = time.monotonic(), False
            try:
                hubo = una_vuelta(db, vivas, datetime.now(mercado.ZONA))
            except Exception as exc:  # noqa: BLE001 - es solo para mirar: nunca detiene la jornada
                logger.error("Comparación en vivo: pasada interrumpida (%s)", type(exc).__name__)
                vivas = {}
                time.sleep(60)
            if time.monotonic() - revisado >= 1:
                try:
                    equipo.revisar()
                except Exception as exc:  # noqa: BLE001 - ídem: la simulación sigue sin la comparación
                    logger.error("Comparación de la simulación: pasada interrumpida (%s)", type(exc).__name__)
                    time.sleep(10)
                revisado = time.monotonic()
            if hubo:
                time.sleep(time.monotonic() - inicio)
            else:
                reposo.dormir(1)
    hilo = threading.Thread(target=ciclo, daemon=True, name="comparadas")
    hilo.start()
    HILO[:] = [hilo]
    return hilo
