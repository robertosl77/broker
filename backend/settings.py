"""Parámetros de funcionamiento editables desde la aplicación (decisión 46, #38).

Cada parámetro se declara una sola vez acá: clave, texto, unidad, tipo y valor inicial. El valor inicial es
None cuando las bases no definen uno (por ejemplo, el delta mínimo): mientras falte, los controles de
Python lo informan y no operan. Nada se inventa."""

import time

import sqlalchemy as sa

from .store import settings as table
from .store import transaction

# clave, texto, unidad, tipo, valor inicial, ayuda
DEFINITIONS = [
    ("nivel3.cantidad_maxima_compra", "Cantidad máxima por compra", "unidades", "int", 1,
     "Valor inicial acordado: una unidad por operación o análisis, no por día. Python ajusta lo propuesto a este máximo."),
    ("nivel3.delta_minimo_neto", "Ganancia neta mínima esperada", "centavos", "int", None,
     "Obligatoria según las bases, pero el valor de la planilla todavía no está verificado. Sin valor no se opera."),
    ("nivel3.comision_compra_pct", "Costo de compra", "% del monto", "float", None,
     "Comisiones y gastos de compra. Sin valor no se puede calcular la ganancia neta."),
    ("nivel3.comision_venta_pct", "Costo de venta", "% del monto", "float", None,
     "Comisiones y gastos de venta. Sin valor no se puede calcular la ganancia neta."),
    ("nivel3.horizonte_intradia", "Operar en el horizonte intradiario", "sí / no", "bool", True,
     "Inicialmente es el único horizonte habilitado para operar; los demás están deshabilitados."),
]
BY_KEY = {d[0]: d for d in DEFINITIONS}


def _coerce(kind, value):
    if value is None:
        return None
    if kind == "bool":
        if isinstance(value, bool):
            return value
        raise ValueError("Se esperaba sí o no.")
    if kind == "int":
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError("Se esperaba un entero mayor o igual a cero.")
        return value
    if kind == "float":
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0 or value > 100:
            raise ValueError("Se esperaba un porcentaje entre 0 y 100.")
        return float(value)
    raise ValueError("Tipo desconocido.")


def values(c):
    saved = {r.key: r.value for r in c.execute(sa.select(table.c.key, table.c.value))}
    return {key: saved[key] if key in saved else default for key, _, _, _, default, _ in DEFINITIONS}


def get(c, key):
    if key not in BY_KEY:
        raise KeyError(key)
    return values(c)[key]


def state(c):
    current = values(c)
    return [{"key": k, "label": label, "unit": unit, "type": kind, "value": current[k],
             "default": default, "help": help_} for k, label, unit, kind, default, help_ in DEFINITIONS]


def save(db, account, key, value, is_admin):
    """Solo el administrador. `value=None` deja el parámetro sin definir."""
    if key not in BY_KEY:
        raise KeyError(key)
    value = _coerce(BY_KEY[key][3], value)
    now = time.time_ns() // 1_000_000
    with transaction(db) as c:
        if not is_admin(c, account):
            raise PermissionError
        updated = c.execute(table.update().where(table.c.key == key).values(
            value=value, updated_at=now, updated_by=account)).rowcount
        if not updated:
            c.execute(table.insert().values(key=key, value=value, updated_at=now, updated_by=account))
    return value
