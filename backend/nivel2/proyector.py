"""Nivel 2: pide las técnicas al nivel 1, las interpreta y devuelve la proyección (nunca lanza).

Con Ollama cada interpretación tarda decenas de segundos. Para no tener la base bloqueada mientras tanto
(decisión 77), el motor puede calcularlas antes con `calcular` y dejarlas en `PRECALCULADAS`; `proyectar`
usa la precalculada si coincide instrumento, intención, corte y estrategia efectiva; si no, interpreta en el momento."""

import contextvars
import json

from .. import central_log as log
from .. import settings, velas
from ..nivel1.ejecutor import ejecutar_estrategia
from ..nivel1.registro import registrada
from ..strategies import label
from . import contrato
from .interprete import INTERPRETES

INTERPRETE_ACTIVO = "mecanico"  # valor por defecto; el vigente sale del parámetro `nivel2.interprete`


def _base(solicitud, nombre, version, estrategia):
    ident, ver = estrategia
    return {"intencion": solicitud["intencion"], "horizonte": solicitud["horizonte"],
            "corte": solicitud["corte"], "instrumento": solicitud["instrumento"]["simbolo"],
            "estrategia": {"id": ident, "version": ver}, "interprete": {"nombre": nombre, "version": version}}


PRECALCULADAS = contextvars.ContextVar("proyecciones_precalculadas", default=None)


def clave(solicitud):
    otro = solicitud.get("otro_autor")  # decisión 269: la venta de un lote que cuida un autor que no es el vigente
    estrategia = solicitud["estrategia"]
    # El mismo autor/version puede tener cuatro configuraciones de la onda. La
    # configuración efectiva forma parte de la identidad sin cambiar el contrato.
    parametros = (estrategia.get("configuracion") or {}).get("parametros") or {}
    return (solicitud["instrumento"]["simbolo"], solicitud["intencion"], solicitud["corte"],
            solicitud["horizonte"], *label(estrategia), json.dumps(parametros, sort_keys=True, default=str)) + (
                (("autor", otro),) if otro else ())


def calcular(solicitud, config, nombre=None, *, _resultados=None):
    """Interpreta sin tocar la base. Devuelve (salida, motivo del rechazo o None, código)."""
    estrategia = solicitud["estrategia"]
    funcion, _ = INTERPRETES[nombre or config.get("nivel2.interprete") or INTERPRETE_ACTIVO]
    resultados = (_resultados if _resultados is not None else
                  ejecutar_estrategia(estrategia, solicitud["corte"], solicitud["instrumento"], solicitud["datos"], config))
    validas = [r for r in resultados if r["estado"] == "VALIDO"]
    instrucciones = list((estrategia.get("nivel_2") or {}).get("instrucciones_ollama") or [])
    if (estrategia.get("nivel_2") or {}).get("modulo_mecanico") == "elder":
        from .elder import oscilador_elegido
        elegido = oscilador_elegido({"config": config, "parametros": (estrategia.get("configuracion") or {}).get("parametros")})
        instrucciones.append(f"Oscilador elegido en esta ejecución: {elegido}. Usar solo este para la segunda pantalla; "
                             "si no hay resultado válido, no sustituirlo por otra técnica ni afirmar que hay señal de compra.")
    try:
        salida = funcion({"intencion": solicitud["intencion"], "horizonte": solicitud["horizonte"],
                          "corte": solicitud["corte"], "instrumento": solicitud["instrumento"],
                          "ultimo": (solicitud["datos"] or {}).get("ultimo"), "tecnicas": validas,
                          "instrucciones": instrucciones,
                          "reglas": [r.get("descripcion") for r in (estrategia.get("nivel_2") or {}).get("reglas") or []],
                          "parametros": (estrategia.get("configuracion") or {}).get("parametros") or {},
                          "modulo": (estrategia.get("nivel_2") or {}).get("modulo_mecanico"),
                          "datos": solicitud["datos"], "config": config, "barra_min": velas.del_autor(estrategia),
                          "noticias": solicitud.get("noticias")})
        motivo = contrato.validar_salida(salida, solicitud)
        # Con precálculo, conservar precisamente los resultados entregados al intérprete,
        # no los que se puedan recalcular más tarde. No cambia su respuesta pública.
        salida = {**(salida if isinstance(salida, dict) else {}), "_evidencia_original": resultados}
        return salida, motivo, "SALIDA_INVALIDA"
    except Exception as e:  # el intérprete falló: es crítico, no se reutiliza una proyección anterior
        return {"_evidencia_original": resultados}, f"{type(e).__name__}: {e}", "INTERPRETE_FALLO"


