"""JSON rápido para lo que la base guarda y lee en cada corte (decisión 310): un corte acumula varios megas y con el módulo de Python
convertirlos era de lo más lento de la simulación. Da los mismos datos. Sin `orjson` instalado, o si algo no lo puede convertir, usa el
de siempre."""

import json

try:
    import orjson
except ImportError:  # pragma: no cover - Broker funciona igual, más lento
    orjson = None


def guardar(x):
    if orjson:
        try:
            return orjson.dumps(x, option=orjson.OPT_NON_STR_KEYS).decode()
        except TypeError:
            pass
    return json.dumps(x)


def leer(texto):
    if orjson:
        try:
            return orjson.loads(texto)
        except ValueError:  # por ejemplo un NaN guardado antes
            pass
    return json.loads(texto)


def huella(x):
    """Texto que identifica esos datos, sin que importe el orden de las claves."""
    if orjson:
        try:
            return orjson.dumps(x, option=orjson.OPT_NON_STR_KEYS | orjson.OPT_SORT_KEYS, default=str)
        except TypeError:
            pass
    return json.dumps(x, sort_keys=True, default=str).encode()


MOTOR = {"json_serializer": guardar, "json_deserializer": leer}  # para `create_engine`
