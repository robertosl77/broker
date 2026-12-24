"""Motor mecánico del nivel 2 con las tres pantallas de Alexander Elder (decisión 191).

Contrato de python.py, que deriva acá si la estrategia declara `nivel_2.modulo_mecanico: "elder"`. Sale de «Trading for a Living»: sección
43 (Triple Screen), 30 (Estocástico) y 45 (canales), solo del lado comprador. Con los marcos que da para operar en el día (pág. 237).
- Primera pantalla, la hora: solo se compra si su media sube.
- Segunda, 10 minutos: se espera una caída; el Estocástico tiene que estar debajo de 30.
- Tercera: la compra espera un escalón por encima del máximo de la última barra (`gatillo`), con el stop debajo de su mínimo.
La proyección es el canal: su línea de abajo es el mínimo y la de arriba, el máximo.

COMPRA: `marea`, `gatillo` y `stop` van siempre que se puedan calcular; `activa` dice si la caída ya está. Si no, `espera` dice qué falta.
VENTA: `tomar_ganancia` dice por qué conviene vender ya (Estocástico en 70 o precio en la línea de arriba), o no está.

Adaptación de Broker: el horario solo sirve para dibujar."""

from math import log

from . import python as base

NOMBRE = "elder"
SENTIDO = {"SUBE": "ALCISTA", "BAJA": "BAJISTA", "PLANA": "NEUTRA"}


def _coma(x):
    return f"{x:g}".replace(".", ",")


def _de_la_marea(marea):
    if not marea:
        return "Faltan ruedas anteriores para saber si el gráfico de una hora sube: Elder no opera sin eso."
    como = {"SUBE": "sube", "BAJA": "baja", "PLANA": "está quieto"}[marea["marea"]]
    return f"El gráfico de una hora {como} (media de {marea['periodo']} barras en {base.pesos(marea['media'])})."


def interpretar(entrada):
    ultimo, tecnicas = (entrada.get("ultimo") or {}).get("precio"), entrada.get("tecnicas") or []
    if not isinstance(ultimo, int) or ultimo <= 0:
        return base._indeterminado(entrada, "No hay precio que interpretar.")
    corte = entrada["corte"]
    n, t0 = base.barras_restantes(corte)
    if n < 1:
        return base._indeterminado(entrada, "La rueda ya terminó: no queda recorrido que proyectar.")
    marea, oscilador = base._resultado(tecnicas, "marea", "60min"), base._resultado(tecnicas, "estocastico", "10min")
    previa, canal = base._resultado(tecnicas, "barra_previa", "10min"), base._resultado(tecnicas, "canal", "10min")
    if not oscilador or not previa or not canal:
        return base._indeterminado(entrada, "Faltan ruedas anteriores guardadas: Elder necesita más de un día de barras de 10 minutos.")
    sigma, _ = base.volatilidad(entrada.get("datos"), corte)
    if sigma is None:
        return base._indeterminado(entrada, "No hay barras suficientes para medir cuánto se mueve la acción.")
    compra = entrada["intencion"] == "COMPRA"
    minimo, maximo = min(canal["abajo"], ultimo), max(canal["arriba"], ultimo)
    fundamentos = [_de_la_marea(marea)]
    valor, extra = oscilador["valor"], {"marea": (marea or {}).get("marea")}
    recorrido = [{"hora": corte, "precio": ultimo, "tipo": "CORTE"}]

    def barras(desde, hasta, quedan):
        return base._barras_para(log(hasta / desde), sigma, max(1, quedan)) if hasta != desde else 1
    if compra:
        extra |= {"gatillo": previa["gatillo"], "stop": previa["stop"], "activa": oscilador["zona"] == "SOBREVENTA"}
        if extra["marea"] != "SUBE":
            extra["espera"] = fundamentos[0] + ("" if not marea else " Elder solo compra cuando sube.")
        elif extra["activa"]:
            fundamentos.append(f"En 10 minutos cayó: el Estocástico está en {_coma(valor)}, debajo de {_coma(oscilador['sobreventa'])}.")
        else:
            extra["espera"] = (f"{fundamentos[0]} Falta una caída para comprar: el Estocástico de 10 minutos está en {_coma(valor)} y tiene que "
                               f"bajar de {_coma(oscilador['sobreventa'])}.")
        ida = min(barras(ultimo, minimo, n), max(1, n - 1))
        recorrido += [{"hora": base._hora(t0, ida), "precio": minimo, "tipo": "MINIMO"},
                      {"hora": base._hora(t0, min(n, ida + barras(minimo, maximo, n - ida))), "precio": maximo, "tipo": "SALIDA"}]
        fundamentos.append(f"Entre {base.pesos(canal['abajo'])} y {base.pesos(canal['arriba'])} se movió casi siempre en la última rueda: es el canal.")
    else:
        recorrido.append({"hora": base._hora(t0, barras(ultimo, maximo, n)), "precio": maximo, "tipo": "MAXIMO"})
        if oscilador["zona"] == "SOBRECOMPRA":
            extra["tomar_ganancia"] = f"el Estocástico de 10 minutos llegó a {_coma(valor)}"
        elif ultimo >= canal["arriba"]:
            extra["tomar_ganancia"] = f"el precio llegó a la línea de arriba del canal ({base.pesos(canal['arriba'])})"
        fundamentos.append(f"El Estocástico de 10 minutos está en {_coma(valor)}; la línea de arriba del canal, en {base.pesos(canal['arriba'])}.")
    escenario = {"id": "principal", "principal": True, "direccion": SENTIDO.get(extra["marea"], "INDETERMINADA"), "recorrido_temporal": recorrido,
                 "objetivo_precio": minimo if compra else maximo, "momento_objetivo": recorrido[1]["hora"],
                 "incertidumbre": "El horario es una estimación de Broker para dibujar la proyección (no sale de la estrategia "
                                  "ni interviene en la decisión).",
                 "fundamentos": fundamentos, "invalidacion": ["Si el gráfico de una hora se da vuelta, se cancela la compra o se vende (I1)."],
                 "referencias_evidencia": [{"tecnica": t["tecnica"], "marco": t["marco"]} for t in tecnicas],
                 "precio_invalidacion": previa["stop"], **extra}
    return {"estado": "COMPLETO", "motivo": None, "intencion": entrada["intencion"], "horizonte": entrada["horizonte"], "escenarios": [escenario]}
