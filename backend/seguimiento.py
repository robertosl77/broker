"""Seguimiento de las proyecciones del nivel 2 (decisión 121, pedido del titular 21/12/2026).

En cada corte se guarda, por empresa, el recorrido que previó el nivel 2 para la HORA SIGUIENTE (cualquier motor:
mecánico, Ollama o Gemini), con los motivos que dio. A medida que pasan las barras se compara con lo que hizo el
precio: error medio y si acertó la dirección. Se ve en el gráfico de la empresa (línea punteada desde el corte) y
en el recuadro del corte; el resumen por empresa sirve para calibrar.

La proyección es una por empresa y corte, igual con cualquier estrategia (decisión 141, `general`). Con IA es la que devolvió en
el corte; ahí, qué recorrido se toma: el de la intención COMPRA si trae al menos un punto después del corte (es el más completo:
mínimo y salida), si no el de VENTA. Entre dos puntos del recorrido el precio se interpola en línea recta; después
del último, se mantiene."""

from datetime import datetime, timedelta

from .simulation_inputs import APERTURA, CIERRE

HORIZONTE_MIN = 60  # el titular: «preferentemente la siguiente hora»
PASO_MIN = 5
APERTURA_MIN = APERTURA
CIERRE_MIN = CIERRE


def _minutos(hora):
    t = datetime.fromisoformat(hora)
    return t.hour * 60 + t.minute + t.second / 60


def tramo(recorrido, corte, minutos=HORIZONTE_MIN):
    """Precios previstos cada 5 minutos desde el corte hasta `minutos` después (sin pasar del cierre)."""
    puntos = sorted(((_minutos(p["hora"]), p["precio"]) for p in recorrido or []
                     if isinstance(p, dict) and isinstance(p.get("precio"), (int, float)) and p.get("hora")),
                    key=lambda p: p[0])
    inicio = _minutos(corte)
    if len(puntos) < 2 or puntos[-1][0] <= inicio:
        return []
    fin = min(inicio + minutos, CIERRE_MIN)
    # el primer punto es el corte; los siguientes caen en la grilla de barras de 5 minutos (un corte fuera de la
    # grilla, por ejemplo 10:59 al iniciar una rueda, no corre toda la línea)
    tiempos = [inicio] + [m for m in range(int(inicio) // PASO_MIN * PASO_MIN + PASO_MIN, int(fin) + 1, PASO_MIN)]
    salida = []
    for t in tiempos:
        antes = [p for p in puntos if p[0] <= t]
        despues = [p for p in puntos if p[0] > t]
        if not antes:
            precio = puntos[0][1]
        elif not despues:
            precio = antes[-1][1]
        else:
            (t0, p0), (t1, p1) = antes[-1], despues[0]
            precio = p0 + (p1 - p0) * (t - t0) / (t1 - t0)
        hora = (datetime(2000, 1, 1) + timedelta(minutes=round(t))).strftime("%H:%M")
        salida.append({"hora": hora, "precio": round(precio)})
    return salida


def del_corte(decisiones, stamp):
    """Una proyección por empresa para este corte (ver criterio arriba)."""
    por_simbolo = {}
    for d in decisiones:
        if not d.get("recorrido") or not d.get("corte"):
            continue
        puntos = tramo(d["recorrido"], d["corte"])
        if len(puntos) < 2:
            continue
        previa = por_simbolo.get(d["symbol"])
        if previa is None or (previa["intencion"] != "COMPRA" and d["intencion"] == "COMPRA"):
            por_simbolo[d["symbol"]] = {"stamp": stamp[11:16], "symbol": d["symbol"], "intencion": d["intencion"],
                                        "interprete": d.get("interprete"), "direccion": d.get("direccion"),
                                        "puntos": puntos, "motivos": d.get("motivos") or d.get("fundamentos") or [],
                                        "evaluacion": None}
    return list(por_simbolo.values())


def general(salida, simbolo, intencion, corte, stamp, referencia=False):
    """La proyección que no depende de la estrategia (decisión 141), o None si `salida` no trae un recorrido. `referencia`: completa
    un corte en que la IA no dejó el suyo; se ve, pero no cuenta para medirla."""
    e = next((x for x in salida.get("escenarios") or [] if x.get("principal")), None)
    puntos = tramo(e["recorrido_temporal"], corte) if e else []
    if len(puntos) < 2:
        return None
    return {"stamp": stamp[11:16], "symbol": simbolo, "intencion": intencion, "interprete": "mecanico", "direccion": e["direccion"],
            "puntos": puntos, "objetivo": e["objetivo_precio"], "general": True, "referencia": referencia, "evaluacion": None, "motivos": e["fundamentos"]}


def _indice(hora):
    return (int(hora[:2]) * 60 + int(hora[3:5]) - APERTURA_MIN) // PASO_MIN


def evaluar(proyeccion, precios):
    """Compara la proyección con las barras reales que ya existen (`precios`: cierres de 5 min desde 10:30)."""
    puntos = proyeccion["puntos"]
    pares = [(p, precios[i]) for p in puntos[1:] if 0 <= (i := _indice(p["hora"])) < len(precios) and precios[i]]
    if not pares:
        return None
    errores = [abs(p["precio"] - real) / real * 100 for p, real in pares]
    completa = len(pares) == len(puntos) - 1
    inicio = puntos[0]["precio"]
    previsto, real = puntos[-1]["precio"] - inicio, pares[-1][1] - inicio
    signo = (lambda n: (n > 0) - (n < 0))
    return {"evaluados": len(pares), "total": len(puntos) - 1, "hasta": pares[-1][0]["hora"], "completa": completa,
            "error_medio_pct": round(sum(errores) / len(errores), 2),
            "direccion_acertada": (signo(previsto) == signo(real)) if completa else None}


def actualizar(proyecciones, assets):
    """Vuelve a evaluar las proyecciones del día con las barras disponibles. Devuelve (proyecciones, resumen)."""
    precios = {a["symbol"]: a.get("prices") or [] for a in assets}
    for p in proyecciones:
        if not (p.get("evaluacion") or {}).get("completa"):
            p["evaluacion"] = evaluar(p, precios.get(p["symbol"], []))
    resumen = {}
    for simbolo in {p["symbol"] for p in proyecciones}:
        hechas = [p["evaluacion"] for p in proyecciones if p["symbol"] == simbolo and (p.get("evaluacion") or {}).get("completa")]
        if hechas:
            resumen[simbolo] = {"evaluadas": len(hechas),
                                "error_medio_pct": round(sum(e["error_medio_pct"] for e in hechas) / len(hechas), 2),
                                "direccion_pct": round(100 * sum(1 for e in hechas if e["direccion_acertada"]) / len(hechas))}
    return proyecciones, resumen
