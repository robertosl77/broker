"""Contrato del nivel 2 (decisión 63, validación intradiaria #76).

Solicitud (la arma el nivel 3 o, hasta que exista, el ciclo del corte):
  {"intencion": COMPRA|VENTA, "horizonte": "INTRADIA", "corte": ISO, "instrumento": {...},
   "datos": <mismo formato de datos del nivel 1>, "estrategia": <JSON de la estrategia vigente>}
Respuesta:
  {"estado": COMPLETO|PARCIAL|INDETERMINADO|ERROR, "motivo", "intencion", "horizonte", "corte",
   "instrumento", "estrategia": {id, version}, "interprete": {nombre, version},
   "insumos": {"usados": [...], "ausentes": [...]},
   "escenarios": [{id, principal, direccion, recorrido_temporal[{hora, precio, tipo}],
                   objetivo_precio, momento_objetivo, incertidumbre, fundamentos, invalidacion,
                   referencias_evidencia}]}
No se inventan alternativas, horarios, probabilidades ni extremos: lo que no se puede sustentar va nulo.
"""

from datetime import datetime, timedelta

from ..simulation_inputs import CIERRE


INTENCIONES = ("COMPRA", "VENTA")
ESTADOS = ("COMPLETO", "PARCIAL", "INDETERMINADO", "ERROR")
DIRECCIONES = ("ALCISTA", "BAJISTA", "NEUTRA", "INDETERMINADA")
CLAVES_ESCENARIO = ("id", "principal", "direccion", "recorrido_temporal", "objetivo_precio",
                    "momento_objetivo", "incertidumbre", "fundamentos", "invalidacion",
                    "referencias_evidencia")


def _precio_valido(valor):
    """El contrato interno usa exclusivamente centavos enteros positivos."""
    return type(valor) is int and valor > 0


def _hora_iso(valor):
    """Hora explícita del mismo reloj ART que utiliza el corte."""
    if not isinstance(valor, str) or "T" not in valor:
        return None
    try:
        hora = datetime.fromisoformat(valor)
    except ValueError:
        return None
    return hora if hora.utcoffset() == timedelta(hours=-3) else None


def _hora_en_rueda(valor, corte, cierre):
    hora = _hora_iso(valor)
    return hora if hora is not None and corte <= hora <= cierre else None


def validar_salida(salida, solicitud):
    """Devuelve None si la salida es admisible, o un motivo de rechazo (I-040).

    No corrige ni inventa cotizaciones, objetivos u horarios del modelo.
    """
    if not isinstance(salida, dict):
        return "La salida no es un objeto JSON."
    estado = salida.get("estado")
    if estado not in ESTADOS[:3]:
        return "Estado ausente o inválido."
    if salida.get("intencion") != solicitud["intencion"] or salida.get("horizonte") != solicitud["horizonte"]:
        return "La intención o el horizonte no coinciden con lo pedido."
    escenarios = salida.get("escenarios")
    if not isinstance(escenarios, list):
        return "Faltan los escenarios."
    if estado == "INDETERMINADO":
        return "Una proyección INDETERMINADA no debe contener escenarios." if escenarios else None
    if not escenarios:
        return "Un estado distinto de INDETERMINADO exige al menos un escenario."
    if sum(1 for e in escenarios if isinstance(e, dict) and e.get("principal") is True) != 1:
        return "Debe haber exactamente un escenario principal."

    corte = _hora_iso(solicitud.get("corte"))
    if corte is None:
        return "No hay un corte ISO válido con zona ART para verificar el recorrido."
    cierre = corte.replace(hour=CIERRE // 60, minute=CIERRE % 60, second=0, microsecond=0)
    ultimo = ((solicitud.get("datos") or {}).get("ultimo") or {}).get("precio")
    if not _precio_valido(ultimo):
        return "Una proyección con escenarios requiere una cotización conocida válida."
    ids = set()
    for e in escenarios:
        if not isinstance(e, dict) or any(k not in e for k in CLAVES_ESCENARIO):
            return "Un escenario no tiene todos los campos del contrato."
        if "probabilidad" in e:
            return "No se admiten probabilidades sin validar."
        if not isinstance(e["id"], str) or not e["id"].strip():
            return "El identificador de escenario debe ser texto no vacío."
        if e["id"] in ids:
            return "Hay escenarios con el mismo identificador."
        ids.add(e["id"])
        if type(e["principal"]) is not bool:
            return "El indicador principal debe ser booleano."
        if e["direccion"] not in DIRECCIONES:
            return "Dirección inválida."
        if not isinstance(e["incertidumbre"], str) or any(
            not isinstance(e[k], list) for k in ("fundamentos", "invalidacion", "referencias_evidencia")
        ):
            return "Incertidumbre y listas de evidencia/invalidación inválidas."
        objetivo = e["objetivo_precio"]
        if objetivo is not None and not _precio_valido(objetivo):
            return "El objetivo de precio debe ser un importe entero positivo en centavos o nulo."
        if objetivo is None and estado == "COMPLETO":
            return "Un escenario sin objetivo debe declararse PARCIAL."
        if e["momento_objetivo"] is not None and (
            objetivo is None or _hora_en_rueda(e["momento_objetivo"], corte, cierre) is None
        ):
            return "El momento del objetivo debe ser ISO ART, dentro de la rueda y con objetivo definido."
        puntos = e["recorrido_temporal"]
        if not isinstance(puntos, list) or not puntos:
            return "El recorrido temporal está vacío."
        anterior = corte
        precios = []
        for i, p in enumerate(puntos):
            if not isinstance(p, dict):
                return "Cada punto del recorrido debe ser un objeto."
            # El esquema vigente de ambos proveedores entrega precios concretos.
            # Los rangos del contrato funcional requieren un formato y consumo acordados.
            precio = p.get("precio")
            if not _precio_valido(precio):
                return "Cada punto del recorrido necesita un precio entero positivo en centavos; rango sin precio aún no soportado."
            hora = _hora_en_rueda(p.get("hora"), corte, cierre)
            if hora is None:
                return "La hora de cada punto debe ser ISO ART y estar entre el corte y el cierre de la misma rueda."
            if hora < anterior:
                return "El recorrido debe estar en orden cronológico."
            tipo = p.get("tipo")
            if not isinstance(tipo, str) or not tipo.strip():
                return "Cada punto necesita un tipo de recorrido."
            if i == 0:
                if tipo != "CORTE" or hora != corte or precio != ultimo:
                    return "El primer punto debe ser el CORTE con la cotización conocida."
            elif tipo == "CORTE" or hora == corte:
                return "Solo el primer punto puede representar el corte; los demás pertenecen al recorrido posterior."
            anterior = hora
            precios.append(precio)
        if objetivo is not None:
            if solicitud["intencion"] == "COMPRA" and objetivo > min(precios):
                return "El objetivo de COMPRA no puede superar el mínimo del recorrido conocido."
            if solicitud["intencion"] == "VENTA" and objetivo < max(precios):
                return "El objetivo de VENTA no puede ser inferior al máximo del recorrido conocido."
    return None
