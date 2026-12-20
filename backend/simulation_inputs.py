"""Único lugar que traduce el escenario simulado al formato de datos del nivel 1.

El nivel 1 recibe exactamente este formato también con datos reales de IOL; no sabe cuál es el origen.
"""

from datetime import date, datetime, timedelta

ZONA = "-03:00"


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
    barras = [
        {
            "t": (apertura + timedelta(minutes=5 * i)).isoformat() + ZONA,
            "c": p,
            "v": volume[i] if i < len(volume) else None,
        }
        for i, p in enumerate(prices)
    ]
    cierres = asset["annual"][:-1]
    anual = [{"t": d.isoformat(), "c": c} for d, c in zip(_dias_habiles_previos(day, len(cierres)), cierres)]
    return {
        "ultimo": {"precio": prices[-1], "hora": barras[-1]["t"]},
        "intradiaria": {"marco": "5min", "barras": barras},
        "anual": {"marco": "1D", "normalizada": True, "version": "escenario", "barras": anual},
        "grafo": None,
    }


def cartera_nivel3(snapshot, asset):
    """Cartera en el formato del nivel 3. En el escenario cada lote es de una unidad."""
    return {"saldo_disponible": snapshot["available"],
            "lotes": [{"id": x["id"], "cantidad": 1, "costo": x["cost"]} for x in asset.get("lots") or []]}
