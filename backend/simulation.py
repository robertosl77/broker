"""Reloj y agenda de una rueda ficticia. Nunca invoca proveedores reales."""

import uuid
from datetime import date, datetime, time, timedelta
from random import choice
from time import monotonic
from zoneinfo import ZoneInfo

import sqlalchemy as sa

from . import central_log as log
from . import (
    config_corte,
    cycle,
    dia_real,
    empresas_sim,
    panel_simulado,
    ritmo,
    seguimiento,
    settings,
    strategies,
)
from .intermediario import simulado
from .nivel1.ejecutor import recordar
from .nivel3.proponente import MOTORES_IA
from .scenario import SIN_EMPUJE, dia_habil_siguiente, snapshot
from .simulation_inputs import APERTURA, CIERRE, HORA_CIERRE
from .store import (
    audit,
    central_log,
    sim_active,
    sim_cuts,
    sim_events,
    sim_orders,
    sim_runs,
    state,
)

ZONE = ZoneInfo("America/Argentina/Buenos_Aires")
OPEN, CLOSE = APERTURA, CIERRE
COMIENZO_DEL_DIA, FIN_DEL_DIA = time(10, 0), time(18, 30)  # decisión 131: fuera de esas horas no pasa nada y el reloj las saltea
NEWS = tuple(range(570, CLOSE, 60))
CALIBRATION = CLOSE + 10
PHASES = (
    ("news", "Grafo de noticias", NEWS[0]),
    ("open", "Inicio de rueda", OPEN),
    ("history", "Históricos", OPEN),
    ("cycle", "Ciclo de análisis", OPEN),
    ("close", "Cierre de rueda", CLOSE),
    ("calibration", "Calibración", CALIBRATION),
)


def clock_label(minutes):
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def active_run(c, account_id):
    return (
        c.execute(
            sim_runs.select()
            .join(sim_active, sim_active.c.run_id == sim_runs.c.id)
            .where(
                sim_active.c.account_id == account_id,
                sim_runs.c.account_id == account_id,
            )
        )
        .mappings()
        .first()
    )


def en_dias_reales(run, dia=None):
    """Si esa simulación recorre días reales; con `dia`, si los precios de ese día lo son. Al terminarlos puede seguir al azar (decisión 209)."""
    desde = run.get("random_from")
    return bool(run.get("replay")) and (not desde or bool(dia) and dia < desde)


