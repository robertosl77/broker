"""Quien propone la decisión del nivel 3. Dos proponentes con la misma entrada y la misma salida:

- `prueba`: determinístico, reemplaza a Ollama mientras no esté conectado (decisión 59).
- `ollama`: el modelo local interpreta la proyección del nivel 2, la cartera y la estrategia (decisión 85, #55).

Ninguno inventa proyecciones ni objetivos: solo actúan con lo que entregó el nivel 2. Ninguno calcula dinero
ni autoriza: Python controla, ajusta o veta después (controles.py).

Semántica del objetivo del nivel 2 (contrato del nivel 2, ADI): para COMPRA es el MÍNIMO defendible de lo que
queda de la rueda; para VENTA, el MÁXIMO defendible. Por eso una compra se hace en el mínimo (o cerca, si el
precio ya está ahí) y no cuando el precio está arriba de él.

entrada: {intencion, ultimo, proyeccion, lotes, salida_prevista, cartera, config, estrategia, datos, corte,
          instrumento}
salida:  {evaluable, motivo, accion, modalidad, precio, cantidad, lote, [fundamentos], [ollama]}

Revisión de una orden pendiente (I-029, decisión 106): con `entrada["revision"]` (la orden pendiente de esa
intención) la acción es MANTENER, MODIFICAR (nuevo precio o modalidad, por el remanente) o CANCELAR."""

NOMBRE_PRUEBA, VERSION_PRUEBA = "prueba", "2"
NOMBRE_OLLAMA, VERSION_OLLAMA = "ollama", "1"


def pesos(centavos):
    """Importe legible para el motivo: 122500 → «$ 1.225,00» (los motivos se muestran tal cual en el panel)."""
    entero, resto = divmod(round(centavos), 100)
    return "$ " + f"{entero:,}".replace(",", ".") + f",{resto:02d}"


def principal(proyeccion):
    return next((e for e in proyeccion.get("escenarios") or [] if e.get("principal")), None)


def salida_prevista(escenario):
    """Precio de salida que sostiene una compra: el mayor precio del recorrido del nivel 2 después del corte
    (decisión 85). Es un dato del nivel 2, no una estimación nueva. None si el recorrido no lo trae."""
    if not escenario:
        return None
    precios = [p.get("precio") for p in escenario.get("recorrido_temporal") or []
               if isinstance(p, dict) and p.get("tipo") != "CORTE" and isinstance(p.get("precio"), int)]
    return max(precios) if precios else None


def _esperar(motivo):
    return {"evaluable": True, "accion": "ESPERAR", "modalidad": None, "precio": None, "cantidad": 0,
            "lote": None, "motivo": motivo}


def prueba(entrada):
    if entrada.get("revision"):
        return revisar_prueba(entrada)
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


def entrada_revision(entrada):
    """La entrada de una propuesta nueva equivalente a la orden en revisión: una venta solo mira el lote de esa
    orden; una compra, lo mismo que una compra nueva (sin la orden pendiente, que es la que se revisa)."""
    orden = entrada["revision"]
    cartera = dict(entrada.get("cartera") or {})
    cartera["ordenes_pendientes"] = [o for o in cartera.get("ordenes_pendientes") or [] if o.get("id") != orden["id"]]
    lotes = [orden["lote"]] if orden["lado"] == "VENTA" and orden.get("lote") else entrada.get("lotes") or []
    return {**entrada, "revision": None, "cartera": cartera, "lotes": lotes}


def revisar_prueba(entrada):
    """Proponente de prueba en revisión: lo que propondría hoy, comparado con la orden que espera."""
    orden = entrada["revision"]
    nueva = prueba(entrada_revision(entrada))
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


def _revision(accion):
    return {"evaluable": True, "accion": accion, "modalidad": None, "precio": None, "cantidad": 0, "lote": None}


# ---------------------------------------------------------------------------------------------------------
# Ollama (decisión 85). Se le habla en pesos, como al nivel 2, y se convierte a centavos a la vuelta.

