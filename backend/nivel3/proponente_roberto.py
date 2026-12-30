"""Motor mecánico del nivel 3 con las reglas de «Roberto IA» (decisión 190): esperar el menor precio y vender cada lote por separado.

proponente_python.py deriva acá cuando la estrategia declara `nivel_3.modulo_mecanico: "roberto"`.
- Compra (D1): el mínimo no se conoce hasta que pasó. Se compra cuando el precio cayó `roberto.caida_pct` y ya subió
  `roberto.rebote_pct` desde lo más bajo del día. Sin lotes, la caída se mide desde lo más alto entre el cierre anterior y
  la rueda de hoy; con lotes (G1), desde la compra más barata que siga sin vender: así una caída larga no se lleva todo el saldo.
- Valle semanal (D4, decisión 235): además, el precio tiene que estar en la parte de abajo del recorrido de los cierres semanales.
- `acciones_por_compra` = 1, sin tope por empresa: el único límite es el saldo (lo definió el titular).
- Sin stop, sin 3 a 1 y sin mirar la tendencia: si sigue bajando, el lote se conserva.
- Venta (D2): cada lote con su propia orden, en el máximo previsto por el nivel 2 y nunca por menos de su costo, las
  comisiones y la ganancia mínima. Perdiendo no se vende.
Los porcentajes y las semanas son criterio propio, medido con precios reales; se cambian en Parámetros."""

from .. import costos, tecnica
from ..nivel1 import contrato
from ..nivel1.tecnicas.tendencia import agrupar
from .proponente import _esperar, pesos, principal
from .proponente_python import _lotes_abiertos, _parametros, revisar


def _pct(valor):
    return f"{valor:g}".replace(".", ",") + " %"


def _referencia(entrada):
    """Desde dónde se mide la caída y cómo se dice. None si no hay con qué medirla."""
    lotes = _lotes_abiertos(entrada)
    if lotes:
        comision = ((entrada.get("config") or {}).get("nivel3.comision_compra_pct") or 0) / 100
        return min(x["costo"] / x["cantidad"] for x in lotes) / (1 + comision), "la compra más barata sin vender"
    datos = entrada["datos"]
    ayer = [b["c"] for b in datos["anual"]["barras"][-1:]]
    hoy = [b["c"] for b in datos["intradiaria"]["barras"]]
    return (max(ayer + hoy), "lo más alto entre ayer y hoy") if ayer or hoy else None


def _fuera_del_valle(entrada):
    """Por qué el precio no está en un valle de la semana (decisión 235), o None si se puede comprar. Solo cuentan cierres anteriores
    al día del corte; la última semana puede estar en curso. Una empresa con menos historia usa la que tenga."""
    config = entrada.get("config") or {}
    parte, semanas = config.get("roberto.valle_pct"), config.get("roberto.valle_semanas")
    if parte == 100:
        return None
    if not parte or not semanas:
        return "Falta definir en Parámetros qué parte de la semana se considera un valle."
    cierres = [b["c"] for b in agrupar(contrato.serie_larga(entrada["datos"], entrada["corte"]), "1W")][-semanas:]
    if len(cierres) < 2:
        return "Todavía no hay cierres semanales para saber si el precio está en un valle."
    bajo, alto = min(cierres), max(cierres)
    limite = int(bajo + (alto - bajo) * parte / 100)
    if entrada["ultimo"] <= limite:
        return None
    return (f"El precio está alto para la semana: se compra hasta {pesos(limite)}, el {_pct(parte)} de abajo entre {pesos(bajo)} y {pesos(alto)}, "
            f"los cierres de las últimas {len(cierres)} semanas.")


