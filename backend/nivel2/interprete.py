"""Intérpretes del nivel 2. Reciben los resultados válidos del nivel 1 y devuelven la proyección.

`prueba` reemplaza a Ollama mientras no esté conectado (decisión 59): mismo formato de entrada y salida.
Es determinístico y NO estima objetivos ni horarios: solo traduce lo que dicen las medias móviles.
"""

NOMBRE_PRUEBA, VERSION_PRUEBA = "prueba", "1"


def prueba(entrada):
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


INTERPRETES = {NOMBRE_PRUEBA: (prueba, VERSION_PRUEBA)}
