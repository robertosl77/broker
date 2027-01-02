"""Interpretación conjunta de las cuatro ondas Elder con el motor IA elegido.

La estrategia suministra propuestas regidas por el libro; la IA compara
pronósticos y evidencia, no cambia gatillos, stop, cantidades ni lotes.
"""
import json
from hashlib import sha256

from ..nivel2.elder import OSCILADORES
from .proponente import MOTORES_IA
from .elder_comparador import rango_proyeccion

SISTEMA = """Sos el intérprete del Nivel 3 de Broker para Elder. Compará las cuatro alternativas de la misma
empresa y corte. La acción válida de cada alternativa fue calculada aplicando las reglas de Elder;
no podés cambiarla, ni combinar osciladores, ni inventar precios, probabilidades, cantidades o stops.
Interpretá la marea, onda, recorrido, fundamentos del pronóstico, beneficio y riesgo netos y evidencia histórica.
Los importes son centavos; los casos sin muestras suficientes tienen esperanza null, no cero.
Podés preferir una alternativa sin calibrar si la evidencia técnica lo justifica, explicando la incertidumbre.
No elijas una alternativa no seleccionable. Para nueva operación, ESPERAR siempre es válido (seleccionada null).
En revisión de orden, elegí una de las propuestas MANTENER/MODIFICAR/CANCELAR; no cambies el criterio por ganancia hipotética.
Explicá por separado las cuatro alternativas, incluso si esperás. No presentes una proyección como una ejecución."""
ESQUEMA = {
    "type": "object",
    "properties": {
        "seleccionada": {"type": ["string", "null"], "enum": [*OSCILADORES, None]},
        "motivo": {"type": "string"},
        "motivos": {"type": "object", "properties": {o: {"type": "string"} for o in OSCILADORES},
                    "required": list(OSCILADORES)},
    },
    "required": ["seleccionada", "motivo", "motivos"],
}


def seleccionable(f, revision=False):
    p = f.get("propuesta") or {}
    if not p.get("evaluable"):
        return False
    if revision:
        return p.get("accion") in ("MANTENER", "MODIFICAR", "CANCELAR")
    # No se presenta como oportunidad positiva un plan con esperanza ya no positiva.
    return p.get("accion") in ("COMPRAR", "VENDER") and (
        f.get("esperanza_neta") is None or f["esperanza_neta"] > 0)


def consulta(fichas, intencion, corte, simbolo, revision=False):
    """No enviar cartera, saldo, credenciales ni límites del dueño al intérprete."""
    alternativas = []
    for f in fichas:
        e, p, plan = f.get("escenario") or {}, f.get("propuesta") or {}, f.get("plan") or {}
        alternativas.append({
            "oscilador": f["oscilador"], "estado_n2": f["estado_n2"], "motivo_n2": f.get("motivo_n2"),
            "seleccionable": seleccionable(f, revision),
            "marea": e.get("marea"), "onda_activa": e.get("onda_activa"),
            "onda": ((e.get("pantallas") or {}).get("onda") or {}).get("resultado"),
            "direccion": e.get("direccion_proyectada") or e.get("direccion"),
            "recorrido": e.get("recorrido_temporal"), "rango": rango_proyeccion(e),
            "fundamentos": e.get("fundamentos_proyeccion") or e.get("fundamentos"),
            "incertidumbre": e.get("incertidumbre"),
            "accion_evaluada": p.get("accion"), "motivo_reglas": p.get("motivo"),
            "precio": p.get("precio"), "stop": p.get("stop"),
            "ganancia_potencial": plan.get("ganancia_potencial"), "perdida_potencial": plan.get("perdida_potencial"),
            "fuente_rango": plan.get("fuente_rango"),
            "cantidad_hipotetica": plan.get("cantidad"),
            "esperanza_neta": f.get("esperanza_neta"), "muestras": f.get("muestras"),
            "frecuencia_ganancia": f.get("frecuencia_ganancia"), "frecuencia_perdida": f.get("frecuencia_perdida"),
            "motivo_no_elegible": f.get("motivo_no_elegible"),
        })
    return {"intencion": intencion, "corte": corte, "instrumento": simbolo, "revision": bool(revision),
            "unidad_importes": "centavos", "alternativas": alternativas}


