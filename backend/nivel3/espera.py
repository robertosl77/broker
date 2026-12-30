"""La espera propia del autor tras la apertura, solo para comprar (decisión 239).

La declara la estrategia en `configuracion.parametros.espera_compra_min` (minutos desde que abre el mercado). Sin ese dato el autor
compra desde el primer corte que le pidan. No conoce la espera general de Broker: esa es del nivel 4 y se aplica antes."""

from .. import tecnica
from ..simulation_inputs import APERTURA, minutos
from .proponente import _esperar
from .salidas import parametros


def exigir(propuesta, estrategia, corte):
    """La misma compra, o la espera si para el autor todavía es temprano."""
    hasta = APERTURA + int(parametros(estrategia).get("espera_compra_min") or 0)
    if minutos(corte) >= hasta:
        return propuesta
    return {**_esperar(f"La estrategia no compra hasta las {hasta // 60:02d}:{hasta % 60:02d}.", tecnica.regla("Espera tras la apertura")), "regla_determinante": "ESPERA_AUTOR"}
