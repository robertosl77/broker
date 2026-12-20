"""Nivel 2: pide las técnicas al nivel 1, las interpreta y devuelve la proyección (nunca lanza)."""

from .. import central_log as log
from .. import settings
from ..nivel1.ejecutor import ejecutar_estrategia
from ..nivel1.registro import registrada
from ..strategies import label
from . import contrato
from .interprete import INTERPRETES, NOMBRE_PRUEBA

INTERPRETE_ACTIVO = NOMBRE_PRUEBA  # valor por defecto; el vigente sale del parámetro `nivel2.interprete`


def _base(solicitud, nombre, version, estrategia):
    ident, ver = estrategia
    return {"intencion": solicitud["intencion"], "horizonte": solicitud["horizonte"],
            "corte": solicitud["corte"], "instrumento": solicitud["instrumento"]["simbolo"],
            "estrategia": {"id": ident, "version": ver}, "interprete": {"nombre": nombre, "version": version}}


def proyectar(c, account_id, solicitud, *, day, mode, interprete=None):
    estrategia = solicitud["estrategia"]
    config = settings.values(c)
    nombre = interprete or config.get("nivel2.interprete") or INTERPRETE_ACTIVO
    funcion, version = INTERPRETES[nombre]
    resultados = ejecutar_estrategia(estrategia, solicitud["corte"], solicitud["instrumento"], solicitud["datos"])
    ident, ver = label(estrategia)
    log.record_level1(c, account_id, resultados, day=day, mode=mode, cut=solicitud["corte"],
                      strategy=ident, strategy_version=ver)
    validas = [r for r in resultados if r["estado"] == "VALIDO"]
    insumos = {
        "usados": [{"tecnica": r["tecnica"], "marco": r["marco"]} for r in validas],
        "ausentes": [{"tecnica": r["tecnica"], "marco": r["marco"], "codigo": r["codigo"], "motivo": r["motivo"]}
                     for r in resultados if r["estado"] != "VALIDO"],
    }
    base = _base(solicitud, nombre, version, (ident, ver))
    try:
        salida = funcion({"intencion": solicitud["intencion"], "horizonte": solicitud["horizonte"],
                          "corte": solicitud["corte"], "instrumento": solicitud["instrumento"],
                          "ultimo": (solicitud["datos"] or {}).get("ultimo"), "tecnicas": validas,
                          "instrucciones": (estrategia.get("nivel_2") or {}).get("instrucciones_ollama"),
                          "reglas": [r.get("descripcion") for r in (estrategia.get("nivel_2") or {}).get("reglas") or []],
                          "datos": solicitud["datos"], "config": config})
        motivo = contrato.validar_salida(salida, solicitud)
        codigo = "SALIDA_INVALIDA"
    except Exception as e:  # el intérprete falló: es crítico, no se reutiliza una proyección anterior
        salida, motivo, codigo = None, f"{type(e).__name__}: {e}", "INTERPRETE_FALLO"
    if motivo:
        respuesta = {**base, "estado": "ERROR", "motivo": motivo, "insumos": insumos, "escenarios": []}
    else:
        respuesta = {**base, "estado": salida["estado"], "motivo": salida.get("motivo"),
                     "insumos": insumos, "escenarios": salida["escenarios"]}
        if salida.get("ollama"):
            respuesta["ollama"] = salida["ollama"]
    common = dict(day=day, mode=mode, level="2", component="nivel2", symbol=base["instrumento"],
                  cut=solicitud["corte"], strategy=ident, strategy_version=ver)
    rid = log.record(c, account_id, kind=log.RESULTADO, result=respuesta["estado"], reason=respuesta["motivo"],
                     detail={"intencion": base["intencion"], "horizonte": base["horizonte"],
                             "interprete": base["interprete"], "insumos": insumos,
                             "escenarios": respuesta["escenarios"], "ollama": respuesta.get("ollama")}, **common)
    respuesta["registro_id"] = rid
    if motivo:
        incidencia = log.record(c, account_id, kind=log.INCIDENCIA, result="ERROR", code=codigo, reason=motivo,
                                severity="CRITICA", origin_id=rid, detail={"intencion": base["intencion"]}, **common)
        respuesta["incidencia_id"] = incidencia
    return respuesta


__all__ = ["proyectar", "registrada"]
