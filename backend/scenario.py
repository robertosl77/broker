"""Datos de ejemplo sin conexión a cuentas ni precios externos. Importes en centavos."""

from datetime import date, timedelta
from functools import lru_cache
from itertools import pairwise
from math import sin
from random import Random
from statistics import mean
from threading import Lock

from . import velas
from .simulation_inputs import BARRAS_POR_RUEDA, CIERRE

ASSETS = [
    ("EDN", "Edenor", "Acción", 122000),
    ("GGAL", "Grupo Galicia", "Acción", 510000),
    ("YPFD", "YPF", "Acción", 3600000),
    ("PAMP", "Pampa Energía", "Acción", 355000),
    ("AAPL", "Apple", "CEDEAR", 823000),
]
# símbolo, decisión, lado, modalidad, objetivo, lote, hora de ejecución, fundamento
EXAMPLES = [
    (
        "EDN",
        "11:20",
        "Compra",
        "Inmediata",
        119000,
        "B",
        "11:21",
        "El lote B se abre tras un rebote en la zona de soporte.",
    ),
    (
        "GGAL",
        "12:00",
        "Compra",
        "Programada",
        510000,
        "C",
        "12:20",
        "Se espera un retroceso hasta el precio de entrada.",
    ),
    (
        "YPFD",
        "12:30",
        "Venta",
        "Inmediata",
        3600000,
        "D",
        "12:31",
        "El lote D alcanzó el objetivo previsto.",
    ),
    (
        "EDN",
        "13:00",
        "Venta",
        "Inmediata",
        124000,
        "A",
        "13:01",
        "El lote A alcanzó su objetivo y se conserva el lote B.",
    ),
    (
        "PAMP",
        "13:50",
        "Compra",
        "Programada",
        343000,
        "E",
        None,
        "La cotización sigue por encima de la entrada prevista.",
    ),
    (
        "EDN",
        "14:30",
        "Venta",
        "Programada",
        129000,
        "B",
        None,
        "La salida del lote B se mantiene cerca de la resistencia. Sin ejecución.",
    ),
]


def indicators(prices):
    """Barras de 5 minutos. Nunca se rellenan intervalos faltantes."""

    def change(n):
        return (
            round(100 * (prices[-1] / prices[-1 - n] - 1), 2)
            if len(prices) > n
            else None
        )

    return {
        "changes": [change(n) for n in (3, 6, 12)],
        "average": [
            round(mean(prices[i - 4 : i + 1])) if i >= 4 else None
            for i in range(len(prices))
        ],
    }


def semilla(day, symbol, curva=0):
    """De acá sale todo lo inventado de una empresa. `curva` distingue simulaciones del mismo día (decisión 126);
    la 0 es la de siempre: depende solo de la fecha."""
    return day + symbol + (f"#{curva}" if curva else "")


def _agregada(day, curva, simbolo):
    """El azar propio de una empresa agregada, o None si es una de las cinco."""
    return None if simbolo is None or simbolo in {a[0] for a in ASSETS} else Random(f"agregada{day}{simbolo}#{curva}")


def en_juego(day, curva, simbolo=None):
    """{símbolo: salto de apertura} de las acciones «en juego» de esa simulación (decisión 129): una o dos de las cinco, que
    abren con un salto de 2,5 a 5 %, se mueven el doble y operan mucho más. Se siguen moviendo al azar: el salto no anticipa
    para dónde van. La curva 0 no tiene, para no cambiar la jornada de siempre. Valores inventados."""
    if not curva:
        return {}
    rng = Random(f"en-juego{day}#{curva}")
    # las cinco de siempre se sortean entre ellas; una agregada (decisión 156) tiene su propio sorteo y no cambia las otras curvas
    if (agregada := _agregada(day, curva, simbolo)) is not None:
        return {simbolo: agregada.choice((-1, 1)) * agregada.uniform(0.025, 0.05)} if agregada.random() < 0.3 else {}
    return {s: rng.choice((-1, 1)) * rng.uniform(0.025, 0.05) for s in rng.sample([a[0] for a in ASSETS], rng.randint(1, 2))}


