"""Seguimiento de las proyecciones del nivel 2 (decisión 121, pedido del titular 21/12/2026).

En cada corte se guarda, por empresa, el recorrido que previó el nivel 2 para la HORA SIGUIENTE (cualquier motor:
mecánico, Ollama, Ollama express o Gemini), con los motivos que dio. A medida que pasan las barras se compara con lo que hizo el
precio: error medio y si acertó la dirección. Se ve en el gráfico de la empresa (línea punteada desde el corte) y
en el recuadro del corte; el resumen por empresa sirve para calibrar.

La proyección la calcula el nivel 2 con las reglas del autor (decisión 153): cada autor llega a sus propios valores. Se toma
su recorrido de COMPRA (baja al mínimo y después sube) y, si no lo hay, el de VENTA (hasta el máximo). Lo que un autor no calcula
queda vacío con el motivo: no se completa con otro. Entre dos puntos del recorrido el precio se interpola en línea recta; después
del último, se mantiene.

Con las reglas de Murphy y de Elder el mínimo y el máximo se limitan a lo alcanzable y no hay recorrido (decisión 183): `limitar`. El mínimo y
el máximo de todos los autores se comparan con los de lo que queda de la rueda: `medir_extremos`."""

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


def _futuros(recorrido, corte):
    """Los puntos previstos después del corte, en orden."""
    return sorted((p for p in recorrido or [] if isinstance(p, dict) and isinstance(p.get("precio"), (int, float)) and p.get("hora")
                   and _minutos(p["hora"]) > _minutos(corte)), key=lambda p: _minutos(p["hora"]))


def _punto(p):
    m = min(round(_minutos(p["hora"])), CIERRE_MIN)
    return {"hora": f"{m // 60:02d}:{m % 60:02d}", "precio": round(p["precio"])}


def proyeccion(simbolo, autor, corte, stamp, compra, venta, interprete="mecanico", referencia=False):
    """Lo que prevé el nivel 2 con las reglas de `autor`. `compra` y `venta`: {recorrido, direccion, motivos, falta} o None.

    `linea` es el recorrido entero, con el mínimo y el máximo; `puntos`, la hora siguiente, que es la que se mide. `referencia`:
    completa un corte en que la IA no dejó el suyo; se ve, pero no cuenta para medirla."""
    compra, venta = compra or {}, venta or {}
    de_compra, de_venta = _futuros(compra.get("recorrido"), corte), _futuros(venta.get("recorrido"), corte)
    usada = compra if de_compra else venta
    minimo = min(de_compra, key=lambda p: p["precio"], default=None)
    despues = [p for p in de_compra if minimo and _minutos(p["hora"]) > _minutos(minimo["hora"])]
    maximo = max(despues or de_venta, key=lambda p: p["precio"], default=None)
    if interprete == "ollama_express" and de_compra:
        # decisión 155: da un solo recorrido, que también puede subir primero o solo bajar. El mínimo y el máximo son los de todo
        # el recorrido, contando el precio del corte, así que siempre están los dos
        todos = [p for p in compra["recorrido"] if isinstance(p.get("precio"), (int, float))]
        minimo, maximo = min(todos, key=lambda p: p["precio"]), max(todos, key=lambda p: p["precio"])
    falta = compra.get("falta") if minimo is None or maximo is None else None
    if maximo is None and minimo is None:
        falta = falta or venta.get("falta")
    puntos = tramo(usada.get("recorrido"), corte)
    linea = [_punto(p) for p in sorted((p for p in usada.get("recorrido") or [] if p.get("hora")), key=lambda p: _minutos(p["hora"]))
             if isinstance(p.get("precio"), (int, float))] if puntos else []
    return {"stamp": stamp[11:16], "symbol": simbolo, "autor": autor, "intencion": "COMPRA" if de_compra else "VENTA", "interprete": interprete,
            "direccion": usada.get("direccion"), "puntos": puntos, "linea": linea, "minimo": _punto(minimo) if minimo else None,
            "maximo": _punto(maximo) if maximo else None, "falta": falta, "referencia": referencia,
            "motivos": usada.get("motivos") or [], "evaluacion": None}


