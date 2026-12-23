"""Ollama express en el nivel 3 (decisión 155): las reglas y los controles del proponente `ollama`, con la consulta y la respuesta
en pocas líneas de texto. Lo que propone pasa por la misma validación y después por los controles de Python."""

from ..nivel2.express import _precio_txt
from .proponente import (
    _consulta,
    _consulta_revision,
    _reglas,
    principal,
    validar,
    validar_revision,
)

NOMBRE, VERSION = "ollama_express", "1"

_LINEAS = """Respondé SOLO estas 6 líneas, reemplazando cada <…> por tu valor (sin los signos < >):
ACCION: <{acciones}>
MODALIDAD: <INMEDIATA|PROGRAMADA|->
PRECIO: <precio en pesos o ->
CANTIDAD: <entero: 1 o más con COMPRAR, VENDER o MODIFICAR; 0 con ESPERAR, MANTENER o CANCELAR>
LOTE: <id del lote o ->
MOTIVO: <una frase corta con los precios en pesos>"""

SISTEMA = """Decidís qué hacer en este corte con UNA acción argentina y UNA intención, usando la proyección
del nivel 2. Python controla después saldo, costos, cantidades y límites, y puede vetar.
- Precios en PESOS, misma escala que el último precio.
- COMPRA: COMPRAR o ESPERAR. minimo_previsto es el precio MÁS BAJO esperado hasta el cierre: el mejor precio para
  comprar, no una meta de suba. Si el último precio ≤ minimo_previsto: INMEDIATA al último precio. Si es mayor:
  PROGRAMADA con precio minimo_previsto (o ESPERAR). La ganancia sale de la suba DESPUÉS del mínimo: si el
  recorrido no sube por encima del precio de compra, ESPERAR. Si ya hay una compra pendiente, ESPERAR.
- VENTA: VENDER o ESPERAR. maximo_previsto es el precio MÁS ALTO esperado hasta el cierre: el mejor precio para
  vender. Si el último precio ≥ maximo_previsto: INMEDIATA al último precio. Si es menor, todavía NO llegó:
  PROGRAMADA con precio maximo_previsto (o ESPERAR), aunque falte poco. Indicá uno de los lotes recibidos y su cantidad.
- Cantidad: entero mayor que cero para COMPRAR o VENDER. Saldo, costos y límites de cantidad los controla Python.
- ESPERAR va con MODALIDAD -, PRECIO -, CANTIDAD 0 y LOTE -. ESPERAR también es una decisión válida y fundada.
- Usá solo los datos recibidos. No inventes indicadores, precios ni horarios.
""" + _LINEAS.format(acciones="COMPRAR|VENDER|ESPERAR")

SISTEMA_REVISION = """Hay una orden PENDIENTE de esta acción enviada en un corte anterior. Con la proyección nueva
del nivel 2 decidís qué hacer con ella. Python controla después saldo, costos, cantidades y límites.
- Precios en PESOS, misma escala que el último precio.
- MANTENER: la orden sigue conveniente a su precio (MODALIDAD -, PRECIO -, CANTIDAD 0, LOTE -).
- MODIFICAR: la proyección nueva justifica otro precio límite o pasar a inmediata; cantidad como máximo la
  pendiente. Compra: precio en minimo_previsto (INMEDIATA si el último ya está en ese mínimo o debajo). Venta:
  precio en maximo_previsto (INMEDIATA solo si el último precio ≥ maximo_previsto).
- CANCELAR: la oportunidad ya no existe (MODALIDAD -, PRECIO -, CANTIDAD 0, LOTE -).
- Si el precio nuevo es prácticamente el mismo, MANTENER. Usá solo los datos recibidos.
""" + _LINEAS.format(acciones="MANTENER|MODIFICAR|CANCELAR")


def _p2(v):
    return "-" if v is None else f"{v:.2f}"