def en_caida(day, curva, simbolo=None):
    """{símbolo: salto de apertura} de la acción «en caída» de esa simulación (decisión 130): una sola, que no está en juego, cerró
    ayer en su mínimo de 10 días, abre 1 a 1,8 % abajo y ese día se mueve el triple. Sin ella casi ninguna simulación daría la caída que
    busca Connors. También se mueve al azar: puede seguir cayendo o no. La curva 0 no tiene. Valores inventados."""
    if not curva:
        return {}
    if (agregada := _agregada(day, curva, simbolo)) is not None:
        return {simbolo: -agregada.uniform(0.01, 0.018)} if 0.3 <= agregada.random() < 0.45 else {}
    rng, movidas = Random(f"en-caida{day}#{curva}"), en_juego(day, curva)
    return {rng.choice([a[0] for a in ASSETS if a[0] not in movidas]): -rng.uniform(0.01, 0.018)}


SIN_EMPUJE = 10_000  # decisión 206: las curvas desde este número se mueven al azar; las anteriores suben solas cerca de 1 % por rueda


def deriva(curva):
    """Lo que se resta de noche para compensar la suba propia de la curva. Quedó corto desde la rueda hasta las 18:00 (decisión 206)."""
    return 0 if curva >= SIN_EMPUJE else DERIVA


def curve(day, symbol, start, count, curva=0, amplitud=1):
    """Los precios de cada barra de 5 minutos. Una simulación empezada antes de la decisión 206 conserva su onda, y con ella sus precios."""
    rng, onda = Random(semilla(day, symbol, curva)), 0 if curva >= SIN_EMPUJE else 0.001
    points = [start]
    for i in range(1, count + 1):
        points.append(
            round(
                points[-1] + start * amplitud * (rng.uniform(-0.004, 0.004) + onda * sin(i / 6))
            )
        )
    if day == "2026-12-18" and not curva:  # precios puestos a mano para el ejemplo del panel
        anchors = {
            "EDN": {10: 119000, 30: 124000, 48: 125000, 60: 126000},
            "GGAL": {22: 510000, 60: 516000},
            "YPFD": {24: 3600000, 60: 3580000},
        }
        for i, value in anchors.get(symbol, {}).items():
            if i <= count:
                points[i] = value
    return points


VAIVEN = 0.0021  # ESTIMADO: desvío por minuto. Con él una barra recorre 0,38 % en promedio, lo medido en 7 empresas del 17 al 22/12/2026


def recorrido(day, symbol, prices, curva=0, amplitud=1):
    """(curva, mínimos, máximos) en el formato de `iol/mercado.recorrido` (decisión 174): un precio por minuto entre dos barras, inventado,
    que sale de una y llega a la otra. No cambia ningún precio de `prices`, que es lo que miran las técnicas."""
    rng = Random("minutos" + semilla(day, symbol, curva))
    puntos, minimos, maximos = [[0, prices[0]]], [prices[0]], [prices[0]]
    for k, (previo, precio) in enumerate(pairwise(prices)):
        desvios = [0]
        for _ in range(5):
            desvios.append(desvios[-1] + rng.gauss(0, VAIVEN * amplitud))
        tramo = [max(1, round(previo + (precio - previo) * i / 5 + previo * (desvios[i] - desvios[5] * i / 5))) for i in range(1, 5)]
        puntos += [[round(k + i / 5, 1), p] for i, p in enumerate(tramo, 1)] + [[k + 1, precio]]
        minimos.append(min(*tramo, precio))
        maximos.append(max(*tramo, precio))
    return puntos, minimos, maximos


BARRAS = BARRAS_POR_RUEDA + 1  # precios de una rueda completa, cada 5 minutos
SALTO_NOCTURNO, DERIVA = 0.01, 0.0007  # ESTIMADO: desvío entre un cierre y la apertura siguiente; la deriva es de las curvas anteriores a la decisión 206
_CADENAS, _CANDADO = {}, Lock()


def dia_habil_siguiente(day):
    """El próximo día de lunes a viernes. No conoce feriados: el calendario real vendrá de IOL."""
    d = date.fromisoformat(day) + timedelta(days=1)
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d.isoformat()


