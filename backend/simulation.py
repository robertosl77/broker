"""Reloj y agenda de una rueda ficticia. Nunca invoca proveedores reales."""

import uuid
from datetime import date, datetime, time, timedelta
from random import choice
from zoneinfo import ZoneInfo

import sqlalchemy as sa

from . import central_log as log
from . import cycle, panel_simulado, seguimiento, settings, strategies
from .nivel3.proponente import MOTORES_IA
from .scenario import snapshot
from .simulation_inputs import APERTURA, CIERRE
from .store import audit, sim_active, sim_cuts, sim_events, sim_runs

ZONE = ZoneInfo("America/Argentina/Buenos_Aires")
OPEN, CLOSE = APERTURA, CIERRE
NEWS = tuple(range(570, CLOSE, 60))
CALIBRATION = 1000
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


def virtual_now(run, real_now):
    anchor = datetime.fromtimestamp(run["virtual_anchor"], ZONE)
    # decisión 122: el reloj simulado puede ir más rápido que el real (solo en simulación)
    elapsed = max(0, int(real_now.timestamp()) - run["real_anchor"]) * (run.get("speed") or 1)
    end = datetime.combine(anchor.date(), time(23, 59, 59), ZONE)
    return min(anchor + timedelta(seconds=elapsed), end)


def minute(now):
    return now.hour * 60 + now.minute


def in_window(now):
    return OPEN <= minute(now) < CLOSE


def event(c, run, key, phase, planned, now, status, detail):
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
            "Históricos anuales sintéticos disponibles para cinco instrumentos.",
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
            "warning",
            "Calibración pendiente de implementar; no se ejecutó.",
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


def store_cut(c, run, now):
    stamp = now.strftime("%Y-%m-%d %H:%M")
    if c.scalar(
        sa.select(sim_cuts.c.stamp).where(
            sim_cuts.c.run_id == run["id"], sim_cuts.c.stamp >= stamp
        )
    ):
        return False
    previo = c.scalar(sa.select(sa.func.max(sim_cuts.c.stamp)).where(sim_cuts.c.run_id == run["id"]))
    omitidos = cortes_omitidos(previo, stamp)
    if omitidos:
        # orquestador §1: si el barrido se demoró o el motor estuvo pausado, no se reproducen cortes atrasados
        log.record(c, run["account_id"], day=stamp[:10], mode="simulacion", level="4", component="nivel4",
                   cut=f"{stamp[:10]}T{stamp[11:]}:00-03:00", kind=log.INCIDENCIA, result="OMITIDO",
                   code="CORTES_OMITIDOS", severity="ADVERTENCIA",
                   reason=f"Se omitieron {len(omitidos)} cortes sin reproducirlos; se retoma con datos vigentes.",
                   detail={"omitidos": omitidos, "anterior": previo})
    data = snapshot(stamp, scripted=False, curva=run.get("curve") or 0)
    c.execute(sim_cuts.insert().values(run_id=run["id"], stamp=stamp, data=data))
    decisiones = cycle.run_cut(c, run["account_id"], stamp, data, strategies.active(c), run_id=run["id"])
    vista = panel_simulado.vista(c, run["id"], settings.values(c, run["account_id"]), data, decisiones)
    vista["cutSummary"] = cycle.resumen(decisiones, None) | {"omitidos": omitidos}
    aviso = aviso_ia(decisiones, stamp)
    if aviso:  # decisión 91: que el usuario vea por qué el corte no decidió (p. ej. Gemini sin cuota)
        vista["iaAlert"] = aviso
        vista["alerts"] = [*vista.get("alerts", []), aviso["text"]]
    # historial de decisiones de la rueda, para marcarlas en el gráfico sin abrir cada corte
    anterior = (c.scalar(sa.select(sim_cuts.c.data).where(sim_cuts.c.run_id == run["id"], sim_cuts.c.stamp == previo))
                if previo else None) or {}
    vista["dayDecisions"] = anterior.get("dayDecisions", []) + [{**d, "stamp": stamp[11:]} for d in vista["decisions"]]
    # decisión 121: proyección de la hora siguiente de cada empresa, comparada con la realidad a medida que pasa
    vista["dayProjections"], vista["projectionSummary"] = seguimiento.actualizar(
        anterior.get("dayProjections", []) + seguimiento.del_corte(vista["decisions"], stamp), data["assets"])
    c.execute(sim_cuts.update().where(sim_cuts.c.run_id == run["id"], sim_cuts.c.stamp == stamp).values(data=vista))
    return True


