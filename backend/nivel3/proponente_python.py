"""Proponente Python del nivel 3 (decisión 120): decide sin IA con las reglas de la estrategia vigente.

Misma entrada y misma salida que los demás proponentes; los controles de Python (nivel 4) siguen después y
pueden ajustar o vetar. Por defecto aplica SOLO reglas de la estrategia de Murphy (decisión 124):
- P1 / D1 / D3: se compra en tendencia alcista, en el retroceso, es decir en el soporte previsto por el nivel 2
  (inmediata si el precio ya está ahí, programada si no). En tendencia bajista o lateral se espera (cap. 4: con el
  mercado lateral, lo más prudente suele ser quedarse afuera).
- R2: sin un stop protector definido (`precio_invalidacion` del escenario) no se compra.
- R1: el beneficio (salida prevista menos compra) tiene que ser al menos `ratio_beneficio_riesgo_minimo` veces el
  riesgo (compra menos stop). Son precios: Murphy no descuenta comisiones en esa cuenta.
- G1: solo se agrega a una posición ganadora, y con tamaño decreciente (menos que el último lote).
- Venta: en la resistencia prevista (inmediata si ya llegó). Se elige el lote más barato. D2 (vender perdedoras por
  stop) no se aplica: los lotes esperan sin plazo (decisión 108). La ganancia mínima la exigen los controles.
- Revisión de una orden pendiente (común a todas las estrategias, decisión 106): se mantiene si el precio nuevo está
  dentro de la tolerancia de soportes y resistencias (no se cambia por diferencias insignificantes).

Agregados que NO son de Murphy: solo si la estrategia los declara en `configuracion.parametros` (hoy ninguna: «Roberto IA» tiene
sus propias reglas en proponente_roberto.py, decisión 190):
- `comisiones_en_beneficio_riesgo`: beneficio y riesgo con las comisiones, y espera si la suba no las cubre.
- `compra_en_lateral`: también compra con dirección neutra.
- `agregado_maximo_del_ultimo_lote`: tope de lo que se agrega, como fracción del último lote (0,5 = la mitad)."""

from .. import costos, tecnica
from .proponente import _esperar, _revision, entrada_revision, pesos, principal

NOMBRE, VERSION = "mecanico", "2"
TENDENCIA = tecnica.es("Tendencia del marco mayor", "tendencia")
NIVELES = ("soporte_resistencia", "tendencia", "medias_moviles", "patrones_precio")  # las que marcan pisos y techos


def _parametros(entrada):
    return ((entrada.get("estrategia") or {}).get("configuracion") or {}).get("parametros") or {}


def _lotes_abiertos(entrada):
    """Todos los lotes sin vender de la empresa, para G1. `lotes` trae solo lo libre para vender: lo que ya tiene una
    venta pendiente viaja en esa orden y sigue siendo una posición abierta hasta que se venda."""
    abiertos = {}
    for x in [*(entrada.get("lotes") or []),
              *(o["lote"] for o in (entrada.get("cartera") or {}).get("ordenes_pendientes") or []
                if o.get("lado") == "VENTA" and o.get("lote"))]:
        previo = abiertos.get(x["id"], {"cantidad": 0, "costo": 0})
        abiertos[x["id"]] = {"id": x["id"], "cantidad": previo["cantidad"] + x["cantidad"], "costo": previo["costo"] + x["costo"]}
    return [abiertos[k] for k in sorted(abiertos)]


def _cantidad_compra(entrada, precio):
    """La máxima por compra, sin pasar del saldo (con la comisión) ni del tamaño decreciente de G1."""
    config = entrada.get("config") or {}
    cantidad = config.get("nivel3.cantidad_maxima_compra") or 1
    lotes = _lotes_abiertos(entrada)
    if lotes:
        ultimo, fraccion = lotes[-1]["cantidad"], _parametros(entrada).get("agregado_maximo_del_ultimo_lote")
        cantidad = min(cantidad, ultimo - 1 if fraccion is None else int(ultimo * fraccion))
    saldo = (entrada.get("cartera") or {}).get("saldo_disponible")
    if isinstance(saldo, int):
        cantidad = min(cantidad, costos.alcanzan(saldo, precio, config))
    return cantidad