def virtual_now(run, real_now):
    """Hora simulada. Sigue día tras día (decisión 131): terminada la rueda pasa a la mañana del día hábil siguiente."""
    if run.get("paused_at"):
        return datetime.fromtimestamp(run["paused_at"], ZONE)
    now = datetime.fromtimestamp(run["virtual_anchor"], ZONE)
    # decisión 122: el reloj simulado puede ir más rápido que el real (solo en simulación)
    elapsed = max(0, int(real_now.timestamp()) - run["real_anchor"]) * (run.get("speed") or 1)
    # decisión 157: no pasa al día siguiente. Con días reales tampoco pasa solo: lo hace `advance`, al próximo grabado (decisión 173)
    if run.get("one_day") or en_dias_reales(run):
        return min(now + timedelta(seconds=elapsed), max(now, datetime.combine(now.date(), time(CALIBRATION // 60, CALIBRATION % 60), ZONE)))
    # si se eligió una hora posterior al fin de la rueda, se ve unos minutos y sigue al otro día
    fin = max(datetime.combine(now.date(), FIN_DEL_DIA, ZONE), now + timedelta(minutes=10))
    queda = (fin - now).total_seconds()
    if elapsed < queda:
        return now + timedelta(seconds=elapsed)
    jornada = (minute(FIN_DEL_DIA) - minute(COMIENZO_DEL_DIA)) * 60
    ruedas, resto = divmod(elapsed - queda, jornada)
    dia = _dia_siguiente(now.date()) + timedelta(weeks=int(ruedas // 5))
    for _ in range(int(ruedas % 5)):
        dia = _dia_siguiente(dia)
    return datetime.combine(dia, COMIENZO_DEL_DIA, ZONE) + timedelta(seconds=resto)


def dia_terminado(c, run):
    """La simulación de un solo día (decisión 157), o la que recorrió todos los días grabados, ya hizo el corte del cierre y quedó detenida."""
    if not (run.get("one_day") or en_dias_reales(run)) or not run.get("paused_at"):
        return False
    dia = datetime.fromtimestamp(run["paused_at"], ZONE).date().isoformat()
    ultimo = c.scalar(sa.select(sa.func.max(sim_cuts.c.stamp)).where(sim_cuts.c.run_id == run["id"]))
    return bool(ultimo) and ultimo >= f"{dia} {HORA_CIERRE}"


def al_reanudar(c, run, real_now):
    """Hora en la que sigue el reloj al reanudar: la misma, o la mañana siguiente si el día ya había terminado. None si no quedan
    días reales grabados."""
    now = reloj(c, run, real_now)
    if not dia_terminado(c, run):
        return now
    dia = _proximo_dia(c, run, now.date(), real_now)
    return datetime.combine(dia, COMIENZO_DEL_DIA, ZONE) if dia else None


def seguir_al_azar(c, run, real_now):
    """Terminados los días reales, la misma simulación sigue con precios inventados que parten del último cierre, con su saldo y sus
    acciones (decisión 209). Anota lo ganado hasta ahí, para mostrarlo aparte. Devuelve la hora en la que sigue el reloj."""
    now = reloj(c, run, real_now)
    dia, vista = _dia_siguiente(now.date()), c.scalar(sa.select(sim_cuts.c.data).where(sim_cuts.c.run_id == run["id"]).order_by(sim_cuts.c.stamp.desc()).limit(1))
    acciones = sum(a["prices"][-1] * x["qty"] for a in vista["assets"] for x in a["lots"])
    valores = {"random_from": dia.isoformat(), "curve": curva_nueva(run.get("curve")), "real_result": round(vista["available"] + vista["reserved"] + acciones - vista["initial"])}
    c.execute(sim_runs.update().where(sim_runs.c.id == run["id"]).values(**valores))
    audit(c, run["account_id"], "Control", f"Terminaron los días reales: desde el {dia:%d/%m} los precios son al azar.")
    return datetime.combine(dia, COMIENZO_DEL_DIA, ZONE)


def _detener(c, run, real_now, now):
    """Terminó el día y se había pedido no seguir: queda en pausa, con la jornada a la vista."""
    fijar_reloj(c, run, real_now, now, detenido=True)
    c.execute(state.update().where(state.c.account_id == run["account_id"]).values(paused=True, revision=state.c.revision + 1))
    audit(c, run["account_id"], "Control", "La simulación terminó el día y se detuvo.")


def _dia_siguiente(dia):
    return date.fromisoformat(dia_habil_siguiente(dia.isoformat()))


def _proximo_dia(c, run, dia, real_now=None):
    """El que sigue en esa simulación: el próximo hábil o, con días reales, el próximo grabado. None si no quedan."""
    if not en_dias_reales(run):
        return _dia_siguiente(dia)
    siguiente = dia_real.proximo(c, run["account_id"], dia.isoformat(), real_now)
    return date.fromisoformat(siguiente) if siguiente else None


def dias_recorridos(c, run, desde, hasta):
    """Los días de esa simulación entre esas fechas, incluidas las dos."""
    if run.get("replay"):
        azar = run.get("random_from") or "9999"
        reales = [d for d in dia_real.dias(c, run["account_id"], desde=desde) if d <= hasta and d < azar]
        if hasta < azar:
            return reales
        desde = max(desde, azar)
        return reales + dias_recorridos(c, {**run, "replay": 0}, desde, hasta)
    dias = [desde]
    while dias[-1] < hasta:
        dias.append(dia_habil_siguiente(dias[-1]))
    return dias


def primer_dia(run):
    """Día en que empezó la simulación. Las ruedas anteriores a la decisión 131 no lo guardaban: era el del reloj."""
    return run.get("first_day") or datetime.fromtimestamp(run["virtual_anchor"], ZONE).date().isoformat()


def reloj(c, run, real_now):
    """`virtual_now`, sin saltearse días: si el motor estuvo apagado o no dio abasto, sigue desde el último corte que hizo. A las
    estrategias que se comparan no las espera (decisión 273)."""
    noticias = espera_de_noticias(c, run, real_now)
    if noticias and virtual_now(run, real_now) >= noticias:
        return noticias
    ia = espera_de_ia(c, run)
    if ia:
        return min(virtual_now(run, real_now), ia)
    return _sin_saltear_dias(c, run, real_now)


def hora_visible(c, run, real_now):
    """La hora que se muestra, y en la que queda al pausar: la del reloj, sin despegarse del último corte hecho (decisión 273)."""
    return min(filter(None, (reloj(c, run, real_now), espera_del_motor(c, run))))


ADELANTO = 30  # minutos simulados que el reloj puede ir delante del último corte hecho


def espera_del_motor(c, run):
    """Hasta qué hora simulada se muestra el reloj acelerado con un motor que analiza todos los cortes: un poco más que el último hecho,
    para que no diga las 14:40 con el gráfico todavía en el día anterior. No frena al motor. None si no hay límite."""
    if run.get("paused_at") or not analiza_todo(c, run):
        return None
    hecho = c.scalar(sa.select(sa.func.max(sim_cuts.c.stamp)).where(sim_cuts.c.run_id == run["id"]))
    if not hecho:
        return None
    ultimo = datetime.strptime(hecho, "%Y-%m-%d %H:%M").replace(tzinfo=ZONE)
    if minute(ultimo) >= CLOSE:
        ultimo = _a_las(datetime.combine(_proximo_dia(c, run, ultimo.date()) or _dia_siguiente(ultimo.date()), time(0), ZONE), OPEN)
    elif minute(ultimo) < OPEN:
        ultimo = _a_las(ultimo, OPEN)
    return ultimo + timedelta(minutes=max(ADELANTO, 2 * run["speed"] / 60))  # al menos dos segundos reales: el ciclo mira cada uno


def espera_de_noticias(c, run, real_now):
    """Con el reloj acelerado, hasta qué hora simulada puede avanzar antes de que abra la rueda: la próxima búsqueda de noticias sin hacer
    (decisión 263). None si no hay que esperar."""
    if run.get("paused_at") or (run.get("speed") or 1) <= 1:
        return None
    if c.scalar(sa.select(sa.func.count()).select_from(sim_cuts).where(sim_cuts.c.run_id == run["id"])) > 1:
        return None  # la rueda ya está en marcha: no se frena
    from .news_free import espera
    return espera(c, run, virtual_now(run, real_now), real_now)


def espera_de_ia(c, run):
    """Con el reloj acelerado y un motor de IA, hasta qué hora simulada puede avanzar: el próximo corte sin hacer (decisión 162). Así
    ninguno se saltea aunque la consulta tarde más que el corte. None si no hay que esperar: en tiempo real, en pausa o sin IA."""
    if run.get("paused_at") or (run.get("speed") or 1) <= 1 or analiza_todo(c, run):
        return None
    hecho = c.scalar(sa.select(sa.func.max(sim_cuts.c.stamp)).where(sim_cuts.c.run_id == run["id"]))
    if not hecho:  # el primer corte lo arma el motor (decisión 79)
        inicio = datetime.fromtimestamp(run["virtual_anchor"], ZONE)
        return max(inicio, datetime.combine(inicio.date(), time(OPEN // 60, OPEN % 60), ZONE))
    ultimo = datetime.strptime(hecho, "%Y-%m-%d %H:%M").replace(tzinfo=ZONE)
    if minute(ultimo) >= CLOSE:
        return datetime.combine(_proximo_dia(c, run, ultimo.date()) or _dia_siguiente(ultimo.date()), time(OPEN // 60, OPEN % 60), ZONE)
    return _a_las(ultimo, ritmo.siguiente(minute(ultimo), cada(c, run, hecho[:10])))


def _sin_saltear_dias(c, run, real_now):
    now = virtual_now(run, real_now)
    if en_dias_reales(run):  # su reloj nunca pasa solo de un día a otro
        return now
    previo = c.scalar(sa.select(sa.func.max(sim_cuts.c.stamp)).where(sim_cuts.c.run_id == run["id"]))
    if run.get("paused_at") or not previo or previo[:10] >= now.date().isoformat():
        return now
    ultimo = datetime.strptime(previo, "%Y-%m-%d %H:%M").replace(tzinfo=ZONE)
    siguiente = _dia_siguiente(ultimo.date())
    cerrado = minute(ultimo) >= CLOSE
    if now.date() <= siguiente and (cerrado or analiza_todo(c, run)):  # `advance` termina primero el día anterior
        return now
    return datetime.combine(siguiente, COMIENZO_DEL_DIA, ZONE) if cerrado else min(ultimo + timedelta(minutes=ritmo.cada_simulada(c, run["account_id"])), _a_las(ultimo, CLOSE))


def precios_cada(c, run, dia):
    """Cada cuántos minutos hay precio ese día de esa simulación: lo grabado si es un día real, 5 si son inventados (decisión 268)."""
    if not en_dias_reales(run, dia):
        return 5
    return settings.recordado(c, ("detalle", run["account_id"], dia), lambda: dia_real.detalle(c, run["account_id"], dia))


def cada(c, run, dia, estrategia=None):
    """Minutos entre dos cortes de ese día simulado: los de la estrategia, nunca más rápido que los precios."""
    return ritmo.cada_simulada(c, run["account_id"], estrategia, precios_cada(c, run, dia))


def analiza_todo(c, run):
    """Decisión 122: con el reloj acelerado no se omiten cortes: se analizan todos, en orden. Con un motor de IA no (tardaría
    minutos dentro de la transacción): ahí el reloj espera cada corte (`espera_de_ia`, decisión 162)."""
    if (run.get("speed") or 1) <= 1:
        return False
    config = settings.values(c, run["account_id"])
    return not {config.get("nivel2.interprete"), config.get("nivel3.proponente")} & set(MOTORES_IA)


def _cortes_hasta(c, run, stamp, hasta_cuando=None):
    """Analiza los cortes que faltan antes de `stamp`; si cambió el día, primero los que quedaban del anterior y su cierre. Pasado
    `hasta_cuando` (time.monotonic) no empieza otro. Devuelve si quedaron hechos todos."""
    previo = c.scalar(sa.select(sa.func.max(sim_cuts.c.stamp)).where(sim_cuts.c.run_id == run["id"]))
    faltan = []
    if previo and previo[:10] < stamp[:10]:
        if minute(datetime.strptime(previo, "%Y-%m-%d %H:%M")) < CLOSE:
            desde = max(previo, f"{previo[:10]} 10:29")
            faltan = [*cortes_omitidos(desde, f"{previo[:10]} {HORA_CIERRE}", cada(c, run, previo[:10])), f"{previo[:10]} {HORA_CIERRE}"]
        previo = f"{stamp[:10]} 10:29"
    from . import login_priority
    for falta in faltan + cortes_omitidos(previo, stamp, cada(c, run, stamp[:10])):
        store_cut(c, run, datetime.strptime(falta, "%Y-%m-%d %H:%M").replace(tzinfo=ZONE))
        if hasta_cuando is not None and (monotonic() >= hasta_cuando or login_priority.waiting(c.engine)):
            return False
    return True


def fijar_reloj(c, run, real_now, now, detenido=False):
    """El reloj simulado marca `now` en este momento real; detenido (pausa) o en marcha. Devuelve la rueda actualizada."""
    valores = {"virtual_anchor": int(now.timestamp()), "real_anchor": int(real_now.timestamp()), "first_day": primer_dia(run),
               "paused_at": int(now.timestamp()) if detenido else None}
    c.execute(sim_runs.update().where(sim_runs.c.id == run["id"]).values(**valores))
    return {**run, **valores}



def pausar_al_abrir(db):
    """Al abrir Broker, la simulación que quedó en marcha espera el play donde estaba al cerrarlo (decisión 271): la hora del último latido,
    y nunca antes de su último corte. Hay que llamarla antes de que el motor vuelva a latir."""
    with db.begin() as c:
        for cuenta in c.execute(sa.select(state).where(state.c.paused.is_(False))).mappings().all():
            run = active_run(c, cuenta["account_id"])
            if not run:
                continue
            if not run["paused_at"]:
                cierre = datetime.fromtimestamp(max(cuenta["heartbeat"] or 0, run["real_anchor"]), ZONE)
                hora = hora_visible(c, run, cierre)
                ultimo = c.scalar(sa.select(sa.func.max(sim_cuts.c.stamp)).where(sim_cuts.c.run_id == run["id"]))
                if ultimo:
                    hora = max(hora, datetime.strptime(ultimo, "%Y-%m-%d %H:%M").replace(tzinfo=ZONE))
                fijar_reloj(c, run, cierre, hora, detenido=True)
            c.execute(state.update().where(state.c.account_id == cuenta["account_id"]).values(paused=True, revision=state.c.revision + 1))
            audit(c, cuenta["account_id"], "Control", "Broker se cerró con la simulación en marcha: queda en pausa.")


def minute(now):
    return now.hour * 60 + now.minute


def _a_las(now, minutos):
    """Ese mismo día, a esa hora en minutos."""
    return now.replace(hour=minutos // 60, minute=minutos % 60, second=0, microsecond=0)


def in_window(now):
    return OPEN <= minute(now) < CLOSE


def _clave_del_dia(run, key, now):
    """Los eventos de los días siguientes al primero llevan la fecha: cada día tiene su agenda (decisión 131)."""
    dia = now.date().isoformat()
    return key if dia == primer_dia(run) else f"{key}@{dia}"


def event(c, run, key, phase, planned, now, status, detail):
    key = _clave_del_dia(run, key, now)
    if c.scalar(
        sa.select(sim_events.c.key).where(
            sim_events.c.run_id == run["id"], sim_events.c.key == key
        )
    ):
        return
    c.execute(
        sim_events.insert().values(
            run_id=run["id"],
            key=key,
            phase=phase,
            planned=clock_label(planned),
            actual=now.strftime("%H:%M"),
            status=status,
            detail=detail,
        )
    )
    audit(
        c,
        run["account_id"],
        "Simulación",
        f"Rueda {run['id'][:8]} · {now:%H:%M} · {detail}"[:255],
    )


def prepare(c, run, now):
    """Actualizar fases transversales ficticias, una sola vez por evento."""
    current = minute(now)
    if current >= OPEN:
        event(c, run, "open", "open", OPEN, now, "ok", "Rueda ficticia iniciada.")
        event(
            c,
            run,
            "history",
            "history",
            OPEN,
            now,
            "ok",
            "Históricos anuales sintéticos disponibles.",
        )
    if current >= CLOSE:
        event(c, run, "close", "close", CLOSE, now, "ok", "Rueda ficticia cerrada.")
    if current >= CALIBRATION:
        event(
            c,
            run,
            "calibration",
            "calibration",
            CALIBRATION,
            now,
            "ok",
            "Las estrategias se comparan con los precios simulados del día.",
        )


def aviso_ia(decisiones, stamp):
    """Aviso visible cuando el corte se interrumpió por el motor de IA. None si no hubo interrupción."""
    caida = next((d for d in decisiones if d["estado"] == "INTERRUMPIDA"), None)
    if not caida:
        return None
    motivo = caida.get("motivo") or ""
    cuota = "sin cuota" in motivo or "(429)" in motivo
    if cuota:
        texto = (f"Gemini se quedó sin cuota en el corte de las {stamp[11:]}: el corte no tomó decisiones. "
                 "Broker lo vuelve a intentar en el próximo corte. Para seguir ya, elegí Ollama en Parámetros. "
                 "La cuota se comparte con las noticias.")
    else:
        texto = f"El corte de las {stamp[11:]} se interrumpió y no tomó decisiones ({caida['instrumento']}): {motivo}"
    return {"kind": "cuota" if cuota else "motor", "text": texto, "detail": motivo, "stamp": stamp}


def _marcar(data, archivadas):
    """Las archivadas que siguen en el corte solo para cerrar lo que la rueda tiene abierto (decisión 159)."""
    for a in data["assets"]:
        if a["symbol"] in archivadas:
            a["archived"] = True
    return data


def datos_del_corte(c, run, stamp, empresas=None):
    """Los precios de la simulación en ese corte: los de un día real grabado (decisión 173) o los de la curva inventada."""
    empresas, archivadas = empresas_sim.del_corte(c, run["id"]) if empresas is None else (empresas, ())
    azar = (run["random_from"], run["curve"]) if run.get("random_from") else None
    data = (dia_real.snapshot(c, run["account_id"], stamp, empresas, azar, fino=precios_cada(c, run, stamp[:10]) < 5) if run.get("replay")
            else snapshot(stamp, scripted=False, curva=run.get("curve") or 0, desde=primer_dia(run), empresas=empresas))
    return _marcar(data, archivadas)


def cerro_antes(c, run, stamp):
    """La hora de la última operación si en ese corte la bolsa ya había cerrado antes de hora (decisión 194), o None."""
    return c.scalar(sa.select(sim_cuts.c.data["closed_early"].as_string()).where(sim_cuts.c.run_id == run["id"], sim_cuts.c.stamp == stamp))


DEL_DIA = ("dayConfig", "dayCuts", "dayDecisions", "dayProjections")  # lo que se acumula corte a corte


@settings.recordar()
@recordar()
def store_cut(c, run, now, data=None, estrategia=None, empresas=None, relojes=None):
    """Analiza y guarda un corte. `data` y `estrategia` vienen dados en una rueda con precios de IOL (iol/jornada.py, decisión
    135); en una simulación salen de la curva inventada y de la estrategia de la cuenta.
    `relojes`: (cada cuánto se decide, cada cuánto se cumplen órdenes) en Real y en las comparaciones; sin él, los de una simulación (decisión 261).
    `empresas`: las que tenía ese corte, cuando se recorre de nuevo (expertos_sim.py); sin ellas, las que sigue la simulación."""
    stamp = now.strftime("%Y-%m-%d %H:%M")
    mode = "real" if data and not run.get("replay") else "simulacion"
    if c.scalar(
        sa.select(sim_cuts.c.stamp).where(
            sim_cuts.c.run_id == run["id"], sim_cuts.c.stamp >= stamp
        )
    ):
        return False
    previo = c.scalar(sa.select(sa.func.max(sim_cuts.c.stamp)).where(sim_cuts.c.run_id == run["id"]))
    relojes = relojes or (cada(c, run, stamp[:10], estrategia), precios_cada(c, run, stamp[:10]))
    # decisión 310: se lee una sola vez; pedirle a la base un dato suelto de un corte de varios megas era convertirlo entero de nuevo
    hecho = (c.scalar(sa.select(sim_cuts.c.data).where(sim_cuts.c.run_id == run["id"], sim_cuts.c.stamp == previo)) if previo else None) or {}
    omitidos = [] if hecho.get("closed_early") else cortes_omitidos(previo, stamp, relojes[0])
    if omitidos:
        # orquestador §1: si el barrido se demoró o el motor estuvo pausado, no se reproducen cortes atrasados
        log.record(c, run["account_id"], day=stamp[:10], mode=mode, level="5", component="nivel5",
                   cut=f"{stamp[:10]}T{stamp[11:]}:00-03:00", kind=log.INCIDENCIA, result="OMITIDO",
                   code="CORTES_OMITIDOS", severity="ADVERTENCIA",
                   reason=f"Se omitieron {len(omitidos)} cortes sin reproducirlos; se retoma con datos vigentes.",
                   detail={"omitidos": omitidos, "anterior": previo})
    if data is None:
        if previo and previo[:10] < stamp[:10]:
            olvidar_detalle(c, run, stamp[:10])
        data = datos_del_corte(c, run, stamp, empresas)
    estrategia = estrategia or strategies.active(c, run["account_id"])
    c.execute(sim_cuts.insert().values(run_id=run["id"], stamp=stamp, data=data))
    decisiones = cycle.run_cut(c, run["account_id"], stamp, data, estrategia, mode=mode, run_id=run["id"])
    vista = panel_simulado.vista(c, run["id"], simulado.con_saldo_real(settings.values(c, run["account_id"]), data), data, decisiones, stamp[:10])
    for a in vista["assets"]:  # decisión 261: los precios por minuto sirven para operar; guardados en cada corte ocuparían de más
        a.pop("minutes", None)
    vista["cutSummary"] = cycle.resumen(decisiones, None) | {"omitidos": omitidos}
    aviso = aviso_ia(decisiones, stamp)
    vista["strategy"] = strategies.label(estrategia)[0]
    if aviso:  # decisión 91: que el usuario vea por qué el corte no decidió (p. ej. Gemini sin cuota)
        vista["iaAlert"] = aviso
        vista["alerts"] = [*vista.get("alerts", []), aviso["text"]]
    # historial de decisiones de la rueda, para marcarlas en el gráfico sin abrir cada corte
    anterior = hecho if previo and previo[:10] == stamp[:10] else {}  # cada día empieza su historial
    # decisión 247: con qué configuración se decidió. Una vez por día y, después, solo lo que cambió
    vista["dayConfig"] = config_corte.sumar(anterior.get("dayConfig"), stamp[11:], config_corte.valores(
        settings.values(c, run["account_id"]) | {k: v for k, v in ritmo.de(c, run["account_id"], estrategia, mode == "real").items() if k in settings.DE_LA_ESTRATEGIA}, estrategia, sum(not a.get("archived") for a in data["assets"]), data.get("iol_cash") is not None, relojes))
    vista["dayCuts"] = anterior.get("dayCuts", []) + [{"stamp": stamp[11:], "strategy": vista["strategy"]}]
    vista["dayDecisions"] = anterior.get("dayDecisions", []) + [{**d, "stamp": stamp[11:], "autor": d.get("autor") or vista["strategy"]} for d in vista["decisions"]]
    # decisión 121: proyección de la hora siguiente de cada empresa, comparada con la realidad a medida que pasa
    vista["dayProjections"], vista["projectionSummary"] = seguimiento.actualizar(
        anterior.get("dayProjections", []) + _proyecciones(vista["decisions"], stamp, data, settings.values(c, run["account_id"]), estrategia),
        [{**a, "prices": [None if i in (a.get("missing") or ()) else p for i, p in enumerate(a["prices"])]} for a in data["assets"]], vista["strategy"])
    c.execute(sim_cuts.update().where(sim_cuts.c.run_id == run["id"], sim_cuts.c.stamp == stamp).values(data=vista))
    if anterior:  # decisión 261: lo acumulado del día queda solo en su último corte. Repetido en cada uno, a 1 minuto serían gigas por rueda
        c.execute(sim_cuts.update().where(sim_cuts.c.run_id == run["id"], sim_cuts.c.stamp == previo).values(
            data={k: v for k, v in anterior.items() if k not in DEL_DIA}))
    return True


def _proyecciones(decisiones, stamp, data, config, estrategia):
    """La proyección del nivel 2 de cada empresa en este corte, con las reglas del autor en uso (decisión 153).

    Con Ollama o Gemini es la que devolvió la IA para decidir: pedirle otra duplicaría las consultas; si no dejó un recorrido se
    completa con el mecánico y el mismo autor, como referencia. Se calcula después de decidir y no interviene en la decisión. Si el
    motor falló no se reemplaza su respuesta."""
    from .nivel2 import proyector
    from .nivel1.ejecutor import recordar
    from .nivel3.decisor import estrategia_proyeccion
    from .nivel2.python import al_alcance
    from .simulation_inputs import ZONA, datos_nivel1, hasta_el_cierre, mercado_abierto
    estrategia = estrategia_proyeccion(estrategia)
    autor, con_ia = strategies.label(estrategia)[0], config.get("nivel2.interprete") in MOTORES_IA
    decisiones = [d for d in decisiones if d.get("autor") in (None, autor)]  # decisión 269: la venta de un lote de otro autor va aparte
    propias = seguimiento.del_corte(decisiones, stamp, autor) if con_ia else []
    hechas = {p["symbol"] for p in propias} | {d["symbol"] for d in decisiones if d["estado"] == "INTERRUMPIDA"}
    faltan = [a for a in data["assets"] if a["symbol"] not in hechas and not a.get("stale") and a["prices"]]
    if not faltan or not mercado_abierto(stamp) or data.get("closed_early"):
        return propias
    corte = f"{stamp[:10]}T{stamp[11:]}:00{ZONA}"

    def prever(a, intencion, datos):
        salida, error, _ = proyector.calcular({"intencion": intencion, "horizonte": "INTRADIA", "corte": corte, "estrategia": estrategia,
                                               "instrumento": {"simbolo": a["symbol"], "moneda": "ARS"}, "datos": datos},
                                              config, "mecanico")
        if error:
            return None
        e = next((x for x in salida["escenarios"] if x.get("principal")), None)
        extra = {"rango_informativo": salida["rango_informativo"]} if "rango_informativo" in salida else {}
        if e is None:
            return {"falta": salida.get("motivo"), **extra}
        if len(e["recorrido_temporal"]) < 2:
            return {"falta": "Este autor no calcula hasta dónde puede bajar o subir el precio: no hay proyección.", **extra}
        return {"recorrido": e["recorrido_temporal"], "direccion": e["direccion"], "motivos": e["fundamentos"], "falta": salida.get("motivo"), **extra,
                **({"rango_proyectado": e["rango_proyectado"]} if "rango_proyectado" in e else {})}

    def una(a):
        with hasta_el_cierre(a), recordar():
            datos = datos_nivel1(a, stamp)
            compra, venta = prever(a, "COMPRA", datos), prever(a, "VENTA", datos)
            p = seguimiento.proyeccion(a["symbol"], autor, corte, stamp, compra, venta, referencia=con_ia)
            ultimo = datos["ultimo"]["precio"]
            rango = (compra or {}).get("rango_proyectado") or (venta or {}).get("rango_proyectado")
            if autor == "elder" and rango:
                return seguimiento.limitar_elder(p, rango, corte, ultimo)
            info = (compra or {}).get("rango_informativo") or (venta or {}).get("rango_informativo")
            if autor == "aziz" and info:
                return seguimiento.rango_aziz(p, info, corte, ultimo)
            return seguimiento.limitar(p, al_alcance(estrategia, datos, corte, ultimo, a.get("alcance")), corte, ultimo)

    return propias + [una(a) for a in faltan]


DIAS_CON_DETALLE = 5
OLVIDA = 60_000  # registros que se borran como mucho en un cambio de día: más que los que deja uno; lo que sobre, en el siguiente


def olvidar_detalle(c, run, day):
    """Al empezar un día simulado, aligera los anteriores (decisión 131): una rueda ocupa unos 7 MB y la simulación no termina.

    De los días pasados queda el corte del cierre. Del registro, pasados unos días, quedan las órdenes, las ejecuciones, las
    incidencias y las decisiones que originaron una orden. No toca el primer día ni otras simulaciones de fechas anteriores."""
    ultimos = c.scalars(sa.select(sa.func.max(sim_cuts.c.stamp)).where(sim_cuts.c.run_id == run["id"], sim_cuts.c.stamp < day)
                        .group_by(sa.func.substr(sim_cuts.c.stamp, 1, 10))).all()
    c.execute(sim_cuts.delete().where(sim_cuts.c.run_id == run["id"], sim_cuts.c.stamp < day, sim_cuts.c.stamp.not_in(ultimos)))
    limite = (date.fromisoformat(day) - timedelta(days=DIAS_CON_DETALLE + 2)).isoformat()
    if limite <= primer_dia(run):
        return
    # decisión 310: primero por día y recién después por cuenta. Buscando por cuenta, SQLite leía el registro entero de todas las
    # simulaciones, con la base tomada, en cada cambio de día
    del_dia = sa.select(central_log.c.id, central_log.c.account_id, central_log.c.mode, central_log.c.kind).where(
        central_log.c.day > primer_dia(run), central_log.c.day < limite).subquery()
    con_orden = sa.select(sim_orders.c.decision_id).where(sim_orders.c.decision_id.is_not(None))
    viejas = c.scalars(sa.select(del_dia.c.id).where(
        sa.func.coalesce(del_dia.c.account_id, "") == run["account_id"], del_dia.c.mode == "simulacion",
        del_dia.c.kind.in_((log.RESULTADO, log.DECISION)), del_dia.c.id.not_in(con_orden)).limit(OLVIDA)).all()
    for i in range(0, len(viejas), 500):
        c.execute(central_log.delete().where(central_log.c.id.in_(viejas[i:i + 500])))


def corte_pendiente(c, run, real_now):
    """Hora del corte que `advance` analizaría ahora, o None si no hay ninguno por analizar."""
    now = reloj(c, run, real_now)
    if not in_window(now):
        return None
    stamp = _a_las(now, ritmo.corte(minute(now), cada(c, run, now.date().isoformat()))).strftime("%Y-%m-%d %H:%M")
    existe = c.scalar(sa.select(sim_cuts.c.stamp).where(sim_cuts.c.run_id == run["id"], sim_cuts.c.stamp >= stamp))
    return None if existe else stamp


def vigente(db, account_id, run_id):
    """La rueda sigue activa y sin pausa (sin rueda indicada no hay nada que verificar)."""
    if run_id is None:
        return True
    from .store import state
    with db.connect() as c:
        run = active_run(c, account_id)
        paused = c.scalar(sa.select(state.c.paused).where(state.c.account_id == account_id))
    return bool(run) and run["id"] == run_id and not paused


def precalcular(db, account_id, stamp, run_id=None, data=None, estrategia=None, sigue=None, cartera_iol=None):
    """Interpreta con Ollama las proyecciones del corte ANTES de abrir la transacción (decisión 77).

    Con SQLite la transacción del corte bloquea toda la base; con Ollama cada consulta tarda decenas de segundos.
    Solo lee la base. Devuelve {clave: (salida, motivo, código)} para `proyector.PRECALCULADAS`. Las ventas que
    surjan de ejecuciones del propio corte (no previstas acá) se interpretan en el momento, como antes.
    Con precios de IOL (decisión 135) recibe los datos, la estrategia, cómo saber si sigue en marcha y los lotes que
    hay en IOL, cuya venta también se evalúa."""
    sigue = sigue or (lambda: vigente(db, account_id, run_id))
    cartera_iol = cartera_iol or {}
    from .nivel2 import proyector
    from .nivel1.ejecutor import recordar
    from .nivel3 import decisor, noticias
    from .nivel4.horario import primer_precio, se_puede_operar
    from .simulation_inputs import ZONA, datos_nivel1, hasta_el_cierre
    from .store import sim_orders
    with db.connect() as c:
        config = simulado.con_saldo_real(settings.values(c, account_id), data)
        if not ({config.get("nivel2.interprete"), config.get("nivel3.proponente")} & set(MOTORES_IA)) or not stamp or not se_puede_operar(stamp, config):
            return {}
        estrategia = estrategia or strategies.active(c, account_id)
        rueda = c.execute(sa.select(sim_runs).where(sim_runs.c.id == run_id)).mappings().first()
        if not data:  # los mismos que usará el corte
            data = datos_del_corte(c, rueda, stamp) if rueda else snapshot(stamp, scripted=False, empresas=empresas_sim.del_corte(c, run_id)[0])
            if not se_puede_operar(stamp, config, primer_precio(data["assets"])):  # decisión 280
                return {}
        if data.get("closed_early"):  # decisión 194: ese corte no decide nada
            return {}
        # ventas: lotes abiertos y también compras pendientes, que pueden ejecutarse al empezar el corte
        comprando = set(c.scalars(sa.select(sim_orders.c.symbol).where(
            sim_orders.c.run_id == run_id, sim_orders.c.side == "COMPRA", sim_orders.c.state.in_(simulado.PENDIENTES)))) if run_id else set()
        # decisión 269: cada venta la decide el autor que compró. {empresa: {autor, si no es el vigente: su estrategia}}
        vendedores = {}
        for simbolo, autor in ({*simulado.autores_de_lotes(c, run_id), *((s, None) for s in comprando)} if run_id else set()) | {
                (s, x.get("autor")) for s, cartera in cartera_iol.items() for x in cartera["lotes"]}:
            cuida, otro = strategies.quien_cuida(autor, estrategia)
            vendedores.setdefault(simbolo, {})[otro] = cuida
    corte = f"{stamp[:10]}T{stamp[11:]}:00{ZONA}"
    motores = "/".join(sorted({config.get("nivel2.interprete"), config.get("nivel3.proponente")} & set(MOTORES_IA)))
    print(f"IA ({motores}): preparando el corte {stamp[11:]}; tarda unos segundos por empresa.", flush=True)
    cache = {}
    for asset in data["assets"]:
        if asset.get("stale"):
            continue
        datos = datos_nivel1(asset, stamp)
        if not sigue():
            # «Nueva simulación» o pausa a mitad de la preparación: no se sigue consultando para una rueda
            # que ya no corre (si no, la rueda nueva esperaba a que terminara la vieja)
            print("IA: preparación cancelada, la rueda cambió o se pausó.", flush=True)
            return {}
        consultas = [("VENTA", cuida, otro) for otro, cuida in vendedores.get(asset["symbol"], {}).items()]
        if not asset.get("archived") or asset["symbol"] in comprando:
            consultas.append(("COMPRA", estrategia, None))
        with recordar():
            for intencion, cuida, otro in consultas:
                solicitud = {"intencion": intencion, "horizonte": "INTRADIA", "corte": corte,
                             "instrumento": {"simbolo": asset["symbol"], "moneda": "ARS"}, "datos": datos,
                             "estrategia": decisor.estrategia_proyeccion(cuida), "otro_autor": otro}
                if decisor.usa_noticias(config):  # mismo subgrafo que usará el corte (decisión 100)
                    with db.connect() as c:
                        solicitud["noticias"], _ = noticias.preparar(c, account_id, asset["symbol"], corte, config)
                variantes = [{**solicitud, "estrategia": v} for v in decisor.variantes_proyeccion(cuida)]
                with hasta_el_cierre(asset):
                    for variante in variantes:
                        if not sigue():
                            return {}
                        cache[proyector.clave(variante)] = proyector.calcular(variante, config)
                    if config.get("nivel3.proponente") in MOTORES_IA and run_id:
                        if not sigue():
                            return {}
                        _precalcular_nivel3(db, cache, solicitud, config, estrategia, stamp, run_id, variantes=variantes, sigue=sigue)
                        if intencion == "VENTA" and asset["symbol"] in cartera_iol and sigue():
                            _precalcular_nivel3(db, cache, solicitud, config, estrategia, stamp, run_id, cartera_iol[asset["symbol"]], variantes=variantes, sigue=sigue)
    if not sigue():
        return {}
    return cache


def _precalcular_nivel3(db, cache, solicitud, config, estrategia, stamp, run_id, cartera_iol=None, *, variantes=None, sigue=lambda: True):
    """Propuesta del nivel 3 con Ollama, también fuera de la transacción (decisión 85). Se calcula con la
    cartera de ahora; el decisor la reutiliza solo si lotes y órdenes pendientes siguen iguales."""
    from .nivel2 import proyector
    from .nivel3 import decisor
    from .simulation_inputs import mercado_abierto
    comparar = decisor.usa_comparador_elder(solicitud["estrategia"])
    variantes = variantes or [{**solicitud, "estrategia": v} for v in decisor.variantes_proyeccion(solicitud["estrategia"])]
    proyecciones = []
    for variante in variantes:
        salida, motivo, _ = cache[proyector.clave(variante)]
        if motivo or not salida:
            return
        proyecciones.append((salida, variante["estrategia"]))
    if all(p["estado"] == "INDETERMINADO" for p, _ in proyecciones):
        return
    simbolo, intencion = solicitud["instrumento"]["simbolo"], solicitud["intencion"]
    vigente, estrategia, otro = estrategia, solicitud["estrategia"], solicitud.get("otro_autor")

    def preparar(cartera, revision=None, opinion=False):
        if not sigue():
            return
        rid = revision["id"] if revision else None
        clave = decisor.clave(simbolo, intencion, solicitud["corte"], rid, otro)
        if opinion:
            clave = ("iol", *clave)
        nombre = config["nivel3.proponente"]
        if comparar:
            with db.connect() as c:
                fichas, resultados, _, _ = decisor.evaluar_elder(c, solicitud, proyecciones, cartera, config,
                        None if opinion else run_id, revision, nombre, registrar=False)
            if any(error for _, _, _, error in resultados):
                return
            datos = decisor.consulta_elder(fichas, solicitud, revision)
            traza, error = decisor.interpretar_elder(nombre, config, datos)
            cache[clave] = ("elder_ia", decisor.elder_ia.firma(datos, nombre), traza, error)
        else:
            entrada = decisor.entrada_proponente(intencion, solicitud["instrumento"], solicitud["corte"], solicitud["datos"],
                                                 salida, cartera, estrategia, config, revision)
            cache[clave] = (decisor.firma(cartera, revision), *decisor.proponer(nombre, entrada))

    def suyos(cartera):
        """Los lotes que cuida ese autor, igual que en el corte (decisión 269)."""
        return {**cartera, "lotes": [x for x in cartera["lotes"] if strategies.quien_cuida(x.get("autor"), vigente)[1] == otro]}
    if cartera_iol and not (cartera_iol := suyos(cartera_iol))["lotes"]:
        return
    if cartera_iol:  # los lotes de IOL van aparte: mismo corte y empresa que los simulados, otra cartera
        preparar(cartera_iol, opinion=True)
        return
    with db.connect() as c:
        cartera = simulado.cartera(c, run_id, simbolo, config, mercado_abierto(stamp))
    lado = "COMPRA" if intencion == "COMPRA" else "VENTA"
    # decisión 106: cada orden pendiente de ese lado se revisa con su propia consulta, igual que en el corte
    revisiones = [o for o in cartera["ordenes_pendientes"] if o["lado"] == lado]
    if intencion == "VENTA":
        cartera = suyos(cartera)
        revisiones = [o for o in revisiones if strategies.quien_cuida((o.get("lote") or {}).get("autor"), vigente)[1] == otro]
    nueva = bool(cartera["lotes"]) if intencion == "VENTA" else not revisiones
    # una venta nueva sin lotes libres saldría de una compra que se ejecute en el corte: se decide en el momento
    for revision in revisiones + ([None] if nueva else []):
        preparar(cartera, revision)


def cortes_omitidos(previo, stamp, frecuencia=10):
    """Cortes de la ventana que quedaron entre el anterior y este (sin contar el cierre)."""
    if not previo or previo[:10] != stamp[:10]:
        return []
    desde, hasta = (int(x[11:13]) * 60 + int(x[14:16]) for x in (previo, stamp))
    return [f"{stamp[:10]} {clock_label(m)}" for m in ritmo.cortes(frecuencia) if desde < m < hasta]


VELOCIDADES = (1, 60, 300, 600, 900)  # tiempo real, 1 s = 1 min, 5 min, 10 min y 15 min (titular)


CURVAS = 10_000  # cuántas hay para elegir, desde `scenario.SIN_EMPUJE`


def curva_nueva(anterior=0):
    """Número de curva para una simulación nueva, distinto del de la anterior (decisión 126) y de las que no suben solas (decisión 206)."""
    return choice([n for n in range(SIN_EMPUJE, SIN_EMPUJE + CURVAS) if n != anterior])


def start(c, account_id, hour, real_now, day: date | None = None, speed=1, curve=0, paused=False, one_day=False, replay=False, then_random=False):
    """`replay`: `day` es un día real grabado y los precios son los de ese día (decisión 173). `then_random`: después del último, sigue al azar
    sin preguntar (decisión 210)."""
    virtual = datetime.combine(day or real_now.astimezone(ZONE).date(), hour, ZONE)
    run = {
        "id": uuid.uuid4().hex,
        "account_id": account_id,
        "real_anchor": int(real_now.timestamp()),
        "virtual_anchor": int(virtual.timestamp()),
        "speed": speed if speed in VELOCIDADES else 1,
        "curve": curve,
        "first_day": virtual.date().isoformat(),
        "started_at": int(real_now.timestamp()),
        "paused_at": int(virtual.timestamp()) if paused else None,
        "one_day": int(one_day),
        "replay": int(replay),
        "then_random": int(then_random),
    }
    c.execute(sim_runs.insert().values(**run))
    c.execute(sim_active.delete().where(sim_active.c.account_id == account_id))
    c.execute(sim_active.insert().values(account_id=account_id, run_id=run["id"]))
    from .expertos_sim import olvidar_otras
    olvidar_otras(c, account_id)
    # decisión 79: con Ollama, «Nueva simulación» no consulta al modelo; el primer corte lo arma el motor
    # (fuera del bloqueo de la base, con el latido activo), igual que todos los demás
    # pero si a esa hora todavía no se decide (espera tras la apertura), el primer corte no consulta a Ollama y
    # se arma enseguida: así la pantalla no queda vacía hasta el corte siguiente
    from .nivel4.horario import se_puede_operar
    config = settings.values(c, account_id)
    if not (in_window(virtual) and ({config.get("nivel2.interprete"), config.get("nivel3.proponente")} & set(MOTORES_IA))
            and se_puede_operar(virtual.strftime("%Y-%m-%d %H:%M"), config)):
        store_cut(c, run, virtual)
    prepare(c, run, virtual)
    audit(
        c,
        account_id,
        "Simulación",
        f"Nueva rueda ficticia {run['id'][:8]} · {virtual:%Y-%m-%d %H:%M} · ritmo {run['speed']}:1 · {'día real' if replay else f'curva {curve}'}",
    )
    return run


@settings.recordar()
def advance(c, run, real_now, hasta_cuando=None):
    """Lleva la simulación hasta su hora. Con `hasta_cuando` (time.monotonic) puede devolver None: quedan cortes y hay que llamar de
    nuevo, en otra transacción (decisión 264)."""
    ficha = log.RESUMIDA.set((run.get("speed") or 1) > 1)
    try:
        return _avanzar(c, run, real_now, hasta_cuando)
    finally:
        log.RESUMIDA.reset(ficha)


def _avanzar(c, run, real_now, hasta_cuando):
    now = reloj(c, run, real_now)
    if run.get("paused_at") or now != virtual_now(run, real_now):
        run = fijar_reloj(c, run, real_now, now)
    cut = _a_las(now, ritmo.corte(minute(now), cada(c, run, now.date().isoformat())))
    if analiza_todo(c, run):
        prepare(c, run, _hasta_lo_hecho(c, run, now))
        if not _cortes_hasta(c, run, cut.strftime("%Y-%m-%d %H:%M"), hasta_cuando):
            return None
    prepare(c, run, now)
    if not in_window(now):
        if minute(now) >= CLOSE:
            created = store_cut(
                c, run, now.replace(hour=CLOSE // 60, minute=CLOSE % 60, second=0, microsecond=0)
            )
            # con el reloj acelerado se puede llegar acá con todos los cortes hechos de corrido (decisión 281)
            stamp = f"{now.date().isoformat()} {HORA_CIERRE}"
            event(c, run, f"cycle-{CLOSE}", "cycle", CLOSE, _a_las(now, CLOSE), *_detalle_ciclo(c, run, stamp))
            if (run.get("one_day") or en_dias_reales(run)) and minute(now) >= CALIBRATION:
                siguiente = None if run.get("one_day") else _proximo_dia(c, run, now.date(), real_now)
                if siguiente:
                    fijar_reloj(c, run, real_now, datetime.combine(siguiente, COMIENZO_DEL_DIA, ZONE))
                elif run.get("then_random") and not run.get("one_day"):
                    fijar_reloj(c, run, real_now, seguir_al_azar(c, run, real_now))
                else:
                    _detener(c, run, real_now, now)
            return created
        return False
    created = store_cut(c, run, cut)
    if not created and not c.scalar(
        sa.select(sim_cuts.c.stamp).where(
            sim_cuts.c.run_id == run["id"],
            sim_cuts.c.stamp == cut.strftime("%Y-%m-%d %H:%M"),
        )
    ):
        return False
    event(
        c,
        run,
        f"cycle-{minute(cut)}",
        "cycle",
        minute(cut),
        now,
        *_detalle_ciclo(c, run, cut.strftime("%Y-%m-%d %H:%M")),
    )
    return created


def _hasta_lo_hecho(c, run, now):
    """La hora que ya se puede marcar en la línea de tiempo mientras quedan cortes atrasados: la del último hecho ese día."""
    if minute(now) < OPEN:
        return now
    hecho = c.scalar(sa.select(sa.func.max(sim_cuts.c.stamp)).where(sim_cuts.c.run_id == run["id"])) or ""
    ultimo = datetime.strptime(hecho, "%Y-%m-%d %H:%M").replace(tzinfo=ZONE) if hecho[:10] == now.date().isoformat() else _a_las(now, OPEN)
    return min(now, max(ultimo, _a_las(now, OPEN)))


def _detalle_ciclo(c, run, stamp):
    data = c.scalar(sa.select(sim_cuts.c.data).where(sim_cuts.c.run_id == run["id"], sim_cuts.c.stamp == stamp)) or {}
    r = data.get("cutSummary")
    if not r:
        return "warning", "Precios e indicadores actualizados; sin resumen de decisiones."
    tipos = ", ".join(f"{k.lower().replace('_', ' ')} {v}" for k, v in sorted(r["por_tipo"].items())) or "sin decisiones"
    texto = f"Barrido {r['resultado'].lower()}: {r['evaluadas']} evaluaciones ({tipos}); {r['ordenes_enviadas']} órdenes enviadas."
    if r.get("omitidos"):
        texto += f" Se omitieron {len(r['omitidos'])} cortes anteriores."
    return "error" if r["resultado"] == "INTERRUMPIDO" else "ok", texto


def agenda(c, run, now):
    completed = (
        c.execute(
            sim_events.select()
            .where(sim_events.c.run_id == run["id"])
            .order_by(sim_events.c.planned, sim_events.c.actual)
        )
        .mappings()
        .all()
        if run
        else []
    )
    if run and now:
        completed = [x for x in completed if x["key"] == _clave_del_dia(run, x["key"].split("@")[0], now)]
    current = minute(now) if now else 0
    result = []
    for key, label, planned in PHASES:
        records = [x for x in completed if x["phase"] == key and key != "news"]
        last = records[-1] if records else None
        next_time = None
        if key in ("news", "cycle"):
            times = NEWS if key == "news" else ritmo.cortes(cada(c, run, now.date().isoformat()) if run and now else ritmo.cada_simulada(c, run["account_id"] if run else None))
            future = [n for n in times if n > current]
            next_time = clock_label(future[0]) if future else None
        result.append(
            {
                "key": key,
                "label": label,
                "planned": last["planned"] if last else clock_label(planned),
                "actual": last["actual"] if last else None,
                "status": last["status"] if last else "pending",
                "detail": last["detail"]
                if last
                else "Pendiente de ejecución simulada.",
                "next": next_time,
            }
        )
    return result
