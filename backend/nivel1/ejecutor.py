"""Ejecuta técnicas del nivel 1. Nunca lanza: devuelve VALIDO, OMITIDO (con motivo) o FALLIDO (con motivo)."""

import contextvars
import hashlib
import json
from contextlib import contextmanager

from .. import rapido, velas
from . import contrato as c
from .registro import TECNICAS

# Al recorrer la misma jornada con varias estrategias, el resultado de una técnica con los mismos precios y parámetros se calcula una
# sola vez (decisión 156/295). Una familia de consultas comparte una caché acotada; nunca es global.
RECORDADAS = contextvars.ContextVar("tecnicas_recordadas", default=None)


@contextmanager
def recordar():
    """Reutilizar resultados dentro de una evaluación; respetar la caché del comparador si ya existe."""
    if RECORDADAS.get() is not None:
        yield
        return
    token = RECORDADAS.set({})
    try:
        yield
    finally:
        RECORDADAS.reset(token)


def ejecutar(solicitud, marco):
    modulo = TECNICAS.get(solicitud.get("tecnica"))
    if modulo is None:
        return c.respuesta(solicitud, None, marco, c.OMITIDO, "Técnica no registrada en el catálogo.", codigo="TECNICA_NO_REGISTRADA")
    if marco not in modulo.MARCOS:
        return c.respuesta(solicitud, modulo.VERSION, marco, c.OMITIDO, f"La técnica no admite el marco {marco}.", codigo="MARCO_NO_ADMITIDO")
    try:
        resultado, cob = modulo.calcular(solicitud.get("parametros"), solicitud.get("datos"), solicitud["corte"], marco)
    except c.Omitida as e:
        return c.respuesta(solicitud, modulo.VERSION, marco, c.OMITIDO, e.motivo, e.cobertura, codigo=e.codigo)
    except Exception as e:  # el fallo de una técnica no detiene a las demás
        return c.respuesta(solicitud, modulo.VERSION, marco, c.FALLIDO, f"{type(e).__name__}: {e}", codigo="ERROR_INTERNO")
    return c.respuesta(solicitud, modulo.VERSION, marco, c.VALIDO, None, cob, resultado)


def parametros(estrategia, tecnica, config=None):
    """Parámetros de la técnica. Los generales de la estrategia con el prefijo de la técnica
    (`rsi_sobreventa` en `configuracion.parametros`) la completan; los propios de la técnica mandan.
    Por encima de todo, lo que el dueño ajustó en Parámetros › Técnicas (`tecnica.<id>.<parametro>`, decisión 113)."""
    ident = tecnica.get("id") or tecnica.get("modulo_ref") or ""
    generales = ((estrategia.get("configuracion") or {}).get("parametros")) or {}
    prefijo = f"{ident}_"
    base = {k[len(prefijo):]: v for k, v in generales.items() if ident and k.startswith(prefijo)}
    ajustes = {}
    if config and ident:
        marca = f"tecnica.{ident}."
        ajustes = {k[len(marca):]: v for k, v in config.items() if k.startswith(marca) and v is not None}
    # parámetros que una técnica toma de otra (decisión 115), por ejemplo la ventana de la tendencia
    modulo = TECNICAS.get(tecnica.get("modulo_ref") or ident)
    compartidos = {}
    for nombre, (otra, clave) in (getattr(modulo, "COMPARTIDOS", None) or {}).items():
        valor = (config or {}).get(f"tecnica.{otra}.{clave}")
        if valor is not None:
            compartidos[nombre] = valor
    propia = velas.del_autor(estrategia) if getattr(modulo, "BARRA_DEL_AUTOR", False) else None
    fina = {"barra_min": propia} if propia else {}
    return {**base, **(tecnica.get("parametros") or {}), **compartidos, **ajustes, **fina}


def ejecutar_estrategia(estrategia, corte, instrumento, datos, config=None):
    """Corre las técnicas que declara el bloque `nivel_1.tecnicas` de la estrategia, una vez por marco."""
    salida = []
    hechas = RECORDADAS.get()
    config = {k: v for k, v in (config or {}).items() if k.startswith("tecnica.")}  # lo único que miran los parámetros de una técnica
    # Dos lecturas del mismo símbolo y corte pueden traer revisiones de precios/volumen.
    # Una huella por solicitud (no por técnica): solo reutilizar datos idénticos.
    huella = (hashlib.sha256(rapido.huella(datos)).digest()
              if hechas is not None else None)
    for t in (estrategia.get("nivel_1") or {}).get("tecnicas") or []:
        for marco in t.get("marcos") or []:
            solicitud = {
                "tecnica": t.get("modulo_ref") or t.get("id"),
                "parametros": parametros(estrategia, t, config),
                "corte": corte,
                "instrumento": instrumento,
                "datos": datos,
            }
            if hechas is None:
                salida.append(ejecutar(solicitud, marco))
                continue
            clave = (corte, instrumento["simbolo"], instrumento.get("moneda"), huella,
                     solicitud["tecnica"], marco, json.dumps(solicitud["parametros"], sort_keys=True, default=str))
            if clave not in hechas:
                hechas[clave] = ejecutar(solicitud, marco)
            salida.append(hechas[clave])
    return salida
