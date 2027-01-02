"""Adaptadores exclusivamente visuales del Nivel 1. No intervienen en N2 ni N3."""
from datetime import datetime, timedelta

from .nivel1.ejecutor import ejecutar, parametros
from .nivel2.elder import oscilador_elegido
from .simulation_inputs import APERTURA, ZONA, datos_nivel1, indice_barra, minutos

ALTERNATIVAS = {"estocastico", "elder_ray", "williams_r", "indice_fuerza"}
# módulo: campos de salida de N1; unidades de precio en centavos.
PRECIOS = {
    "canal": {"media": "Canal · media", "abajo": "Canal · inferior", "arriba": "Canal · superior"},
    "barra_previa": {"gatillo": "Gatillo barra previa", "stop": "Stop barra previa"},
    "vwap": {"valor": "VWAP"},
    "cierre_anterior": {"valor": "Cierre anterior"},
    "rango_apertura": {"maximo": "Rango apertura · máximo", "minimo": "Rango apertura · mínimo"},
    "caida_dia": {"limite": "Caída del día · umbral"},
    "media_salida": {"nivel": "Media de salida"},
    "retroceso": {"minimo": "Último mínimo importante", "nivel": "Retroceso del 40 %"},
    "ruptura_semanas": {"maximo": "Máximo de cuatro semanas"},
}
OSC = {
    "estocastico": {"k": "%K", "d": "%D"},
    "elder_ray": {"bull_power": "Bull Power", "bear_power": "Bear Power"},
    "williams_r": {"valor": "Williams %R"},
    "indice_fuerza": {"valor": "Índice de fuerza", "ema_larga": "Fuerza · EMA larga"},
    "rsi": {"rsi": "RSI"},
    "macd": {"macd": "MACD", "macd_senal": "Señal", "histograma": "Histograma"},
    "accion_en_juego": {"volumen_relativo": "Volumen relativo"},
}
GENERICAS = {"tendencia", "soporte_resistencia", "patrones_precio", "medias_moviles", "confirmacion_volumen"}


def declaradas(estrategia, config):
    # Las vistas históricas conservan su oscilador guardado. Si el corte tiene
    # una selección N3, API la pasa aquí; si no, se dibuja la referencia estocástica.
    from .nivel3.decisor import estrategia_proyeccion
    elegida = config.get("elder.oscilador") or oscilador_elegido({
        "parametros": (estrategia_proyeccion(estrategia).get("configuracion") or {}).get("parametros")})
    return [{"id": t["id"], "module": t.get("modulo_ref") or t["id"], "frames": t.get("marcos") or [],
             "params": parametros(estrategia, t, config)}
            for t in (estrategia.get("nivel_1") or {}).get("tecnicas") or []
            if (estrategia.get("identificacion") or {}).get("id") != "elder" or t["id"] not in ALTERNATIVAS or t["id"] == elegida]


def _de_la_barra_fina(t, asset, stamp):
    """[(posición, resultado)] de la tercera pantalla de Elder con sus barras de 2 minutos (decisión 262). Lee solo lo cerrado a cada hora."""
    datos, n = datos_nivel1(asset, stamp), min(minutos(stamp) - APERTURA, len(asset["minutes"]["prices"]) - 1)
    for k in sorted({*range(0, n + 1, t["params"]["barra_min"]), n}):
        m = APERTURA + k
        corte = f"{stamp[:10]}T{m // 60:02d}:{m % 60:02d}:00{ZONA}"
        # antes de abrir (Simulación empieza a las 7:00) la lectura va al comienzo del gráfico, como en las demás técnicas
        yield max(0, k) / 5, ejecutar({"tecnica": t["module"], "parametros": t["params"], "datos": datos, "corte": corte,
                               "instrumento": {"simbolo": asset["symbol"]}}, "10min")


def hasta_barra(asset, i):
    n = i + 1
    a = {**{k: v for k, v in asset.items() if k not in ("last", "recent_lows")}, **{k: asset[k][:n] for k in ("prices", "volume", "volume_day", "lows", "highs", "average") if asset.get(k)},
         "missing": [j for j in asset.get("missing") or () if j < n]}
    if a.get("annual"):
        a["annual"] = [*a["annual"][:-1], a["prices"][-1]]
    return a


