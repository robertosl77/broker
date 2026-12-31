"""La jornada con precios reales (decisión 135): Broker decide con lo que pasa en IOL y NO envía ninguna orden.

Es una rueda igual a la simulada (mismos niveles, estrategia, controles y registro) con dos diferencias: el reloj es el real y los precios
son de IOL. Las órdenes van al intermediario simulado, que las da por ejecutadas solo si el
precio real pasó por ahí. No existe ningún camino hacia IOL para una orden: el cliente solo sabe consultar.

Lo que hay de verdad en IOL se lee en cada corte y va aparte: Broker opina si vendería esos lotes, sin mezclarlos con los
simulados. La rueda sigue de un día al otro, con sus lotes, hasta que se desconecta la cuenta."""

import logging
import threading
import time
import uuid
from datetime import datetime, timedelta

import sqlalchemy as sa

from .. import central_log as log
from .. import cycle, news, reposo, ritmo, settings, simulation, strategies
from ..intermediario import simulado
from ..nivel2.proyector import PRECALCULADAS
from ..nivel3 import decisor
from ..nivel4.autorizador import autorizar
from ..nivel4.horario import se_puede_operar
from ..panel_simulado import resumen_decisiones
from ..scenario import indicators
from ..simulation_inputs import (
    APERTURA,
    CIERRE,
    HORA_CIERRE,
    ZONA,
    datos_nivel1,
    mercado_abierto,
    minutos,
    precio_actual,
)
from ..store import central_log, exclusive, iol_accounts, sim_cuts, sim_runs
from . import cierre as cierre_antes
from . import cuentas, empresas, enlaces, mercado, repaso, vivo
from .cliente import IolError

logger = logging.getLogger(__name__)
FAVORITOS_CADA = 600  # segundos
TENENCIAS_CADA = 285  # segundos: 5 minutos, menos lo que tarda un corte
_SIN_OPERACIONES = {}  # {cuenta: (rueda, corte)}: el último que no se analizó porque la bolsa cerró antes, para no mirarlo de nuevo


def rueda(c, account):
    """La rueda con precios reales de la cuenta, o None si todavía no empezó."""
    return c.execute(sa.select(sim_runs).join(iol_accounts, iol_accounts.c.run_id == sim_runs.c.id)
                     .where(iol_accounts.c.account_id == account)).mappings().first()


def _crear(c, account, now):
    run = {"id": uuid.uuid4().hex, "account_id": account, "real_anchor": int(now.timestamp()), "virtual_anchor": int(now.timestamp()),
           "speed": 1, "curve": 0, "first_day": now.date().isoformat(), "started_at": int(now.timestamp()), "source": "iol"}
    c.execute(sim_runs.insert().values(**run))
    c.execute(iol_accounts.update().where(iol_accounts.c.account_id == account).values(run_id=run["id"]))
    return run


def corte_vigente(now, frecuencia):
    """El corte que corresponde analizar a esta hora, o None. Espera un minuto: es lo que tarda en cerrarse su barra."""
    t = now - timedelta(seconds=mercado.TOLERANCIA)
    m = t.hour * 60 + t.minute
    if t.weekday() >= 5 or m < APERTURA:
        return None
    m = ritmo.corte(m, frecuencia)
    return f"{t.date().isoformat()} {m // 60:02d}:{m % 60:02d}"


def _ultimo(c, run):
    return c.scalar(sa.select(sa.func.max(sim_cuts.c.stamp)).where(sim_cuts.c.run_id == run["id"])) if run else None


def ultimo_dia(c, run):
    return (_ultimo(c, run) or "")[:10] or None


def pendiente(c, account, now):
    """(fila de la cuenta, corte por analizar) o (None, None)."""
    row, stamp = cuentas.fila(c, account), corte_vigente(now, ritmo.cada(c, account))
    if not row or not row["secret"] or row["paused"] or not stamp or not mercado.hay_rueda(c, stamp[:10]):
        return None, None
    if (_ultimo(c, rueda(c, account)) or "") >= stamp:
        return None, None
    return dict(row), stamp


