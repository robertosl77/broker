"""Contrato del nivel 2 (decisión 63, pendiente de validación).

Solicitud (la arma el nivel 3 o, hasta que exista, el ciclo del corte):
  {"intencion": COMPRA|VENTA, "horizonte": "INTRADIA", "corte": ISO, "instrumento": {...},
   "datos": <mismo formato de datos del nivel 1>, "estrategia": <JSON de la estrategia vigente>}
Respuesta:
  {"estado": COMPLETO|PARCIAL|INDETERMINADO|ERROR, "motivo", "intencion", "horizonte", "corte",
   "instrumento", "estrategia": {id, version}, "interprete": {nombre, version},
   "insumos": {"usados": [...], "ausentes": [...]},
   "escenarios": [{id, principal, direccion, recorrido_temporal[{hora, precio, tipo}],
                   objetivo_precio, momento_objetivo, incertidumbre, fundamentos, invalidacion,
                   referencias_evidencia}]}
No se inventan alternativas, horarios, probabilidades ni extremos: lo que no se puede sustentar va nulo.
"""

INTENCIONES = ("COMPRA", "VENTA")
ESTADOS = ("COMPLETO", "PARCIAL", "INDETERMINADO", "ERROR")
DIRECCIONES = ("ALCISTA", "BAJISTA", "NEUTRA", "INDETERMINADA")
CLAVES_ESCENARIO = ("id", "principal", "direccion", "recorrido_temporal", "objetivo_precio",
                    "momento_objetivo", "incertidumbre", "fundamentos", "invalidacion",
                    "referencias_evidencia")


def validar_salida(salida, solicitud):
    """Devuelve None si la salida del intérprete es admisible o el motivo si no lo es."""
    if not isinstance(salida, dict):
        return "La salida no es un objeto JSON."
    if salida.get("estado") not in ESTADOS[:3]:
        return "Estado ausente o inválido."
    if salida.get("intencion") != solicitud["intencion"] or salida.get("horizonte") != solicitud["horizonte"]:
        return "La intención o el horizonte no coinciden con lo pedido."
    escenarios = salida.get("escenarios")
    if not isinstance(escenarios, list):
        return "Faltan los escenarios."
    if salida["estado"] != "INDETERMINADO" and not escenarios:
        return "Un estado distinto de INDETERMINADO exige al menos un escenario."
    if escenarios and sum(1 for e in escenarios if isinstance(e, dict) and e.get("principal") is True) != 1:
        return "Debe haber exactamente un escenario principal."
    ids = set()
    for e in escenarios:
        if not isinstance(e, dict) or any(k not in e for k in CLAVES_ESCENARIO):
            return "Un escenario no tiene todos los campos del contrato."
        if "probabilidad" in e:
            return "No se admiten probabilidades sin validar."
        if e["id"] in ids:
            return "Hay escenarios con el mismo identificador."
        ids.add(e["id"])
        if e["direccion"] not in DIRECCIONES:
            return "Dirección inválida."
        if e["objetivo_precio"] is not None and (
            isinstance(e["objetivo_precio"], bool) or not isinstance(e["objetivo_precio"], int)
        ):
            return "El objetivo de precio debe ser un importe entero en centavos o nulo."
        puntos = e["recorrido_temporal"]
        if not isinstance(puntos, list) or not puntos:
            return "El recorrido temporal está vacío."
        for p in puntos:
            if not isinstance(p, dict) or (p.get("precio") is None and p.get("rango") is None):
                return "Cada punto del recorrido necesita un precio o un rango."
    return None
