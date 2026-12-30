"""Motor mecánico del nivel 3 con las reglas de Larry Connors (decisión 130). BORRADOR: sale de un resumen, no del libro.

proponente_python.py deriva acá cuando la estrategia declara `nivel_3.modulo_mecanico: "connors"`.
- Compra (D1): al precio que da el nivel 2; inmediata si ya cayó hasta ahí, si no una orden que espera todo el día.
- Sin stop (R1): si la acción sigue bajando, se conserva.
- Venta (D2): cerca del cierre, si el precio está por encima de su media de 5 días.
- `no_vender_perdiendo` (D3) lo pidió el titular; no es de Connors, que a veces vende perdiendo.
- `lotes_maximos` (G1) es de Broker: hasta tener el libro no se compra de nuevo si sigue bajando."""

from .. import costos, tecnica
from .proponente import _esperar, _revision, entrada_revision, pesos, principal
from .proponente_python import _lotes_abiertos, _parametros
from .salidas import fin_de_rueda


def _cantidad(entrada, precio):
    """La máxima por compra, sin pasar del saldo (con la comisión)."""
    config = entrada.get("config") or {}
    cantidad, saldo = config.get("nivel3.cantidad_maxima_compra") or 1, (entrada.get("cartera") or {}).get("saldo_disponible")
    if isinstance(saldo, int):
        cantidad = min(cantidad, costos.alcanzan(saldo, precio, config))
    return cantidad


def comprar(entrada, escenario):
    precio, limite = entrada["ultimo"], escenario.get("objetivo_precio")
    if any(o.get("lado") == "COMPRA" for o in (entrada.get("cartera") or {}).get("ordenes_pendientes") or []):
        return _esperar("Ya hay una compra pendiente de esta empresa.", tecnica.PENDIENTE)
    if limite is None:
        return _esperar(escenario.get("espera") or "No se cumple la caída que busca Connors.", escenario.get("tecnica"))
    if len(_lotes_abiertos(entrada)) >= (_parametros(entrada).get("lotes_maximos") or 1):
        return _esperar("Ya hay una compra de esta empresa sin vender: se espera el rebote.", tecnica.regla("Una sola compra abierta (G1)"))
    compra = min(precio, limite)
    cantidad = _cantidad(entrada, compra)
    if cantidad < 1:
        return _esperar("No alcanza el saldo.", tecnica.SALDO)
    ya = precio <= limite
    return {"evaluable": True, "accion": "COMPRAR", "modalidad": "INMEDIATA" if ya else "PROGRAMADA", "precio": compra,
            "cantidad": cantidad, "lote": None, "tecnica": escenario.get("tecnica"),
            "motivo": (f"Cayó hasta {pesos(precio)}: ya está en el precio que busca Connors ({pesos(limite)})." if ya else
                       f"Compra programada en {pesos(limite)}, por si cae hasta ahí (hoy {pesos(precio)})."),
            "fundamentos": (escenario.get("fundamentos") or [])[:3]}


def _perderia(entrada, lote, precio):
    """Si vender a ese precio deja menos que lo que costó, ya descontada la comisión."""
    config = entrada.get("config") or {}
    pct = config.get("nivel3.comision_venta_pct") or 0
    if (lote.get("abierto") or "")[:10] == entrada["corte"][:10] and config.get("nivel3.comision_venta_intradia_pct") is not None:
        pct = config["nivel3.comision_venta_intradia_pct"]
    return precio * lote["cantidad"] * (1 - pct / 100) < lote["costo"]


def vender(entrada, escenario):
    precio, nivel, lotes = entrada["ultimo"], escenario["objetivo_precio"], entrada.get("lotes") or []
    if not lotes:
        return _esperar("No hay lote para vender.", tecnica.SIN_LOTE)
    if not fin_de_rueda(entrada["corte"]):
        return _esperar("Connors decide la venta con el cierre del día: se mira desde las 17:40.", tecnica.regla("Decide con el cierre del día"))
    if precio <= nivel:
        return _esperar(f"Todavía no rebotó: para vender tiene que cerrar arriba de {pesos(nivel)} y está en {pesos(precio)}.", escenario.get("tecnica"))
    lote = min(lotes, key=lambda x: x["costo"] / x["cantidad"])
    if _parametros(entrada).get("no_vender_perdiendo") and _perderia(entrada, lote, precio):
        return _esperar(f"Rebotó, pero vender a {pesos(precio)} sería perdiendo: se conserva.", tecnica.regla("No vender perdiendo"))
    # con límite en el precio de ahora: si en los últimos minutos baja, no se vende por menos de lo controlado
    return {"evaluable": True, "accion": "VENDER", "modalidad": "PROGRAMADA", "precio": precio, "cantidad": lote["cantidad"],
            "lote": lote["id"], "motivo": f"Rebotó: a {pesos(precio)} cierra arriba de su media corta ({pesos(nivel)}).", "tecnica": escenario.get("tecnica"),
            "fundamentos": (escenario.get("fundamentos") or [])[:3]}


def revisar(entrada):
    orden = entrada["revision"]
    nueva = proponer(entrada_revision(entrada))
    if not nueva.get("evaluable"):
        return nueva
    if nueva["accion"] == "ESPERAR":
        if orden["lado"] == "VENTA" and entrada["ultimo"] > principal(entrada["proyeccion"])["objetivo_precio"]:
            return {**_revision("MANTENER", nueva.get("tecnica")), "motivo": "Se mantiene la venta: bajarla sería vender perdiendo."}
        return {**_revision("CANCELAR", nueva.get("tecnica")), "motivo": "Ya no conviene: " + nueva["motivo"]}
    limite = orden.get("limite")
    if limite is None or nueva["precio"] == limite or (orden["lado"] == "COMPRA" and nueva["modalidad"] == "INMEDIATA") or (
            orden["lado"] == "VENTA" and nueva["precio"] > limite):  # ya se está ejecutando a ese precio o mejor
        return {**_revision("MANTENER", nueva.get("tecnica")), "motivo": "Se mantiene la orden: su precio sigue valiendo."}
    return {**nueva, "accion": "MODIFICAR", "cantidad": min(nueva["cantidad"], orden["cantidad"]),
            "lote": (orden.get("lote") or {}).get("id"),
            "motivo": f"Se cambia la orden de {pesos(limite)} a {pesos(nueva['precio'])}: " + nueva["motivo"]}


def proponer(entrada):
    escenario = principal(entrada["proyeccion"])
    if escenario is None or entrada.get("ultimo") is None:
        return {"evaluable": False, "motivo": "El nivel 2 no entregó una lectura; no hay con qué evaluar la entrada o la salida."}
    if entrada.get("revision"):
        return revisar(entrada)
    return comprar(entrada, escenario) if entrada["intencion"] == "COMPRA" else vender(entrada, escenario)