def _cartera(posicion, stamp, config, salidas, autores):
    """Los lotes de IOL como los ve el nivel 3. Una posición anterior al período consultado no tiene fecha de compra."""
    return {"saldo_disponible": 0, "mercado_abierto": mercado_abierto(stamp), "ordenes_pendientes": [],
            "lotes": [{**{k: x[k] for k in ("id", "cantidad", "costo", "abierto")}, **({"autor": autores[x["id"]]} if x["id"] in autores else {}), **({**salidas[x["id"]], "restante": x["cantidad"]} if x["id"] in salidas else {})}
                      for x in posicion["lots"]]}


def _carteras(row, stamp, config, salidas, autores):
    return {p["symbol"]: _cartera(p, stamp, config, salidas, autores) for p in (row["portfolio"] or {}).get("positions") or [] if p["state"] == "OK" and p["lots"]}


def _incidencia(c, account, stamp, texto):
    """Falta crítica (I-040): se registra una vez por corte y ese corte no se analiza."""
    corte = f"{stamp[:10]}T{stamp[11:]}:00{ZONA}"
    if c.scalar(sa.select(central_log.c.id).where(central_log.c.account_id == account, central_log.c.cut == corte,
                                                 central_log.c.code == "IOL_SIN_DATOS").limit(1)):
        return
    log.record(c, account, day=stamp[:10], mode="real", level="4", component="iol", cut=corte, kind=log.INCIDENCIA,
               result="OMITIDO", code="IOL_SIN_DATOS", severity="CRITICA", reason=texto)


def avanzar(db, account, now):
    """Analiza el corte que toca, si toca. Devuelve su hora o None."""
    with db.connect() as c:
        row, stamp = pendiente(c, account, now)
    if not row or _SIN_OPERACIONES.get(account) == (row["run_id"], stamp):
        return None
    with db.connect() as c:
        reglas = ritmo.de(c, account, real=True)
        data = mercado.snapshot(c, stamp, account, row["run_id"], True)
    if data.get("closed_early"):
        with db.connect() as c:
            run = rueda(c, account)
            anterior = _ultimo(c, run)
            if anterior and anterior[:10] == stamp[:10] and simulation.cerro_antes(c, run, anterior):
                _SIN_OPERACIONES[account] = row["run_id"], stamp  # decisión 194: el corte que venció lo pendiente ya se hizo
                return None
    cierre = minutos(stamp) >= CIERRE
    if not data["assets"] or (not cierre and all(a["stale"] for a in data["assets"])):
        with db.begin() as c:
            _incidencia(c, account, stamp, "IOL no dio precios para este corte: no se decidió nada.")
        return None
    # lo comprado o vendido a mano se ve en este corte. Si se decide cada 1 o 2 minutos, cada 5: son tres consultas más a IOL (decisión 261)
    leido = row["portfolio"] and ritmo.efectiva(reglas) < 5 and now.timestamp() - (row["synced_at"] or 0) < TENENCIAS_CADA
    error = None if leido else cuentas.sincronizar(db, account, now)
    with db.connect() as c:
        row, config = dict(cuentas.fila(c, account)), settings.values(c, account)
        estrategia, run = strategies.active(c, account, real=True), rueda(c, account)
    if run is None:
        with exclusive(db, account) as (c, _):
            run = _crear(c, account, now)
    if error:
        data["alerts"].append(f"No se pudieron actualizar tus tenencias de IOL: {error} Se muestran las últimas conocidas.")
    # decisión 149: las compras se proponen con el saldo de IOL, el último conocido. Sin ninguno, no se propone comprar
    data["iol_cash"] = (row["portfolio"] or {}).get("cash")
    if data["iol_cash"] is None:
        data["iol_cash"] = 0
        data["alerts"].append("IOL todavía no informó tu saldo: en este corte no se proponen compras.")
    data["iol_waiting"] = enlaces.en_espera(row["portfolio"])
    # decisión 207: lo puesto en cada empresa, para el máximo por empresa. Si no se sabe cuánto costó, a lo que vale
    data["iol_costs"] = {p["symbol"]: sum(x["costo"] for x in p["lots"]) if p["lots"] else round((p.get("price") or 0) * p["qty"])
                         for p in (row["portfolio"] or {}).get("positions") or []}
    with exclusive(db, account) as (c, _):  # decisión 150: lo que el titular hizo a mano cumple la propuesta, no se suma a ella
        enlaces.sincronizar(c, account, run, row["portfolio"], config)
        data["iol_extra"] = enlaces.de_mas(c, run, row["portfolio"])
        # para las demás estrategias: el saldo como si nada de lo propuesto se hubiera comprado
        data["iol_cash_free"] = data["iol_cash"] + sum(simulado.cubierto(c, run["id"], simulado.con_saldo_real(config, data)))

    def sigue():
        with db.connect() as c:
            actual = cuentas.fila(c, account)
        return bool(actual["secret"]) and not actual["paused"] and actual["revision"] == row["revision"]
    with db.connect() as c:
        carteras = _carteras(row, stamp, config, enlaces.salidas(c, run), enlaces.autores(c, run))
    cache = simulation.precalcular(db, account, stamp, run["id"], data=data, estrategia=estrategia, sigue=sigue, cartera_iol=carteras)
    if not sigue():
        return None
    with db.connect() as c:
        if decisor.usa_noticias(config) and not news.startup_authorized(c, account, now):
            # decisión 135: acá no se envía nada, así que analizar con noticias incompletas no arriesga plata; se avisa
            data["alerts"].append("Faltan noticias del día anterior: este análisis usó las disponibles.")
    token = PRECALCULADAS.set(cache)
    try:
        with exclusive(db, account) as (c, _):
            anterior = _ultimo(c, run)
            if anterior and anterior[:10] < stamp[:10]:
                simulado.cerrar_rueda(c, account, run["id"], f"{anterior[:10]} {HORA_CIERRE}")  # Broker se apagó antes del cierre
            if not simulation.store_cut(c, run, datetime.strptime(stamp, "%Y-%m-%d %H:%M"), data=data, estrategia=estrategia, relojes=(ritmo.efectiva(reglas), ritmo.PRECIOS)):
                return None
            vista = c.scalar(sa.select(sim_cuts.c.data).where(sim_cuts.c.run_id == run["id"], sim_cuts.c.stamp == stamp))
            vista["holdings"] = _opinar(c, account, stamp, data, row, carteras, estrategia, config, cache)
            c.execute(sim_cuts.update().where(sim_cuts.c.run_id == run["id"], sim_cuts.c.stamp == stamp).values(data=vista))
    finally:
        PRECALCULADAS.reset(token)
    return stamp


