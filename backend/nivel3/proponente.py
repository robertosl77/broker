"""Quien propone la decisión. `prueba` reemplaza a Ollama (decisión 59): mismas entradas y salida.

Solo actúa con lo que entregó el nivel 2: no inventa proyecciones ni objetivos. No es una estrategia."""

NOMBRE_PRUEBA, VERSION_PRUEBA = "prueba", "1"


def pesos(centavos):
    """Importe legible para el motivo: 122500 → «$ 1.225,00» (los motivos se muestran tal cual en el panel)."""
    entero, resto = divmod(round(centavos), 100)
    return "$ " + f"{entero:,}".replace(",", ".") + f",{resto:02d}"


def prueba(entrada):
    """entrada: {intencion, ultimo, proyeccion (respuesta del nivel 2), lotes}.
    Devuelve {evaluable, motivo, accion, modalidad, precio, cantidad, lote}."""
    escenario = next((e for e in entrada["proyeccion"]["escenarios"] if e["principal"]), None)
    precio = entrada["ultimo"]
    if escenario is None or escenario["objetivo_precio"] is None or precio is None:
        return {"evaluable": False, "motivo": "El nivel 2 no entregó un objetivo de precio; no hay con qué evaluar la entrada o la salida."}
    objetivo = escenario["objetivo_precio"]
    if entrada["intencion"] == "COMPRA":
        if escenario["direccion"] == "ALCISTA" and objetivo > precio:
            return {"evaluable": True, "accion": "COMPRAR", "modalidad": "INMEDIATA", "precio": precio,
                    "cantidad": 1, "lote": None,
                    "motivo": f"Proyección alcista con objetivo {pesos(objetivo)} por encima de {pesos(precio)}."}
        return {"evaluable": True, "accion": "ESPERAR", "modalidad": None, "precio": None, "cantidad": 0,
                "lote": None, "motivo": "La proyección no es alcista con un objetivo por encima del precio."}
    lote = entrada["lotes"][0] if entrada["lotes"] else None
    if lote and objetivo > precio:
        return {"evaluable": True, "accion": "VENDER", "modalidad": "PROGRAMADA", "precio": objetivo,
                "cantidad": lote["cantidad"], "lote": lote["id"],
                "motivo": f"Máximo defendible {pesos(objetivo)} por encima de {pesos(precio)}."}
    return {"evaluable": True, "accion": "ESPERAR", "modalidad": None, "precio": None, "cantidad": 0,
            "lote": None, "motivo": "No hay un máximo defendible por encima del precio o no hay lote."}


PROPONENTES = {NOMBRE_PRUEBA: (prueba, VERSION_PRUEBA)}
