"""Compra que no cubre las comisiones (decisión 309), ganancia mínima, pérdida máxima (decisiones 101, 216, 227, 229, 299 y 301) y encarecimiento máximo de una compra (decisión 298). Importes en centavos, con las comisiones ya descontadas.

La misma regla (`freno`) se usa al elegir qué salida del autor se puede vender y al aprobar la orden. Al ejecutarla el intermediario
repite la de la pérdida con el precio y la comisión reales; la ganancia mínima viaja en la orden como el menor precio admitido.

  límite de pérdida 0 %     ninguna venta pierde ni deja menos que la ganancia mínima, la pida quien la pida
  límite mayor que 0 %      cada lote puede perder hasta ese porcentaje de lo que costó, haya pasado lo que haya pasado con los demás.
                            Solo lo usan las salidas obligadas del autor (stop, cambio de tendencia, fin de la rueda); una venta
                            común espera la ganancia mínima
  sin límite                solo puede perder la salida obligada del autor

Vender en pérdida porque otra ganancia la compensa no va acá: es del nivel 6 (decisiones 276 y 299)."""

from .. import costos

CLAVE_PERDIDA = "nivel4.perdida_maxima_lote_pct"

CLAVE_SUBA = "nivel4.suba_maxima_compra_pct"

NO_CUBRE = "NO_CUBRE_COMISIONES"

PIERDE, GANA_POCO = "PERDIDA_MAXIMA_LOTE", "DELTA_INSUFICIENTE"


def no_cubre(precio, salida, neto):
    """El motivo para no comprar si la venta prevista no deja ganancia con las dos comisiones, o None (decisión 309)."""
    if neto is None or neto > 0:
        return None
    resultado = f"perdería {costos.pesos(-neto)}" if neto else "no dejaría ganancia"
    return f"La compra a {costos.pesos(precio)} {resultado} con las comisiones, aunque el precio llegue al máximo previsto para hoy, {costos.pesos(salida)}."


def compra_sin_ganancia(precio, maximo):
    """El motivo para cancelar una compra que al ejecutarse costaría más de lo que deja ganancia, o None."""
    if maximo is None or precio <= maximo:
        return None
    return f"A {costos.pesos(precio)} ya no cubre las comisiones: con el máximo previsto se ganaba comprando hasta {costos.pesos(maximo)}"


def compra_encarecida(precio, acordado, config):
    """El motivo para cancelar una compra si ese precio pasa el máximo sobre el que tenía al decidirse, o None si se puede pagar
    (decisión 298). Justo en el máximo se compra. Sin el parámetro, o vacío, no hay máximo."""
    maximo = (config or {}).get(CLAVE_SUBA)
    if maximo is None or not acordado or precio <= acordado * (1 + maximo / 100) + 1e-6:
        return None
    return f"El precio subió de {costos.pesos(acordado)} a {costos.pesos(precio)} ({pct((precio / acordado - 1) * 100)} más) y tu máximo es {pct(maximo)}"


def pct(x):
    return f"{x:.2f}".rstrip("0").rstrip(".").replace(".", ",") + " %"


def limite_perdida(config):
    """Porcentaje del costo del lote que se puede perder al venderlo (decisión 301). None = sin límite."""
    return (config or {}).get(CLAVE_PERDIDA)


def perdida_autorizada(neto, costo, config):
    """Si una venta con ese resultado entra en el límite. `costo`: lo que costó lo que se vende, con la comisión de compra. Como cada
    parte se mide contra su propio costo, las partes de un lote juntas tampoco pasan el límite del lote."""
    limite = limite_perdida(config)
    return neto >= 0 or limite is None or -neto <= costo * limite / 100 + 1e-6


def minimo_exigido(config, cantidad, delta_unidad, obligada, de_hoy=True):
    """Centavos netos que tiene que dejar esa venta en total (decisión 254), o None si no se le exige un mínimo. `de_hoy`: si lo que se
    vende se compró en esta misma rueda (decisión 284)."""
    limite = limite_perdida(config)
    if obligada and limite != 0:
        return None
    if limite is None and costos.preferencia(config, de_hoy) is None and delta_unidad is None:
        return None
    return costos.ganancia_minima(config, delta_unidad, cantidad, de_hoy)


def freno(neto, costo, cantidad, config, delta_unidad=None, obligada=False, neto_completo=None, de_hoy=True):
    """Qué límite frena esa venta (PIERDE o GANA_POCO), o None si se puede vender. `neto_completo`: lo que deja contando también lo que
    el titular compró de más en IOL; la ganancia mínima se mide con eso y la pérdida, solo con lo que vende Broker."""
    if not perdida_autorizada(neto, costo, config):
        return PIERDE
    minimo = minimo_exigido(config, cantidad, delta_unidad, obligada, de_hoy)
    return GANA_POCO if minimo is not None and max(neto, neto if neto_completo is None else neto_completo) < minimo else None
