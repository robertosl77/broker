"""Repaso de cierre (calibración, decisión 136): la misma jornada real recorrida con cada estrategia.

Terminada la rueda (18:10) toma los precios guardados de las últimas ruedas y las recorre con cada estrategia, siempre con el motor
mecánico, el mismo saldo y las mismas comisiones: lo único que cambia es la estrategia. Corre en una base en memoria;
no toca las decisiones que Broker tomó en vivo ni consulta a IOL ni a una IA.

Medidas, por separado como piden las bases:
- proyección (nivel 2): cuánto se equivocó en el precio de la hora siguiente y cuántas veces acertó la dirección, contra la
  referencia de suponer que el precio no cambia;
- decisión (nivel 3): qué tan cerca del mínimo del día compró y del máximo vendió (100 es el mejor precio posible);
- resultado: lo realizado, ya con comisiones, y lo que quedó sin vender al precio de cierre."""

import logging
import re
import threading
from datetime import datetime, timedelta
from time import monotonic, sleep, time

import sqlalchemy as sa

from .. import central_log as log
from .. import (
    config_corte,
    news_free,
    periodos,
    rapido,
    reposo,
    ritmo,
    seguimiento,
    settings,
    simulation,
    store,
    strategies,
)
from ..nivel3.tendencia_noticias import leer_de
from ..simulation_inputs import APERTURA, CIERRE, HORA_CIERRE
from ..store import (
    account_reviews,
    market_daily,
    market_ticks,
    market_trades,
    sim_cuts,
    sim_runs,
)
from . import cuentas, mercado
from .cuentas import elegibles

logger = logging.getLogger(__name__)
RUEDAS = 10  # las que se recorren seguidas, con los lotes pasando de un día al otro
CUENTA = "repaso"
QUIETA = 60  # segundos sin que la comparación del día avance para dejar de esperarla
MUESTRA = ("second", "price", "volume", "open_price", "high_price", "low_price", "path")  # cada cotización, para simular ese día en otra PC (decisión 173)


def _promedio(xs):
    return round(sum(xs) / len(xs), 2) if xs else None