def corte_pendiente(c, run, real_now):
    """Hora del corte que `advance` analizaría ahora, o None si no hay ninguno por analizar."""
    now = virtual_now(run, real_now)
    if not in_window(now):
        return None
    stamp = now.replace(minute=now.minute // 10 * 10, second=0, microsecond=0).strftime("%Y-%m-%d %H:%M")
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


def precalcular(db, account_id, stamp, run_id=None):
    """Interpreta con Ollama las proyecciones del corte ANTES de abrir la transacción (decisión 77).

    Con SQLite la transacción del corte bloquea toda la base; con Ollama cada consulta tarda decenas de segundos.
    Solo lee la base. Devuelve {clave: (salida, motivo, código)} para `proyector.PRECALCULADAS`. Las ventas que
    surjan de ejecuciones del propio corte (no previstas acá) se interpretan en el momento, como antes."""
    from .nivel2 import proyector
    from .nivel3 import decisor, noticias
    from .simulation_inputs import ZONA, datos_nivel1, decide
    from .store import sim_lots, sim_orders
    with db.connect() as c:
        config = settings.values(c, account_id)
        if config.get("nivel2.interprete") not in MOTORES_IA or not stamp or not decide(stamp, config):
            return {}
        estrategia = strategies.active(c)
        curva = c.scalar(sa.select(sim_runs.c.curve).where(sim_runs.c.id == run_id)) or 0  # la misma que usará el corte
        # ventas: lotes abiertos y también compras pendientes, que pueden ejecutarse al empezar el corte
        con_lotes = (set(c.scalars(sa.select(sim_lots.c.symbol).where(
            sim_lots.c.run_id == run_id, sim_lots.c.qty_remaining > 0)))
            | set(c.scalars(sa.select(sim_orders.c.symbol).where(
                sim_orders.c.run_id == run_id, sim_orders.c.side == "COMPRA",
                sim_orders.c.state.in_(("PENDIENTE", "PARCIAL")))))) if run_id else set()
    corte = f"{stamp[:10]}T{stamp[11:]}:00{ZONA}"
    motores = "/".join(sorted({config.get("nivel2.interprete"), config.get("nivel3.proponente")} & set(MOTORES_IA)))
    print(f"IA ({motores}): preparando el corte {stamp[11:]}; tarda unos segundos por empresa.", flush=True)
    cache = {}
    for asset in snapshot(stamp, scripted=False, curva=curva)["assets"]:
        datos = datos_nivel1(asset, stamp)
        if not vigente(db, account_id, run_id):
            # «Nueva simulación» o pausa a mitad de la preparación: no se sigue consultando para una rueda
            # que ya no corre (si no, la rueda nueva esperaba a que terminara la vieja)
            print("IA: preparación cancelada, la rueda cambió o se pausó.", flush=True)
            return {}
        for intencion in (("VENTA",) if asset["symbol"] in con_lotes else ()) + ("COMPRA",):
            solicitud = {"intencion": intencion, "horizonte": "INTRADIA", "corte": corte,
                         "instrumento": {"simbolo": asset["symbol"], "moneda": "ARS"}, "datos": datos,
                         "estrategia": estrategia}
            if decisor.usa_noticias(config):  # mismo subgrafo que usará el corte (decisión 100)
                with db.connect() as c:
                    solicitud["noticias"], _ = noticias.preparar(c, account_id, asset["symbol"], corte, config)
            cache[proyector.clave(solicitud)] = proyector.calcular(solicitud, config)
            if config.get("nivel3.proponente") in MOTORES_IA and run_id:
                _precalcular_nivel3(db, cache, solicitud, config, estrategia, stamp, run_id)
    return cache


def _precalcular_nivel3(db, cache, solicitud, config, estrategia, stamp, run_id):
    """Propuesta del nivel 3 con Ollama, también fuera de la transacción (decisión 85). Se calcula con la
    cartera de ahora; el decisor la reutiliza solo si lotes y órdenes pendientes siguen iguales."""
    from .intermediario import simulado
    from .nivel2 import proyector
    from .nivel3 import decisor
    from .simulation_inputs import mercado_abierto
    salida, motivo, _ = cache[proyector.clave(solicitud)]
    if motivo or not salida or salida.get("estado") == "INDETERMINADO":
        return  # sin proyección utilizable el decisor no llega a pedir propuesta
    simbolo, intencion = solicitud["instrumento"]["simbolo"], solicitud["intencion"]
    with db.connect() as c:
        cartera = simulado.cartera(c, run_id, simbolo, config, mercado_abierto(stamp))
    lado = "COMPRA" if intencion == "COMPRA" else "VENTA"
    # decisión 106: cada orden pendiente de ese lado se revisa con su propia consulta, igual que en el corte
    revisiones = [o for o in cartera["ordenes_pendientes"] if o["lado"] == lado]
    nueva = bool(cartera["lotes"]) if intencion == "VENTA" else not revisiones
    # una venta nueva sin lotes libres saldría de una compra que se ejecute en el corte: se decide en el momento
    for revision in revisiones + ([None] if nueva else []):
        entrada = decisor.entrada_proponente(intencion, solicitud["instrumento"], solicitud["corte"], solicitud["datos"],
                                             salida, cartera, estrategia, config, revision)
        propuesta, error = decisor.proponer(config["nivel3.proponente"], entrada)
        rid = revision["id"] if revision else None
        cache[decisor.clave(simbolo, intencion, solicitud["corte"], rid)] = (decisor.firma(cartera, revision), propuesta, error)


def cortes_omitidos(previo, stamp):
    """Cortes de 10 minutos de la ventana que quedaron entre el anterior y este (sin contar el cierre)."""
    if not previo or previo[:10] != stamp[:10]:
        return []
    desde, hasta = (int(x[11:13]) * 60 + int(x[14:16]) for x in (previo, stamp))
    return [f"{stamp[:10]} {clock_label(m)}" for m in range(OPEN, CLOSE, 10) if desde < m < hasta]


VELOCIDADES = (1, 60, 300, 600)  # tiempo real, 1 s = 1 min, 1 s = 5 min, 1 s = 10 min (titular)


CURVAS = 9999


def curva_nueva(anterior=0):
    """Número de curva para una simulación nueva, distinto del de la anterior (decisión 126)."""
    return choice([n for n in range(1, CURVAS + 1) if n != anterior])


def start(c, account_id, hour, real_now, day: date | None = None, speed=1, curve=0):
    virtual = datetime.combine(day or real_now.astimezone(ZONE).date(), hour, ZONE)
    run = {
        "id": uuid.uuid4().hex,
        "account_id": account_id,
        "real_anchor": int(real_now.timestamp()),
        "virtual_anchor": int(virtual.timestamp()),
        "speed": speed if speed in VELOCIDADES else 1,
        "curve": curve,
    }
    c.execute(sim_runs.insert().values(**run))
    c.execute(sim_active.delete().where(sim_active.c.account_id == account_id))
    c.execute(sim_active.insert().values(account_id=account_id, run_id=run["id"]))
    # decisión 79: con Ollama, «Nueva simulación» no consulta al modelo; el primer corte lo arma el motor
    # (fuera del bloqueo de la base, con el latido activo), igual que todos los demás
    # pero si a esa hora todavía no se decide (espera tras la apertura), el primer corte no consulta a Ollama y
    # se arma enseguida: así la pantalla no queda vacía hasta el corte siguiente
    from .simulation_inputs import decide
    config = settings.values(c, account_id)
    if not (in_window(virtual) and config.get("nivel2.interprete") in MOTORES_IA
            and decide(virtual.strftime("%Y-%m-%d %H:%M"), config)):
        store_cut(c, run, virtual)
    prepare(c, run, virtual)
    audit(
        c,
        account_id,
        "Simulación",
        f"Nueva rueda ficticia {run['id'][:8]} · {virtual:%Y-%m-%d %H:%M} · ritmo {run['speed']}:1 · curva {curve}",
    )
    return run


def advance(c, run, real_now):
    now = virtual_now(run, real_now)
    prepare(c, run, now)
    if not in_window(now):
        if minute(now) >= CLOSE:
            return store_cut(
                c, run, now.replace(hour=16, minute=30, second=0, microsecond=0)
            )
        return False
    cut = now.replace(minute=now.minute // 10 * 10, second=0, microsecond=0)
    if (run.get("speed") or 1) > 1:
        # decisión 122: con el reloj acelerado no se omiten cortes: se analizan todos, en orden. Con un motor de
        # IA no (tardaría minutos dentro de la transacción): ahí rige la omisión de siempre
        config = settings.values(c, run["account_id"])
        if not {config.get("nivel2.interprete"), config.get("nivel3.proponente")} & set(MOTORES_IA):
            previo = c.scalar(sa.select(sa.func.max(sim_cuts.c.stamp)).where(sim_cuts.c.run_id == run["id"]))
            for stamp in cortes_omitidos(previo, cut.strftime("%Y-%m-%d %H:%M")):
                store_cut(c, run, datetime.strptime(stamp, "%Y-%m-%d %H:%M").replace(tzinfo=ZONE))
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


def _detalle_ciclo(c, run, stamp):
    data = c.scalar(sa.select(sim_cuts.c.data).where(sim_cuts.c.run_id == run["id"], sim_cuts.c.stamp == stamp)) or {}
    r = data.get("cutSummary")
    if not r:
        return "warning", "Precios e indicadores actualizados; sin resumen de decisiones."
    tipos = ", ".join(f"{k.lower().replace('_', ' ')} {v}" for k, v in sorted(r["por_tipo"].items())) or "sin decisiones"
    texto = f"Barrido {r['resultado'].lower()}: {r['evaluadas']} evaluaciones ({tipos}); {r['ordenes_enviadas']} órdenes enviadas."
    if r.get("omitidos"):
        texto += f" Se omitieron {len(r['omitidos'])} cortes anteriores."
    # amarillo mientras el nivel 2 sea el intérprete de prueba (#55): la cañería funciona, la proyección no es real
    if r["resultado"] == "INTERRUMPIDO":
        return "error", texto
    if settings.values(c).get("nivel2.interprete") in MOTORES_IA:
        return "ok", texto
    return "warning", texto + " Intérprete de prueba: elegí Ollama o Gemini en Parámetros."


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
    current = minute(now) if now else 0
    result = []
    for key, label, planned in PHASES:
        records = [x for x in completed if x["phase"] == key and key != "news"]
        last = records[-1] if records else None
        next_time = None
        if key in ("news", "cycle"):
            times = NEWS if key == "news" else range(OPEN, CLOSE, 10)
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