def _opinar(c, account, stamp, data, row, carteras, estrategia, config, cache):
    """Qué haría Broker con lo que hay de verdad en IOL: solo la opinión, sin intermediario no hay orden posible."""
    precios = {a["symbol"]: a for a in data["assets"]}
    propias = {k[1:]: v for k, v in cache.items() if k[0] == "iol"}
    token, salida = PRECALCULADAS.set({**cache, **propias}), []
    try:
        for p in (row["portfolio"] or {}).get("positions") or []:
            a, opinion = precios.get(p["symbol"]), None
            if a and not a["stale"] and p["symbol"] in carteras and se_puede_operar(stamp, config) and not data.get("closed_early"):
                # decisión 269: opina el autor que compró cada lote. Con más de uno se muestra el que vendería
                ds = [autorizar(c, account, intencion="VENTA", instrumento={"simbolo": p["symbol"], "moneda": "ARS"},
                                corte=f"{stamp[:10]}T{stamp[11:]}:00{ZONA}", datos=datos_nivel1(a, stamp),
                                cartera={**carteras[p["symbol"]], "lotes": suyos, **({"otro_autor": otro} if otro else {})},
                                estrategia=cuida, config=config, day=stamp[:10], mode="real", intermediario=None)
                      for cuida, otro, suyos in strategies.repartir(carteras[p["symbol"]]["lotes"], estrategia)]
                r = resumen_decisiones([next((d for d in ds if d["accion"] == "VENDER"), ds[0])])[0]
                opinion = {k: r[k] for k in ("estado", "accion", "motivo", "limite", "cantidad")}
            costo = sum(x["costo"] for x in p["lots"])
            salida.append({**p, "cost": costo, "price": precio_actual(a) if a else None, "opinion": opinion})
    finally:
        PRECALCULADAS.reset(token)
    return salida


