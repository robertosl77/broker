"""Datos de ejemplo sin conexión a cuentas ni precios externos. Importes en centavos."""

from math import sin
from random import Random
from statistics import mean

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


def en_juego(day, curva):
    """{símbolo: salto de apertura} de las acciones «en juego» de esa simulación (decisión 129): una o dos de las cinco, que
    abren con un salto de 2,5 a 5 %, se mueven el doble y operan mucho más. Se siguen moviendo al azar: el salto no anticipa
    para dónde van. La curva 0 no tiene, para no cambiar la jornada de siempre. Valores inventados."""
    if not curva:
        return {}
    rng = Random(f"en-juego{day}#{curva}")
    return {s: rng.choice((-1, 1)) * rng.uniform(0.025, 0.05) for s in rng.sample([a[0] for a in ASSETS], rng.randint(1, 2))}


def en_caida(day, curva):
    """{símbolo: salto de apertura} de la acción «en caída» de esa simulación (decisión 130): una sola, que no está en juego, cerró
    ayer en su mínimo de 10 días, abre 1 a 1,8 % abajo y ese día se mueve el triple. Sin ella casi ninguna simulación daría la caída que
    busca Connors. También se mueve al azar: puede seguir cayendo o no. La curva 0 no tiene. Valores inventados."""
    if not curva:
        return {}
    rng, movidas = Random(f"en-caida{day}#{curva}"), en_juego(day, curva)
    return {rng.choice([a[0] for a in ASSETS if a[0] not in movidas]): -rng.uniform(0.01, 0.018)}


def curve(day, symbol, start, count, curva=0, amplitud=1):
    rng = Random(semilla(day, symbol, curva))
    points = [start]
    for i in range(1, count + 1):
        points.append(
            round(
                points[-1] + start * amplitud * (rng.uniform(-0.004, 0.004) + 0.001 * sin(i / 6))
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


def snapshot(stamp, *, scripted=True, curva=0):
    day, clock = stamp.split()
    count = max(0, (min(990, int(clock[:2]) * 60 + int(clock[3:])) - 630) // 5)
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
    movidas, caidas = en_juego(day, curva), en_caida(day, curva)
    for symbol, name, kind, start in ASSETS:
        base = semilla(day, symbol, curva)
        rng = Random("annual" + base)
        annual = [
            round(start * (0.86 + 0.12 * sin(i / 31) + rng.uniform(-0.04, 0.04)))
            for i in range(249)
        ]
        salto = movidas.get(symbol)
        if salto is not None:
            prices = curve(day, symbol, round(annual[-1] * (1 + salto)), count, curva, amplitud=2)
        elif symbol in caidas:
            annual[-1] = round(min(annual[-10:-1]) * 0.995)
            prices = curve(day, symbol, round(annual[-1] * (1 + caidas[symbol])), count, curva, amplitud=3)
        else:
            prices = curve(day, symbol, start, count, curva)
        annual.append(prices[-1])
        held = [{"id": k, "cost": cost} for k, (s, cost) in lots.items() if s == symbol]
        opened += sum(prices[-1] - x["cost"] for x in held)
        annual_volume_rng = Random("annual-volume" + base)
        annual_volume = [annual_volume_rng.randint(40_000, 400_000) for _ in range(249)]
        volume_rng = Random("volume" + base)
        assets.append(
            dict(
                symbol=symbol,
                name=name,
                kind=kind,
                lots=held,
                annual=annual,
                annual_volume=annual_volume,
                prices=prices,
                preopen=clock < "10:30",
                volume=[volume_rng.randint(100, 2400) * (6 if salto is not None else 1) for _ in prices]
                if clock >= "10:30"
                else [0],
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
