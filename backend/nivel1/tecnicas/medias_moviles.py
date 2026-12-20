"""Medias móviles simples sobre cierres diarios (Murphy, M:9). Parámetro: periodos (sin valor por defecto)."""

from statistics import mean

from ..contrato import Omitida, cobertura, serie

NOMBRE, VERSION, MARCOS = "medias_moviles", "1", ("1D",)


def calcular(parametros, datos, corte, marco):
    periodos = (parametros or {}).get("periodos")
    if (
        not isinstance(periodos, list)
        or not periodos
        or not all(isinstance(p, int) and not isinstance(p, bool) and p > 0 for p in periodos)
    ):
        raise Omitida(
            "Falta el parámetro 'periodos' o no es una lista de enteros positivos.", codigo="PARAMETRO_AUSENTE"
        )
    barras = serie(datos, marco, corte)
    cob = cobertura(marco, max(periodos), barras)
    if len(barras) < max(periodos):
        raise Omitida(
            f"Hacen falta {max(periodos)} cierres diarios y hay {len(barras)}.",
            cob,
            "COBERTURA_INSUFICIENTE",
        )
    precio = ((datos or {}).get("ultimo") or {}).get("precio")
    if precio is None:
        raise Omitida("No hay último valor de la acción.", cob, "ULTIMO_AUSENTE")
    cierres = [b["c"] for b in barras]
    medias = [{"periodo": p, "valor": round(mean(cierres[-p:]))} for p in sorted(set(periodos))]
    posicion = []
    for m in medias:
        rel = "ARRIBA" if precio > m["valor"] else "ABAJO" if precio < m["valor"] else "IGUAL"
        posicion.append(
            {"periodo": m["periodo"], "relacion": rel, "distancia_pct": round(100 * (precio / m["valor"] - 1), 2)}
        )
    orden = None
    if len(medias) > 1:
        corta, larga = medias[0]["valor"], medias[-1]["valor"]
        orden = "CORTA_SOBRE_LARGA" if corta > larga else "CORTA_BAJO_LARGA" if corta < larga else "IGUALES"
    return {"ultimo": precio, "medias": medias, "posicion": posicion, "orden": orden}, cob