def comisiones(config):
    """Comisión de compra y de venta, como fracción. Se compra para vender en el día: rige la comisión de venta
    intradiaria bonificada si está definida (decisión 102)."""
    intradia = config.get("nivel3.comision_venta_intradia_pct")
    venta = intradia if intradia is not None else config.get("nivel3.comision_venta_pct") or 0
    return (config.get("nivel3.comision_compra_pct") or 0) / 100, venta / 100


def beneficio_y_riesgo(compra, salida, stop, config, con_comisiones=False):
    """Lo que se ganaría por acción si llega a la salida y lo que se perdería si cae al stop (R1)."""
    if not con_comisiones:
        return salida - compra, compra - stop
    c_compra, c_venta = comisiones(config)
    costo = compra * (1 + c_compra)
    return salida * (1 - c_venta) - costo, costo - stop * (1 - c_venta)


def comprar(entrada, escenario):
    precio, objetivo = entrada["ultimo"], escenario["objetivo_precio"]
    config = entrada.get("config") or {}
    cartera = entrada.get("cartera") or {}
    if any(o.get("lado") == "COMPRA" for o in cartera.get("ordenes_pendientes") or []):
        return _esperar("Ya hay una compra pendiente de esta empresa.", tecnica.PENDIENTE)
    tendencia = escenario.get("tecnica_tendencia") or TENDENCIA
    if escenario.get("direccion") == "BAJISTA":
        return _esperar("La dirección prevista es bajista: no se compra contra la tendencia (Murphy).", tendencia)
    parametros = _parametros(entrada)
    if escenario.get("aviso") and not parametros.get("compra_en_lateral"):
        return _esperar(escenario["aviso"] + " No se compra (D1).", tendencia)
    if escenario.get("direccion") != "ALCISTA" and not parametros.get("compra_en_lateral"):
        return _esperar("No hay una tendencia alcista: Murphy compra retrocesos en tendencia alcista y, si no la hay, "
                        "se queda afuera (D1).", tendencia)
    # contra el precio al que se compraría: con una compra programada más abajo, el lote puede quedar en pérdida (decisión 134)
    perdedores = [x for x in _lotes_abiertos(entrada) if x["costo"] / x["cantidad"] > min(precio, objetivo)]
    if perdedores:
        return _esperar("Hay un lote de esta empresa que está o quedaría en pérdida al comprar: solo se agrega a posiciones ganadoras (G1).",
                        tecnica.regla("Agregar solo si viene ganando (G1)"))
    salida = entrada.get("salida_prevista")
    compra = min(precio, objetivo)
    if salida is None or salida <= compra:
        return _esperar(f"No hay una venta prevista por encima de {pesos(compra)}: sin objetivo de ganancia no se compra (R1).", tecnica.es("Resistencia que marque la suba", *NIVELES))
    stop = escenario.get("precio_invalidacion")
    if not isinstance(stop, int) or stop >= compra:
        return _esperar("No hay un stop protector definido debajo de la compra (R2): no se opera.", tecnica.regla("Stop debajo de la compra (R2)", *tecnica.usa(escenario.get("tecnica"))))
    beneficio, riesgo = beneficio_y_riesgo(compra, salida, stop, config, bool(parametros.get("comisiones_en_beneficio_riesgo")))
    minimo = parametros.get("ratio_beneficio_riesgo_minimo")
    ratio = beneficio / riesgo if riesgo > 0 else 0
    texto_ratio = f"{ratio:.1f}".replace(".", ",")
    if beneficio <= 0:
        return _esperar(f"La suba prevista hasta {pesos(salida)} no cubre las comisiones de comprar a {pesos(compra)}.", tecnica.regla("Cubrir las comisiones", *tecnica.usa(escenario.get("tecnica_salida"))))
    if isinstance(minimo, (int, float)) and ratio < minimo:
        return _esperar(f"Ganaría {pesos(beneficio)} y arriesgaría {pesos(riesgo)} por acción (stop {pesos(stop)}): "
                        f"{texto_ratio} a 1, menos que {minimo:g} a 1 (R1).",
                        tecnica.regla(f"Ganar {minimo:g} por cada 1 en riesgo (R1)",
                                      *dict.fromkeys([*tecnica.usa(escenario.get("tecnica")), *tecnica.usa(escenario.get("tecnica_salida"))])))
    cantidad = _cantidad_compra(entrada, compra)
    if cantidad < 1:
        return _esperar("No alcanza el saldo, o el tamaño decreciente (G1) ya no permite agregar.", tecnica.regla("Saldo o tamaño decreciente (G1)"))
    modalidad = "INMEDIATA" if precio <= objetivo else "PROGRAMADA"
    inicio = (f"El precio {pesos(precio)} ya está en el mínimo previsto" if modalidad == "INMEDIATA"
              else f"Compra programada en el mínimo previsto {pesos(objetivo)} (hoy {pesos(precio)})")
    return {"evaluable": True, "accion": "COMPRAR", "modalidad": modalidad, "precio": compra, "cantidad": cantidad,
            "lote": None, "tecnica": tecnica.con(escenario.get("tecnica"), tendencia), "motivo": f"{inicio}; salida prevista {pesos(salida)}, stop {pesos(stop)} ({texto_ratio} a 1).",
            "fundamentos": (escenario.get("fundamentos") or [])[:3]}


