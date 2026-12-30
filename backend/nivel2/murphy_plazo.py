"""Motor mecánico del nivel 2 para Murphy en su plazo, de semanas a meses (decisión 285, ficha M-T10).

Contrato de python.py, que deriva acá si la estrategia declara `nivel_2.modulo_mecanico: "murphy_plazo"`. Todo sale de ruedas cerradas:
durante el día solo se mira si el precio ya llegó.

COMPRA: con la tendencia semanal en suba, si ayer cerró por encima del máximo de cuatro semanas se compra hoy (ruptura); si no, se espera
que devuelva el 40 % de la última suba (retroceso). `entrada` lleva el precio, el stop (3 % debajo del último mínimo importante) y la meta.
VENTA: se conserva mientras la tendencia semanal suba. El stop y el fin de la tendencia son ventas obligadas (nivel3/salidas.py).

Murphy no da un horario: el recorrido queda solo con el corte y no se inventa nada."""

from .. import tecnica
from . import python as base

NOMBRE = "murphy_plazo"
SEMANAL = tecnica.es("Tendencia semanal", "tendencia_semanal 1D")
RUPTURA = tecnica.es("Ruptura del máximo de cuatro semanas", "ruptura_semanas 1D", "tendencia_semanal 1D")
RETROCESO = tecnica.es("Retroceso dentro de la suba", "retroceso 1D", "tendencia_semanal 1D")
SUBA_MINIMA = 1.02  # menos de 2 % entre el mínimo y el máximo no es una suba que medir


def stop_de(minimo, margen_pct):
    return round(minimo * (1 - margen_pct / 100))


def texto_tendencia(semanal):
    if semanal["tendencia"] == "ALCISTA":
        return "La tendencia semanal sube: cada pico y cada valle son más altos que los anteriores."
    if semanal["perforo_el_valle"]:
        return f"La tendencia semanal no sube: la última semana cerró en {base.pesos(semanal['cierre'])}, debajo de su último valle ({base.pesos(semanal['valles'][1])})."
    return "La tendencia semanal no sube: el último pico o el último valle no superan a los anteriores."


def _bajo_de_hoy(entrada):
    """El precio más bajo que se vio hoy."""
    bloque = (entrada.get("datos") or {}).get("velas") or {}
    return min([entrada["ultimo"]["precio"], *(x for x in bloque.get("minimos") or [] if x), *(x for _, x in bloque.get("recientes") or [])])


def _entrada(entrada, ultimo, retroceso, ruptura):
    """(la compra que corresponde o None, por qué no, la técnica)."""
    minimo, maximo, cierre = (retroceso[k] for k in ("minimo", "maximo", "cierre_anterior"))
    stop, suba = stop_de(minimo, entrada["parametros"]["stop_margen_pct"]), maximo - minimo
    if ruptura and ruptura["rompio"]:
        precio, ya, marca, tipo, mide = ultimo, True, RUPTURA, "RUPTURA", ruptura["maximo"] - ruptura["minimo"]
    else:
        marca, tipo, mide = RETROCESO, "RETROCESO", suba
        if maximo <= minimo * SUBA_MINIMA:
            return None, "La última suba es muy chica para medir un retroceso.", marca
        if cierre <= retroceso["espera"] or cierre <= stop:
            return None, f"Ayer cerró en {base.pesos(cierre)}: ya devolvió demasiado de la última suba. Murphy lo toma como un posible cambio de tendencia.", marca
        if ultimo <= retroceso["limite"]:
            return None, f"Hoy cae hasta {base.pesos(ultimo)} y pasa el límite del retroceso ({base.pesos(retroceso['limite'])}): no se compra.", marca
        ya = ultimo <= retroceso["nivel"]
        precio = ultimo if ya else retroceso["nivel"]
    if precio <= stop or _bajo_de_hoy(entrada) <= stop:
        return None, f"El precio ya tocó hoy el stop que tendría la compra ({base.pesos(stop)}): no se compra.", marca
    return {"tipo": tipo, "ya": ya, "precio": precio, "stop": stop, "meta": precio + mide,
            "recorrido": ruptura["recorrido"] if ruptura else None}, None, marca


def interpretar(entrada):
    ultimo, tecnicas = (entrada.get("ultimo") or {}).get("precio"), entrada.get("tecnicas") or []
    if not isinstance(ultimo, int) or ultimo <= 0 or not tecnicas:
        return base._indeterminado(entrada, "No hay precio o técnicas válidas que interpretar.")
    semanal, retroceso, ruptura = (base._resultado(tecnicas, t, "1D") for t in ("tendencia_semanal", "retroceso", "ruptura_semanas"))
    if not semanal or not retroceso:
        return base._indeterminado(entrada, "Faltan ruedas para medir la tendencia semanal o el último mínimo.")
    sube, fundamentos, objetivo = semanal["tendencia"] == "ALCISTA", [texto_tendencia(semanal)], None
    extra = {"tendencia": semanal["tendencia"], "tecnica": SEMANAL}
    if entrada["intencion"] == "COMPRA" and not sube:
        extra["espera"] = fundamentos[0] + " Murphy solo compra a favor de la tendencia."
    elif entrada["intencion"] == "COMPRA":
        compra, por_que, extra["tecnica"] = _entrada(entrada, ultimo, retroceso, ruptura)
        if not compra:
            extra["espera"] = por_que
        else:
            objetivo = compra["precio"]
            extra |= {"entrada": compra, "precio_invalidacion": compra["stop"]}
            fundamentos.append(f"Ayer cerró en {base.pesos(ruptura['cierre_anterior'])}, por encima del máximo de las cuatro semanas anteriores ({base.pesos(ruptura['maximo'])})."
                               if compra["tipo"] == "RUPTURA" else
                               f"Subió de {base.pesos(retroceso['minimo'])} a {base.pesos(retroceso['maximo'])}; devolver el 40 % es llegar a {base.pesos(retroceso['nivel'])}.")
            fundamentos.append(f"El stop va en {base.pesos(compra['stop'])}, debajo del último mínimo importante ({base.pesos(retroceso['minimo'])}), y la meta en {base.pesos(compra['meta'])}.")
    escenario = {"id": "principal", "principal": True, "direccion": {"ALCISTA": "ALCISTA", "BAJISTA": "BAJISTA"}.get(semanal["tendencia"], "NEUTRA"),
                 "recorrido_temporal": [{"hora": entrada["corte"], "precio": ultimo, "tipo": "CORTE"}],
                 "objetivo_precio": objetivo, "momento_objetivo": None,
                 "incertidumbre": "La operación se piensa para semanas o meses: no hay una hora prevista.",
                 "fundamentos": fundamentos, "invalidacion": [],
                 "referencias_evidencia": [{"tecnica": t["tecnica"], "marco": t["marco"]} for t in tecnicas], **extra}
    return {"estado": "COMPLETO", "motivo": None, "intencion": entrada["intencion"], "horizonte": entrada["horizonte"], "escenarios": [escenario]}
