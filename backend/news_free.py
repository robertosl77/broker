"""Noticias gratis en el grafo, en horario y sin IA (decisión 255, #20): cuándo se busca, qué queda guardado y cómo se muestra.

Decisión 303: adquisición automática exclusivamente por estas fuentes. Se preservan las versiones legadas de IA. Las notas se guardan
aparte y se concilian en la vista del grafo, sin afirmar cobertura exhaustiva ni introducir todavía artículos crudos al motor operativo."""

import hashlib
import json
import logging
import threading
import time
from weakref import WeakKeyDictionary
from datetime import datetime, timedelta

import sqlalchemy as sa
from cryptography.fernet import InvalidToken

from . import news, news_feeds, reposo, settings
from .news_subgraph import resolve_entities
from .news_identity import article_url
from .news_events import consolidate_events
from .company_identity import review_candidates
from .news_company_links import CompanyLinks, universe
from .news_topics import NOMBRES, SIN_TEMA, explicar, tema
from .simulation import OPEN, ZONE, active_run, clock_label, primer_dia, reloj
from .store import (
    accounts,
    account_settings,
    iol_accounts,
    audit,
    connect_insert,
    free_news_keys,
    free_news_notes,
    free_news_runs,
    free_news_requests,
    free_news_run_details,
    free_news_sim_runs,
    sim_active,
    sim_runs,
    transaction,
)

logger = logging.getLogger(__name__)
GNEWS = 480  # 8:00: la primera búsqueda de la mañana
CIERRE = 1020  # 17:00: desde ahí no se busca más hasta la rueda siguiente
NOVEDADES = (615, *range(690, CIERRE, 60))  # 10:15, antes de que abra la rueda, y cada hora de 11:30 a 16:30
GRAFO = 525  # 8:45: con las tres búsquedas hechas, el grafo del día está armado
FUENTES = {  # horarios elegidos por el titular; Yahoo no tiene página de medios argentinos y GNews gratis llega con 12 h de atraso
    "gnews": ("GNews", (GNEWS,)), "ambito": ("Ámbito", (495, *NOVEDADES)), "yahoo": ("Yahoo", (510, *NOVEDADES)),
}
MANUAL_SLOT = -1  # distinto de los horarios negativos de simulación
INTENTOS, REINTENTO = 3, 10 * 60  # por horario, y segundos entre uno y otro
COLGADA = 10 * 60  # segundos: una búsqueda que no terminó en este tiempo quedó cortada
RECIENTE = 55 * 60  # segundos en que una simulación usa lo que ya se trajo, como la búsqueda con IA; GNews, una vez por día
ATRAS = timedelta(days=4)  # cubre el fin de semana; lo que ya estaba no se repite
MOSTRAR, POR_EMPRESA = timedelta(days=7), 10
CONSERVAR = timedelta(days=365)  # un año: la calibración de un día anterior también las lleva (decisión 258)
PAUSA = {"gnews": 1.2, "yahoo": 0.3}  # segundos entre pedidos: GNews gratis admite uno por segundo


# --- La clave de GNews ----------------------------------------------------------------------------------------------

def clave(c):
    fila = c.execute(sa.select(free_news_keys).where(free_news_keys.c.source == "gnews")).mappings().first()
    if not fila:
        return None
    try:
        return news.cipher().decrypt(fila["secret"].encode()).decode()
    except (InvalidToken, OSError, ValueError):
        return ""


def publica(c):
    """Lo que ve el dueño: el nombre y cómo termina, nunca la clave."""
    fila = c.execute(sa.select(free_news_keys).where(free_news_keys.c.source == "gnews")).mappings().first()
    return {"name": fila["name"], "ending": news.key_ending(fila["secret"])} if fila else None


def guardar_clave(db, account, nombre, nueva):
    """Cambia el nombre, la clave o las dos. Una clave nueva se comprueba antes con un pedido. Devuelve un aviso o «»."""
    aviso = ""
    with db.connect() as c:
        if not news.is_admin(c, account):
            raise PermissionError()
        if not nueva and not publica(c):
            raise ValueError("Pegá la clave de GNews.")
    if nueva:
        try:
            news_feeds.gnews(nueva, ("YPF",), datetime.now(ZONE) - ATRAS)
        except news_feeds.Bloqueo:
            aviso = "Se guardó sin comprobar: la red de esta PC no deja entrar a GNews."
        except news_feeds.Falla as e:
            if any(f"HTTP {x}" in str(e) for x in (400, 401)):
                raise ValueError("GNews rechazó la clave. Copiala de nuevo, completa.") from None
            aviso = f"Se guardó sin comprobar: {e}."
    with transaction(db) as c:
        valores = {"name": " ".join(nombre.split())}
        if nueva:
            valores |= {"secret": news.cipher(create=True).encrypt(nueva.encode()).decode(), "updated_at": int(time.time())}
        if not c.execute(free_news_keys.update().where(free_news_keys.c.source == "gnews").values(**valores)).rowcount:
            if not nueva:
                raise ValueError("Pegá la clave de GNews.")
            c.execute(free_news_keys.insert().values(source="gnews", **valores))
        audit(c, account, "Noticias", "Clave de GNews guardada" if nueva else "Nombre de la clave de GNews actualizado")
    return aviso


def borrar_clave(db, account):
    with transaction(db) as c:
        if not news.is_admin(c, account):
            raise PermissionError()
        c.execute(free_news_keys.delete().where(free_news_keys.c.source == "gnews"))
        audit(c, account, "Noticias", "Clave de GNews eliminada")


# --- Cuándo toca ----------------------------------------------------------------------------------------------------

def _corridas(c, dia, fuente):
    t = free_news_runs
    return [dict(r) for r in c.execute(sa.select(t).where(t.c.day == dia, t.c.source == fuente).order_by(t.c.at, t.c.id)).mappings()]


def _desde_la_clave(c, fuente):
    """Los intentos hechos con otra clave no cuentan: con una nueva se vuelve a buscar enseguida."""
    return (c.scalar(sa.select(free_news_keys.c.updated_at).where(free_news_keys.c.source == fuente)) or 0) if fuente == "gnews" else 0