def vender(entrada, escenario):
    precio, objetivo = entrada["ultimo"], escenario["objetivo_precio"]
    lotes = entrada.get("lotes") or []
    if not lotes:
        return _esperar("No hay lote para vender.", tecnica.SIN_LOTE)
    lote = min(lotes, key=lambda x: x["costo"] / x["cantidad"])
    if precio >= objetivo:
        modalidad, limite = "INMEDIATA", precio
        motivo = f"El precio {pesos(precio)} ya alcanzó el máximo previsto ({pesos(objetivo)})."
    else:
        modalidad, limite = "PROGRAMADA", objetivo
        motivo = f"Venta programada en el máximo previsto {pesos(objetivo)} (hoy {pesos(precio)})."
    return {"evaluable": True, "accion": "VENDER", "modalidad": modalidad, "precio": limite,
            "cantidad": lote["cantidad"], "lote": lote["id"], "motivo": motivo, "tecnica": escenario.get("tecnica"),
            "fundamentos": (escenario.get("fundamentos") or [])[:3]}


def proponer(entrada):
    modulo = ((entrada.get("estrategia") or {}).get("nivel_3") or {}).get("modulo_mecanico")
    if modulo:  # un autor con otra forma de operar trae sus propias reglas (decisión 127)
        from . import (
            proponente_aziz,
            proponente_connors,
            proponente_elder,
            proponente_murphy_plazo,
            proponente_roberto,
        )
        autor = {"aziz": proponente_aziz, "connors": proponente_connors, "elder": proponente_elder, "roberto": proponente_roberto,
                 "murphy_plazo": proponente_murphy_plazo}.get(modulo)
        if autor is None:
            raise ValueError(f"El motor mecánico no conoce las reglas «{modulo}».")
        return autor.proponer(entrada)
    if entrada.get("revision"):
        return revisar(entrada)
    escenario = principal(entrada["proyeccion"])
    if escenario is None or escenario.get("objetivo_precio") is None or entrada.get("ultimo") is None:
        return {"evaluable": False,
                "motivo": "El nivel 2 no entregó un objetivo de precio; no hay con qué evaluar la entrada o la salida."}
    return comprar(entrada, escenario) if entrada["intencion"] == "COMPRA" else vender(entrada, escenario)


def revisar(entrada):
    orden = entrada["revision"]
    nueva = proponer(entrada_revision(entrada))
    if not nueva.get("evaluable"):
        return nueva
    if nueva["accion"] == "ESPERAR":
        return {**_revision("CANCELAR", nueva.get("tecnica")), "motivo": "Ya no conviene: " + nueva["motivo"]}
    tolerancia = ((entrada.get("config") or {}).get("tecnica.soporte_resistencia.tolerancia_pct") or 0) / 100
    igual = nueva["modalidad"] == orden["tipo"] and (
        nueva["modalidad"] == "INMEDIATA"
        or (orden.get("limite") and abs(nueva["precio"] - orden["limite"]) <= orden["limite"] * tolerancia))
    if igual:
        return {**_revision("MANTENER", nueva.get("tecnica")), "motivo": "Se mantiene la orden: el precio previsto prácticamente no cambió."}
    return {**nueva, "accion": "MODIFICAR", "cantidad": min(nueva["cantidad"], orden["cantidad"]),
            "lote": (orden.get("lote") or {}).get("id"),
            "motivo": f"Se cambia la orden{' de ' + pesos(orden['limite']) if orden.get('limite') else ''} a "
                      f"{pesos(nueva['precio'])}{' (inmediata)' if nueva['modalidad'] == 'INMEDIATA' else ''}: "
                      + nueva["motivo"]}