# --- precios -----------------------------------------------------------------------------------------
def recolectar(db, now):
    """Una pasada: con la primera conexión que funcione, la historia que falte y la cotización de cada empresa. Devuelve
    cuántos segundos conviene esperar de más (0 normalmente). Si IOL corta a mitad de camino, lo ya leído se guarda y se avisa
    qué empresas quedaron sin precio; la pasada siguiente empieza por ellas (decisión 148)."""
    with db.connect() as c:
        simbolos = mercado.primero_las_atrasadas(c, mercado.con_precio(c), now.date().isoformat())
        filas, faltan = cuentas.conectadas(c), mercado.falta_historia(c, simbolos, now.date())
    espera = 0
    for row in filas:
        try:
            cli = cuentas.cliente(row)
        except IolError as e:
            historias, muestras, error = [], [], e
        else:
            historias, error = _de_cada_una(faltan, lambda s, cli=cli: mercado.pedir_historia(cli, s, now.date()))
            muestras, error = ([], error) if error else _de_cada_una(simbolos, lambda s, cli=cli: mercado.tick(cli.cotizacion(s), now))
        for s, barras in historias:
            if not barras:
                continue
            with db.begin() as c:
                recortada = mercado.guardar_historia(c, s, barras, now.date())
                if recortada:
                    log.record(c, row["account_id"], day=now.date().isoformat(), mode="real", level="1", component="iol", symbol=s,
                               kind=log.INCIDENCIA, result="PARCIAL", code="HISTORIA_SIN_AJUSTAR", severity="ADVERTENCIA",
                               reason=f"La historia de {s} tiene un salto que parece un cambio de cantidad de acciones: se usa desde {recortada}.")
        leidas = {s for s, _ in muestras}
        simbolos = [s for s in simbolos if s not in leidas]
        with db.begin() as c:
            for s, m in muestras:
                mercado.guardar(c, s, m)
            if not error:
                if row["status"] != "ok":
                    cuentas.anotar(c, row, "ok")
                _de_lo_operado(c, simbolos, now)
                return 0
            motivo = f"{error} Sin precio a las {now:%H:%M}: {', '.join(simbolos)}." if error.codigo in ("LIMITE", "RED") and simbolos else str(error)
            cuentas.anotar(c, row, error.codigo, motivo)
            if error.codigo == "LIMITE":
                log.record(c, row["account_id"], day=now.date().isoformat(), mode="real", level="4", component="iol", kind=log.INCIDENCIA,
                           result="PARCIAL", code="IOL_LIMITE", severity="ADVERTENCIA", reason=motivo)
        espera = max(espera, 120 if error.codigo == "LIMITE" else 60 if error.codigo in ("CREDENCIALES", "SIN_PERMISO") else 0)
    with db.begin() as c:
        _de_lo_operado(c, simbolos, now)
    return espera


def _de_lo_operado(c, simbolos, now):
    """Las que quedaron sin cotización pueden tener operaciones recibidas en vivo (decisión 174)."""
    for s in simbolos:
        mercado.guardar_de_lo_operado(c, s, now)


def _de_cada_una(simbolos, consulta):
    """([(símbolo, respuesta)], error). Si IOL no contesta bien por una sola empresa, las demás siguen; si falla con todas o el
    problema es de la conexión, se corta ahí y se devuelve lo ya leído con el error."""
    salida, error = [], None
    for s in simbolos:
        try:
            salida.append((s, consulta(s)))
        except IolError as e:
            if e.codigo not in ("NO_EXISTE", "RESPUESTA"):
                return salida, e
            error = e
    return salida, None if salida else error


def favoritos(db, now):
    """Cada diez minutos, suma al seguimiento de cada cuenta que lo pidió sus favoritos nuevos de IOL (decisiones 146 y 168)."""
    with db.connect() as c:
        filas = [row for row in cuentas.conectadas(c) if (o := empresas.opcion_favoritos(c, row["account_id"])) and o["active"] and now.timestamp() - o["checked_at"] >= FAVORITOS_CADA]
    for row in filas:
        empresas.traer_favoritos(db, row["account_id"], cuentas.cliente(row), now)


def toca_consultar(abierto, actual, ultima, transcurrido, intervalo):
    """Limita el respaldo a una pasada por minuto y las reconsultas al intervalo de sistema."""
    return actual != ultima and (abierto or transcurrido >= intervalo)