def _primer_dia(day, symbol, start, curva, count):
    """(cierres anteriores, volúmenes diarios anteriores, precios del día, volúmenes del día) del día en que empieza la simulación."""
    base, salto, caida = semilla(day, symbol, curva), en_juego(day, curva, symbol).get(symbol), en_caida(day, curva, symbol).get(symbol)
    rng = Random("annual" + base)
    annual = [round(start * (0.86 + 0.12 * sin(i / 31) + rng.uniform(-0.04, 0.04))) for i in range(249)]
    if salto is not None:
        prices = curve(day, symbol, round(annual[-1] * (1 + salto)), count, curva, amplitud=2)
    elif caida is not None:
        annual[-1] = round(min(annual[-10:-1]) * 0.995)
        prices = curve(day, symbol, round(annual[-1] * (1 + caida)), count, curva, amplitud=3)
    else:
        prices = curve(day, symbol, start, count, curva)
    rng_diario, rng_dia = Random("annual-volume" + base), Random("volume" + base)
    return (annual, [rng_diario.randint(40_000, 400_000) for _ in range(249)], prices,
            [rng_dia.randint(100, 2400) * (6 if salto is not None else 1) for _ in prices])


def _continuar(day, symbol, previo, curva):
    """Una rueda que sigue a otra (decisión 131): abre cerca del cierre anterior y se mueve al azar, sin tendencia. También hay una o dos
    acciones en juego por día; la caída que busca Connors no se fuerza: aparece sola o no aparece."""
    salto, base = en_juego(day, curva, symbol).get(symbol), semilla(day, symbol, curva)
    apertura = salto if salto is not None else Random("salto" + base).gauss(-deriva(curva), SALTO_NOCTURNO)
    # curva -1: los precios puestos a mano del 18/12 son solo de la curva 0 en su primer día
    prices = curve(day, symbol, round(previo * (1 + apertura)), BARRAS - 1, curva or -1, amplitud=2 if salto is not None else 1)
    rng = Random("volume" + base)
    return prices, [rng.randint(100, 2400) * (6 if salto is not None else 1) for _ in prices]


def _rueda(day, symbol, start, curva, desde, count):
    """Lo mismo que `_primer_dia`, para un día posterior al del comienzo. Los días ya calculados se recuerdan."""
    with _CANDADO:
        clave = (symbol, start, curva, desde)
        if clave not in _CADENAS:
            while len(_CADENAS) >= 200:  # cuatro simulaciones con el máximo de empresas
                _CADENAS.pop(next(iter(_CADENAS)))
            annual, volumen, prices, volume = _primer_dia(desde, symbol, start, curva, BARRAS - 1)
            _CADENAS[clave] = {"annual": annual, "volumen": volumen, "dias": [desde], "ruedas": [(prices, volume)]}
        cadena = _CADENAS[clave]
        dias, ruedas = cadena["dias"], cadena["ruedas"]
        while dias[-1] < day:
            siguiente = dia_habil_siguiente(dias[-1])
            ruedas.append(_continuar(siguiente, symbol, ruedas[-1][0][-1], curva))
            dias.append(siguiente)
        n = dias.index(day)
        prices, volume = ruedas[n]
        previos = ruedas[max(0, n - 249):n]
        return ([*cadena["annual"], *(p[-1] for p, _ in previos)][-249:], [*cadena["volumen"], *(sum(v) for _, v in previos)][-249:],
                prices[:count + 1], volume[:count + 1])