def firma(datos, nombre):
    return sha256(json.dumps([nombre, datos], sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def leer_express(crudo):
    if not isinstance(crudo, str):
        raise ValueError("Respuesta comparativa Express no es texto.")
    campos = {}
    esperados = {"SELECCIONADA", "MOTIVO", *(o.upper() for o in OSCILADORES)}
    for linea in crudo.strip().strip("`").splitlines():
        k, sep, v = linea.partition(":")
        if sep and k.strip().upper() in esperados:
            k = k.strip().upper()
            if k in campos:
                raise ValueError("Campo comparativo Express duplicado.")
            campos[k] = v.strip()
    if set(campos) != esperados:
        raise ValueError("Respuesta comparativa Express incompleta.")
    seleccion = campos["SELECCIONADA"].lower()
    return {"seleccionada": None if seleccion in ("esperar", "null") else seleccion, "motivo": campos["MOTIVO"],
            "motivos": {o: campos[o.upper()] for o in OSCILADORES}}


def validar(crudo, datos):
    if not isinstance(crudo, dict) or not {"seleccionada", "motivo", "motivos"} <= crudo.keys():
        raise ValueError("Respuesta comparativa Elder incompleta.")
    permitidas = {f["oscilador"] for f in datos["alternativas"] if f["seleccionable"]}
    seleccion = crudo["seleccionada"]
    if seleccion is None:
        if datos["revision"] and permitidas:
            raise ValueError("Una revisión debe elegir una propuesta válida.")
    elif not isinstance(seleccion, str) or seleccion not in permitidas:
        raise ValueError("El motor eligió una alternativa no seleccionable.")
    motivos = crudo["motivos"]
    if not isinstance(motivos, dict) or set(motivos) != set(OSCILADORES) or not all(
            isinstance(v, str) and v.strip() for v in motivos.values()):
        raise ValueError("Faltan motivos individuales de las cuatro alternativas.")
    if not isinstance(crudo["motivo"], str) or not crudo["motivo"].strip():
        raise ValueError("Falta el motivo de la decisión comparativa.")
    return {"seleccionada": seleccion, "motivo": crudo["motivo"].strip(),
            "motivos": {o: motivos[o].strip() for o in OSCILADORES}}


def elegir(nombre, config, datos):
    """Una consulta por intención. Express mantiene su protocolo de texto."""
    if nombre not in MOTORES_IA:
        raise ValueError("Motor no interpretativo.")
    if not any(f["seleccionable"] for f in datos["alternativas"]):
        # No se solicita elegir una operación que las reglas no permiten.
        return {"seleccionada": None, "motivo": "Ninguna alternativa permite una acción según las reglas y la evidencia disponible.",
                "motivos": {f["oscilador"]: f.get("motivo_no_elegible") or f.get("motivo_reglas") or
                            f.get("motivo_n2") or "Alternativa no seleccionable." for f in datos["alternativas"]},
                "sin_consulta": True}
    if nombre == "gemini":
        from .. import gemini_cliente
        crudo, meta = gemini_cliente.chat(config, SISTEMA, datos, ESQUEMA)
    else:
        from .. import ollama_cliente
        if nombre == "ollama_express":
            formato = "\nRespondé exactamente seis líneas: SELECCIONADA: oscilador o ESPERAR; MOTIVO: explicación; luego una línea por cada oscilador usando su identificador seguido de dos puntos y motivo. Cada campo en una línea propia."
            crudo, meta = ollama_cliente.chat(config, SISTEMA+formato, json.dumps(datos, ensure_ascii=False, separators=(",", ":")), None)
            crudo = leer_express(crudo)
        else:
            crudo, meta = ollama_cliente.chat(config, SISTEMA, datos, ESQUEMA)
    return {**validar(crudo, datos), "meta": meta}
