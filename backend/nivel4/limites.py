"""Ganancia mínima, pérdida máxima (decisiones 101, 216, 227 y 229) y encarecimiento máximo de una compra (decisión 298). Importes en centavos, con las comisiones ya descontadas.

La misma regla (`freno`) se usa al elegir qué salida del autor se puede vender y al aprobar la orden. Al ejecutarla el intermediario
repite la de la pérdida con el precio y la comisión reales; la ganancia mínima viaja en la orden como el menor precio admitido.

  límite de pérdida $ 0     ninguna venta pierde ni deja menos que la ganancia mínima, la pida quien la pida
  límite mayor que $ 0      lo ganado hoy en la empresa suma margen. Solo lo usan las salidas obligadas del autor (stop, cambio de
                            tendencia, fin de la rueda); una venta común espera la ganancia mínima
  sin límite                solo puede perder la salida obligada del autor"""

from .. import costos

CLAVE_PERDIDA = "nivel3.delta_perdida_diaria_empresa"  # el nombre viejo se conserva: es la clave guardada de cada cuenta

CLAVE_SUBA = "nivel4.suba_maxima_compra_pct"

PIERDE, GANA_POCO = "DELTA_PERDIDA_DIARIA", "DELTA_INSUFICIENTE"


def compra_encarecida(precio, acordado, config):
    """El motivo para cancelar una compra si ese precio pasa el máximo sobre el que tenía al decidirse, o None si se puede pagar
    (decisión 298). Justo en el máximo se compra. Sin el parámetro, o vacío, no hay máximo."""
    maximo = (config or {}).get(CLAVE_SUBA)
    if maximo is None or not acordado or precio <= acordado * (1 + maximo / 100) + 1e-6:
        return None
    return f"El precio subió de {costos.pesos(acordado)} a {costos.pesos(precio)} ({_pct((precio / acordado - 1) * 100)} más) y tu máximo es {_pct(maximo)}"


def _pct(x):
    return f"{x:.2f}".rstrip("0").rstrip(".").replace(".", ",") + " %"


def limite_perdida(config):
    """Centavos netos por empresa y jornada. None = sin límite. Sin el dato rige el viejo «Permitir vender en pérdida» (decisión 199)."""
    config = config or {}
    if CLAVE_PERDIDA in config:
        return config[CLAVE_PERDIDA]
    return 0 if config.get("nivel3.permitir_perdida") is False else None


def perdida_autorizada(balance, neto, config):
    """Si una venta con ese resultado entra en el límite. `balance`: lo ganado o perdido hoy en la empresa; None si no se conoce."""
    limite = limite_perdida(config)
    return neto >= 0 or limite is None or (limite > 0 and balance is not None and balance + neto >= -limite)


def minimo_exigido(config, cantidad, delta_unidad, obligada, de_hoy=True):
    """Centavos netos que tiene que dejar esa venta en total (decisión 254), o None si no se le exige un mínimo. `de_hoy`: si lo que se
    vende se compró en esta misma rueda (decisión 284)."""
    limite = limite_perdida(config)
    if obligada and limite != 0:
        return None
    if limite is None and costos.preferencia(config, de_hoy) is None and delta_unidad is None:
        return None
    return costos.ganancia_minima(config, delta_unidad, cantidad, de_hoy)


def freno(neto, cantidad, config, balance, delta_unidad=None, obligada=False, neto_completo=None, de_hoy=True):
    """Qué límite frena esa venta (PIERDE o GANA_POCO), o None si se puede vender. `neto_completo`: lo que deja contando también lo que
    el titular compró de más en IOL; la ganancia mínima se mide con eso y la pérdida, solo con lo que vende Broker."""
    if not perdida_autorizada(balance, neto, config):
        return PIERDE
    minimo = minimo_exigido(config, cantidad, delta_unidad, obligada, de_hoy)
    return GANA_POCO if minimo is not None and max(neto, neto if neto_completo is None else neto_completo) < minimo else None