def mirar_mercado(db):
    """Consulta de precios de cada minuto, independiente del análisis: el respaldo de lo que llega en línea (decisión 266). Fuera de la
    línea de tiempo de Real no consulta nada (decisión 270)."""
    def ciclo():
        ultima, consultada = None, 0
        while True:
            espera = 0
            try:
                now = datetime.now(mercado.ZONA)
                with db.connect() as c:
                    abierto = reposo.real(c, now)
                    intervalo = reposo.reconsulta_segundos(c)
                if mercado.en_horario(now):
                    actual = now.date(), now.hour, now.minute
                    if toca_consultar(abierto, actual, ultima, time.time() - consultada, intervalo):
                        consultada = time.time()
                        espera = recolectar(db, now)
                        ultima = actual
                else:
                    ultima = None
                if abierto:
                    favoritos(db, now)
            except Exception as exc:  # noqa: BLE001 - el mercado sigue aunque falle una pasada
                logger.error("Precios de IOL: pasada interrumpida (%s)", type(exc).__name__)
            time.sleep(espera or 60 - time.time() % 60 + 5)  # a los :05 de cada minuto
    hilo = threading.Thread(target=ciclo, daemon=True, name="iol")
    hilo.start()
    return hilo


def _barra_vigilable(now, anterior, vigilada, frecuencia, paso=5):
    """Siguiente momento a vigilar entre análisis, cada `paso` minutos y nunca después del siguiente corte pendiente.
    No reescribe decisiones ni ejecuta sobre precios aún no recibidos.
    """
    cerrada = corte_vigente(now, paso)
    if not anterior or not cerrada or anterior[:10] != cerrada[:10]:
        return None
    desde = max(anterior, vigilada or anterior)
    if desde[:10] != anterior[:10]:
        return None
    siguiente = APERTURA + ((minutos(desde) - APERTURA) // paso + 1) * paso
    limite = ritmo.siguiente(minutos(anterior), frecuencia)
    if siguiente >= limite or siguiente > minutos(cerrada):
        return None
    return f"{anterior[:10]} {siguiente // 60:02d}:{siguiente % 60:02d}"


def vigilar(db, account, now):
    """Procesa solo órdenes simuladas/stop ya definidos, sin solicitar N2/N3 a los motores.
    La cuenta se serializa con el corte normal; antes de mutar se vuelve a comprobar el reloj.
    """
    with db.connect() as c:
        row, run = cuentas.fila(c, account), rueda(c, account)
        if not row or not row["secret"] or row["paused"] or not run:
            return None
        anterior = _ultimo(c, run)
        reglas = ritmo.de(c, account, real=True)
        reloj = ritmo.efectiva(reglas), ritmo.PRECIOS
        stamp = _barra_vigilable(now, anterior, run["watched_stamp"], *reloj)
        if not stamp or not simulado.en_curso(c, [run["id"]]):
            return None
        data = mercado.snapshot(c, stamp, account, run["id"], True)
        if data.get("closed_early") or not data["assets"] or all(a["stale"] for a in data["assets"]):
            return None
    with exclusive(db, account) as (c, _):
        actual, rueda_actual = cuentas.fila(c, account), rueda(c, account)
        if not actual or not actual["secret"] or actual["paused"] or not rueda_actual or rueda_actual["id"] != run["id"]:
            return None
        if stamp != _barra_vigilable(now, _ultimo(c, rueda_actual), rueda_actual["watched_stamp"], *reloj):
            return None
        config = settings.values(c, account)
        portfolio = actual.get("portfolio") or {}
        data["iol_cash"] = portfolio.get("cash") or 0
        data["iol_waiting"] = enlaces.en_espera(portfolio)
        data["iol_costs"] = {p["symbol"]: sum(x["costo"] for x in p["lots"]) if p["lots"] else round((p.get("price") or 0) * p["qty"])
                              for p in portfolio.get("positions") or []}
        data["iol_extra"] = enlaces.de_mas(c, run, portfolio)
        config = simulado.con_saldo_real(config, data)
        estrategia = strategies.active(c, account, real=True)
        cycle._stops_en(c, account, stamp, minutos(stamp), data["assets"], estrategia, config, "real", run["id"])
        c.execute(sim_runs.update().where(sim_runs.c.id == run["id"]).values(watched_stamp=stamp))
    return stamp


def mirar_pendientes(db):
    """Reloj de vigilancia separado del motor. Con cualquier autor, mira cada minuto (decisión 266)."""
    def pasar():
        while True:
            try:
                with db.connect() as c:
                    cuentas_activas = [r["account_id"] for r in cuentas.conectadas(c) if not r["paused"]]
                now = datetime.now(mercado.ZONA)
                if mercado.en_horario(now):
                    for account in cuentas_activas:
                        vigilar(db, account, now)
            except Exception as exc:  # noqa: BLE001
                logger.error("Vigilancia de pendientes interrumpida (%s)", type(exc).__name__)
            reposo.dormir(5)
    hilo = threading.Thread(target=pasar, daemon=True, name="iol-pendientes")
    hilo.start()
    return hilo


# --- lo que ve el panel ------------------------------------------------------------------------------
def preparado(c, row, ultimo, now):
    """El día de hoy si corresponde mostrar su gráfico vacío, a la espera de precios (decisión 241), o None. Desde las 00:00 de un día de
    lunes a viernes hasta su primer corte. Los feriados los dice IOL: sin precios de hoy a poco de abrir, sigue la última jornada."""
    hoy, m = now.date().isoformat(), now.hour * 60 + now.minute
    if not row or not row["secret"] or not ultimo or ultimo[:10] >= hoy or now.weekday() >= 5 or m >= CIERRE + 2:
        return None
    return None if reposo.feriado(c, now) else hoy


def _en_blanco(c, a, anterior, dia):
    """La empresa sin precios de `dia`: queda como referencia el último conocido, que pasa a ser su cierre más reciente."""
    guardadas = [d for d in mercado.historia(c, a["symbol"], dia) if d["day"] >= anterior]
    factor = 1 if a.get("annual_volume_source") != "pesos" else 100
    nuevos = [(d["day"], d["close"], round(d["volume"] * factor / d["close"]) if factor > 1 else d["volume"]) for d in guardadas]
    if not nuevos or nuevos[0][0] > anterior:
        nuevos.insert(0, (anterior, a["prices"][-1], (a.get("volume_day") or [0])[-1]))
    dias, cierres, volumenes = zip(*nuevos, strict=True)
    precio, n = cierres[-1], mercado.RUEDAS
    return {**{k: a[k] for k in ("symbol", "name", "kind", "lots", "realized", "openResult", "older_closes", "annual_version", "annual_volume_source", "archived") if k in a},
            "prices": [precio], "volume": [0], "missing": [], "stale": False, "preopen": True, "waiting": anterior if len(dias) == 1 else dias[-1],
            "annual": [*[*a["annual"][:-1], *cierres][-n:], precio], "annual_dates": [*a["annual_dates"], *dias][-n:],
            "annual_volume": [*a["annual_volume"], *volumenes][-n:], **indicators([precio])}


def vista_preparada(c, run, dia):
    """El corte que se muestra antes del primero de `dia`. Se arma al mirarlo con el último guardado y no se guarda: ese día no tiene
    datos, así que tampoco figura entre las jornadas."""
    ultimo = _ultimo(c, run)
    if not ultimo or ultimo[:10] >= dia:
        return None
    data = c.scalar(sa.select(sim_cuts.c.data).where(sim_cuts.c.run_id == run["id"], sim_cuts.c.stamp == ultimo))
    fuera = ("iaAlert", "cutSummary", "projectionSummary", "closed_early")
    return {**{k: v for k, v in data.items() if k not in fuera}, "alerts": [], "decisions": [], "dayCuts": [], "dayDecisions": [], "dayProjections": [],
            "holdings": [{**h, "opinion": None} for h in data.get("holdings") or []],
            "assets": [_en_blanco(c, a, ultimo[:10], dia) for a in data["assets"]]}


def estado(c, account, now):
    """Resumen para la pantalla del modo Real: `phase` es el color y `text` lo que se lee."""
    row, run = cuentas.fila(c, account), rueda(c, account)
    ultimo = _ultimo(c, run)
    cortes = c.scalars(sa.select(sim_cuts.c.stamp).where(sim_cuts.c.run_id == run["id"], sim_cuts.c.stamp >= ultimo[:10])
                       .order_by(sim_cuts.c.stamp.desc())).all() if ultimo else []
    base = {"connected": bool(row and row["secret"]), "paused": bool(row and row["paused"]), "runId": run["id"] if run else None,
            "stamps": cortes, "preparing": preparado(c, row, ultimo, now), "strategy": strategies.label(strategies.active(c, account, real=True))[0]}
    return {**base, **dict(zip(("phase", "text"), _situacion(c, row, cortes, now), strict=True))}


def _situacion(c, row, cortes, now):
    if not row or not row["secret"]:
        return "idle", "Conectá tu cuenta de IOL en Parámetros para analizar con precios reales."
    if row["status"] not in ("ok", "sin_probar"):
        return "error", row["detail"] or "IOL no está respondiendo."
    if row["paused"]:
        return "idle", "En pausa: no se analizan los cortes."
    m, hoy = now.hour * 60 + now.minute, now.date().isoformat()
    if now.weekday() >= 5:
        return "idle", "Mercado cerrado: vuelve el lunes a las 10:30."
    if m < APERTURA:
        return "idle", "Conectado. La rueda empieza a las 10:30."
    if not mercado.hay_rueda(c, hoy):
        if m < reposo.limite_apertura(c):
            return "running", "Esperando los primeros precios del día."
        if reposo.feriado(c, now):
            return "warning", "IOL no informa precios de hoy: sin rueda; en reposo con reconsultas programadas."
        return "warning", "Sin precios de hoy; no se pudo confirmar que no haya rueda."
    if m >= CIERRE + 2:
        return "ok", "Rueda terminada."
    if cortes and cortes[0][:10] == hoy and (hora := simulation.cerro_antes(c, rueda(c, row["account_id"]), cortes[0])):
        return "warning", cierre_antes.texto(hora)
    if cortes and cortes[0][:10] == hoy:
        datos = "online" if vivo.llegan(c, now) else "consulta por minuto (respaldo online)"
        return "running", f"Datos de IOL: {datos}. Último corte de análisis: {cortes[0][11:]}."
    return "running", "Recibiendo precios de IOL. El primer corte sale en minutos."


def agenda(c, account, now, noticias):
    """Línea de tiempo del modo Real, con lo que pasó de verdad."""
    e, hoy = estado(c, account, now), now.date().isoformat()
    hechos = [s[11:] for s in e["stamps"] if s[:10] == hoy]
    hay, m = mercado.hay_rueda(c, hoy), now.hour * 60 + now.minute
    historia = not mercado.falta_historia(c, mercado.con_precio(c, account), now.date())
    cerrada = hoy == (e["stamps"] or [""])[0][:10] and simulation.cerro_antes(c, {"id": e["runId"]}, e["stamps"][0])
    calibracion = repaso.paso(c, account, now)
    valores = {
        "open": ("ok", "Hay rueda: IOL informa precios de hoy.") if hay else ("pending", e["text"]),
        "history": ("ok", "Historia diaria de las empresas recibida de IOL.") if historia else ("pending", "Se pide a IOL al abrir la rueda."),
        "cycle": (("ok" if m >= CIERRE or cerrada else "running") if hechos else "pending",
                  f"{len(hechos)} cortes analizados hoy. No se envía ninguna orden a IOL." if hechos else "Sin cortes analizados hoy."),
        "close": ("ok", "Rueda cerrada: lo pendiente venció.") if HORA_CIERRE in hechos or cerrada else ("pending", "Al cierre vencen las propuestas pendientes."),
        "calibration": (calibracion["status"], calibracion["detail"]),
    }
    pasos = [noticias]
    for key, label, planned in simulation.PHASES:
        if key == "news":
            continue
        status, detalle = valores[key]
        siguiente = next((f"{x // 60:02d}:{x % 60:02d}" for x in ritmo.cortes(ritmo.cada(c, account)) if x > m), None) if key == "cycle" and hay and not cerrada else None
        pasos.append({"key": key, "label": label, "planned": simulation.clock_label(planned), "actual": hechos[0] if key == "cycle" and hechos else None,
                      "status": status, "detail": detalle, "next": siguiente, **({k: calibracion[k] for k in ("note", "action") if k in calibracion} if key == "calibration" else {})})
    return pasos
