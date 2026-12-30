"""El stop de Murphy en su plazo, que solo sube (decisión 285).

Al comprar va un 3 % debajo del último mínimo importante. Cuando después de la compra se confirma un mínimo más alto, pasa debajo de ese.
Se recalcula con las ruedas cerradas, así que no hace falta guardar nada. Se cumple con solo tocarlo."""

from ..nivel2.murphy_plazo import stop_de
from ..simulation_inputs import APERTURA, barra_que_incluye, minutos


def vigente(lote, minimos, margen_pct):
    """`minimos`: [[día en que se confirmó, precio]] de la técnica `retroceso`."""
    nuevos = [stop_de(precio, margen_pct) for dia, precio in minimos or () if dia >= lote["abierto"][:10]]
    return max([lote["stop"], *nuevos])


def tocado(lote, stop, datos, corte, ultimo):
    """Si hoy, y después de comprar, el precio llegó al stop."""
    bloque, hoy = (datos or {}).get("velas") or {}, lote["abierto"][:10] == corte[:10]
    barra, minuto = (barra_que_incluye(lote["abierto"]), minutos(lote["abierto"]) - APERTURA) if hoy else (-1, -1)
    return (ultimo <= stop or any(x and x <= stop for i, x in enumerate(bloque.get("minimos") or ()) if i > barra)
            or any(x <= stop for n, x in bloque.get("recientes") or () if n > minuto))
