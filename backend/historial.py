"""Los últimos meses reales de cada empresa, para no tener que esperar días hasta poder analizarla (decisión 195).

IOL solo da un precio por día de los días pasados. Yahoo da barras de 5 minutos de los últimos 60 días (decisión 209), de 11:00 a 17:00, de acciones argentinas y
CEDEARs. De los días más nuevos da también barras de 2 y de 1 minuto: de cada día se guarda la más fina (decisión 268). Se piden una vez, al empezar a seguir la empresa, y otra solo si alguien lo pide. No es un servicio oficial y sus condiciones no
permiten bajar datos en forma automática: el titular lo aprobó sabiéndolo. Si falla, la empresa se sigue igual y queda el aviso.

Los días se guardan aparte de los de IOL. Cuando un día está en los dos vale lo de IOL, y lo de Yahoo completa los tramos que falten."""

import logging
import re
import threading
import time
from datetime import datetime, timedelta
from itertools import pairwise

import requests
import sqlalchemy as sa

from .iol import mercado
from .simulation_inputs import APERTURA, BARRAS_POR_RUEDA, CIERRE
from .store import (
    account_companies,
    connect_insert,
    history_imports,
    imported_days,
    market_daily,
    market_ticks,
    sim_companies,
    watchlist,
)

logger = logging.getLogger(__name__)
URL = "https://query1.finance.yahoo.com/v8/finance/chart/{}.BA"
HASTA = 17 * 60  # Yahoo no trae la última hora
RANGO = "60d"  # días de bolsa: lo máximo que Yahoo da con barras de 5 minutos
FINOS = {1: 29, 2: 48}  # días corridos en que Yahoo todavía da ese detalle. Medido el 30/12/2026: 30 y 47
TRAMO = 7  # días corridos por pedido de barras de 1 minuto: Yahoo acepta hasta 8
SIN_DETALLE = 0.1  # ESTIMADO: si a más de esta parte de las barras de 5 minutos le falta el detalle fino, ese día se deja cada 5
DEMORA = 25 * 60  # ESTIMADO, segundos: Yahoo informa Buenos Aires con demora; lo más nuevo puede estar incompleto
DIAS = 366  # corridos: la ventana que se cuenta y se muestra. Lo que Yahoo deja de dar se conserva
AMPLIADO = 1798300382  # lo pedido antes de la decisión 209 trajo un solo mes: se vuelve a pedir sin esperar al otro día
PAUSA = 2  # segundos entre una empresa y la siguiente
ENTRE_PEDIDOS = 0.5  # segundos entre dos pedidos de la misma empresa
INTENTOS = (0, 3, 10)  # segundos de espera antes de cada intento: una falla suelta no demora a la empresa
REINTENTO = 300  # segundos antes de volver a probar si Yahoo sigue sin responder
NO_RESPONDE = "Yahoo no respondió. Broker vuelve a probar solo mientras trabaja."
VIGENTE = 12 * 3600  # si se trajo hace menos, volver a seguirla no la pide de nuevo


class SinDatos(Exception):
    """Yahoo respondió, pero no tiene precios útiles de esa empresa."""


# --- Yahoo ---------------------------------------------------------------------------------------------
def consultar(simbolo, intervalo, rango):
    """La respuesta de Yahoo para ese símbolo en Buenos Aires. `rango`: «60d» o (desde, hasta) en segundos. Lanza SinDatos o RequestException."""
    cuando = {"range": rango} if isinstance(rango, str) else {"period1": int(rango[0]), "period2": int(rango[1])}
    r = requests.get(URL.format(simbolo.replace(".", "-")), params={"interval": intervalo, **cuando}, timeout=20,
                     headers={"User-Agent": "Broker/1.0"})
    if r.status_code == 422:
        raise SinDatos(f"Yahoo ya no da ese detalle de {simbolo} para esas fechas.")
    if r.status_code == 404:
        raise SinDatos(f"Yahoo no tiene {simbolo} en la bolsa de Buenos Aires.")
    r.raise_for_status()
    try:
        serie = r.json()["chart"]["result"][0]
        moneda, precios = serie["meta"]["currency"], serie["indicators"]["quote"][0]
        momentos = serie.get("timestamp") or []
        filas = [dict(zip(("t", "open", "high", "low", "close", "volume"), x)) for x in zip(
            momentos, *(precios.get(k) or [None] * len(momentos) for k in ("open", "high", "low", "close", "volume")), strict=True)]
    except (ValueError, KeyError, IndexError, TypeError):
        raise SinDatos("Yahoo devolvió una respuesta que Broker no entiende.") from None
    if moneda != "ARS":
        raise SinDatos(f"Yahoo no tiene {simbolo} en pesos.")
    return filas