def limitar(p, alcance, corte, ultimo):
    """La misma proyección con el mínimo y el máximo limitados a `alcance` (piso, techo), sin recorrido: no se sabe cuál llega primero
    (decisión 183). En `anterior` queda lo que se mostraba antes, para comparar los dos cálculos sobre la misma rueda."""
    if not alcance:
        return p
    from .nivel2.python import pesos
    from .simulation_inputs import CIERRE_DEL_DIA
    piso, techo = alcance
    fin = CIERRE_DEL_DIA.get()
    cierre = f"{fin // 60:02d}:{fin % 60:02d}"
    de_abajo, de_arriba = (("la línea de abajo del canal", "la línea de arriba del canal") if p.get("autor") == "elder"
                           else ("el soporte más cercano", "la resistencia más cercana"))

    def lado(nombre, nivel, llega, borde, cual):
        """(punto, motivo). Sin un nivel de ese lado no se inventa un precio (PR3): sigue vacío."""
        if not nivel:
            return None, None
        precio = nivel["precio"] if llega(nivel["precio"]) else borde
        por = f"{cual}, al alcance antes del cierre" if precio == nivel["precio"] else (
            f"lo que el precio suele recorrer hasta el cierre. {cual[0].upper() + cual[1:]}, {pesos(nivel['precio'])}, queda más lejos")
        return {"hora": cierre, "precio": precio}, f"{nombre} previsto {pesos(precio)}: {por}."
    minimo, de_minimo = lado("Mínimo", p["minimo"], lambda x: x >= piso, piso, de_abajo)
    maximo, de_maximo = lado("Máximo", p["maximo"], lambda x: x <= techo, techo, de_arriba)
    # esos motivos del motor describen el soporte y la resistencia como si fueran el recorrido del día
    resto = [m for m in p["motivos"] if not m.startswith(("Mínimo previsto", "Máximo previsto", "Después del mínimo"))]
    return {**p, "rango": True, "puntos": [], "linea": [{"hora": corte[11:16], "precio": ultimo}] if minimo or maximo else [],
            "minimo": minimo, "maximo": maximo, "motivos": [m for m in (de_minimo, de_maximo) if m] + resto,
            "anterior": {"minimo": p["minimo"], "maximo": p["maximo"]}}


def limitar_elder(p, rango, corte, ultimo):
    """Usa el alcance calculado en N2, no recalcula ni cambia la decisión.
    Mantiene el canal legado y el alcance simétrico anterior como comparadores.
    """
    sin_sesgo = rango["simetrico"]
    simetrico = limitar(p, (sin_sesgo["piso_alcance"], sin_sesgo["techo_alcance"]), corte, ultimo)
    nuevo = limitar(p, (rango["piso_alcance"], rango["techo_alcance"]), corte, ultimo)
    nuevo["simetrico"] = {k: simetrico[k] for k in ("minimo", "maximo")}
    nuevo["ajuste_direccional"] = {k: rango[k] for k in ("sesgo", "motivo", "fuente")}
    nuevo["motivos"].append(f"Alcance direccional {rango['sesgo']:+.0%}: {rango['motivo']}; base {rango['fuente']}.")
    return nuevo



def rango_aziz(p, info, corte, ultimo):
    """Muestra el alcance de N2, NO sus metas/horario. Guarda los extremos legados como comparador."""
    from .nivel2.python import pesos
    from .simulation_inputs import CIERRE_DEL_DIA
    nuevo = {**p, "rango": True, "puntos": [], "linea": [], "minimo": None, "maximo": None,
             "anterior": {k: p[k] for k in ("minimo", "maximo")},
             "rango_informativo": info, "falta_operativa": p.get("falta")}
    if info["estado"] != "COMPLETO":
        return {**nuevo, "falta": info["motivo"]}
    fin = CIERRE_DEL_DIA.get()
    cierre = f"{fin // 60:02d}:{fin % 60:02d}"
    motivos = [f"Rango informativo hasta el cierre ({info['fuente']}), no es una meta de Aziz."]
    for lado, ref, extremo in (("Mínimo", "soporte_referencia", "minimo"), ("Máximo", "resistencia_referencia", "maximo")):
        referencia = info[ref]
        texto = ("sin referencia técnica de ese lado" if referencia is None else
                 f"referencia {pesos(referencia)}" + (", fuera del alcance" if referencia != info[extremo] else ", al alcance"))
        motivos.append(f"{lado} previsto {pesos(info[extremo])}: {texto}.")
        nuevo[extremo] = {"hora": cierre, "precio": info[extremo]}
    if p.get("falta"):
        motivos.append("Evidencia operativa ausente: " + p["falta"])
    return {**nuevo, "linea": [{"hora": corte[11:16], "precio": ultimo}], "falta": None, "motivos": motivos + p["motivos"]}

def _desde_cada_barra(a):
    """[(mínimo, máximo, cuántas)] de lo que hubo desde cada barra hasta ahora. Se calcula una vez por empresa y corte (decisión 310)."""
    precios, bajos, altos = a.get("prices") or [], a.get("lows") or [], a.get("highs") or []
    salida, minimo, maximo, n = [None] * (len(precios) + 1), None, None, 0
    for i in range(len(precios) - 1, -1, -1):
        if precios[i]:
            bajo, alto = (bajos[i] if i < len(bajos) else None) or precios[i], (altos[i] if i < len(altos) else None) or precios[i]
            minimo, maximo, n = bajo if n == 0 else min(minimo, bajo), alto if n == 0 else max(maximo, alto), n + 1
        salida[i] = (minimo, maximo, n) if n else None
    return salida


