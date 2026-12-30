"""Único lugar que traduce el escenario simulado al formato de datos del nivel 1.

El nivel 1 recibe exactamente este formato también con datos reales de IOL; no sabe cuál es el origen.
"""

from contextlib import contextmanager
from contextvars import ContextVar
from datetime import date, datetime, timedelta

from . import velas

ZONA = "-03:00"
APERTURA, CIERRE = 630, 1080  # minutos desde las 00:00: 10:30 y 18:00, el horario de BYMA desde el 2/11/2026 (decisión 137)
HORA_CIERRE = f"{CIERRE // 60:02d}:{CIERRE % 60:02d}"
BARRAS_POR_RUEDA = (CIERRE - APERTURA) // 5  # de 5 minutos


CIERRE_DEL_DIA = ContextVar("cierre_del_dia", default=CIERRE)


@contextmanager
def hasta_el_cierre(asset):
    """Mientras se decide sobre esa empresa, la rueda termina cuando terminan sus precios (`closes_at`, en minutos). Solo lo traen los
    días importados, que llegan hasta las 17:00 (decisión 195): si no, lo que se cierra en el día quedaría sin vender."""
    ficha = CIERRE_DEL_DIA.set(asset.get("closes_at") or CIERRE)
    try:
        yield
    finally:
        CIERRE_DEL_DIA.reset(ficha)


def minutos(stamp):
    return int(stamp[11:13]) * 60 + int(stamp[14:16])


def indice_barra(stamp):
    """Posición de la barra de 5 minutos del corte en la curva del escenario (0 = apertura)."""
    return max(0, (min(CIERRE, minutos(stamp)) - APERTURA) // 5)


def barra_que_incluye(stamp):
    """La barra de 5 minutos que contiene ese minuto: lo de las 11:33 está en la que cierra a las 11:35 (decisión 261)."""
    return max(0, -(-(min(CIERRE, minutos(stamp)) - APERTURA) // 5))


def precio_actual(asset):
    """El último precio que se conocía en el corte. Entre dos barras de 5 minutos es más nuevo que el cierre de la última."""
    return asset.get("last") or asset["prices"][-1]


def mercado_abierto(stamp):
    return APERTURA <= minutos(stamp) < CIERRE


def _dias_habiles_previos(day, cantidad):
    cursor, dias = date.fromisoformat(day), []
    while len(dias) < cantidad:
        cursor -= timedelta(days=1)
        if cursor.weekday() < 5:
            dias.append(cursor)
    return list(reversed(dias))


def datos_nivel1(asset, stamp):
    """`asset` es un elemento de snapshot()['assets']; `stamp` es 'AAAA-MM-DD HH:MM'."""
    day, clock = stamp.split()
    apertura = datetime.fromisoformat(f"{day}T10:30:00")
    prices, volume = asset["prices"], asset["volume"]
    faltan = set(asset.get("missing") or ())  # decisión 135: con precios reales, una barra sin dato no se le muestra a nadie
    barras = [
        {
            "t": (apertura + timedelta(minutes=5 * i)).isoformat() + ZONA,
            "c": p,
            "v": volume[i] if i < len(volume) else None,
            **({"va": asset["volume_day"][i]} if asset.get("volume_day") else {}),
        }
        for i, p in enumerate(prices) if i not in faltan
    ]
    cierres = asset["annual"][:-1]
    volumenes = asset.get("annual_volume") or []
    dias = asset.get("annual_dates")
    dias = [date.fromisoformat(d) for d in dias] if dias else _dias_habiles_previos(day, len(cierres))
    anual = [{"t": d.isoformat(), "c": c, "v": volumenes[i] if i < len(volumenes) else None}
             for i, (d, c) in enumerate(zip(dias, cierres))]
    rango = asset.get("annual_range") or []  # decisión 285: mínimo y máximo de cada rueda anterior; solo los mira Murphy en su plazo
    return {
        "ultimo": {"precio": precio_actual(asset), "hora": barras[-1]["t"] if barras and not asset.get("last") else f"{day}T{clock}:00{ZONA}"},
        "intradiaria": {"marco": "5min", "barras": barras},
        "anual": {"marco": "1D", "normalizada": True, "version": asset.get("annual_version") or "escenario", "barras": anual},
        # decisión 179: el año más lo anterior, resumido por semana y por mes; solo para la tendencia de esos dos marcos
        "larga": {"marco": "1D", "barras": [*({"t": d, "c": c} for d, c in asset.get("older_closes") or ()), *anual]},
        "velas": velas.de_empresa(asset),  # decisión 191: barras de 10 minutos y de una hora; solo las usa Elder
        **({"alcance_historico": asset["alcance"]} if asset.get("alcance") is not None else {}),
        **({"extremos": {anual[i]["t"]: r for i, r in enumerate(rango) if r}} if len(rango) == len(anual) else {}),
        "grafo": None,
    }


def cartera_nivel3(snapshot, asset):
    """Cartera en el formato del nivel 3. En el escenario cada lote es de una unidad."""
    return {"saldo_disponible": snapshot["available"],
            "lotes": [{"id": x["id"], "cantidad": 1, "costo": x["cost"]} for x in asset.get("lots") or []]}