def comprar(entrada):
    precio, config, cartera = entrada["ultimo"], entrada.get("config") or {}, entrada.get("cartera") or {}
    if any(o.get("lado") == "COMPRA" for o in cartera.get("ordenes_pendientes") or []):
        return _esperar("Ya hay una compra pendiente de esta empresa.", tecnica.PENDIENTE)
    caida, rebote = config.get("roberto.caida_pct"), config.get("roberto.rebote_pct")
    if not caida or rebote is None:
        return _esperar("Falta definir en Parámetros cuánto tiene que caer o rebotar la acción para comprar.", tecnica.regla("Falta un parámetro"))
    referencia = _referencia(entrada)
    if referencia is None:
        return _esperar("Todavía no hay precios para medir la caída.", tecnica.es("Caída"))
    desde, nombre = referencia
    limite = int(desde * (1 - caida / 100))
    if precio > limite:
        return _esperar(f"Se espera un precio más bajo: hasta {pesos(limite)}, {_pct(caida)} menos que {nombre} ({pesos(desde)}).", tecnica.es(f"Caída de {_pct(caida)}"))
    minimo = min([precio, *(b["c"] for b in entrada["datos"]["intradiaria"]["barras"])])
    if precio < minimo * (1 + rebote / 100):
        return _esperar(f"Cayó lo suficiente, pero todavía no rebotó {_pct(rebote)} desde lo más bajo del día ({pesos(minimo)}): puede seguir bajando.",
                        tecnica.es(f"Rebote de {_pct(rebote)}"))
    if motivo := _fuera_del_valle(entrada):
        return _esperar(motivo, tecnica.es("Valle semanal"))
    cantidad = _parametros(entrada).get("acciones_por_compra") or 1
    saldo = cartera.get("saldo_disponible")
    if isinstance(saldo, int):
        cantidad = min(cantidad, costos.alcanzan(saldo, precio, config))
    if cantidad < 1:
        return _esperar("Es momento de comprar, pero no alcanza el saldo.", tecnica.SALDO)
    return {"evaluable": True, "accion": "COMPRAR", "modalidad": "INMEDIATA", "precio": precio, "cantidad": cantidad, "lote": None,
            "motivo": f"Cayó más de {_pct(caida)} desde {nombre} ({pesos(desde)}), tocó {pesos(minimo)} y empezó a subir.",
            "tecnica": tecnica.es(f"Caída de {_pct(caida)} y rebote de {_pct(rebote)}"), "fundamentos": []}


def precio_minimo(entrada, lote):
    """El menor precio de venta que deja la ganancia mínima de la venta, con la misma cuenta que el nivel 4."""
    config = entrada.get("config") or {}
    ganancia = costos.ganancia_minima(config, _parametros(entrada).get("delta_minimo_neto_por_unidad"), lote["cantidad"],
                                      costos.comprado_hoy(lote, entrada["corte"][:10]))
    return costos.precio_minimo(lote, config, entrada["corte"][:10], ganancia)


def vender(entrada, escenario):
    precio, lotes = entrada["ultimo"], entrada.get("lotes") or []
    if not lotes:
        return _esperar("No hay lote para vender.", tecnica.SIN_LOTE)
    lote = min(lotes, key=lambda x: x["costo"] / x["cantidad"])
    minimo, previsto = precio_minimo(entrada, lote), escenario["objetivo_precio"]
    limite = max(minimo, previsto)
    if precio >= limite:
        limite, motivo = precio, f"Ya llegó a {pesos(precio)}: deja la ganancia mínima."
    elif previsto >= minimo:
        motivo = f"Venta programada en el máximo previsto {pesos(limite)} (hoy {pesos(precio)})."
    else:
        motivo = f"Venta programada en {pesos(limite)}, el menor precio que deja la ganancia mínima (hoy {pesos(precio)})."
    # siempre con límite: si el precio baja antes de ejecutarse, no se vende por menos
    return {"evaluable": True, "accion": "VENDER", "modalidad": "PROGRAMADA", "precio": limite, "cantidad": lote["cantidad"],
            "lote": lote["id"], "motivo": motivo, "tecnica": escenario.get("tecnica") if previsto >= minimo else tecnica.regla("Ganancia mínima de la venta"),
            "fundamentos": (escenario.get("fundamentos") or [])[:3]}


def proponer(entrada):
    if entrada.get("revision"):
        return revisar(entrada)
    escenario = principal(entrada["proyeccion"])
    if escenario is None or escenario.get("objetivo_precio") is None or entrada.get("ultimo") is None:
        return {"evaluable": False, "motivo": "El nivel 2 no entregó un objetivo de precio; no hay con qué evaluar la entrada o la salida."}
    return comprar(entrada) if entrada["intencion"] == "COMPRA" else vender(entrada, escenario)