def medir_extremos(p, a, desde=None):
    """Cuánto se alejaron el mínimo y el máximo previstos de los que hubo desde el corte hasta ahora (decisión 183). Es provisorio
    hasta el cierre. Usa el mínimo y el máximo de cada barra; una barra sin dato no cuenta."""
    k, precios = _indice(p["stamp"]), a.get("prices") or []
    desde = _desde_cada_barra(a) if desde is None else desde
    hubo = desde[max(0, k + 1)] if k + 1 < len(desde) else None
    if not hubo:
        return None
    real, barras = {"minimo": hubo[0], "maximo": hubo[1]}, hubo[2]

    def error(q):
        return {f"{x}_pct": round(abs(q[x]["precio"] - real[x]) / real[x] * 100, 2) if q.get(x) else None for x in real}
    return {**error(p), "real_minimo": real["minimo"], "real_maximo": real["maximo"], "barras": barras,
            "completa": len(precios) > (CIERRE_MIN - APERTURA_MIN) // PASO_MIN,
            **({"anterior": error(p["anterior"])} if p.get("anterior") else {}),
            **({"simetrico": error(p["simetrico"])} if p.get("simetrico") else {})}


def medidas(proyecciones):
    """Las que ya se pueden medir: pasó al menos una hora desde el corte, o cerró la rueda."""
    return [p["extremos"] for p in proyecciones if (e := p.get("extremos")) and (e["completa"] or e["barras"] >= HORIZONTE_MIN // PASO_MIN)]


def del_corte(decisiones, stamp, autor=None):
    """La proyección de cada empresa a partir de lo que devolvió el motor para decidir (Ollama o Gemini)."""
    por_simbolo = {}
    for d in decisiones:
        if d.get("recorrido") and d.get("corte") and len(tramo(d["recorrido"], d["corte"])) > 1:
            por_simbolo.setdefault(d["symbol"], {})[d["intencion"]] = d
    salida = []
    for simbolo, ds in por_simbolo.items():
        una = next(iter(ds.values()))
        partes = {i: {"recorrido": d["recorrido"], "direccion": d.get("direccion"), "motivos": d.get("motivos") or d.get("fundamentos")}
                  for i, d in ds.items()}
        salida.append(proyeccion(simbolo, autor, una["corte"], stamp, partes.get("COMPRA"), partes.get("VENTA"), una.get("interprete")))
    return salida


def _indice(hora):
    return (int(hora[:2]) * 60 + int(hora[3:5]) - APERTURA_MIN) // PASO_MIN


def evaluar(proyeccion, precios):
    """Compara la proyección con las barras reales que ya existen (`precios`: cierres de 5 min desde 10:30)."""
    puntos = proyeccion["puntos"]
    if not puntos:  # decisión 183: sin recorrido no hay hora siguiente que comparar; se mide con `medir_extremos`
        return None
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


def actualizar(proyecciones, assets, autor=None):
    """Vuelve a evaluar las proyecciones del día con las barras disponibles. Devuelve (proyecciones, resumen); el resumen
    cuenta solo las de `autor`: el acierto de cada uno se mide por separado."""
    activos = {a["symbol"]: a for a in assets}
    precios = {s: a.get("prices") or [] for s, a in activos.items()}
    desde = {s: _desde_cada_barra(a) for s, a in activos.items()}
    for p in proyecciones:
        if p["symbol"] in activos and (p.get("minimo") or p.get("maximo")) and not (p.get("extremos") or {}).get("completa"):
            p["extremos"] = medir_extremos(p, activos[p["symbol"]], desde[p["symbol"]])
        if not (p.get("evaluacion") or {}).get("completa"):
            p["evaluacion"] = evaluar(p, precios.get(p["symbol"], []))
    resumen = {}
    for simbolo in {p["symbol"] for p in proyecciones}:
        hechas = [p["evaluacion"] for p in proyecciones if p["symbol"] == simbolo and p.get("autor") == autor
                  and not p.get("referencia") and (p.get("evaluacion") or {}).get("completa")]
        if hechas:
            resumen[simbolo] = {"evaluadas": len(hechas),
                                "error_medio_pct": round(sum(e["error_medio_pct"] for e in hechas) / len(hechas), 2),
                                "direccion_pct": round(100 * sum(1 for e in hechas if e["direccion_acertada"]) / len(hechas))}
    return proyecciones, resumen