def proyectar(c, account_id, solicitud, *, day, mode, interprete=None, evidencia_registrada=None):
    estrategia = solicitud["estrategia"]
    config = settings.values(c, account_id)
    nombre = interprete or config.get("nivel2.interprete") or INTERPRETE_ACTIVO
    _, version = INTERPRETES[nombre]
    previa = (PRECALCULADAS.get() or {}).get(clave(solicitud)) if not interprete else None
    if previa:
        salida, motivo, codigo = previa
        resultados = (salida or {}).get("_evidencia_original")
        # No recalcular la evidencia para registrar un precálculo. Un precálculo
        # sin evidencia (p. ej. de una prueba) no se atribuye a lecturas nuevas.
        resultados = resultados if resultados is not None else []
    else:
        resultados = ejecutar_estrategia(estrategia, solicitud["corte"], solicitud["instrumento"], solicitud["datos"], config)
        salida, motivo, codigo = calcular(solicitud, config, nombre, _resultados=resultados)
    ident, ver = label(estrategia)
    # Una familia N3 de solicitudes Elder comparte el cálculo y el log N1.
    # Si un precálculo trae evidencia distinta, también se registra.
    if evidencia_registrada is None or resultados not in evidencia_registrada:
        log.record_level1(c, account_id, resultados, day=day, mode=mode, cut=solicitud["corte"],
                          strategy=ident, strategy_version=ver)
        if evidencia_registrada is not None:
            evidencia_registrada.append(resultados)
    validas = [r for r in resultados if r["estado"] == "VALIDO"]
    insumos = {
        "usados": [{"tecnica": r["tecnica"], "marco": r["marco"]} for r in validas],
        "ausentes": [{"tecnica": r["tecnica"], "marco": r["marco"], "codigo": r["codigo"], "motivo": r["motivo"]}
                     for r in resultados if r["estado"] != "VALIDO"],
    }
    base = _base(solicitud, nombre, version, (ident, ver))
    if solicitud.get("noticias_ref"):
        base["noticias"] = solicitud["noticias_ref"]
    if not motivo and (estrategia.get("nivel_2") or {}).get("modulo_mecanico") == "elder":
        principal = next((e for e in salida["escenarios"] if e.get("principal")), None)
        # Solo lo evaluado en pantallas para decidir se registra como usado;
        # el pronóstico y alternativas quedan diferenciados. Si no hay escenario
        # no se atribuyen decisiones a resultados disponibles.
        insumos["usados"] = (principal or {}).get("referencias_evidencia", [])
        insumos["proyeccion"] = (principal or {}).get("referencias_proyeccion", [])
        claves = {(t["tecnica"], t["marco"]) for t in insumos["usados"] + insumos["proyeccion"]}
        insumos["informativos"] = [{"tecnica": r["tecnica"], "marco": r["marco"]} for r in validas
                                   if (r["tecnica"], r["marco"]) not in claves]
    if motivo:
        respuesta = {**base, "estado": "ERROR", "motivo": motivo, "insumos": insumos, "escenarios": []}
    else:
        respuesta = {**base, "estado": salida["estado"], "motivo": salida.get("motivo"),
                     "insumos": insumos, "escenarios": salida["escenarios"]}
        if salida.get("ollama"):
            respuesta["ollama"] = salida["ollama"]
        if nombre == "mecanico" and (estrategia.get("nivel_2") or {}).get("modulo_mecanico") == "aziz" and "rango_informativo" in salida:
            respuesta["rango_informativo"] = salida["rango_informativo"]
    common = dict(day=day, mode=mode, level="2", component="nivel2", symbol=base["instrumento"],
                  cut=solicitud["corte"], strategy=ident, strategy_version=ver)
    seleccion = (estrategia.get("configuracion") or {}).get("parametros") or {}
    rid = log.record(c, account_id, kind=log.RESULTADO, result=respuesta["estado"], reason=respuesta["motivo"],
                     detail={"intencion": base["intencion"], "horizonte": base["horizonte"],
                             "interprete": base["interprete"], "insumos": insumos,
                             "escenarios": respuesta["escenarios"], "ollama": respuesta.get("ollama"),
                             "noticias": base.get("noticias"),
                             **({"oscilador_principal": seleccion.get("oscilador_principal")}
                                if (estrategia.get("nivel_2") or {}).get("modulo_mecanico") == "elder" else {}),
                             **({"rango_informativo": respuesta["rango_informativo"]}
                                if "rango_informativo" in respuesta else {})}, **common)
    respuesta["registro_id"] = rid
    if not motivo and isinstance(salida, dict) and not log.EN_SILENCIO.get():
        respuesta["_evidencia_original"] = salida.get("_evidencia_original")
    if motivo:
        incidencia = log.record(c, account_id, kind=log.INCIDENCIA, result="ERROR", code=codigo, reason=motivo,
                                severity="CRITICA", origin_id=rid, detail={"intencion": base["intencion"]}, **common)
        respuesta["incidencia_id"] = incidencia
    return respuesta


__all__ = ["proyectar", "registrada"]