def horarios(c, fuente):
    """Se conservan las búsquedas iniciales; el incremental usa los parámetros vigentes."""
    if fuente == "gnews":
        return FUENTES[fuente][1]
    desde, hasta = news.news_window(c)
    intervalo = news.incremental_minutes(c)
    candidatos = (NOVEDADES[0], *range(NOVEDADES[1], CIERRE, intervalo))
    return (FUENTES[fuente][1][0], *(h for h in candidatos if news.in_agenda(
        datetime(2000, 1, 1, h // 60, h % 60, tzinfo=ZONE), desde, hasta)))


def ventana(c):
    """Ventana solicitada, no cobertura certificada; Ámbito/Yahoo solo devuelven últimas notas."""
    key = "noticias.ventana_fuentes_dias"
    return timedelta(days=settings.get(c, key) or settings.BY_KEY[key][4])


def _lock_source(c, fuente):
    t = free_news_requests
    c.execute(connect_insert(c)(t).values(source=fuente, requested_at=None).on_conflict_do_nothing(index_elements=[t.c.source]))
    return c.scalar(sa.select(t.c.requested_at).where(t.c.source == fuente).with_for_update())


def manual_pending(c, fuente=None):
    t = free_news_requests.c
    q = sa.select(t.source).where(t.requested_at.is_not(None))
    return c.scalar(q.where(t.source == fuente).limit(1) if fuente else q.limit(1)) is not None


def request_update(db, account, now):
    """La acción manual encola una actualización pública por fuente, sin IA ni duplicados."""
    with transaction(db) as c:
        if not news.is_admin(c, account):
            raise PermissionError()
        for fuente in FUENTES:
            if fuente == "gnews" and not clave(c):
                continue
            if _lock_source(c, fuente) is None:
                c.execute(free_news_requests.update().where(free_news_requests.c.source == fuente)
                          .values(requested_at=int(now.timestamp())))
        audit(c, account, "Noticias", "Actualización de fuentes gratuitas solicitada")


def _finish_request(c, fuente, stamp):
    c.execute(free_news_requests.update().where(free_news_requests.c.source == fuente,
                                               free_news_requests.c.requested_at == stamp).values(requested_at=None))


def _manual_status(c, fuente, now):
    """(solicitud, estado, hora posible). Reutiliza una consulta reciente y limita cuota diaria."""
    stamp = c.scalar(sa.select(free_news_requests.c.requested_at).where(free_news_requests.c.source == fuente))
    if stamp is None:
        return None, "idle", None
    if fuente == "gnews" and not clave(c):
        return stamp, "skip", None
    ahora = int(now.timestamp())
    t = free_news_runs.c
    rows = [dict(r) for r in c.execute(sa.select(free_news_runs).where(
        t.source == fuente, t.at >= min(stamp, ahora - REINTENTO), t.at >= _desde_la_clave(c, fuente)
    ).order_by(t.at, t.id)).mappings()]
    if any(r["status"] == "running" and ahora - r["at"] < COLGADA for r in rows):
        return stamp, "running", None
    propias = [r for r in rows if r["at"] >= stamp and r["slot"] == MANUAL_SLOT]
    buenas = [r for r in rows if r["status"] in ("ok", "warning")]
    if buenas and (buenas[-1]["at"] >= stamp or ahora - buenas[-1]["at"] < REINTENTO):
        return stamp, "done", None
    if fuente == "gnews":
        # Conserva una ronda diaria con la misma clave; no gastar de nuevo por botón o simulación.
        dia = [r for r in _corridas(c, now.date().isoformat(), fuente) if r["at"] >= _desde_la_clave(c, fuente)]
        if any(r["status"] in ("ok", "warning") or r["status"] == "error" and news_feeds.definitiva(r["detail"]) for r in dia) or len(dia) >= INTENTOS:
            return stamp, "done", None
    if len(propias) >= INTENTOS:
        return stamp, "done", None
    if rows and rows[-1]["status"] == "error" and news_feeds.definitiva(rows[-1]["detail"]):
        return stamp, "done", None
    if rows and rows[-1]["status"] in ("error", "warning") and ahora - rows[-1]["at"] < REINTENTO:
        return stamp, "waiting", rows[-1]["at"] + REINTENTO
    return stamp, "ready", ahora


def actualizada(c, fuente, now, sim=False):
    """La última búsqueda buena de hoy (día real) de esa fuente, o None: antes de la apertura no se repite (decisión 311). En Real, una hecha
    de madrugada, por una simulación, no reemplaza la de la mañana."""
    desde = _desde_la_clave(c, fuente)
    if not sim:
        desde = max(desde, int(now.replace(hour=GNEWS // 60, minute=GNEWS % 60, second=0, microsecond=0).timestamp()))
    return next((r for r in reversed(_corridas(c, now.date().isoformat(), fuente)) if r["status"] in ("ok", "warning") and r["at"] >= desde), None)


def pendiente(c, fuente, now):
    """El horario que toca buscar ahora, o None. Si Broker se abrió tarde, el último que ya pasó."""
    minuto = now.hour * 60 + now.minute
    if not news.market_day(now.date()) or minuto >= CIERRE:
        return None
    if fuente == "gnews" and not clave(c):
        return None
    horario = max((h for h in horarios(c, fuente) if h <= minuto), default=None)
    if horario is None:
        return None
    ahora = int(now.timestamp())
    previas = [r for r in _corridas(c, now.date().isoformat(), fuente) if r["at"] >= _desde_la_clave(c, fuente)]
    if any(r["status"] == "running" and ahora - r["at"] < COLGADA for r in previas):
        return None
    if fuente == "gnews" and (any(r["status"] in ("ok", "warning") or
                                  r["status"] == "error" and news_feeds.definitiva(r["detail"]) for r in previas)
                              or len(previas) >= INTENTOS):
        return None
    if horario < OPEN and actualizada(c, fuente, now):
        return None
    if any(r["slot"] == MANUAL_SLOT and r["status"] in ("ok", "warning") and
           r["at"] >= int(now.replace(hour=horario//60, minute=horario%60, second=0, microsecond=0).timestamp()) - RECIENTE
           for r in previas):
        return None
    previas = [r for r in previas if r["slot"] == horario]
    if any(r["status"] in ("ok", "warning") for r in previas) or len(previas) >= INTENTOS:
        return None
    return horario if not previas or ahora - previas[-1]["at"] >= REINTENTO else None


# --- En la simulación (decisión 260) --------------------------------------------------------------------------------

def simulada(c, account, now):
    """(simulación en curso, su hora), o (None, None) si no hay ninguna."""
    run = active_run(c, account)
    return (run, reloj(c, run, now)) if run else (None, None)


def _corridas_simuladas(c, run, fuente):
    """Las búsquedas que cubrieron los horarios de esa simulación, con su horario y su hora simulados."""
    t, s = free_news_runs, free_news_sim_runs
    return [{**r, "slot": r["sim_slot"]} for r in c.execute(
        sa.select(t, s.c.slot.label("sim_slot"), s.c.minute).join(s, s.c.search_id == t.c.id).where(s.c.run_id == run["id"], t.c.source == fuente)
        .order_by(t.c.at, t.c.id, s.c.slot)).mappings()]


def _reciente(c, fuente, now, horario):
    """La última búsqueda de esa fuente, si todavía sirve: así reiniciar la simulación no gasta los pedidos gratis. Antes de la apertura
    sirve cualquiera de hoy (decisión 311); dentro de la rueda, una de los últimos 55 minutos."""
    buena = actualizada(c, fuente, now, sim=True)
    return buena if buena and (fuente == "gnews" or horario < OPEN or int(now.timestamp()) - buena["at"] < RECIENTE) else None


def pendiente_simulado(c, fuente, now, sim):
    """Como `pendiente`, a la hora simulada y solo el primer día. No importa si la bolsa real está abierta. Acelerada, una rueda dura
    segundos: si el primer día se fue sin ninguna búsqueda buena, se hace igual, una sola vez."""
    run = sim[0]
    if not run or run.get("paused_at") or news.selected_mode(c, run["account_id"]) != "simulation":
        return None
    if fuente == "gnews" and not clave(c):
        return None
    minuto = _minuto(now, sim)
    horario = max((h for h in horarios(c, fuente) if h <= minuto), default=None)
    if horario is None:
        return None
    propias = [r for r in _corridas_simuladas(c, run, fuente) if (r["slot"] == horario or minuto >= CIERRE) and r["at"] >= _desde_la_clave(c, fuente)]
    if any(r["status"] in ("ok", "warning") for r in propias) or len(propias) >= INTENTOS:
        return None
    if _reciente(c, fuente, now, horario):
        return horario  # no consulta: usa lo que ya se trajo
    # la espera es con el reloj real y vale para cualquier búsqueda: acelerada, o reiniciada, no insiste de más con una fuente que no contesta
    globales = [r for r in _corridas(c, now.date().isoformat(), fuente) if r["at"] >= _desde_la_clave(c, fuente)]
    if fuente == "gnews" and (len(globales) >= INTENTOS or
            any(r["status"] == "error" and news_feeds.definitiva(r["detail"]) for r in globales)):
        return None
    ultima = max(globales, key=lambda r: r["at"], default=None)
    if ultima and ultima["status"] in ("running", "error") and int(now.timestamp()) - ultima["at"] < REINTENTO:
        return None
    return horario


ESPERA = 45  # segundos reales que el reloj simulado espera, como mucho, a cada fuente
_ESPERANDO = {}  # {(simulación, fuente): cuándo empezó a esperarla}


def espera(c, run, hora, now):
    """Con el reloj acelerado, la hora simulada en que hay que detenerse hasta que termine la búsqueda de esa fuente (decisión 263), o None.
    Una que falló o que tarda demasiado no frena más."""
    if news.selected_mode(c, run["account_id"]) != "simulation" or hora.date().isoformat() != primer_dia(run):
        return None
    inicio = datetime.fromtimestamp(run["virtual_anchor"], ZONE)
    for fuente, (_, horarios) in FUENTES.items():
        if fuente == "gnews" and not clave(c) or any(r["status"] != "running" for r in _corridas_simuladas(c, run, fuente)):
            continue
        hasta = max(inicio, inicio.replace(hour=horarios[0] // 60, minute=horarios[0] % 60, second=0, microsecond=0))
        if hora < hasta:
            return hasta
        if now.timestamp() - _ESPERANDO.setdefault((run["id"], fuente), now.timestamp()) < ESPERA:
            return hasta
    return None


def _cubrir(c, sim, busqueda, horario):
    t, run = free_news_sim_runs, sim[0]
    c.execute(t.delete().where(t.c.run_id.not_in(sa.select(sim_active.c.run_id))))
    c.execute(t.insert().values(run_id=run["id"], search_id=busqueda, slot=horario, minute=_minuto(None, sim)))


# --- Buscar ---------------------------------------------------------------------------------------------------------

def catalogo(c, account):
    """Catálogo propio y tenencias conocidas; no se envían cantidades ni saldos."""
    catalog = universe(c, account)
    portfolio = c.scalar(sa.select(iol_accounts.c.portfolio).where(
        iol_accounts.c.account_id == account, iol_accounts.c.secret != "")) or {}
    for p in portfolio.get("positions") or []:
        if p.get("symbol") and p.get("qty") and p.get("kind") and p["symbol"] not in catalog:
            catalog[p["symbol"]] = {"symbol": p["symbol"], "name": p.get("name") or p["symbol"],
                                    "kind": p["kind"], "modes": {"real": False}}
    return catalog


def empresas(c):
    """{símbolo: (símbolo en EE. UU., nombres, argentina)} de empresas conocidas."""
    salida = {}
    for account in c.scalars(sa.select(accounts.c.id)).all():
        for symbol, row in catalogo(c, account).items():
            actual = any(not archived for archived in row["modes"].values())
            value = news_feeds.empresa(symbol, row["name"], row["kind"])
            if symbol not in salida or actual:
                salida[symbol] = (actual, value)
    return {s: info for s, (_, info) in sorted(salida.items(), key=lambda x: (not x[1][0], x[0]))}


def buscar(fuente, seguidas, desde, secreto=None, dormir=time.sleep):
    """([(símbolo, nota)], pedidos hechos, [fallas])."""
    notas, fallas, resultados = [], [], []
    if fuente == "ambito":
        partes = [(canal, lambda canal=canal: news_feeds.ambito(canal)) for canal in news_feeds.CANALES]
    elif fuente == "gnews":
        partes = [(s, lambda n=nombres: news_feeds.gnews(secreto, n, desde)) for s, (_, nombres, argentina) in seguidas.items() if argentina and nombres]
    else:
        partes = [(s, lambda u=afuera, n=nombres: news_feeds.yahoo(u, n, desde)) for s, (afuera, nombres, _) in seguidas.items() if afuera and nombres]
    for i, (parte, pedir) in enumerate(partes):
        if i:
            dormir(PAUSA.get(fuente, 0))
        try:
            traidas = pedir()
        except news_feeds.Falla as e:
            fallas.append(f"{parte}: {e}")
            resultados.append({"key": parte, "status": "error", "detail": str(e)[:255]})
            if news_feeds.definitiva(str(e)):
                fallas += [f"{p}: {e}" for p, _ in partes[i + 1:]]
                resultados += [{"key": p, "status": "not_attempted", "detail": "Proveedor bloqueado"} for p, _ in partes[i + 1:]]
                break
            continue
        resultados.append({"key": parte, "status": "ok", "returned": len(traidas)})
        if fuente == "ambito":
            notas += [(s, n) for n in traidas if n["fecha"] >= desde for s, (_, nombres, _) in seguidas.items()
                      if news_feeds.nombra(nombres, n["titulo"] + " " + n["resumen"])]
        else:
            notas += [(parte, n) for n in traidas]
    return notas, len(partes), fallas, resultados


def correr(db, fuente, now, dormir=time.sleep, account=None, manual=False):
    """Única adquisición: agenda real, reloj simulado o solicitud manual; nunca IA."""
    dia, inicio = now.date().isoformat(), int(now.timestamp())
    with db.connect() as c:
        if manual:
            if not manual_pending(c, fuente):
                return None
        elif (pendiente_simulado(c, fuente, now, simulada(c, account, now)) if account else pendiente(c, fuente, now)) is None:
            return None
    with transaction(db) as c:
        _lock_source(c, fuente)
        sim = simulada(c, account, now) if account else None
        stamp = None
        if manual:
            stamp, estado, _ = _manual_status(c, fuente, now)
            if estado in ("done", "skip"):
                _finish_request(c, fuente, stamp)
                return "reused"
            if estado != "ready":
                return None
            horario = MANUAL_SLOT
        else:
            horario = pendiente_simulado(c, fuente, now, sim) if account else pendiente(c, fuente, now)
            if horario is None:
                return None
        if sim and (hecha := _reciente(c, fuente, now, horario)):
            _cubrir(c, sim, hecha["id"], horario)
            return "reused"
        t = free_news_runs
        # La exclusión por fuente también cubre una búsqueda de otro reloj.
        if c.scalar(sa.select(t.c.id).where(t.c.source == fuente, t.c.status == "running",
                                          t.c.at > inicio - COLGADA).limit(1)) is not None:
            return None
        secreto, seguidas = clave(c) if fuente == "gnews" else None, empresas(c)
        desde = now - ventana(c)
        elegibles = [s for s, (u, ns, ar) in seguidas.items() if ns and
                     (fuente == "ambito" or fuente == "gnews" and ar or fuente == "yahoo" and u)]
        fila = c.execute(t.insert().values(day=dia, source=fuente, slot=-horario if sim else horario,
                                          at=inicio, status="running", detail="", found=0, new=0)).inserted_primary_key[0]
        c.execute(free_news_run_details.insert().values(search_id=fila, requested_from=int(desde.timestamp()),
                  requested_to=inicio, symbols=elegibles, parts=[], finished_at=None))
        if sim:
            _cubrir(c, sim, fila, horario)
    inicio_monotono = time.monotonic()
    try:
        notas, pedidos, fallas, partes = buscar(fuente, seguidas, desde, secreto, dormir)
        estado = "ok" if pedidos and not fallas else "error" if fallas and len(fallas) >= pedidos else "warning"
        detalle = ("Sin empresas aplicables a esta fuente." if not pedidos else "" if not fallas else
                   fallas[0].split(": ", 1)[1] if estado == "error" else f"faltó {', '.join(f.split(':')[0] for f in fallas)}")
    except Exception as e:  # noqa: BLE001
        logger.warning("Noticias gratis: %s interrumpida (%s)", fuente, type(e).__name__)
        notas, partes, estado, detalle = [], [], "error", "la búsqueda se interrumpió"
    fin = inicio + int(time.monotonic() - inicio_monotono)
    with transaction(db) as c:
        # No presentar una noticia antes de que termine la adquisición.
        nuevas = 0
        for simbolo, n in notas:
            if int(n["fecha"].timestamp()) > fin:
                continue
            nuevas += c.execute(connect_insert(c)(free_news_notes).values(
                symbol=simbolo, digest=hashlib.sha256(article_url(n["url"]).encode()).hexdigest(), source=fuente,
                title=n["titulo"], medium=n["medio"], url=n["url"], summary=n["resumen"],
                published_at=int(n["fecha"].timestamp()), found_at=fin,
            ).on_conflict_do_nothing(index_elements=[free_news_notes.c.symbol, free_news_notes.c.digest])).rowcount
        c.execute(free_news_notes.delete().where(free_news_notes.c.published_at < int((now - CONSERVAR).timestamp())))
        c.execute(t.update().where(t.c.id == fila).values(status=estado, detail=detalle[:255], found=len(notas), new=nuevas))
        c.execute(free_news_run_details.update().where(free_news_run_details.c.search_id == fila)
                  .values(parts=partes, finished_at=fin))
        if stamp is not None and estado in ("ok", "warning"):
            _finish_request(c, fuente, stamp)
    print(f"Noticias: {FUENTES[fuente][0]} {'(manual)' if manual else clock_label(horario)}: "
          + (f"{nuevas} nuevas." if estado != "error" else f"no se pudo ({detalle})."), flush=True)
    return estado


def limpiar_cortadas(db):
    """Al arrancar no hay ninguna búsqueda en curso: las que dicen que sí quedaron cortadas al cerrar Broker y se vuelven a hacer."""
    t, s = free_news_runs, free_news_sim_runs
    with transaction(db) as c:
        cortadas = sa.select(t.c.id).where(t.c.status == "running")
        c.execute(s.delete().where(s.c.search_id.in_(cortadas)))
        c.execute(free_news_run_details.delete().where(free_news_run_details.c.search_id.in_(cortadas)))
        c.execute(t.delete().where(t.c.status == "running"))


def _pausa(db):
    """Acelerada, una simulación pasa de las 8:00 a la apertura en segundos: se mira cada uno."""
    with db.connect() as c:
        return 1 if c.scalar(sa.select(sim_runs.c.id).join(sim_active, sim_active.c.run_id == sim_runs.c.id)
                             .where(sim_runs.c.speed > 1, sim_runs.c.paused_at.is_(None)).limit(1)) else 20


def migrar_solicitudes(db, now):
    """Convertir solicitudes antiguas pendientes, sin tocar las tareas ni las versiones históricas."""
    with transaction(db) as c:
        if c.scalar(sa.select(account_settings.c.account_id).where(account_settings.c.key == news.MANUAL_KEY).limit(1)) is None:
            return
        for fuente in FUENTES:
            if fuente == "gnews" and not clave(c):
                continue
            if _lock_source(c, fuente) is None:
                c.execute(free_news_requests.update().where(free_news_requests.c.source == fuente)
                          .values(requested_at=int(now.timestamp())))
        c.execute(account_settings.delete().where(account_settings.c.key == news.MANUAL_KEY))


def _revisar(db, fuente):
    try:
        with db.connect() as c:
            en_real, cuentas = reposo.real(c, datetime.now(ZONE)), c.scalars(sa.select(sim_active.c.account_id)).all()
            manual = manual_pending(c, fuente)
        if manual:
            correr(db, fuente, datetime.now(ZONE), manual=True)
            return
        if en_real:
            correr(db, fuente, datetime.now(ZONE))
        for account in cuentas:
            correr(db, fuente, datetime.now(ZONE), account=account)
    except Exception as exc:  # noqa: BLE001 - se vuelve a intentar en la próxima pasada
        logger.warning("Noticias gratis sin revisar (%s)", type(exc).__name__)


def pasada(db):
    """Las fuentes a la vez: son sitios distintos y la simulación, al empezar, espera a la que más tarda y no a la suma (decisión 310)."""
    hilos = [threading.Thread(target=_revisar, args=(db, fuente), daemon=True, name=f"noticias-{fuente}") for fuente in FUENTES]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()


def mirar(db):
    def ciclo():
        try:
            limpiar_cortadas(db)
            migrar_solicitudes(db, datetime.now(ZONE))
        except sa.exc.SQLAlchemyError as exc:
            logger.warning("Búsquedas cortadas sin revisar (%s)", type(exc).__name__)
        while True:
            pasada(db)
            try:
                fin = time.monotonic() + 20
                while True:  # una simulación que recién empieza no espera a la próxima pasada (decisión 310)
                    reposo.dormir(1)
                    if time.monotonic() >= fin or _pausa(db) == 1:
                        break
            except sa.exc.SQLAlchemyError:
                reposo.dormir(20)
    hilo = threading.Thread(target=ciclo, daemon=True, name="noticias-gratis")
    hilo.start()
    return hilo


# --- Lo que se ve ---------------------------------------------------------------------------------------------------

def _cuantas(n):
    return "ninguna nueva" if not n else "1 nueva" if n == 1 else f"{n} nuevas"


def _hora(r):
    return clock_label(r["minute"]) if "minute" in r else f"{datetime.fromtimestamp(r['at'], ZONE):%H:%M}"


def _para_ver(c, fuente, now, sim):
    """Las búsquedas a mostrar. En una simulación, cada una una sola vez aunque haya cubierto varios horarios."""
    if not sim:
        return _corridas(c, now.date().isoformat(), fuente)
    vistas = {}
    for r in _corridas_simuladas(c, sim[0], fuente) if sim[0] else []:
        vistas.setdefault(r["id"], r)
    return list(vistas.values())


def _minuto(now, sim):
    """La hora de la jornada que se mira. Pasado el primer día simulado ya no se busca: vale como cerrada."""
    if not sim:
        return now.hour * 60 + now.minute
    run, hora = sim
    if not run:
        return 0
    return min(hora.hour * 60 + hora.minute, CIERRE) if hora.date().isoformat() == primer_dia(run) else CIERRE


def aclaracion(sim, now):
    """Si se simula otro día, que se sepa que las noticias son las de hoy."""
    if not sim or not sim[0] or sim[1].date() == now.date():
        return ""
    return (f"Las noticias gratuitas son de estos días reales (hoy es {now:%d/%m}), no del {sim[1]:%d/%m} que se simula: "
            "sirven para el grafo y no cuentan en las decisiones.")


def paso(c, fuente, now, sim=None):
    """Un círculo de la línea de tiempo, con los estados y colores de siempre (decisión 95). `sim`, de `simulada`: el de la simulación."""
    p = _paso(c, fuente, now, sim)
    return {**p, "detail": f"{p['detail']} {nota}"} if (nota := aclaracion(sim, now)) and p["actual"] else p


def _paso(c, fuente, now, sim):
    nombre, hs = FUENTES[fuente][0], horarios(c, fuente)
    ahora, minuto = int(now.timestamp()), _minuto(now, sim)
    base = {"key": fuente, "label": nombre, "planned": clock_label(hs[0]), "actual": None, "status": "pending", "next": None}
    if not sim and not news.market_day(now.date()) and not _corridas(c, now.date().isoformat(), fuente):
        return {**base, "detail": "Hoy no hay rueda: no se buscan noticias automáticamente."}
    sin_clave = fuente == "gnews" and not clave(c)
    corridas = _para_ver(c, fuente, now, sim)
    # con la primera hecha, lo que sigue es dentro de la rueda
    desde = max(minuto, OPEN - 1) if corridas and actualizada(c, fuente, now, sim=bool(sim)) else minuto
    siguiente = None if sin_clave else next((clock_label(h) for h in hs if h > desde and minuto < CIERRE), None)
    if not corridas:
        detalle = ("Falta la clave de GNews. El dueño la carga en Parámetros › Noticias." if sin_clave else
                   "Se busca al iniciar la simulación." if sim and not sim[0] else
                   "Se busca al reanudar la simulación." if sim and sim[0].get("paused_at") else
                   "Hoy no se buscó: Broker estuvo apagado durante la rueda." if minuto >= CIERRE and not sim else
                   "Todavía no se buscó." if minuto < hs[0] else "Se busca en instantes.")
        return {**base, "detail": detalle, "next": siguiente, **({"note": "Falta la clave"} if sin_clave else {})}
    ultima = corridas[-1]
    base |= {"actual": _hora(ultima), "next": siguiente}
    if ultima["status"] == "running" and ahora - ultima["at"] < COLGADA:
        return {**base, "status": "running", "detail": "Buscando noticias."}
    total = (f" Búsqueda real del {datetime.fromtimestamp(ultima['at'], ZONE):%d/%m a las %H:%M}." if sim else "") + (
        " En esta simulación: " if sim else " Hoy: ") * (len(corridas) > 1) + ("; ".join(
        f"{_hora(r)}, {_cuantas(r['new']) if r['status'] in ('ok', 'warning') else 'no se pudo'}"
        for r in corridas) + "." if len(corridas) > 1 else "")
    if ultima["status"] == "ok":
        return {**base, "status": "ok", "detail": f"Conectó bien: {_cuantas(ultima['new'])}.{total}"}
    if ultima["status"] == "warning":
        return {**base, "status": "warning", "detail": f"Conectó, pero {ultima['detail']}. Trajo {_cuantas(ultima['new'])}.{total}"}
    motivo = ultima["detail"] or "la búsqueda se interrumpió"
    # ámbar: se reintenta solo; rojo: en este horario no va a volver a probar
    intentos = sum(r["slot"] == ultima["slot"] and r["at"] >= _desde_la_clave(c, fuente) for r in corridas)
    if sim and minuto >= CIERRE:
        intentos = INTENTOS if any(r["status"] in ("ok", "warning") for r in corridas) else len(corridas)
    insiste = not sin_clave and (minuto < CIERRE or sim) and intentos < INTENTOS
    if fuente == "gnews" and news_feeds.definitiva(motivo):
        insiste = False
    return {**base, "status": "warning" if insiste else "error",
            "detail": f"No se pudo: {motivo}.{' Vuelve a probar en unos minutos.' if insiste else ''}{total}"}


def pasos(c, now, sim=None):
    return [paso(c, fuente, now, sim) for fuente in FUENTES]


def _y(nombres):
    return " y ".join(filter(None, [", ".join(nombres[:-1]), nombres[-1]]))


def linea(c, now, con_ia, sim=None):
    """Las tres búsquedas y, después, si con ellas se armó el grafo. El paso base no ejecuta IA."""
    tres = pasos(c, now, sim)
    if not sim and not news.market_day(now.date()) and not any(_corridas(c, now.date().isoformat(), f) for f in FUENTES):
        return [*tres, {**con_ia, "planned": clock_label(GRAFO), "status": "pending", "actual": None, "detail": "Sin búsqueda automática hoy; se conservan las noticias anteriores."}]
    usadas = {f: p for f, p in zip(FUENTES, tres) if f != "gnews" or clave(c)}
    cerro = not sim and _minuto(now, sim) >= CIERRE
    corridas = {f: _para_ver(c, f, now, sim) for f in usadas}
    buenas = {f: [r for r in rs if r["status"] in ("ok", "warning")] for f, rs in corridas.items()}
    conectaron = [FUENTES[f][0] for f in usadas if buenas[f]]
    faltan = [f for f in usadas if not buenas[f]]
    nuevas = _cuantas(sum(r["new"] for rs in buenas.values() for r in rs))
    if any(p["status"] == "running" for p in usadas.values()):
        estado, detalle = "running", "Consultando fuentes para el grafo."
    elif not faltan:
        parciales = [FUENTES[f][0] for f in usadas if usadas[f]["status"] in ("warning", "error")]
        estado = "warning" if parciales else "ok"
        detalle = f"Armado hoy con {_y(conectaron)}: {nuevas}."
        if parciales:
            detalle += f" Última consulta parcial o fallida: {_y(parciales)}."
    elif not cerro and any(not corridas[f] for f in faltan):
        estado = "pending"
        detalle = f"Todavía no está completo: ya buscó en {_y(conectaron)} y falta {_y([FUENTES[f][0] for f in faltan])}." if conectaron else "Hoy todavía no se armó."
    elif conectaron:
        estado, detalle = "warning", f"Armado hoy solo con {_y(conectaron)}: {nuevas}. No se pudo con {_y([FUENTES[f][0] for f in faltan])}."
    elif any(corridas.values()):
        insiste = any(usadas[f]["status"] == "warning" for f in faltan)
        estado, detalle = "warning" if insiste else "error", "Hoy no se armó: ninguna fuente conectó." + (" Vuelve a probar en unos minutos." if insiste else "")
    else:
        estado, detalle = "pending", "Hoy no se armó: Broker estuvo apagado durante la rueda."
    if "gnews" not in usadas:
        detalle += " GNews no participa: falta su clave."
    if any(buenas.values()) and (nota := aclaracion(sim, now)):
        detalle += " " + nota
    ultima = max((r for rs in buenas.values() for r in rs), key=lambda r: (r.get("minute", 0), r["at"]), default=None)
    return [*tres, {**con_ia, "planned": clock_label(GRAFO), "status": estado,
                    "actual": _hora(ultima) if ultima else None,
                    "detail": detalle,
                    "next": min((p["next"] for p in usadas.values() if p["next"]), default=None)}]


def alertas(c, now, sim=None):
    """Para «Alertas»: las fuentes que hoy fallaron en su última búsqueda."""
    return [{"source": p["label"], "text": f"Noticias de {p['label']}. {p['detail']}"} for p in pasos(c, now, sim) if p["status"] in ("warning", "error")]


def del_dia(c, dia, simbolos):
    """Lo de ese día para la calibración (decisión 258): cada búsqueda y las notas nuevas de esas empresas, con las palabras que decidieron el
    tema. Se explica con la lista de palabras de ahora, igual que en el grafo."""
    inicio = datetime.fromisoformat(dia).replace(tzinfo=ZONE)
    desde, hasta = (int(d.timestamp()) for d in (inicio, inicio + timedelta(days=1)))
    t, notas = free_news_notes, {}
    for f in c.execute(sa.select(t).where(t.c.symbol.in_(list(simbolos)), t.c.found_at >= desde, t.c.found_at < hasta)
                       .order_by(t.c.found_at, t.c.source, t.c.published_at.desc(), t.c.digest, t.c.symbol)).mappings():
        if f["digest"] in notas:
            notas[f["digest"]]["empresas"].append(f["symbol"])
            continue
        valor, palabras, lugar, otros = explicar(f["title"], f["summary"])
        notas[f["digest"]] = {
            "empresas": [f["symbol"]], "fuente": FUENTES[f["source"]][0], "hora": f"{datetime.fromtimestamp(f['found_at'], ZONE):%H:%M}",
            "publicada": f"{datetime.fromtimestamp(f['published_at'], ZONE):%Y-%m-%d %H:%M}", "medio": f["medium"], "titulo": f["title"], "resumen": f["summary"],
            "enlace": f["url"], "tema": valor, "palabras": palabras, "decidio": lugar, "otros_temas": [{"tema": v, "palabras": p} for v, p in otros]}
    return {"busquedas": [{"fuente": FUENTES[f][0], "hora": f"{datetime.fromtimestamp(r['at'], ZONE):%H:%M}", "estado": r["status"], "detalle": r["detail"], "nuevas": r["new"]}
                          for f in FUENTES for r in _corridas(c, dia, f)], "notas": list(notas.values())}


def rubros(c, account, simbolos):
    """{rubro: [símbolos]} según las uniones empresa–sector que la IA o una carga a mano dejaron en el grafo de la cuenta. Broker no guarda
    el rubro de cada empresa: donde el grafo no lo dice, falta, y no se supone."""
    from . import news_external

    grafo = news.graph(c, account)
    if not grafo:
        return {}
    sectores = {n["id"]: n["label"] for n in grafo["nodes"] if n.get("kind") == "sector"}
    nombres, salida = news_external.empresas(c, account), {}
    for s in simbolos:
        propios = set(resolve_entities(grafo, s, nombres.get(s, s)))
        for e in grafo["edges"]:
            sector = e["to"] if e["from"] in propios else e["from"] if e["to"] in propios else None
            if sector in sectores and s not in salida.setdefault(sectores[sector], []):
                salida[sectores[sector]].append(s)
    return salida


def _nota_en_texto(n):
    tema_ = "" if n["tema"] == SIN_TEMA else (
        f"{NOMBRES[n['tema']]}, por «{n['palabras']}»{' en el resumen' if n['decidio'] == 'resumen' else ''}"
        + "".join(f"; también coincidía {NOMBRES[o['tema']]}, por «{o['palabras']}»" for o in n["otros_temas"]) + " | ")
    corto = n["resumen"][:200] if n["tema"] == SIN_TEMA or n["decidio"] == "resumen" else ""  # solo donde ayuda a ver qué se escapó
    return f"- {n['hora']} {n['fuente']} | {', '.join(n['empresas'])} | {tema_}{n['titulo']} ({n['medio'] or 'sin medio'}, {n['publicada']})" + (f" Resumen: {corto}" if corto else "")


def en_texto(c, dia, simbolos, rubros_=None, sola=None):
    """La misma información, para «Copiar» y «Calibración». Con `sola`, las notas de esa empresa y, aparte, las de las otras de su rubro."""
    rubros_ = rubros_ or {}
    if sola:
        propios = {r: [s for s in ss if s != sola] for r, ss in rubros_.items() if sola in ss}
        hermanas = sorted({s for ss in propios.values() for s in ss})
        simbolos = [sola]
    d = del_dia(c, dia, simbolos)
    lineas = ["", "NOTICIAS GRATUITAS DE ESE DÍA (no cambian compras ni ventas; el tema se reconoce por palabras, sin IA, y puede estar mal)"]
    for nombre, _ in FUENTES.values():
        hechas = [b for b in d["busquedas"] if b["fuente"] == nombre]
        lineas.append(f"Búsquedas de {nombre}: " + ("; ".join(
            f"{b['hora']} " + (f"FALLÓ ({b['detalle'] or 'se interrumpió'})" if b["estado"] == "error" else "quedó sin terminar" if b["estado"] == "running"
                               else _cuantas(b["nuevas"]) + (f", INCOMPLETA ({b['detalle']})" if b["estado"] == "warning" else "")) for b in hechas)
            if hechas else "ninguna") + ".")
    con, sin = ([n for n in d["notas"] if (n["tema"] == SIN_TEMA) == falta] for falta in (False, True))
    lineas += [f"Con tema ({len(con)}):", *map(_nota_en_texto, con), f"Sin clasificar ({len(sin)}):", *map(_nota_en_texto, sin)]
    if not sola:
        sin_rubro = [s for s in simbolos if not any(s in ss for ss in rubros_.values())]
        return [*lineas, "Rubros según el grafo: " + ("; ".join(f"{r}: {', '.join(ss)}" for r, ss in sorted(rubros_.items())) or "ninguno") + "."
                + (f" Sin rubro conocido: {', '.join(sin_rubro)}." if sin_rubro else "")]
    if not propios:
        return [*lineas, f"Del mismo rubro: no se sabe, el grafo no dice el rubro de {sola}."]
    suyas = {n["enlace"] for n in d["notas"]}
    otras = [n for n in del_dia(c, dia, hermanas)["notas"] if n["enlace"] not in suyas] if hermanas else []
    return [*lineas, f"Del mismo rubro, según el grafo ({', '.join(sorted(propios))}; otras empresas seguidas: {', '.join(hermanas) or 'ninguna'}) ({len(otras)}):",
            *(_nota_en_texto(n) + (" [sin clasificar]" if n["tema"] == SIN_TEMA else "") for n in otras)]


# Caché por objeto Engine: dos bases SQLite :memory: nunca comparten contenido.
_JUNTOS = WeakKeyDictionary()


def en_el_grafo(c, account, base, now=None, *, full=False):
    """Vista local conciliada de ambos orígenes, solo conocimiento disponible hoy.

    Las notas están persistidas en free_news_notes; esta vista no modifica
    snapshots de IA, no acredita cobertura histórica ni alimenta órdenes.
    """
    now = now or datetime.now(ZONE)
    links = CompanyLinks(c, account)
    catalog = catalogo(c, account)
    cutoff = int(now.timestamp())
    t = free_news_notes
    filas = c.execute(sa.select(t).where(t.c.symbol.in_(list(catalog)),
                       t.c.published_at >= int((now - (CONSERVAR if full else MOSTRAR)).timestamp()),
                       t.c.published_at <= cutoff, t.c.found_at <= cutoff)
                      .order_by(t.c.published_at.desc(), t.c.digest, t.c.symbol)).mappings().all()
    if not base and not filas:
        return None
    marca = (full, base and hashlib.sha256(json.dumps(base, sort_keys=True, ensure_ascii=False).encode()).hexdigest(),
             tuple((f["symbol"], f["digest"], f["found_at"]) for f in filas), links.stamp(), tuple((s, r["name"]) for s, r in catalog.items()))
    cache = _JUNTOS.setdefault(c.engine, {})
    if account in cache and cache[account][0] == marca:
        return cache[account][1]

    nodos, aristas, fuentes, lugar, cuantas = {}, [], [], {}, {}
    visibles = set()
    for f in filas:
        simbolo = f["symbol"]
        url = article_url(f["url"])
        articulo = hashlib.sha256(url.encode()).hexdigest()
        if (simbolo, articulo) in visibles or not full and cuantas.get(simbolo, 0) >= POR_EMPRESA:
            continue
        visibles.add((simbolo, articulo))
        cuantas[simbolo] = cuantas.get(simbolo, 0) + 1
        nombre = FUENTES[f["source"]][0]
        if articulo not in lugar:
            lugar[articulo] = len(fuentes)
            fecha = datetime.fromtimestamp(f["published_at"], ZONE).isoformat()
            fuentes.append({"title": f"{f['medium'] or nombre}: {f['title']}", "url": f["url"],
                            "origin": "gratuita", "feed": nombre, "publishedAtBasis": "declared",
                            "publishedAt": fecha[:10]})
            nodos[articulo] = {"id": articulo, "label": f["title"], "kind": "noticia",
                              "detail": f["summary"] or f"Publicada por {f['medium'] or nombre}.",
                              "eventDate": None, "validFrom": None, "validTo": None, "confirmation": None,
                              "publishedAt": fecha, "articleUrl": url, "incorporatedAt": f["found_at"],
                              "sources": [lugar[articulo]], "topic": tema(f["title"], f["summary"])}
        elif nombre != fuentes[lugar[articulo]]["feed"]:
            feeds = fuentes[lugar[articulo]].setdefault("otherFeeds", [])
            if nombre not in feeds:
                feeds.append(nombre)
        if simbolo not in nodos:
            entry = links.dictionary.entities.get(links.dictionary.by_symbol.get(simbolo))
            etiqueta = entry["name"] if entry and links.dictionary.resolve(entry["name"]) == entry else simbolo if entry else catalog[simbolo]["name"]
            nodos[simbolo] = {"id": simbolo, "label": etiqueta, "kind": "empresa", "sources": [],
                              "detail": etiqueta, "incorporatedAt": f["found_at"]}
        nodos[simbolo]["sources"].append(lugar[articulo])
        aristas.append({"from": articulo, "to": simbolo, "label": "menciona a",
                        "sources": [lugar[articulo]]})

    batch = {"nodes": list(nodos.values()), "edges": aristas, "sources": fuentes}
    junto = news.merge_graph(base, batch, company_identity=links.identity)
    junto = {**(base or {"model": "Fuentes gratuitas, sin IA", "provider": "GRATIS"}),
             **{k: junto[k] for k in ("nodes", "edges", "sources", "evidence", "impacts", "corporateEvents")}}
    if base:
        junto["legacyModel"] = base.get("model")
    if filas:
        junto["model"] = "Fuentes gratuitas + evidencia previa" if base else "Fuentes gratuitas, sin IA"
        if base:
            junto["legacyProvider"] = base.get("provider")
            junto["provider"] = "MIXTO"
    junto["generatedAt"] = max(junto.get("generatedAt") or 0, max((f["found_at"] for f in filas), default=0))
    for node in junto["nodes"]:
        node.pop("companyGraph", None)
        node.pop("companyIdentity", None)
        if node.get("_instrumentRole"):
            node["kind"] = "instrumento"
            node.pop("_instrumentRole", None)
            continue
        if node.get("kind") == "empresa":
            identity = links.describe(node)
            node["companyIdentity"] = identity
            if target := links.target(node):
                node["companyGraph"] = target
            if identity["state"] == "matched":
                original = node["label"]
                node["label"] = identity["name"]
                node["aliases"] = list(dict.fromkeys(
                    a for a in [original, *node.get("aliases", []), *(v["name"] for v in identity["aliases"])]
                    if a != node["label"]))
    junto["identityReview"] = review_candidates(junto["nodes"])
    disponibles = {(f["symbol"], article_url(f["url"])) for f in filas}
    junto["freeCoverage"] = {"companies": len(catalog),
                             "archivedOnly": sum(all(r["modes"].values()) for r in catalog.values()),
                             "available": len(disponibles), "shown": len(visibles),
                             "byCompany": [{"symbol": s, "shown": cuantas.get(s, 0),
                                            "archived": all(r["modes"].values())}
                                           for s, r in catalog.items()]}
    junto = consolidate_events(junto)
    cache[account] = (marca, junto)
    return junto


LIMITACIONES = {
    "gnews": "Consulta por empresa y ventana; devuelve hasta 10 resultados por pedido y el plan gratuito tiene atraso. No acredita exhaustividad.",
    "ambito": "Últimas notas de los canales RSS; la fuente no permite solicitar fechas anteriores.",
    "yahoo": "Últimos resultados por símbolo de EE. UU.; no permite solicitar un histórico completo por fechas.",
}


def public_state(c, account, now=None):
    """Estado de adquisición activo. La antigua cola IA queda como evidencia legada, no como progreso."""
    now = now or datetime.now(ZONE)
    catalog = catalogo(c, account)
    clock, clock_at = news.agenda_clock(c, account, now)
    epoch = int(now.timestamp())
    t, d = free_news_runs.c, free_news_run_details.c
    n = free_news_notes.c
    sources = []
    next_times = []
    started = manual_pending(c)
    for f, (name, _) in FUENTES.items():
        configured = f != "gnews" or bool(clave(c))
        scope = [s for s, item in catalog.items()
                 if (lambda v: bool(v[1]) and (f == "ambito" or f == "gnews" and v[2] or f == "yahoo" and v[0]))(
                     news_feeds.empresa(s, item["name"], item["kind"]))]
        # Resultados guardados, no cantidad de noticias del mundo.
        count, first, last = c.execute(sa.select(sa.func.count(), sa.func.min(n.published_at), sa.func.max(n.published_at))
                    .where(n.source == f, n.symbol.in_(catalog), n.found_at <= epoch, n.published_at <= epoch)).one()
        latest = c.execute(sa.select(free_news_runs, d.requested_from, d.requested_to, d.symbols, d.parts, d.finished_at)
                           .outerjoin(free_news_run_details, d.search_id == t.id)
                           .where(t.source == f, t.at <= epoch, t.at >= _desde_la_clave(c, f))
                           .order_by(t.at.desc(), t.id.desc()).limit(1)).mappings().first()
        req, manual, next_manual = _manual_status(c, f, now)
        started |= req is not None
        if latest and latest["status"] == "running" and epoch - latest["at"] < COLGADA:
            status = "running"
        elif req is not None and manual in ("ready", "waiting", "running"):
            status = "pending"
        elif not configured:
            status = "disabled"
        else:
            status = latest["status"] if latest and latest["status"] != "running" else "pending"
        if next_manual is not None:
            next_times.append(next_manual * 1000)
        elif configured and req is None and not started:
            # La agenda de presentación respeta modo, horarios y capacidad real de consulta.
            hs = horarios(c, f)
            minute = clock_at.hour * 60 + clock_at.minute
            upcoming = [h for h in hs if h > minute]
            if upcoming and (clock == "simulation" or news.market_day(clock_at.date())):
                target = clock_at.replace(hour=upcoming[0]//60, minute=upcoming[0]%60, second=0, microsecond=0)
                next_times.append(int(target.timestamp()*1000))
        parts = [p for p in (latest["parts"] or []) if f == "ambito" or p["key"] in scope] if latest else []
        detail = ("Falta la clave de GNews." if not configured else
                  "Solicitud en espera de reintento." if manual == "waiting" else
                  "Solicitud pendiente." if req is not None and status == "pending" else
                  "Consulta en curso." if status == "running" else
                  "Última consulta con errores o resultados parciales." if latest and status in ("warning", "error") else
                  "Última consulta respondida; no certifica cobertura completa." if latest and status == "ok" else
                  "Todavía no se consultó esta fuente.")
        sources.append({"key": f, "label": name, "configured": configured, "status": status,
                        "scope": scope, "searchedScope": [s for s in (latest["symbols"] or []) if s in scope] if latest else [], "stored": count, "oldest": first, "newest": last,
                        "lastAttempt": latest["at"] if latest else None,
                        "requestedFrom": latest["requested_from"] if latest else None,
                        "requestedTo": latest["requested_to"] if latest else None,
                        "finishedAt": latest["finished_at"] if latest else None,
                        "parts": parts, "detail": detail, "limitation": LIMITACIONES[f],
                        "manual": req is not None, "retryAt": next_manual if manual == "waiting" else None})
    statuses = [s["status"] for s in sources if s["configured"]]
    status = ("running" if "running" in statuses else "warning" if any(x in ("warning", "error") for x in statuses)
              else "pending" if started or any(x == "pending" for x in statuses) else "ok")
    detail = ("Consultando fuentes gratuitas." if status == "running" else "Actualización de fuentes solicitada." if started
              else "Hay fuentes con fallos o resultados parciales." if status == "warning"
              else "Fuentes gratuitas consultadas; cobertura limitada por cada proveedor." if status == "ok"
              else "Esperando las consultas de las fuentes gratuitas.")
    row = news.account_state(c, account)
    interval = news.incremental_minutes(c)
    start, end = news.news_window(c)
    schedule = {"manual": started, "clock": "real" if started else clock, "clockAt": epoch * 1000 if started else int(clock_at.timestamp()*1000),
                "incrementalMinutes": interval, "minMinutes": news.MIN_INCREMENTAL_MINUTES, "maxMinutes": news.MAX_INCREMENTAL_MINUTES,
                "agenda": news.in_agenda(clock_at, start, end), "agendaWindow": f"{start:%H:%M}–{end:%H:%M}",
                "nextExecution": min(next_times, default=None), "reason": detail}
    # I-040 conserva evidencia y decisiones previas. Las APIs no certifican un día completo.
    startup = {**news.startup_state(c, account, now), "limitedSources": True}
    acquisition = {"sources": sources, "stored": sum(s["stored"] for s in sources),
                   "oldest": min((s["oldest"] for s in sources if s["oldest"] is not None), default=None),
                   "newest": max((s["newest"] for s in sources if s["newest"] is not None), default=None),
                   "lookbackDays": ventana(c).days, "retentionDays": CONSERVAR.days,
                   "manual": started, "companies": len(catalog)}
    return {"configured": True, "canManage": news.is_admin(c, account), "graph": row["data"] if row else None,
            "progress": None, "research": None, "startup": startup, "schedule": schedule,
            "status": status, "detail": detail, "activity": {"status": status, "detail": detail},
            "acquisition": acquisition}
