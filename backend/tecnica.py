"""Con qué técnica se tomó cada decisión (decisión 282): un dato propio, no algo que haya que deducir del motivo.

Cada autor lo marca en la rama que decide: `tecnica` viaja en su pedido y acá se resuelve la de la decisión completa, ya con los límites
de dinero. Se separan tres cosas para no atribuirle al autor lo que hizo Broker:
- TECNICA: lectura del gráfico (la marea, un soporte, el VWAP).
- REGLA: norma que no lee el gráfico (3 a 1, el horario, una orden ya pendiente).
- `freno`: el límite de dinero de Broker que impidió lo que el autor pedía.
Cada marca lleva además `nivel1`: las técnicas del nivel 1 que la sostienen, con su marco. Vacío en una TECNICA quiere decir que mira el
precio directo, sin pasar por el nivel 1.
Si no se sabe (una IA no lo informa) se dice; nunca se adivina. No interviene en ninguna decisión."""

TECNICA, REGLA, SIN_DATO = "TECNICA", "REGLA", "SIN_DATO"
LARGO = 40  # el de la columna `technique` del log central

FRENOS = {"NO_CUBRE_COMISIONES": "no cubre las comisiones", "DELTA_INSUFICIENTE": "ganancia mínima", "PERDIDA_MAXIMA_LOTE": "pérdida máxima por lote", "DELTA_PERDIDA_DIARIA": "límite de pérdida diaria", "TOPE_EMPRESA": "máximo por empresa",
          "SALDO_INSUFICIENTE": "no alcanza la plata", "ORDEN_PENDIENTE": "ya hay una compra pendiente", "SIN_STOP": "falta un stop",
          "FUERA_DE_HORARIO": "mercado cerrado", "CANTIDAD_INVALIDA": "cantidad en cero", "PARAMETRO_NO_DEFINIDO": "falta un parámetro",
          "LOTE_INEXISTENTE": "el lote ya no está"}


def es(nombre, *nivel1):
    """`nivel1`: «módulo marco», por ejemplo «marea 60min»."""
    return {"nombre": nombre, "tipo": TECNICA, "nivel1": list(nivel1)}


def regla(nombre, *nivel1):
    return {"nombre": nombre, "tipo": REGLA, "nivel1": list(nivel1)}


def usa(marca):
    return (marca or {}).get("nivel1") or []


def con(marca, otra):
    """La misma, sostenida también por las técnicas de la otra."""
    return {**marca, "nivel1": list(dict.fromkeys([*usa(otra), *usa(marca)]))} if marca else marca


PENDIENTE, SIN_LOTE = regla("Compra ya pendiente"), regla("Sin acciones para vender")
SALDO, HORARIO, EN_CAMINO = regla("Saldo disponible"), regla("Queda poca rueda"), regla("Orden ya en camino")


def de(base, proy=None):
    """La de una decisión del nivel 4: {nombre, tipo, nivel1, freno}. `proy`: la del nivel 2, para decir qué se miró si no alcanzó."""
    pedido, retenida = base.get("propuesta_original") or {}, base.get("salida_retenida")
    codigo = next((v["codigo"] for v in base.get("vetos") or ()), None)
    if retenida and base.get("accion") in (None, "ESPERAR") and not codigo:  # el autor quería salir y un límite lo frenó
        marca, codigo = retenida.get("tecnica"), retenida["codigo"]
    elif base.get("estado") in ("NO_EVALUABLE", "INTERRUMPIDA"):
        insumos = (proy or {}).get("insumos") or {}
        marca = {"nombre": "No se pudo evaluar", "tipo": SIN_DATO, "nivel1": _lista(insumos.get("usados")), "faltan": _lista(insumos.get("ausentes"))}
    else:
        marca = pedido.get("tecnica")
    marca = marca or {"nombre": "No informada por el motor", "tipo": SIN_DATO, "nivel1": []}
    return {**marca, "freno": FRENOS.get(codigo, codigo)}


def _lista(tecnicas):
    return list(dict.fromkeys(f"{t['tecnica']} {t['marco']}" for t in tecnicas or ()))


def _nivel1(marca):
    """« [nivel 1: marea 60min, estocastico 10min]», con los nombres que usa la calibración."""
    partes = []
    if usa(marca):
        partes.append("nivel 1: " + ", ".join(usa(marca)))
    elif marca["tipo"] == TECNICA:
        partes.append("nivel 1: ninguna, mira el precio directo")
    if marca.get("faltan"):
        partes.append("sin resultado: " + ", ".join(marca["faltan"]))
    return f" [{'; '.join(partes)}]".replace("_", " ") if partes else ""


def para_log(marca):
    return marca["nombre"][:LARGO] if marca else None


def texto(marca):
    """«Técnica: Marea de 60 minutos». Vacío en lo guardado antes de la decisión 282."""
    if not marca:
        return ""
    titulo = "Regla" if marca["tipo"] == REGLA else "Técnica"
    nombre = marca["nombre"][0].lower() + marca["nombre"][1:] if marca["tipo"] == SIN_DATO else marca["nombre"]
    return f"{titulo}: {nombre}{_nivel1(marca)}" + (f"; la frenó Broker: {marca['freno']}" if marca.get("freno") else "")
