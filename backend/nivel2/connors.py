"""Motor mecánico del nivel 2 con las reglas de Larry Connors (decisión 130). BORRADOR.

La fuente es un resumen de «Short Term Trading Strategies That Work» hecho por un lector, no el libro: hay que revisarlo cuando
esté el texto completo. Contrato de python.py, que deriva acá si la estrategia declara `nivel_2.modulo_mecanico: "connors"`.

COMPRA (C:VIII): ayer cerró en su mínimo de 10 días y por encima de su media de 200 días → comprar si hoy cae un 5 % más. El objetivo
es ese precio. Si no se cumple, `espera` dice qué falta y no hay objetivo.
VENTA (C:XIII): el objetivo es el precio desde el que cierra por encima de su media de 5 días.

Connors no da un precio de venta al comprar, ni un horario, ni un stop: el recorrido queda solo con el corte y no se inventa nada."""

from .. import tecnica
from . import python as base

NOMBRE = "connors"


def interpretar(entrada):
    ultimo, tecnicas = (entrada.get("ultimo") or {}).get("precio"), entrada.get("tecnicas") or []
    if not isinstance(ultimo, int) or ultimo <= 0 or not tecnicas:
        return base._indeterminado(entrada, "No hay precio o técnicas válidas que interpretar.")
    caida = base._resultado(tecnicas, "caida_dia", "1D")
    larga = ((base._resultado(tecnicas, "medias_moviles", "1D") or {}).get("medias") or [None])[-1]
    corta = base._resultado(tecnicas, "media_salida", "1D")
    compra = entrada["intencion"] == "COMPRA"
    if not caida or not larga or (not compra and not corta):
        return base._indeterminado(entrada, "Faltan cierres diarios para medir la caída o las medias.")
    previo = caida["cierre_anterior"]
    sobre_la_media = previo > larga["valor"]
    fundamentos = [(f"Ayer cerró en {base.pesos(previo)}, {'por encima' if sobre_la_media else 'por debajo'} de su media de "
                    f"{larga['periodo']} días ({base.pesos(larga['valor'])}).")]
    objetivo, extra = None, {}
    if compra:
        if not sobre_la_media:
            extra["tecnica"] = tecnica.es(f"Media móvil de {larga['periodo']} días", "medias_moviles 1D")
            extra["espera"] = fundamentos[0] + " Connors solo compra acciones que vienen subiendo a largo plazo."
        elif not caida["en_minimo"]:
            extra["tecnica"] = tecnica.es(f"Mínimo de {caida['dias']} días", "caida_dia 1D")
            extra["espera"] = (f"Ayer no cerró en su mínimo de {caida['dias']} días: cerró en {base.pesos(previo)} y el mínimo es "
                               f"{base.pesos(caida['minimo'])}. Connors compra después de una caída.")
        else:
            objetivo = caida["limite"]
            extra["tecnica"] = tecnica.es(f"Caída tras un mínimo de {caida['dias']} días", "caida_dia 1D", "medias_moviles 1D")
            fundamentos.append(f"Ese cierre es el más bajo de los últimos {caida['dias']} días.")
            fundamentos.append(f"Hoy varía {caida['variacion_pct']:+.1f} %; la compra es en {base.pesos(objetivo)}.".replace(".", ",", 1))
    else:
        objetivo = corta["nivel"]
        extra["tecnica"] = tecnica.es(f"Media móvil de {corta['dias']} días", "media_salida 1D")
        fundamentos.append(f"Se vende si cierra por encima de su media de {corta['dias']} días: hoy, arriba de {base.pesos(objetivo)}.")
    escenario = {"id": "principal", "principal": True, "direccion": "ALCISTA" if sobre_la_media else "BAJISTA",
                 "recorrido_temporal": [{"hora": entrada["corte"], "precio": ultimo, "tipo": "CORTE"}],
                 "objetivo_precio": objetivo, "momento_objetivo": None,
                 "incertidumbre": "Connors no estima cuándo ni hasta dónde sube: espera el rebote el tiempo que haga falta.",
                 "fundamentos": fundamentos, "invalidacion": [],
                 "referencias_evidencia": [{"tecnica": t["tecnica"], "marco": t["marco"]} for t in tecnicas], **extra}
    return {"estado": "COMPLETO", "motivo": None, "intencion": entrada["intencion"], "horizonte": entrada["horizonte"],
            "escenarios": [escenario]}