def entrada_texto(entrada):
    """La misma información que la consulta vigente del nivel 3 (sin datos de dinero, decisión 89), en texto."""
    consulta = _consulta_revision(entrada) if entrada.get("revision") else _consulta(entrada)
    lineas = [(f"{consulta['instrumento']} · corte {str(consulta['corte'])[11:16]} · intención {consulta['intencion']}"
               f" · último {consulta['ultimo_precio']:.2f}")]
    for e in consulta["proyeccion_nivel_2"]:
        nombre = "minimo_previsto" if consulta["intencion"] == "COMPRA" else "maximo_previsto"
        puntos = " → ".join(f"{str(p['hora'])[11:16]} {p['precio']:.2f}" for p in e["recorrido_temporal"]
                            if p.get("precio") is not None)
        extremo = e.get(nombre)
        lineas.append(f"Escenario {'principal' if e.get('principal') else e.get('id')} {e.get('direccion')}: {puntos}"
                      f" | {nombre} {_p2(extremo)}"
                      f" ({str(e.get('momento_' + nombre) or '-')[11:16] or '-'})")
        if nombre == "maximo_previsto" and e.get("principal") and extremo is not None:
            # el 8b daba por alcanzado un máximo todavía lejano (15 de 15 casos): la comparación va hecha
            ultimo = consulta["ultimo_precio"]
            lineas.append(f"Comparación: último {ultimo:.2f} " + (
                f"≥ maximo_previsto {extremo:.2f}: ya llegó" if ultimo >= extremo else
                f"< maximo_previsto {extremo:.2f}: todavía NO llegó"))
    for x in consulta["lotes"]:
        lineas.append(f"Lote {x['lote']}: cantidad {x['cantidad']}, costo por unidad {x['costo_por_unidad']:.2f}")
    for o in consulta["ordenes_pendientes"]:
        lineas.append(f"Orden pendiente: {o['lado']} {o['tipo']} cantidad {o['cantidad']} límite "
                      f"{_p2(o['limite'])}")
    if consulta.get("orden_pendiente"):
        o = consulta["orden_pendiente"]
        lineas.append(f"ORDEN EN REVISIÓN: {o['lado']} {o['tipo']} cantidad pendiente {o['cantidad_pendiente']} límite "
                      f"{_p2(o['limite'])} enviada {str(o.get('enviada'))[11:16]}")
    return "\n".join(lineas)


def leer(texto):
    if not isinstance(texto, str):
        raise ValueError("Respuesta N3 no es texto")  # noqa: TRY004 — el corte trata igual toda respuesta inválida
    campos = {}
    for linea in texto.strip().strip("`").splitlines():
        clave, sep, resto = linea.partition(":")
        if sep:
            campos[clave.strip().upper()] = resto.strip()

    def vacio(v):
        return not (v or "").strip().strip("<>-").strip()
    try:
        precio = None if vacio(campos.get("PRECIO")) else _precio_txt(campos["PRECIO"])
        cantidad = 0 if vacio(campos.get("CANTIDAD")) else int(campos["CANTIDAD"].split()[0])
    except (ValueError, KeyError) as e:
        raise ValueError("Respuesta N3 mal formada") from e
    lote = None if vacio(campos.get("LOTE")) else campos["LOTE"].split()[0]
    return {"accion": (campos.get("ACCION") or campos.get("ACCIÓN") or "").upper(),
            "modalidad": None if vacio(campos.get("MODALIDAD")) else campos["MODALIDAD"].upper(),
            "precio": precio, "cantidad": cantidad, "lote": lote,
            "motivo": campos.get("MOTIVO", ""), "fundamentos": []}


def proponer(entrada, *, chat=None):
    from .. import ollama_cliente
    escenario = principal(entrada["proyeccion"])
    if escenario is None or escenario.get("objetivo_precio") is None or entrada["ultimo"] is None:
        return {"evaluable": False, "motivo": "El nivel 2 no entregó un objetivo de precio; no hay con qué evaluar la entrada o la salida."}
    revision = entrada.get("revision")
    sistema = (SISTEMA_REVISION if revision else SISTEMA) + _reglas(entrada.get("estrategia"))
    crudo, meta = (chat or ollama_cliente.chat)(entrada["config"], sistema, entrada_texto(entrada), None)
    return {**(validar_revision if revision else validar)(leer(crudo), entrada), "ollama": meta}
