"""Motor fijo para las pruebas automáticas: no estima objetivos. Dejó de ser una opción de Broker (decisión 139)."""

from backend.nivel3.proponente import (
    _esperar,
    _revision,
    entrada_revision,
    pesos,
    principal,
)


def interpretar(entrada):
    """entrada: {intencion, horizonte, corte, instrumento, ultimo, tecnicas: [resultados válidos]}"""
    medias = next((t for t in entrada["tecnicas"] if t["tecnica"] == "medias_moviles"), None)
    ultimo = entrada["ultimo"]["precio"] if entrada.get("ultimo") else None
    if medias is None or ultimo is None:
        return {"estado": "INDETERMINADO", "motivo": "No hay resultados válidos que interpretar.",
                "intencion": entrada["intencion"], "horizonte": entrada["horizonte"], "escenarios": []}
    relaciones = [p["relacion"] for p in medias["resultado"]["posicion"]]
    direccion = ("ALCISTA" if all(r == "ARRIBA" for r in relaciones)
                 else "BAJISTA" if all(r == "ABAJO" for r in relaciones) else "NEUTRA")
    periodos = ", ".join(str(m["periodo"]) for m in medias["resultado"]["medias"])
    return {
        "estado": "PARCIAL",
        "motivo": "Intérprete de prueba: no estima objetivo de precio ni momento.",
        "intencion": entrada["intencion"],
        "horizonte": entrada["horizonte"],
        "escenarios": [{
            "id": "principal", "principal": True, "direccion": direccion,
            "recorrido_temporal": [{"hora": entrada["corte"], "precio": ultimo, "tipo": "CORTE"}],
            "objetivo_precio": None, "momento_objetivo": None,
            "incertidumbre": "No evaluada por el intérprete de prueba.",
            "fundamentos": [f"Medias móviles ({periodos}): el último valor está {', '.join(r.lower() for r in relaciones)}."],
            "invalidacion": [],
            "referencias_evidencia": [{"tecnica": "medias_moviles", "marco": medias["marco"], "corte": medias["corte"]}],
        }],
    }


def proponer(entrada):
    if entrada.get("revision"):
        return revisar(entrada)
    escenario = principal(entrada["proyeccion"])
    precio = entrada["ultimo"]
    if escenario is None or escenario["objetivo_precio"] is None or precio is None:
        return {"evaluable": False, "motivo": "El nivel 2 no entregó un objetivo de precio; no hay con qué evaluar la entrada o la salida."}
    objetivo = escenario["objetivo_precio"]
    if entrada["intencion"] == "COMPRA":
        salida = entrada.get("salida_prevista")
        if salida is None or salida <= max(objetivo, precio):
            return _esperar(f"El nivel 2 no prevé una suba después del mínimo de {pesos(objetivo)}: no hay con qué ganar.")
        if precio <= objetivo:
            return {"evaluable": True, "accion": "COMPRAR", "modalidad": "INMEDIATA", "precio": precio, "cantidad": 1,
                    "lote": None, "motivo": f"El precio {pesos(precio)} ya está en el mínimo previsto ({pesos(objetivo)}) "
                                            f"y el nivel 2 prevé llegar a {pesos(salida)}."}
        return {"evaluable": True, "accion": "COMPRAR", "modalidad": "PROGRAMADA", "precio": objetivo, "cantidad": 1,
                "lote": None, "motivo": f"Compra programada en el mínimo previsto {pesos(objetivo)} (hoy {pesos(precio)}); "
                                        f"después el nivel 2 prevé llegar a {pesos(salida)}."}
    lote = entrada["lotes"][0] if entrada["lotes"] else None
    if not lote:
        return _esperar("No hay lote para vender.")
    if precio >= objetivo:
        return {"evaluable": True, "accion": "VENDER", "modalidad": "INMEDIATA", "precio": precio,
                "cantidad": lote["cantidad"], "lote": lote["id"],
                "motivo": f"El precio {pesos(precio)} ya alcanzó el máximo previsto ({pesos(objetivo)})."}
    return {"evaluable": True, "accion": "VENDER", "modalidad": "PROGRAMADA", "precio": objetivo,
            "cantidad": lote["cantidad"], "lote": lote["id"],
            "motivo": f"Venta programada en el máximo previsto {pesos(objetivo)} (hoy {pesos(precio)})."}


def revisar(entrada):
    """Proponente de prueba en revisión: lo que propondría hoy, comparado con la orden que espera."""
    orden = entrada["revision"]
    nueva = proponer(entrada_revision(entrada))
    if not nueva.get("evaluable"):
        return nueva
    if nueva["accion"] == "ESPERAR":
        return {**_revision("CANCELAR"), "motivo": "Ya no conviene: " + nueva["motivo"]}
    if nueva["modalidad"] == orden["tipo"] == "INMEDIATA" or (
            nueva["modalidad"] == orden["tipo"] == "PROGRAMADA" and nueva["precio"] == orden["limite"]):
        return {**_revision("MANTENER"), "motivo": "Se mantiene la orden: el nivel 2 sigue previendo ese precio."}
    return {**nueva, "accion": "MODIFICAR", "cantidad": min(nueva["cantidad"], orden["cantidad"]),
            "lote": (orden.get("lote") or {}).get("id"),
            "motivo": f"Se cambia la orden{' de ' + pesos(orden['limite']) if orden['limite'] else ''} a {pesos(nueva['precio'])}"
                      f"{' (inmediata)' if nueva['modalidad'] == 'INMEDIATA' else ''}: " + nueva["motivo"]}