def preparar(estrategia, config, asset, stamp):
    tecnicas = declaradas(estrategia, config)
    overlays, oscillators, missing = [], [], []
    apertura = datetime.fromisoformat(stamp[:10] + " 10:30")
    ultimo = min(len(asset["prices"]) - 1, indice_barra(stamp))
    if ultimo < 0:
        return {"techniques": tecnicas, "overlays": [], "oscillators": [], "missing": ["Sin precios"]}
    datos = {}
    def entrada(i):
        if i not in datos:
            t = (apertura + timedelta(minutes=5*i)).strftime("%Y-%m-%d %H:%M")
            datos[i] = (datos_nivel1(hasta_barra(asset, i), t), t.replace(" ", "T") + ":00" + ZONA)
        return datos[i]
    for t in tecnicas:
        mod = t["module"]
        if mod in GENERICAS or mod not in {*PRECIOS, *OSC, "marea", "medias_intradia", "patron_abcd"}:
            continue
        for marco in t["frames"]:
            if marco not in ("5min", "10min", "60min", "1H", "1D"):
                continue
            paso = {"5min": 1, "10min": 2, "60min": 12, "1H": 12, "1D": 1}[marco]
            # Valores de marco diario: una lectura al corte, señalada como tal; no inventamos una serie intradía.
            indices = [ultimo] if marco == "1D" else sorted({*range(0, ultimo+1, paso), ultimo})
            series, osc, limites, motivo = {}, {}, [], None
            def punto(dest, nombre, i, valor):
                if isinstance(valor, dict):
                    valor = valor.get("valor")
                if isinstance(valor, (float, int)) and not isinstance(valor, bool):
                    dest.setdefault(nombre, []).append([i, valor])
            fina = mod == "barra_previa" and t["params"].get("barra_min") if asset.get("minutes") else None

            def lecturas(mod=mod, t=t, marco=marco, indices=indices):
                for i in indices:
                    if i not in (asset.get("missing") or []):
                        d, corte = entrada(i)
                        yield i, ejecutar({"tecnica": mod, "parametros": t["params"], "datos": d, "corte": corte,
                                           "instrumento": {"simbolo": asset["symbol"]}}, marco)
            for i, r in _de_la_barra_fina(t, asset, stamp) if fina else lecturas():
                x = r.get("resultado")
                if not x:
                    motivo = r.get("motivo")
                    continue
                for k, label in PRECIOS.get(mod, {}).items():
                    punto(series, label, i, x.get(k))
                for k, label in OSC.get(mod, {}).items():
                    punto(osc, label + (" (ARS)" if mod in ("macd", "elder_ray") else " (ARS × volumen)" if mod == "indice_fuerza" else ""), i, x[k]/100 if mod in ("macd", "elder_ray", "indice_fuerza") and isinstance(x.get(k), (int,float)) else x.get(k))
                if mod == "marea":
                    if x.get("indicador") == "macd":
                        punto(osc, "Marea · histograma MACD (ARS)", i, x["histograma"]/100 if x.get("histograma") is not None else None)
                    else:
                        punto(series, f"Marea · EMA{ x.get('periodo', 13) }", i, x.get("media"))
                if mod == "medias_intradia":
                    for m in x.get("medias") or []:
                        punto(series, f"{m.get('tipo')} {m.get('periodo')}", i, m.get("valor"))
                if mod == "patron_abcd" and i == ultimo:
                    for k in ("a", "b", "c"):
                        p = x.get(k) or {}
                        if p.get("t"):
                            punto(series, "Patrón ABCD", indice_barra(p["t"]), p.get("valor"))
                umbrales = x.get("umbrales") or x
                limites = [umbrales[k] for k in ("sobreventa", "sobrecompra") if isinstance(umbrales.get(k), (int, float))]
            if marco == "1D" and ultimo > 0:
                # Una referencia diaria conocida al corte se dibuja como nivel, no como una falsa serie.
                series = {label: [[0, pts[-1][1]], *pts] for label, pts in series.items()}
            overlays += [{"id": f"{t['id']}:{marco}:{label}", "label": f"{label} · {f'{fina}min' if fina else marco}", "points": pts} for label, pts in series.items()]
            if osc:
                oscillators.append({"id": f"{t['id']}:{marco}", "label": t["id"].replace("_", " ") + " · " + marco,
                                    "series": [{"label": label, "points": pts} for label, pts in osc.items()], "thresholds": limites})
            if not series and not osc:
                missing.append(f"{t['id']} · {marco}: {motivo or 'sin datos suficientes'}")
    return {"techniques": tecnicas, "overlays": overlays, "oscillators": oscillators, "missing": missing}
