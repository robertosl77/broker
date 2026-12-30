"""Desde cuándo se puede operar: el marco común a todas las estrategias (decisiones 79 y 239).

Es lo mínimo que se espera tras la apertura, sea quien sea el autor. El barrido lo consulta antes de pedir decisiones: mientras no pasa,
el corte solo observa. Si el autor quiere esperar más para comprar lo dice él, en el nivel 3 (`espera_compra_min`): al final rige la
espera más larga de las dos."""

from ..simulation_inputs import APERTURA, mercado_abierto, minutos

CLAVE_ESPERA = "nivel4.espera_apertura_min"


def se_puede_operar(stamp, config):
    """Si a esa hora se pueden pedir decisiones: mercado abierto y pasada la espera general."""
    return mercado_abierto(stamp) and minutos(stamp) >= APERTURA + int(config.get(CLAVE_ESPERA) or 0)