def sin_cambio(proyecciones, precios):
    """Error que habría tenido suponer que el precio se queda quieto, en las mismas proyecciones ya vencidas."""
    errores = []
    for p in proyecciones:
        if not (p.get("evaluacion") or {}).get("completa"):
            continue
        serie, inicio = precios.get(p["symbol"], []), p["puntos"][0]["precio"]
        reales = [serie[i] for x in p["puntos"][1:] if 0 <= (i := (int(x["hora"][:2]) * 60 + int(x["hora"][3:]) - APERTURA) // 5) < len(serie)]
        if reales:
            errores.append(sum(abs(inicio - r) / r * 100 for r in reales) / len(reales))
    return _promedio(errores)


def medir(vista, dia, previa=None):
    """Lo que dejó una jornada, a partir de su último corte. `previa`: el cierre del día anterior, para aislar el del día."""
    # con el mínimo y el máximo que informó IOL, si están (decisión 139)
    precios = {a["symbol"]: [p for _, p in a.get("curve") or ()] or [p for i, p in enumerate(a["prices"]) if i not in (a.get("missing") or ())] for a in vista["assets"]}
    completos = {a["symbol"]: a["prices"] for a in vista["assets"]}
    entradas, salidas, compras, ventas = [], [], 0, 0
    for o in vista.get("orders") or []:
        if o.get("day") != dia or not o.get("fills"):
            continue
        compra = o["side"] == "Compra"
        compras, ventas = compras + compra, ventas + (not compra)
        serie = precios.get(o["symbol"]) or []
        if serie and max(serie) > min(serie):
            precio = sum(f["price"] * f["qty"] for f in o["fills"]) / sum(f["qty"] for f in o["fills"])
            alto = min(100, max(0, 100 * (precio - min(serie)) / (max(serie) - min(serie))))
            (entradas if compra else salidas).append(100 - alto if compra else alto)
    # solo las del autor en uso; las que completan un corte en que la IA no dejó recorrido no cuentan para medirla (decisión 153)
    proyecciones = [p for p in vista.get("dayProjections") or [] if p.get("autor") == vista.get("strategy") and not p.get("referencia")]
    hechas = [p["evaluacion"] for p in proyecciones if (p.get("evaluacion") or {}).get("completa")]
    # decisión 183: el mínimo y el máximo contra los de lo que quedaba de la rueda, y los del cálculo anterior si los hay
    extremos = seguimiento.medidas(proyecciones)
    antes = [e["anterior"] for e in extremos if e.get("anterior")]
    pares_sim = [e for e in extremos if e.get("simetrico")]

    def error(xs, k):
        return _promedio([x[k] for x in xs if x.get(k) is not None])
    total = vista["realized"] + vista["openResult"]
    return {"compras": compras, "ventas": ventas, "realizado": vista["realized"], "abierto": vista["openResult"], "total": total,
            "del_dia": total - ((previa["realized"] + previa["openResult"]) if previa else 0), "comisiones": vista["fees"],
            "proyecciones": len(hechas) or len(extremos),
            "error_minimo_pct": error(extremos, "minimo_pct"), "error_maximo_pct": error(extremos, "maximo_pct"),
            "anterior_minimo_pct": error(antes, "minimo_pct"), "anterior_maximo_pct": error(antes, "maximo_pct"), "error_pct": _promedio([e["error_medio_pct"] for e in hechas]),
            **({"cortes_alcance_direccional": len(pares_sim),
                "simetrico_minimo_pct": error([e["simetrico"] for e in pares_sim], "minimo_pct"),
                "simetrico_maximo_pct": error([e["simetrico"] for e in pares_sim], "maximo_pct"),
                "direccional_minimo_pct": error(pares_sim, "minimo_pct"),
                "direccional_maximo_pct": error(pares_sim, "maximo_pct")} if pares_sim else {}),
            "error_sin_cambio_pct": sin_cambio(proyecciones, completos),
            "direccion_pct": round(100 * sum(bool(e["direccion_acertada"]) for e in hechas) / len(hechas)) if hechas else None,
            "calidad_compra": _promedio(entradas), "calidad_venta": _promedio(salidas)}


def al_cierre(vista):
    """Lo que hace falta de un cierre para aislar después el resultado del día siguiente, en total y por empresa."""
    return {**{k: vista[k] for k in ("realized", "openResult")}, "assets": [{k: a.get(k) for k in ("symbol", "realized", "openResult")} for a in vista["assets"]]}


def por_empresa(vista, dia, previa=None):
    """{símbolo: resultado del día, compras y ventas} (decisión 158). `previa`: el cierre anterior, como en `medir`."""
    def total(a):
        return (a.get("realized") or 0) + (a.get("openResult") or 0)
    antes = {a["symbol"]: total(a) for a in (previa or {}).get("assets") or ()}
    salida = {a["symbol"]: {"result": total(a) - antes.get(a["symbol"], 0), "buys": 0, "sells": 0} for a in vista["assets"]}
    for o in vista.get("orders") or []:
        if o.get("day") == dia and o.get("fills") and o["symbol"] in salida:
            salida[o["symbol"]]["buys" if o["side"] == "Compra" else "sells"] += 1
    return salida


def nueva_rueda(c, estrategia_id, primer_dia):
    """La rueda de esa estrategia en la base aparte."""
    cuenta = f"{CUENTA}-{estrategia_id}"
    run = {"id": cuenta, "account_id": cuenta, "real_anchor": 0, "virtual_anchor": 0, "speed": 1, "curve": 0, "first_day": primer_dia, "source": "iol"}
    c.execute(sim_runs.insert().values(**run))
    return run


def saldos_de_iol(c, account):
    """[(corte, saldo de IOL)] de los cortes en vivo de esa cuenta (decisiones 149 y 168)."""
    fila = cuentas.fila(c, account)
    if not fila or not fila["run_id"]:
        return []
    saldo = sa.func.coalesce(sim_cuts.c.data["iol_cash_free"].as_integer(), sim_cuts.c.data["iol_cash"].as_integer())
    return [tuple(x) for x in c.execute(sa.select(sim_cuts.c.stamp, saldo).where(sim_cuts.c.run_id == fila["run_id"], saldo.is_not(None)).order_by(sim_cuts.c.stamp))]


def saldo_en(saldos, stamp):
    """El que se conocía en ese corte; antes del primero, el primero. None si no hay ninguno: rige el capital de Parámetros."""
    return next((s for t, s in reversed(saldos) if t <= stamp), saldos[0][1] if saldos else None)


def un_corte(c, run, stamp, estrategia, saldo=None):
    """Analiza ese corte con los precios que había a esa hora. Sin cotizaciones no hay corte, salvo el de cierre."""
    data = mercado.snapshot(c, stamp)
    if not data["assets"] or (stamp[11:] != HORA_CIERRE and all(a["stale"] for a in data["assets"])):
        return False
    data["iol_cash"] = saldo
    return simulation.store_cut(c, run, datetime.strptime(stamp, "%Y-%m-%d %H:%M"), data=data, estrategia=estrategia)


def recorrer(db, estrategia_id, dias, saldos=(), respiro=False):
    """Las ruedas de `dias` con esa estrategia. `db`: una base aparte que ya tiene los precios. Devuelve {día: último corte}.
    `respiro`: descansa después de cada corte lo que tardó, para no ocupar más de medio núcleo (decisión 270)."""
    estrategia, cierres = strategies.load(estrategia_id), {}
    with db.begin() as c:
        run, cada = nueva_rueda(c, estrategia_id, dias[0]), ritmo.cada_simulada(c, account=None, estrategia=estrategia)
    for dia in dias:
        for m in (*ritmo.cortes(cada), CIERRE):
            inicio = monotonic()
            with db.begin() as c:
                stamp = f"{dia} {m // 60:02d}:{m % 60:02d}"
                un_corte(c, run, stamp, estrategia, saldo_en(saldos, stamp))
            if respiro:
                sleep(monotonic() - inicio)
        with db.connect() as c:
            vista = c.scalar(sa.select(sim_cuts.c.data).where(sim_cuts.c.run_id == run["id"], sim_cuts.c.stamp == f"{dia} {HORA_CIERRE}"))
        if vista:
            cierres[dia] = vista
    return cierres


def base_aparte(db, dias, account):
    """Base en memoria con los precios de `dias`, las empresas y los parámetros de esa cuenta, y siempre el motor mecánico."""
    with db.connect() as c:
        ticks = [dict(r) for r in c.execute(sa.select(market_ticks).where(market_ticks.c.day.in_(dias))).mappings()]
        diarias = [dict(r) for r in c.execute(sa.select(market_daily)).mappings()]
        empresas = [{"symbol": s, "name": n, "kind": k, "active": True, "added_at": 0, "position": i} for i, (s, n, k) in enumerate(mercado.seguidas(c, account))]
        parametros = [dict(r) for r in c.execute(sa.select(store.settings)).mappings()]
        propios = [dict(r) for r in c.execute(sa.select(store.account_settings).where(store.account_settings.c.account_id == account)).mappings() if r["key"] not in settings.DE_LA_ESTRATEGIA]
    memoria = sa.create_engine("sqlite://", poolclass=sa.pool.StaticPool, connect_args={"check_same_thread": False}, **rapido.MOTOR)
    store.initialize(memoria)
    with memoria.begin() as c:
        c.execute(store.accounts.insert().values(id=CUENTA, google_sub=CUENTA, email="repaso@example.test"))
        for tabla, filas in ((market_ticks, ticks), (market_daily, diarias)):
            if filas:
                c.execute(tabla.insert(), filas)
        c.execute(store.watchlist.delete())
        c.execute(store.watchlist.insert(), empresas)
        for ident in elegibles(simulacion=True):  # la cuenta de cada estrategia (`nueva_rueda`), con las preferencias de esta
            c.execute(store.accounts.insert().values(id=f"{CUENTA}-{ident}", google_sub=f"{CUENTA}-{ident}", email="repaso@example.test"))
            if propios:
                c.execute(store.account_settings.insert(), [{**p, "account_id": f"{CUENTA}-{ident}"} for p in propios])
        motores = ("nivel2.interprete", "nivel3.proponente")
        c.execute(store.settings.delete())
        c.execute(store.settings.insert(), [
            *({**p, "updated_by": CUENTA} for p in parametros if p["key"] in settings.BY_KEY and p["key"] not in motores),
            *({"key": k, "value": "mecanico", "updated_at": 0, "updated_by": CUENTA} for k in motores)])
    return memoria


def comparar(db, account, dia, respiro=False):
    """Recorre las últimas ruedas hasta `dia` con cada estrategia, para esa cuenta, y devuelve sus medidas."""
    with db.connect() as c:
        dias, saldos = mercado.dias_guardados(c, dia, RUEDAS), saldos_de_iol(c, account)
    memoria = base_aparte(db, dias, account)
    token, filas = log.EN_SILENCIO.set(True), []
    try:
        for ident in elegibles():
            with leer_de(db, account):
                cierres = recorrer(memoria, ident, dias, saldos, respiro)
            if dia in cierres:
                previos = [d for d in cierres if d < dia]
                filas.append({"estrategia": ident, **medir(cierres[dia], dia, cierres[max(previos)] if previos else None)})
    finally:
        log.EN_SILENCIO.reset(token)
        memoria.dispose()
    return _completa(db, account, dia, dias, filas)


def _completa(db, account, dia, dias, filas):
    with db.connect() as c:
        faltan = {a["symbol"]: len(a["missing"]) for a in mercado.snapshot(c, f"{dia} {HORA_CIERRE}", account)["assets"] if a["missing"]}
    return {"dia": dia, "cierre": HORA_CIERRE, "ruedas": dias, "estrategias": filas, "faltantes": faltan}


def del_dia(db, account, dia):
    """La calibración de `dia` con lo que cada estrategia fue haciendo durante la rueda (`comparadas`), que es el mismo recorrido
    (decisión 282). Si falta algo y se está haciendo, lo espera. None si no se va a completar: hay que recorrer todo."""
    from . import comparadas
    inicio = monotonic() if comparadas.andando() else -QUIETA
    while True:
        with db.connect() as c:
            run_id = (cuentas.fila(c, account) or {}).get("run_id")
            hechas = [comparadas.ultima(c, i, dia, run_id) for i in elegibles()]
            if all(f and f.stamp[11:] == HORA_CIERRE and f.data.get("measure") for f in hechas):
                dias = mercado.dias_guardados(c, dia, RUEDAS)
                break
            va = c.scalar(sa.select(sa.func.max(sim_cuts.c.stamp)).where(sim_cuts.c.run_id == run_id)) == f"{dia} {HORA_CIERRE}"
        if not va or monotonic() - max(inicio, comparadas.AVANCES.get(account, -QUIETA)) > QUIETA:
            return None
        sleep(1)
    return _completa(db, account, dia, dias, [f.data["measure"] for f in hechas])


def leer(c, account, dia):
    return c.scalar(sa.select(account_reviews.c.data).where(account_reviews.c.account_id == account, account_reviews.c.day == dia))


def ultimo_dia(now):
    """El último día que ya debería tener su calibración: hoy desde las 18:10 o, antes, el anterior de lunes a viernes."""
    dia = now.date()
    if reposo.minuto(now) < reposo.CALIBRACION:
        dia -= timedelta(days=1)
    while dia.weekday() >= 5:
        dia -= timedelta(days=1)
    return dia.isoformat()


def falta(c, account, now):
    """El día cuya calibración falta y se puede hacer con los precios de esta PC, o None."""
    fila, dia = cuentas.fila(c, account), ultimo_dia(now)
    return dia if fila and fila["secret"] and mercado.hay_rueda(c, dia) and leer(c, account, dia) is None else None


def hacer(db, account, dia):
    """Compara las estrategias con los precios de ese día y lo guarda. Mientras dura queda anotada, para que la pantalla lo muestre."""
    with db.begin() as c:
        reposo.pedir(c, account, dia)
    try:
        datos = del_dia(db, account, dia) or comparar(db, account, dia, respiro=True)
        with db.begin() as c:
            c.execute(account_reviews.delete().where(account_reviews.c.account_id == account, account_reviews.c.day == dia))
            c.execute(account_reviews.insert().values(account_id=account, day=dia, created_at=int(time()), data=datos))
    finally:
        reposo.hecha(db, account, dia)


def pendientes(db, now, intentadas=None):
    """La de hoy, a las 18:10 y sola, si Broker ya estaba abierto (decisión 270). Devuelve el día, o None si no había nada que hacer.
    `intentadas`: las que ya se hicieron o fallaron, para no insistir."""
    intentadas, hoy = set() if intentadas is None else intentadas, now.date().isoformat()
    if now.weekday() >= 5 or not reposo.CALIBRACION <= reposo.minuto(now) < reposo.DUERME:
        return None
    if reposo.INICIADO.date() == now.date() and reposo.minuto(reposo.INICIADO) >= reposo.CALIBRACION:
        return None
    with db.connect() as c:
        faltan = [f["account_id"] for f in cuentas.conectadas(c) if (f["account_id"], hoy) not in intentadas and falta(c, f["account_id"], now) == hoy]
    for account in faltan:
        intentadas.add((account, hoy))
        hacer(db, account, hoy)
    return hoy if faltan else None


def pedidas(db):
    """Las que alguien pidió con «Hacer ahora»."""
    t = reposo.calibration_requests.c
    with db.connect() as c:
        filas = [(r.account_id, r.target) for r in c.execute(sa.select(t.account_id, t.target).order_by(t.at)) if len(r.target) == 10]
    for account, dia in filas:
        hacer(db, account, dia)
    return bool(filas)


def mirar(db):
    """Hilo propio y a media máquina: no demora los precios ni los cortes."""
    def ciclo():
        intentadas = set()
        while True:
            for tarea in (lambda: pendientes(db, datetime.now(mercado.ZONA), intentadas), lambda: pedidas(db)):
                try:
                    tarea()
                except Exception as exc:  # noqa: BLE001 - la pantalla la vuelve a ofrecer
                    logger.error("Calibración interrumpida (%s)", type(exc).__name__)
            reposo.dormir(5)
    hilo = threading.Thread(target=ciclo, daemon=True, name="calibracion")
    hilo.start()
    return hilo


def paso(c, account, now):
    """El círculo «Calibración» de Real: {status, detail} y, si falta una que se puede hacer, `note` y `action`."""
    hoy, dia, fila = now.date().isoformat(), ultimo_dia(now), cuentas.fila(c, account)
    espera, corto = "Al terminar la rueda se comparan las estrategias.", f"{dia[8:]}/{dia[5:7]}"
    if leer(c, account, hoy) is not None:
        return {"status": "ok", "detail": "Estrategias comparadas con los precios de hoy."}
    if reposo.dias_pedidos(c, account):
        return {"status": "running", "detail": "Comparando las estrategias. Tarda unos minutos."}
    if not fila or not fila["secret"] or leer(c, account, dia) is not None:
        return {"status": "pending", "detail": espera}
    if not mercado.hay_rueda(c, dia):
        return {"status": "pending", "detail": f"{espera} La del {corto} no se puede hacer: esta PC no tiene precios de ese día."}
    if dia == hoy and reposo.minuto(now) < reposo.CALIBRACION + 2 and not (
            reposo.INICIADO.date() == now.date() and reposo.minuto(reposo.INICIADO) >= reposo.CALIBRACION):
        return {"status": "pending", "detail": espera}  # está por empezar sola
    return {"status": "warning", "detail": f"Falta la del {corto}. Tarda unos minutos.", "note": f"Falta la del {corto}", "action": True}


def _vistas_en_vivo(c, run, dia):
    """(cortes del día, el último, el último de antes de ese día) de lo que Broker decidió en vivo, o None."""
    if not run:
        return None
    cortes = c.scalars(sa.select(sim_cuts.c.stamp).where(sim_cuts.c.run_id == run["id"], sim_cuts.c.stamp <= f"{dia} {HORA_CIERRE}")
                       .order_by(sim_cuts.c.stamp)).all()
    del_dia, antes = [s for s in cortes if s[:10] == dia], [s for s in cortes if s[:10] < dia]
    if not del_dia:
        return None
    def vista(stamp):
        return c.scalar(sa.select(sim_cuts.c.data).where(sim_cuts.c.run_id == run["id"], sim_cuts.c.stamp == stamp))
    return del_dia, vista(del_dia[-1]), vista(antes[-1]) if antes else None


def en_vivo(c, run, dia):
    """Las mismas medidas sobre lo que Broker decidió en vivo, con el motor y la estrategia elegidos."""
    vistas = _vistas_en_vivo(c, run, dia)
    if not vistas:
        return None
    del_dia, ultima, previa = vistas
    return {"estrategia": ultima.get("strategy"), "cortes": len(del_dia), "hasta": del_dia[-1], **medir(ultima, dia, previa)}


def en_vivo_por_empresa(c, run, dia):
    """Aparte de `en_vivo` a propósito: no va en «Descargar jornada», donde dejaría ver operaciones del titular (decisión 150 g)."""
    vistas = _vistas_en_vivo(c, run, dia)
    return por_empresa(vistas[1], dia, vistas[2]) if vistas else None


MONTOS_DEL_TOPE = ((re.compile(r"ya tiene \$ [\d.]+,\d\d de los \$ [\d.]+,\d\d que le tocan"), "ya tiene lo que le toca"),
                   (re.compile(r"el máximo para cada empresa es \$ [\d.]+,\d\d"), "no entran más en el máximo para cada empresa"))


def sin_montos(x):
    """Los mismos datos sin el máximo por empresa en pesos: por la cantidad de empresas da el saldo más lo invertido (decisión 248)."""
    if isinstance(x, str):
        for patron, texto in MONTOS_DEL_TOPE:
            x = patron.sub(texto, x)
        return x
    if isinstance(x, dict):
        return {k: sin_montos(v) for k, v in x.items()}
    return [sin_montos(v) for v in x] if isinstance(x, (list, tuple)) else x


def ordenes_sin_iol(ordenes, dia):
    """Las del día, para compartir. Lo que el titular hizo a mano no sale de su PC: ni la marca, ni la hora, ni el precio de su
    operación (decisión 150)."""
    return [{k: v for k, v in o.items() if not o.get("iol") or k not in ("iol", "fill", "fills", "net", "state", "filled")
             and not (k == "reason" and "a mano" in v)}
            for o in ordenes if o.get("day") == dia and not (o.get("iol") and o["side"] == "Venta")]


def parametros_del_archivo(conf, config, real):
    """`parametros`: los del último corte. `configuracion`: qué rigió desde cada corte y qué no quedó guardado (decisión 247)."""
    return {"parametros": {k: v for k, v in config.items() if k in settings.BY_KEY and k not in config_corte.NO_DECIDEN and not (real and k == config_corte.CAPITAL)},
            "configuracion": conf.para_archivo(real)}


def archivo(c, account, run, dia, incluye_mercado=True):
    """La jornada para revisarla con una IA. Sin saldo, tenencias, operaciones de IOL ni datos de la cuenta: solo precios del
    mercado y decisiones de Broker con órdenes simuladas."""
    cortes = dict(c.execute(sa.select(sim_cuts.c.stamp, sim_cuts.c.data).where(
        sim_cuts.c.run_id == run["id"], sim_cuts.c.stamp >= dia, sim_cuts.c.stamp <= f"{dia} {HORA_CIERRE}").order_by(sim_cuts.c.stamp)).all())
    if not cortes:
        return None
    ultima, config = cortes[max(cortes)], settings.values(c, account)
    conf, real = config_corte.en_vivo(c, run, dia, max(cortes), ultima), run.get("source") == "iol"
    config = conf.en(max(cortes)[11:], config)
    # decisión 182: lo de los gráficos Semanal y Mensual, con su tendencia. Se calcula igual que al mostrarlos
    vistas = periodos.agregar(ultima, max(cortes), config)["assets"]
    decisiones, ordenes = ultima.get("dayDecisions"), ordenes_sin_iol(ultima["orders"], dia)
    if real:
        decisiones, ordenes = sin_montos(decisiones), sin_montos(ordenes)
    return {"formato": "broker-jornada-1", "dia": dia, "parametros_tecnicos_guardados": ultima.get("graphConfig") is not None, "motores": {k: config.get(k) for k in ("nivel2.interprete", "nivel3.proponente", "ollama.modelo")},
            **parametros_del_archivo(conf, config, real),
            "estrategia_por_corte": {**{s[11:]: d.get("strategy") for s, d in cortes.items()}, **{x["stamp"]: x["strategy"] for x in ultima.get("dayCuts") or []}},
            "precios": [{k: a.get(k) for k in ("symbol", "prices", "volume", "missing", "annual", "annual_dates", "annual_volume", "annual_volume_source", "older_closes", "weekly", "monthly", "volume_day", "lows", "highs", "previas")}
                        | {"muestras": [list(x) for x in c.execute(sa.select(*(market_ticks.c[k] for k in MUESTRA)).where(
                            market_ticks.c.symbol == a["symbol"], market_ticks.c.day == dia).order_by(market_ticks.c.second))] if incluye_mercado else [],
                           # para comprobar que el volumen de la consulta por minuto es el del día (decisión 174)
                           "operado_en_vivo": c.scalar(sa.select(sa.func.max(market_trades.c.volume)).where(
                               market_trades.c.symbol == a["symbol"], market_trades.c.day == dia)) if incluye_mercado else None} for a in vistas],
            "decisiones": decisiones, "proyecciones": ultima.get("dayProjections"),
            "ordenes_simuladas": ordenes,
            "en_vivo": en_vivo(c, run, dia), "comparacion": leer(c, account, dia),
            **({"noticias_gratuitas": news_free.del_dia(c, dia, [a["symbol"] for a in ultima["assets"]])} if real else {})}  # decisión 258