@lru_cache(maxsize=512)
def _previas(day, symbol, start, curva, desde):
    """Las barras de las ruedas anteriores (velas.py). Los primeros días de una simulación no tienen: se inventan, con su propio azar para
    no cambiar ninguna curva, y se escalan para terminar en el cierre de ayer."""
    dias, cursor = [], date.fromisoformat(day)
    while len(dias) < velas.RUEDAS:
        cursor -= timedelta(days=1)
        if cursor.weekday() < 5:
            dias.append(cursor.isoformat())
    dias.reverse()
    inventados, ruedas = [d for d in dias if d < desde], []
    if inventados:
        precios, previo = [], start
        for d in inventados:
            rng = Random("previas" + semilla(d, symbol, curva))
            precios.append(curve(d, "previas" + symbol, round(previo * (1 + rng.gauss(-deriva(curva), SALTO_NOCTURNO))), BARRAS - 1, curva or -1))
            previo = precios[-1][-1]
        escala = _primer_dia(desde, symbol, start, curva, 0)[0][-1] / previo
        ruedas += [(d, [round(p * escala) for p in ps], 1) for d, ps in zip(inventados, precios)]
    for d in dias[len(inventados):]:
        movida = 2 if symbol in en_juego(d, curva, symbol) else 3 if d == desde and symbol in en_caida(d, curva, symbol) else 1
        precios = (_rueda(d, symbol, start, curva, desde, BARRAS - 1) if desde < d else _primer_dia(d, symbol, start, curva, BARRAS - 1))[2]
        ruedas.append((d, precios, movida))
    return velas.previas([(ps, *recorrido(d, symbol, ps, curva, movida)[1:]) for d, ps, movida in ruedas])


def snapshot(stamp, *, scripted=True, curva=0, desde=None, empresas=None):
    """`empresas`: las que sigue la simulación (decisión 156), como `ASSETS`; sin ellas, las cinco de siempre. `desde`: el día en que empezó la simulación (decisión 131). Los siguientes continúan sus precios; sin él, el día es único."""
    day, clock = stamp.split()
    count = max(0, (min(CIERRE, int(clock[:2]) * 60 + int(clock[3:])) - 630) // 5)
    sample = scripted and day == "2026-12-18"
    lots = {"A": ("EDN", 112000), "D": ("YPFD", 3520000)} if sample else {}
    cash = 10000000
    reserved = net = fees = 0
    orders = []
    for symbol, at, side, kind, target, lot, fill, why in EXAMPLES if sample else []:
        if at > clock:
            continue
        done = fill is not None and fill <= clock
        gain = None
        if done:
            fee = 500 if side == "Compra" else 1000
            fees += fee
            cash -= fee
            if side == "Compra":
                cash -= target
                lots[lot] = (symbol, target + fee)
            else:
                cash += target
                gain = target - lots.pop(lot)[1] - fee
                net += gain
        elif side == "Compra":
            reserved += target
        orders.append(
            {
                "symbol": symbol,
                "at": at,
                "side": side,
                "kind": kind,
                "target": target,
                "lot": lot,
                "fill": fill if done else None,
                "reason": why,
                "net": gain,
            }
        )
    assets = []
    opened = 0
    for symbol, name, kind, start in ASSETS if empresas is None else empresas:
        annual, annual_volume, prices, volume = (_rueda(day, symbol, start, curva, desde, count) if desde and desde < day
                                                 else _primer_dia(day, symbol, start, curva, count))
        annual = [*annual, prices[-1]]
        movida = 2 if symbol in en_juego(day, curva, symbol) else 3 if not (desde and desde < day) and symbol in en_caida(day, curva, symbol) else 1
        puntos, minimos, maximos = recorrido(day, symbol, prices, curva, movida)
        held = [{"id": k, "cost": cost} for k, (s, cost) in lots.items() if s == symbol]
        opened += sum(prices[-1] - x["cost"] for x in held)
        assets.append(
            dict(
                symbol=symbol,
                name=name,
                kind=kind,
                lots=held,
                annual=annual,
                annual_volume=annual_volume,
                prices=prices,
                curve=puntos,
                lows=minimos,
                highs=maximos,
                previas=_previas(day, symbol, start, curva, min(desde or day, day)),
                preopen=clock < "10:30",
                volume=volume if clock >= "10:30" else [0],
                volume_source="SIMULADO",
                **indicators(prices),
            )
        )
    return {
        "assets": assets,
        "orders": orders,
        "cash": cash,
        "reserved": reserved,
        "available": cash - reserved,
        "realized": net,
        "openResult": opened,
        "fees": fees,
        "alerts": [
            "Gemini · Cuota agotada a las 14:50. Cobertura hasta las 14:40. El análisis continuó."
        ]
        if sample and clock >= "14:50"
        else [],
    }


def historical():
    for stamp in ["2026-12-17 16:30", "2026-12-18 12:10", "2026-12-18 15:30"]:
        yield stamp, snapshot(stamp)