def _separar(filas, paso=5):
    """{día: {minuto: barra}} de las que tienen precio."""
    dias = {}
    for f in filas:
        cuando = datetime.fromtimestamp(f["t"], mercado.ZONA)
        minuto = cuando.hour * 60 + cuando.minute
        if f["close"] and f["close"] > 0 and cuando.second == 0 and minuto % paso == 0 and APERTURA <= minuto < HASTA:
            dias.setdefault(cuando.date().isoformat(), {})[minuto] = f
    return dias


def _con_respaldo(finas, gruesas, paso):
    """Las barras finas de un día y, donde Yahoo solo tiene la de 5 minutos, esa, con el precio al terminarla. None si falta demasiado."""
    faltan = [m for m in gruesas if not any(m - paso < x < m + 5 for x in finas)]
    if len(faltan) > SIN_DETALLE * len(gruesas):
        return None
    return finas | {min(HASTA - paso, -(-(m + 5) // paso) * paso - paso): gruesas[m] for m in faltan}


def _en_ticks(barras, paso=5):
    """Las barras de un día en el formato de `replay_days`: una cotización por barra, con el precio al terminarla.

    Yahoo omite las barras sin operaciones. Ahí el precio sigue siendo el último, igual que en la cotización de IOL. Antes de la primera
    operación del día no se inventa nada."""
    primera, tercio = min(barras), paso * 20
    ticks, volumen, precio = [], 0, None
    for minuto in range(primera, HASTA, paso):
        f, fin, camino = barras.get(minuto), (minuto + paso) * 60, None
        if f:
            precio, volumen = mercado._centavos(f["close"]), volumen + int(f["volume"] or 0)
            abre, bajo, alto = (mercado._centavos(f[k]) or precio for k in ("open", "low", "high"))
            if minuto == primera:
                ticks.append([minuto * 60, abre, 0, None, None, None, None])
            bajo, alto = min(bajo, abre, precio), max(alto, abre, precio)
            # el orden dentro de la barra no se conoce: si cerró arriba, se supone primero el mínimo
            puntos = [bajo, alto] if precio >= abre else [alto, bajo]
            camino = [[fin - 2 * tercio, puntos[0]], [fin - tercio, puntos[1]]]
        ticks.append([fin, precio, volumen, None, None, None, camino])
    return ticks


def por_dia(filas, paso=5):
    """{día: cotizaciones}, una por barra de `paso` minutos."""
    return {dia: _en_ticks(barras, paso) for dia, barras in _separar(filas, paso).items()}


def _mas_finos(series):
    """{día: (cada cuántos minutos, cotizaciones)}, cada día con el detalle más fino que haya. `series`: {minutos por barra: filas}."""
    gruesas = _separar(series.get(5) or ())
    salida = {dia: (5, _en_ticks(barras)) for dia, barras in gruesas.items()}
    for paso in sorted(set(series) - {5}, reverse=True):
        for dia, barras in _separar(series[paso], paso).items():
            completas = _con_respaldo(barras, gruesas.get(dia, {}), paso)
            if completas:
                salida[dia] = paso, _en_ticks(completas, paso)
    return salida


def _barras(ticks):
    return len({mercado.barra(x[0]) for x in ticks})


def _medianoche(dia):
    return int(datetime.fromisoformat(dia).replace(tzinfo=mercado.ZONA).timestamp())


def completo(dia, traido):
    """Si a esa hora Yahoo ya tenía toda la rueda de ese día."""
    return traido >= _medianoche(dia) + HASTA * 60 + DEMORA


def _guardados(db, simbolo):
    """{día: cada cuántos minutos} de los días de Yahoo que ya están completos."""
    i = imported_days.c
    with db.connect() as c:
        return {r.day: r.step for r in c.execute(sa.select(i.day, i.step, i.fetched_at).where(i.symbol == simbolo)) if completo(r.day, r.fetched_at)}


def _pedir_finas(simbolo, paso, dias, filas):
    """Suma a `filas` las barras de `paso` minutos de esos días, en los pedidos que hagan falta. Las que Yahoo ya no da, faltan y nada más."""
    dias = sorted(dias)
    while dias:
        desde = _medianoche(dias[0])
        hasta = desde + (TRAMO if paso == 1 else 60) * 86400
        tanda, dias = [d for d in dias if _medianoche(d) < hasta], [d for d in dias if _medianoche(d) >= hasta]
        hasta = _medianoche(tanda[-1]) + 86400
        time.sleep(ENTRE_PEDIDOS)
        try:  # Yahoo agrega al final la última barra de hoy aunque no esté en lo pedido
            filas += [f for f in consultar(simbolo, f"{paso}m", (desde, hasta)) if desde <= f["t"] < hasta]
        except SinDatos:
            pass


def bajar(simbolo, now, guardados=None):
    """({minutos por barra: filas}, falla) con los días de esa empresa. De los días que ya están con el mejor detalle no lo pide de nuevo.
    Si Yahoo deja de responder a mitad de camino, devuelve lo que llegó y la falla."""
    series, guardados, hoy = {5: consultar(simbolo, "5m", RANGO)}, guardados or {}, now.date()
    dias = {d for d in _separar(series[5]) if d < hoy.isoformat()}
    try:
        for paso, corridos in sorted(FINOS.items()):
            limite = (hoy - timedelta(days=corridos)).isoformat()
            ya = {d for p in series if p < 5 for d, (de, _) in _mas_finos({5: series[5], p: series[p]}).items() if de == p}
            series[paso] = []
            _pedir_finas(simbolo, paso, {d for d in dias - ya if d >= limite and guardados.get(d, 5) > paso}, series[paso])
    except requests.RequestException as e:
        return series, e
    return series, None


def traer(db, simbolo, now):
    """Descarga y guarda los días de esa empresa. Devuelve cuántos días quedaron. Los que Yahoo ya no da se conservan."""
    series, falla = bajar(simbolo, now, _guardados(db, simbolo))
    n = guardar(db, simbolo, series, lambda: _diarias(simbolo, consultar(simbolo, "1d", f"{mercado.ANIOS}y"), now), now)
    if falla:
        raise falla  # lo que llegó ya está guardado; lo demás se vuelve a pedir
    return n


def guardar(db, simbolo, series, pedir_diarias, now):
    """Guarda cada día con el detalle más fino de `series`, venga de Yahoo o de un archivo (decisión 234). Lo grabado con IOL está aparte
    y no se toca. Un día que ya estaba completo y más fino queda como está. `pedir_diarias` solo se usa si Broker no tiene ningún cierre
    de esa empresa."""
    dias = {d: x for d, x in _mas_finos(series).items() if d < now.date().isoformat()}
    if not dias:
        raise SinDatos(f"Yahoo no tiene precios de {simbolo} de los últimos meses.")
    with db.connect() as c:
        cierres = dict(c.execute(sa.select(market_daily.c.day, market_daily.c.close).where(market_daily.c.symbol == simbolo)).all())
    diarias = []
    if not cierres:
        try:
            diarias = pedir_diarias()
        except SinDatos:
            pass
    # un precio que no se parece al cierre de ese día está en otra escala (un cambio de cantidad de acciones): ese día no sirve
    dias = {d: x for d, x in dias.items() if d not in cierres or abs(x[1][-1][1] / cierres[d] - 1) <= mercado.SALTO_DUDOSO}
    if not dias:
        raise SinDatos(f"Los precios de {simbolo} en Yahoo no coinciden con los de IOL.")
    ahora, guardados = int(now.timestamp()), _guardados(db, simbolo)
    nuevos = {d: x for d, x in dias.items() if x[0] <= guardados.get(d, 5)}
    with db.begin() as c:
        c.execute(imported_days.delete().where(imported_days.c.symbol == simbolo, imported_days.c.day.in_(list(nuevos))))
        if nuevos:
            c.execute(imported_days.insert(), [{"symbol": simbolo, "day": d, "bars": _barras(t), "ticks": t, "fetched_at": ahora, "step": paso}
                                               for d, (paso, t) in nuevos.items()])
        if diarias:  # sin IOL conectado no hay cierres anteriores; cuando IOL los dé, los reemplaza
            c.execute(connect_insert(c)(market_daily).on_conflict_do_nothing(), diarias)
    return len(dias)


def _diarias(simbolo, barras, now):
    """Los cierres diarios de Yahoo, para una empresa de la simulación que Broker nunca consultó en IOL."""
    hoy, filas = now.date().isoformat(), {}
    for f in barras:
        dia = datetime.fromtimestamp(f["t"], mercado.ZONA).date().isoformat()
        if f["close"] and f["close"] > 0 and dia < hoy:
            filas[dia] = {"symbol": simbolo, "day": dia, "close": mercado._centavos(f["close"]), "volume": int(f["volume"] or 0), "fetched": "yahoo",
                          **dict(zip(("low", "high"), mercado.extremos(f, mercado._centavos(f["close"])), strict=True))}
    return list(filas.values())


# --- pedidos ---------------------------------------------------------------------------------------------
def pedir(c, simbolo, siempre=False):
    """Deja anotado que hay que traer el mes de esa empresa. Lo hace el hilo de `mirar`, para no demorar la pantalla."""
    t = history_imports.c
    previo = c.execute(sa.select(t.status, t.at).where(t.symbol == simbolo)).first()
    if previo and (previo.status == "pendiente" or not siempre and previo.status == "ok" and time.time() - previo.at < VIGENTE):
        return
    _anotar(c, simbolo, "pendiente", "", 0)


def _anotar(c, simbolo, estado, detalle, cuando):
    valores = {"status": estado, "detail": detalle[:255], "at": cuando}
    if not c.execute(history_imports.update().where(history_imports.c.symbol == simbolo).values(**valores)).rowcount:
        c.execute(history_imports.insert().values(symbol=simbolo, **valores))


def anotar_carga(c, simbolo, bajado):
    """Los días llegaron por archivo. Vale como un pedido hecho cuando se bajó el archivo, salvo que ya haya uno más nuevo."""
    t = history_imports.c
    previo = c.execute(sa.select(t.status, t.at).where(t.symbol == simbolo)).first()
    if not previo or previo.status != "ok" or previo.at < bajado:
        _anotar(c, simbolo, "ok", "", bajado)


def seguidas(c, modo=None):
    """Las empresas que sigue alguna cuenta: en Real, en la simulación o, sin `modo`, en cualquiera."""
    if not modo:
        return seguidas(c, "real") | seguidas(c, "simulation")
    p, cat = account_companies.c, (watchlist if modo == "real" else sim_companies).c
    return {*c.scalars(sa.select(p.symbol).where(p.active, p.mode == modo).distinct()), *c.scalars(sa.select(cat.symbol).where(cat.active, cat.position >= 0))}


def pendientes(c, ahora):
    """Las empresas seguidas por alguna cuenta a las que todavía hay que traerles el mes. Una vez por día se vuelve a pedir: así no falta
    la rueda anterior si Broker estuvo apagado (decisión 196). Las de Real, desde las 8:00 de un día de bolsa, porque los autores las usan
    para decidir; las de la simulación, con una andando (decisión 270). Lo que alguien pidió, siempre."""
    from . import reposo  # `reposo` se carga con el motor
    siguen, t = seguidas(c), history_imports.c
    de_hoy = ((seguidas(c, "real") if reposo.real(c, datetime.fromtimestamp(ahora, mercado.ZONA)) else set())
              | (seguidas(c, "simulation") if reposo.simulando(c) else set()))
    hechas = {r.symbol: r for r in c.execute(sa.select(t.symbol, t.status, t.at))}
    hoy = datetime.fromtimestamp(ahora, mercado.ZONA).date()

    def toca_ya(r):
        if r.status == "error":
            return ahora - r.at >= REINTENTO
        return r.status == "pendiente" or r.at < AMPLIADO or datetime.fromtimestamp(r.at, mercado.ZONA).date() < hoy
    toca = [s for s in siguen if s in hechas and hechas[s].status == "pendiente" or s in de_hoy and (s not in hechas or toca_ya(hechas[s]))]
    # primero lo que alguien acaba de pedir
    return sorted(toca, key=lambda s: (s not in hechas or hechas[s].status != "pendiente", s))


def _motivo(error):
    """Por qué falló, para la consola: el código recibido y quién contestó, o la causa de fondo. El tipo solo («SSLError») no alcanza para saber qué corregir."""
    if error.response is not None:
        r = error.response
        # en una red de empresa puede contestar el filtro y no Yahoo: el servidor y el título de la página dicen quién fue
        titulo = re.search(r"<title[^>]*>(.*?)</title>", r.text[:5000], re.IGNORECASE | re.DOTALL)
        datos = [str(r.status_code), f"servidor {r.headers.get('Server') or 'sin nombre'}"]
        return ", ".join(datos + ([f"página «{' '.join(titulo[1].split())[:100]}»"] if titulo else []))
    causa = error.args[0] if error.args else ""
    causa = getattr(causa, "reason", None) or causa
    return f"{type(error).__name__}: {causa}"[:300] if str(causa) else type(error).__name__


def una(db, simbolo, now):
    """Un intento con esa empresa; el resultado queda anotado. Devuelve False si Yahoo no respondió."""
    estado, detalle = "error", NO_RESPONDE
    for espera in INTENTOS:
        time.sleep(espera)
        try:
            traer(db, simbolo, now)
            estado, detalle = "ok", ""
        except SinDatos as e:
            estado, detalle = "sin_datos", str(e)
        except requests.RequestException as e:
            logger.warning("Historial de %s: Yahoo no respondió (%s)", simbolo, _motivo(e))
            continue
        break
    with db.begin() as c:
        _anotar(c, simbolo, estado, detalle, int(now.timestamp()))
    return estado != "error"


def mirar(db):
    """Hilo propio del motor: trae de a una las empresas que falten. Si Yahoo no responde, no insiste con las demás."""
    from . import huecos, reposo  # `huecos` usa este módulo

    def ciclo():
        while True:
            nada = True
            try:
                with db.connect() as c:
                    faltan, en_real = pendientes(c, time.time()), reposo.real(c, datetime.now(mercado.ZONA))
                nada = not faltan and not (en_real and huecos.uno(db, datetime.now(mercado.ZONA)))  # decisión 237: los tramos de hoy sin precio
                if faltan and not una(db, faltan[0], datetime.now(mercado.ZONA)):
                    with db.begin() as c:
                        for s in faltan[1:]:
                            _anotar(c, s, "error", NO_RESPONDE, int(time.time()))
            except Exception as exc:  # noqa: BLE001 - el resto de Broker sigue aunque falle una pasada
                logger.error("Historial de empresas: pasada interrumpida (%s)", type(exc).__name__)
            (reposo.dormir if nada else time.sleep)(PAUSA)
    hilo = threading.Thread(target=ciclo, daemon=True, name="historial")
    hilo.start()
    return hilo


# --- lo que hay guardado ----------------------------------------------------------------------------------
def terminada(dia, now=None):
    """Si esa rueda ya terminó. La de hoy cuenta desde las 18:02, con el corte del cierre hecho."""
    now = now or datetime.now(mercado.ZONA)
    return dia < now.date().isoformat() or dia == now.date().isoformat() and now.hour * 60 + now.minute > CIERRE + 1


def _desde(now):
    return (now.date() - timedelta(days=DIAS)).isoformat()


def barras_por_dia(c, simbolos, desde=""):
    """{(símbolo, día): barras con precio}: las de IOL y las que completa Yahoo (decisión 268)."""
    t, i = market_ticks.c, imported_days.c
    salida = {(s, d): n for s, d, n in c.execute(sa.select(i.symbol, i.day, i.bars).where(i.symbol.in_(simbolos), i.day >= desde))}
    # las de Yahoo van seguidas hasta las 17:00: de las de IOL se suman las que quedan antes o después
    ultima, k = mercado.barra(HASTA * 60), mercado.barra(t.second)
    fuera = sa.case((sa.or_(i.bars.is_(None), k > ultima, k <= ultima - i.bars), k))
    for s, d, n in c.execute(sa.select(t.symbol, t.day, sa.func.count(sa.distinct(fuera))).select_from(
            market_ticks.outerjoin(imported_days, sa.and_(i.symbol == t.symbol, i.day == t.day))).where(
            t.symbol.in_(simbolos), t.day >= desde).group_by(t.symbol, t.day)):
        salida[s, d] = salida.get((s, d), 0) + n
    return salida


def resumen(c, simbolos, now):
    """{símbolo: {days, expected, coverage, status, detail}} guardados. `coverage`: qué parte del horario de esas ruedas
    tiene precio, en %, contando también los días que faltan."""
    if not simbolos:
        return {}
    desde, hoy, m, t = _desde(now), now.date().isoformat(), market_daily.c, history_imports.c
    guardadas, ruedas = {}, {}
    for (s, d), n in barras_por_dia(c, simbolos, desde).items():
        if terminada(d, now):
            guardadas.setdefault(s, {})[d] = min(n, BARRAS_POR_RUEDA + 1)
    for s, d in c.execute(sa.select(m.symbol, m.day).where(m.symbol.in_(simbolos), m.day >= desde, m.day < hoy)):
        ruedas.setdefault(s, set()).add(d)
    estados = {r.symbol: r for r in c.execute(sa.select(t.symbol, t.status, t.detail).where(t.symbol.in_(simbolos)))}
    salida = {}
    for s in simbolos:
        dias = guardadas.get(s, {})
        previstas = len({d for d in ruedas.get(s, ()) if d >= min(dias)} | set(dias)) if dias else 0
        salida[s] = {"days": len(dias), "expected": previstas, "status": estados[s].status if s in estados else "pendiente",
                     "detail": estados[s].detail if s in estados else "",
                     "coverage": round(100 * sum(dias.values()) / previstas / (BARRAS_POR_RUEDA + 1)) if previstas else 0}
    return salida


def dias(c, simbolo, now):
    """Las curvas guardadas de esa empresa, de la más nueva a la más vieja."""
    cierres = {r["day"]: r["close"] for r in mercado.historia(c, simbolo, now.date().isoformat())}
    orden, salida = sorted(cierres), []
    for (_, dia), n in sorted(barras_por_dia(c, [simbolo], _desde(now)).items(), reverse=True):
        if not terminada(dia, now):
            continue
        curva, _, _ = mercado.recorrido_de(mercado.guardadas(c, simbolo, dia), f"{dia} {CIERRE // 60}:{CIERRE % 60:02d}")
        if not curva:
            continue
        previo = next((cierres[d] for d in reversed(orden) if d < dia), None)
        precios = [p for _, p in curva]
        salida.append({"day": dia, "coverage": min(100, round(100 * n / (BARRAS_POR_RUEDA + 1))), "curve": curva, "previous": previo,
                       "last": precios[-1], "low": min(precios), "high": max(precios)})
    return salida


def valido(simbolo):
    return bool(re.fullmatch(r"[A-Z0-9.]{1,12}", simbolo))


def ultimo_precio(ticks_por_empresa):
    """Hasta qué minuto hubo operaciones ese día, mirando todas las empresas importadas juntas. En una rueda normal, las 17:00: una sola
    empresa poco operada puede callarse antes sin que la bolsa haya cerrado."""
    ultimo = 0
    for filas in ticks_por_empresa:
        for a, b in pairwise(filas):
            if b["volume"] > a["volume"]:
                ultimo = max(ultimo, b["second"] // 60)
    return HASTA if ultimo >= HASTA - 30 or not ultimo else ultimo