ESQUEMA = {
    "type": "object",
    "properties": {
        "accion": {"type": "string", "enum": ["COMPRAR", "VENDER", "ESPERAR"]},
        "modalidad": {"type": ["string", "null"], "enum": ["INMEDIATA", "PROGRAMADA", None]},
        "precio": {"type": ["number", "null"]},
        "cantidad": {"type": "integer"},
        "lote": {"type": ["integer", "string", "null"]},
        "motivo": {"type": "string"},
        "fundamentos": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["accion", "modalidad", "precio", "cantidad", "lote", "motivo", "fundamentos"],
}

SISTEMA = """Sos el motor de decisiones (nivel 3) de Broker, un sistema de operación intradiaria de acciones
argentinas. Recibís la proyección del nivel 2 para UNA empresa y UNA intención, la cartera y la estrategia, y
proponés qué hacer en este corte. Python controla después costos, saldo, cantidades y límites, y puede vetar.
Reglas obligatorias:
- Todos los precios están en PESOS con hasta dos decimales, en la misma escala que el último precio.
- Intención COMPRA: solo COMPRAR o ESPERAR. minimo_previsto es el precio MÁS BAJO que el nivel 2 espera de acá
  al cierre: el mejor precio para comprar, no una meta de suba. No compres caro: si el último precio es igual o
  menor que minimo_previsto, la compra puede ser INMEDIATA al último precio; si es mayor, la compra es
  PROGRAMADA con precio límite en minimo_previsto (o ESPERAR). La ganancia sale de la suba que muestra el
  recorrido DESPUÉS del mínimo: si el recorrido no sube por encima del precio de compra, ESPERAR.
- Intención VENTA: solo VENDER o ESPERAR. maximo_previsto es el precio MÁS ALTO que el nivel 2 espera de acá al
  cierre. Si el último precio ya llegó a ese máximo, la venta puede ser INMEDIATA al último precio; si no,
  PROGRAMADA con precio límite en maximo_previsto (o ESPERAR). Indicá el lote a vender (uno de los recibidos)
  y su cantidad.
- Si ya hay una compra pendiente de esta empresa, no propongas otra compra: ESPERAR.
- Cantidad: entero mayor que cero. Saldo, costos y límites de cantidad los controla Python después.
- Usá solo la proyección y los datos recibidos. No inventes indicadores, precios ni horarios. ESPERAR también es
  una decisión válida y fundada.
- ESPERAR va con modalidad null, precio null, cantidad 0 y lote null.
- motivo: una o dos frases cortas en castellano simple, con los precios en pesos. fundamentos: lo que usaste.
Respondé SOLO el objeto JSON pedido."""


ESQUEMA_REVISION = {**ESQUEMA, "properties": {**ESQUEMA["properties"],
                                              "accion": {"type": "string", "enum": ["MANTENER", "MODIFICAR", "CANCELAR"]}}}

SISTEMA_REVISION = """Sos el motor de decisiones (nivel 3) de Broker, un sistema de operación intradiaria de acciones
argentinas. Hay una orden PENDIENTE de esta empresa enviada en un corte anterior (orden_pendiente). Con la
proyección nueva del nivel 2 decidís qué hacer con ella en este corte. Python controla después costos, saldo,
cantidades y límites, y puede vetar.
Reglas obligatorias:
- Todos los precios están en PESOS con hasta dos decimales, en la misma escala que el último precio.
- MANTENER: la orden sigue siendo conveniente a su precio. Va con modalidad null, precio null, cantidad 0, lote null.
- MODIFICAR: la proyección nueva justifica otro precio límite o pasar a inmediata. Indicá modalidad, precio y
  cantidad (como máximo la cantidad pendiente: nunca más). Compra: precio en minimo_previsto (INMEDIATA al último
  precio si ya está en ese mínimo o por debajo). Venta: precio en maximo_previsto (INMEDIATA si ya llegó).
- CANCELAR: la oportunidad ya no existe (compra: el recorrido ya no sube después del mínimo; venta: la
  proyección se invalidó). Va con modalidad null, precio null, cantidad 0, lote null.
- No cambies el precio por diferencias insignificantes: si el precio nuevo es prácticamente el mismo, MANTENER.
- Usá solo la proyección y los datos recibidos. No inventes indicadores, precios ni horarios.
- motivo: una o dos frases cortas en castellano simple, con los precios en pesos. fundamentos: lo que usaste.
Respondé SOLO el objeto JSON pedido."""


def _pesos_num(x):
    return None if x is None else x / 100


def _escenario_pesos(e, intencion):
    # Con «objetivo» el modelo lo leía como precio meta y compraba porque «está por debajo del objetivo» (prueba
    # con Gemini, 20/12): se le pasa con el nombre de lo que es
    nombre = "minimo_previsto" if intencion == "COMPRA" else "maximo_previsto"
    return {"id": e.get("id"), "principal": e.get("principal"), "direccion": e.get("direccion"),
            nombre: _pesos_num(e.get("objetivo_precio")), "momento_" + nombre: e.get("momento_objetivo"),
            "incertidumbre": e.get("incertidumbre"), "fundamentos": e.get("fundamentos"),
            "invalidacion": e.get("invalidacion"),
            "recorrido_temporal": [{"hora": p.get("hora"), "precio": _pesos_num(p.get("precio")), "tipo": p.get("tipo")}
                                   for p in e.get("recorrido_temporal") or [] if isinstance(p, dict)]}


def _consulta(entrada):
    cartera = entrada.get("cartera") or {}
    return {
        "intencion": entrada["intencion"], "corte": entrada.get("corte"),
        "instrumento": (entrada.get("instrumento") or {}).get("simbolo"),
        "ultimo_precio": _pesos_num(entrada["ultimo"]),
        "proyeccion_nivel_2": [_escenario_pesos(e, entrada["intencion"]) for e in entrada["proyeccion"].get("escenarios") or []],
        "lotes": [{"lote": x["id"], "cantidad": x["cantidad"], "costo_por_unidad": round(x["costo"] / x["cantidad"]) / 100}
                  for x in entrada.get("lotes") or []],
        "ordenes_pendientes": [{"lado": o["lado"], "tipo": o["tipo"], "cantidad": o["cantidad"],
                                "limite": _pesos_num(o.get("limite"))} for o in cartera.get("ordenes_pendientes") or []],
        # decisión 89: ni saldo, ni costos, ni límites de cantidad: son controles de dinero de Python, no de la IA
    }


def _consulta_revision(entrada):
    """La orden en revisión sin datos de dinero (decisión 89): lado, tipo, cantidad pendiente, límite y hora."""
    orden = entrada["revision"]
    consulta = _consulta(entrada_revision(entrada))
    consulta["orden_pendiente"] = {"lado": orden["lado"], "tipo": orden["tipo"], "cantidad_pendiente": orden["cantidad"],
                                   "limite": _pesos_num(orden.get("limite")), "enviada": orden.get("enviada")}
    return consulta


def _sistema(estrategia):
    n3 = (estrategia or {}).get("nivel_3") or {}
    reglas = [r.get("descripcion") for r in (n3.get("reglas") or []) + (n3.get("gestion_posiciones") or []) if r.get("descripcion")]
    reglas += [i for i in n3.get("instrucciones_ollama") or [] if i]
    return SISTEMA + ("\nReglas de la estrategia vigente:\n" + "\n".join("- " + r for r in reglas) if reglas else "")


def validar(salida, entrada):
    """Revisa y normaliza lo que propuso el modelo (precios a centavos). Una salida inadmisible es una falla
    del proponente (I-040: Ollama devuelve una salida inválida → se interrumpe el corte), no una espera."""
    if not isinstance(salida, dict):
        raise TypeError("Ollama no devolvió un objeto.")
    accion, ultimo = salida.get("accion"), entrada["ultimo"]
    permitida = "COMPRAR" if entrada["intencion"] == "COMPRA" else "VENDER"
    if accion not in (permitida, "ESPERAR"):
        raise ValueError(f"Acción {accion!r} no admitida para la intención {entrada['intencion']}.")
    motivo = str(salida.get("motivo") or "").strip() or "Sin motivo informado por el modelo."
    fundamentos = [str(f) for f in salida.get("fundamentos") or []][:5]
    if accion == "ESPERAR":
        return {**_esperar(motivo), "fundamentos": fundamentos}
    modalidad = salida.get("modalidad")
    if modalidad not in ("INMEDIATA", "PROGRAMADA"):
        raise ValueError("Falta la modalidad (INMEDIATA o PROGRAMADA).")
    precio = salida.get("precio")
    if precio is None and modalidad == "INMEDIATA":
        precio_c = ultimo
    elif isinstance(precio, (int, float)) and not isinstance(precio, bool):
        precio_c = round(precio * 100)
    else:
        raise ValueError("Una orden programada necesita precio límite.")
    if not ultimo / 2 <= precio_c <= ultimo * 2:
        raise ValueError(f"Precio {precio_c} fuera de rango para el último {ultimo}: posible error de unidades.")
    cantidad = salida.get("cantidad")
    if isinstance(cantidad, bool) or not isinstance(cantidad, int) or cantidad < 1:
        raise ValueError("La cantidad debe ser un entero mayor que cero.")
    lote = None
    if accion == "VENDER":
        lotes = entrada.get("lotes") or []
        lote = salida.get("lote")
        ids = {str(x["id"]): x["id"] for x in lotes}
        if lote is None and len(lotes) == 1:
            lote = lotes[0]["id"]
        elif str(lote) in ids:
            lote = ids[str(lote)]
        else:
            raise ValueError(f"El lote {lote!r} no está entre los lotes con saldo.")
    return {"evaluable": True, "accion": accion, "modalidad": modalidad, "precio": precio_c, "cantidad": cantidad,
            "lote": lote, "motivo": motivo, "fundamentos": fundamentos}


def validar_revision(salida, entrada):
    """MANTENER y CANCELAR no llevan orden; MODIFICAR se valida como una propuesta nueva por el remanente."""
    if not isinstance(salida, dict):
        raise TypeError("El modelo no devolvió un objeto.")
    accion = salida.get("accion")
    if accion not in ("MANTENER", "MODIFICAR", "CANCELAR"):
        raise ValueError(f"Acción {accion!r} no admitida al revisar una orden pendiente.")
    motivo = str(salida.get("motivo") or "").strip() or "Sin motivo informado por el modelo."
    fundamentos = [str(f) for f in salida.get("fundamentos") or []][:5]
    if accion != "MODIFICAR":
        return {**_revision(accion), "motivo": motivo, "fundamentos": fundamentos}
    orden = entrada["revision"]
    base = entrada_revision(entrada)
    if orden["lado"] == "VENTA" and orden.get("lote"):
        salida = {**salida, "lote": orden["lote"]["id"]}
    nueva = validar({**salida, "accion": "COMPRAR" if orden["lado"] == "COMPRA" else "VENDER"}, base)
    return {**nueva, "accion": "MODIFICAR", "cantidad": min(nueva["cantidad"], orden["cantidad"])}


def ollama(entrada, *, chat=None):
    from .. import ollama_cliente
    chat = chat or ollama_cliente.chat
    escenario = principal(entrada["proyeccion"])
    if escenario is None or escenario.get("objetivo_precio") is None or entrada["ultimo"] is None:
        # no se le pregunta al modelo: el nivel 3 no inventa lo que el nivel 2 no entregó
        return {"evaluable": False, "motivo": "El nivel 2 no entregó un objetivo de precio; no hay con qué evaluar la entrada o la salida."}
    if entrada.get("revision"):
        sistema = SISTEMA_REVISION + _sistema(entrada.get("estrategia"))[len(SISTEMA):]
        salida, meta = chat(entrada["config"], sistema, _consulta_revision(entrada), ESQUEMA_REVISION)
        return {**validar_revision(salida, entrada), "ollama": meta}
    salida, meta = chat(entrada["config"], _sistema(entrada.get("estrategia")), _consulta(entrada), ESQUEMA)
    return {**validar(salida, entrada), "ollama": meta}


def gemini(entrada):
    """Decisión 90: la misma propuesta que con Ollama, consultada a Gemini."""
    from .. import gemini_cliente
    return ollama(entrada, chat=gemini_cliente.chat)


NOMBRE_GEMINI, VERSION_GEMINI = "gemini", "1"
PROPONENTES = {NOMBRE_PRUEBA: (prueba, VERSION_PRUEBA), NOMBRE_OLLAMA: (ollama, VERSION_OLLAMA),
               NOMBRE_GEMINI: (gemini, VERSION_GEMINI)}


def python(entrada):
    """Decisión 120: propone sin IA con las reglas de la estrategia (proponente_python.py)."""
    from . import proponente_python
    return proponente_python.proponer(entrada)


PROPONENTES["mecanico"] = (python, "1")
MOTORES_IA = ("ollama", "gemini")  # los que tardan: se precalculan fuera de la transacción
