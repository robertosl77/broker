"""Desde cuándo se puede operar: el marco común a todas las estrategias (decisiones 79 y 239).

Es lo mínimo que se espera tras la apertura, sea quien sea el autor. El barrido lo consulta antes de pedir decisiones: mientras no pasa,
el corte solo observa. Si el autor quiere esperar más para comprar lo dice él, en el nivel 3 (`espera_compra_min`): al final rige la
espera más larga de las dos."""

from ..simulation_inputs import APERTURA, mercado_abierto, minutos

CLAVE_ESPERA = "nivel4.espera_apertura_min"


def se_puede_operar(stamp, config, desde=APERTURA):
    """Si a esa hora se pueden pedir decisiones: mercado abierto y pasada la espera general, que se cuenta `desde` ese minuto. None:
    todavía no hubo ningún precio."""
    return mercado_abierto(stamp) and desde is not None and minutos(stamp) >= desde + int(config.get(CLAVE_ESPERA) or 0)


def primer_precio(assets):
    """El minuto del primer precio del día, el de la empresa que empezó antes (decisión 280). Los de Yahoo empiezan a las 11:00; los
    inventados y los de una rueda grabada entera, con la apertura. None si todavía no hay ninguno."""
    vistos = []
    for a in assets:
        por_minuto, barras = (a.get("minutes") or {}).get("prices"), a.get("lows")
        paso, serie = (1, por_minuto) if por_minuto else (5, barras)
        if a.get("preopen"):
            continue
        if not serie:  # precios inventados
            return APERTURA
        vistos += [APERTURA + paso * i for i, p in enumerate(serie) if p][:1]
    return min(vistos, default=None)
