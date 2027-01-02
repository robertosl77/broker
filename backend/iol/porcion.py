"""«Copiar»: la jornada según una estrategia, en texto, para pegarla en un chat: de una empresa (decisión 176) o de todas (decisión 188).

Tiene que alcanzar para explicar por qué Broker decidió lo que decidió, sin pedir nada más: por eso lleva también las reglas de la
estrategia, con su cita del libro, y lo que dio cada técnica (decisión 182), y la configuración que rigió en cada corte (decisión 247). Sale de los mismos datos que «Descargar jornada» (`repaso.archivo`) y deja afuera lo mismo: saldo, tenencias, operaciones de IOL y datos
de la cuenta. Es texto y no JSON porque pesa menos y se lee sin explicación. Los importes van en pesos."""

import re

import sqlalchemy as sa

from .. import config_corte, news_free, periodos, settings, strategies, tecnica
from ..nivel1.ejecutor import ejecutar_estrategia
from ..simulation import en_dias_reales
from ..simulation_inputs import APERTURA, HORA_CIERRE, ZONA, datos_nivel1, indice_barra
from ..store import sim_cuts
from . import comparadas, por_tecnica
from .repaso import ordenes_sin_iol, sin_montos

CIERRES = 60  # ruedas anteriores: alcanza para las medias de 20 y 50 días sin llevar el año entero


def _hora(barra):
    m = APERTURA + barra * 5
    return f"{m // 60:02d}:{m % 60:02d}"


def _numero(x):
    return f"{x:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".").removesuffix(",00")


def _precio(centavos):
    return "s/d" if centavos is None else _numero(centavos / 100)


def _barras(a):
    """Una línea por barra de 5 minutos: precio, mínimo y máximo tocados y acciones operadas."""
    faltan, minimos, maximos, volumen = set(a.get("missing") or ()), a.get("lows") or [], a.get("highs") or [], a.get("volume") or []
    salida = []
    for i, p in enumerate(a["prices"]):
        if i in faltan:
            salida.append(f"{_hora(i)} sin dato")
            continue
        extremos = [_precio(x[i]) if i < len(x) and x[i] else "" for x in (minimos, maximos)]
        salida.append(" | ".join([_hora(i), _precio(p), *extremos, str(volumen[i]) if i < len(volumen) else ""]))
    return salida


def _periodo(titulo, p):
    """Lo que muestran los gráficos Semanal y Mensual (decisión 182): los cierres y la tendencia del nivel 1."""
    if not p or not p["closes"]:
        return []
    dias, cierres, t = p["days"], p["closes"], p["trend"]
    lineas = ["", f"{titulo}, DEL MÁS VIEJO AL MÁS NUEVO ({len(cierres)}, del {dias[0]} al {dias[-1]}; el último puede estar en curso)", " · ".join(map(_precio, cierres))]
    if not t:
        return [*lineas, f"Tendencia: no se puede calcular. {p['reason']}"]

    def puntos(indices):
        return ", ".join(f"{_precio(cierres[i])} ({dias[i]})" for i in indices)
    return [*lineas, (f"Tendencia: {t['kind']}{', rota' if t['broken'] else ''}. Máximos confirmados: {puntos(t['highs'])}. Mínimos confirmados: {puntos(t['lows'])}. "
            f"Hoy la línea de los mínimos pasa por {_precio(t['support'])} y la de los máximos por {_precio(t["resistance"])}.")]



def _reglas(estrategia):
    """Las reglas que nombran los motivos (G1, R1, PR3), con la cita del libro o la aclaración de que las agregó Broker."""
    libros = [f"{f['id']}: {f['titulo']}" + (f" ({f['edicion']})" if f.get("edicion") else "") for f in estrategia.get("fuentes") or () if f.get("titulo")]
    n2, n3 = estrategia.get("nivel_2") or {}, estrategia.get("nivel_3") or {}
    grupos = (estrategia.get("principios"), n2.get("reglas"), n3.get("reglas"), n3.get("gestion_posiciones"),
              (estrategia.get("riesgo") or {}).get("reglas"), estrategia.get("invalidacion"))
    autor = (estrategia.get("identificacion") or {}).get("autor")
    return ["", f"REGLAS DE LA ESTRATEGIA ({autor}. {'; '.join(libros)}. El número es el capítulo)",
            *(f"- {r['id']} ({r.get('referencia') if r.get('origen') == 'AUTOR' else 'criterio de Broker, no del autor'}): {r['descripcion']}"
              for g in grupos for r in g or ())]


EN_PESOS = {"valor", "c", "macd", "macd_senal", "histograma", "histograma_anterior", "minimo", "maximo", "limite", "nivel", "cierre_anterior",
            "media", "media_anterior", "abajo", "arriba", "gatillo", "stop", "recorrido",  # las últimas, de Elder
            "precio_primero", "precio_segundo"}
DE_0_A_100 = EN_PESOS - {"valor"}
FUERZA = EN_PESOS | {"bull_power", "bull_anterior", "bear_power", "bear_anterior", "anterior", "ema_larga", "oscilador_primero", "oscilador_segundo"}
UNIDADES = {"estocastico": DE_0_A_100, "williams_r": DE_0_A_100, "elder_ray": FUERZA, "indice_fuerza": FUERZA}  # las demás, EN_PESOS
SOBRAN = {"ultimo", "ultimo_cierre", "hasta", "umbrales", "patrones", "minutos"}


def _dato(clave, v, en_pesos=EN_PESOS):
    if isinstance(v, dict):
        if "t" in v and "c" in v:
            return f"{_precio(v['c'])} ({v['t'][11:16] or v['t']})"
        if set(v) == {"valor"}:
            return _precio(v["valor"])
        return ", ".join(f"{k.replace('_', ' ')} {_dato(k, x, en_pesos)}" for k, x in v.items() if k not in SOBRAN)
    if isinstance(v, list):
        return "[" + "; ".join(_dato(clave, x, en_pesos) for x in v) + "]"
    if v is None or isinstance(v, bool):
        return "sí" if v else "no"
    if isinstance(v, (int, float)):
        return _precio(v) if clave in en_pesos else _numero(v)
    return v[11:16] if re.match(r"\d{4}-\d\d-\d\dT", v) else v.lower().replace("_", " ") if v.isupper() else v


def _resumen(r):
    """Lo de una técnica de 5 minutos en pocas palabras, para ver cómo cambió de un corte al otro."""
    x, zona = r["resultado"], lambda z: _precio(z["valor"]) if z else "no hay"
    if r["tecnica"] == "tendencia":
        return f"tendencia {x['tendencia'].lower()}{' rota' if x['rota'] else ''}"
    if r["tecnica"] == "soporte_resistencia":
        return f"soporte {zona(x['soporte'])}, resistencia {zona(x['resistencia'])}"
    if r["tecnica"] == "patrones_precio":
        p = x.get("activo")
        return f"{_dato('tipo', p['tipo'])} {p['estado'].lower()}" + (f" con objetivo {_precio(p['objetivo']['valor'])}" if p.get("objetivo") else "") if p else None
    if r["tecnica"] == "rsi":
        return f"RSI {_numero(x['rsi'])}" + (f" con divergencia {x['divergencia'].lower()}" if x["divergencia"] else "")
    if r["tecnica"] == "confirmacion_volumen":
        return f"volumen {_numero(x['relacion'])} veces el promedio" if x.get("relacion") is not None else None
    return f"VWAP {_precio(x['valor'])}" if r["tecnica"] == "vwap" else None


def _tecnicas(estrategia, a, stamp, config):
    from ..grafico_tecnicas import hasta_barra
    hasta = hasta_barra(a, min(indice_barra(stamp), len(a["prices"]) - 1))
    return ejecutar_estrategia(estrategia, stamp.replace(" ", "T") + ":00" + ZONA, {"simbolo": a["symbol"]}, datos_nivel1(hasta, stamp), config)


def _todas(resultados):
    lineas = []
    for r in resultados:
        if r["marco"] in ("1M", "1W"):  # ya está con los cierres de cada semana y de cada mes
            continue
        x, titulo = r["resultado"], f"- {r['tecnica'].replace('_', ' ')} {r['marco']}: "
        lineas.append(titulo + (_dato("", x, UNIDADES.get(r["tecnica"], EN_PESOS)) if x else f"sin resultado. {r['motivo']}"))
        for p in (x or {}).get("patrones") or ():
            if p != x.get("activo"):
                lineas.append(f"  Descartado: {_dato('tipo', p['tipo'])} {p['estado'].lower()}, {', '.join(p['motivos']) or 'no es el vigente'}")
    return lineas


def _prevision(p):
    if not p:
        return []
    partes = [f"{nombre} {_precio(p[k]['precio'])}" + ("" if p.get("rango") else f" a las {p[k]['hora']}") for k, nombre in (("minimo", "mínimo"), ("maximo", "máximo")) if p.get(k)]
    lineas = [f"  Previsto: {p['direccion'].lower() if p.get('direccion') else 'sin dirección'}" + (f"; {', '.join(partes)}" if partes else "")
              + (" (la completó el motor mecánico, no intervino)" if p.get("referencia") else "") + (f". Falta: {p['falta']}" if p.get("falta") else "")]
    if p.get("rango"):  # decisión 183: el cálculo anterior viaja al lado para compararlos
        lineas[0] += " (hasta el cierre, sin decir cuál llega primero)"
        lineas.append("  Con el cálculo anterior: " + ", ".join(f"{nombre} {_precio(p['anterior'][k]['precio']) if p['anterior'].get(k) else 'sin dato'}"
                                                                for k, nombre in (("minimo", "mínimo"), ("maximo", "máximo"))))
    if sim := p.get("simetrico"):
        lineas.append("  Con el alcance simétrico: " + ", ".join(
            f"{nombre} {_precio(sim[k]['precio']) if sim.get(k) else 'sin dato'}"
            for k, nombre in (("minimo", "mínimo"), ("maximo", "máximo"))))
        ajuste = p.get("ajuste_direccional") or {}
        if ajuste:
            lineas.append(f"  Sesgo: {ajuste['sesgo']:+.0%}; {ajuste['motivo']}; base {ajuste['fuente']}.")
    if x := p.get("extremos"):
        def error(q):
            return " y ".join(f"{_numero(q[k])} % en el {nombre}" for k, nombre in (("minimo_pct", "mínimo"), ("maximo_pct", "máximo")) if q.get(k) is not None)
        lineas.append(f"  Desde el corte {'hasta el cierre' if x['completa'] else 'hasta ahora'}: mínimo real {_precio(x['real_minimo'])}, máximo real "
                      f"{_precio(x['real_maximo'])}; error {error(x)}" + (f" (cálculo anterior: {error(x['anterior'])})" if x.get("anterior") else "")
                      + (f" (alcance simétrico: {error(x['simetrico'])})" if x.get("simetrico") else ""))
    e = p.get("evaluacion") or {}
    if e.get("completa"):
        lineas.append(f"  Pasó: error medio {_numero(e['error_medio_pct'])} %, dirección {'acertada' if e['direccion_acertada'] else 'errada'}")
    return lineas


def _sin_numeros(texto):
    return re.sub(r"[\d.,]+", "#", texto)


def _alcance(x):
    """Cuántas acciones podía comprar, sin decir el saldo (decisión 248)."""
    if not x:
        return "Para cuántas acciones alcanzaba: no quedó guardado."

    def hasta(n):
        return f"{n} o más" if n >= x["maximo"] else str(n)
    return f"Podía comprar: {hasta(x['alcanza'])} por el saldo" + (f"; {hasta(x['empresa'])} por el máximo de la empresa" if x.get("empresa") is not None else "") + "."


def _decision(d, previos):
    neto = (d.get("calculos") or {}).get("neto_esperado")
    detalle = [f"{t} {v}" for t, v in (
        ("límite", _precio(d["limite"]) if d.get("limite") else None), ("cantidad", d.get("cantidad") or None),
        ("ganancia neta esperada", _precio(neto) if neto is not None else None)) if v]
    lineas = [f"- {d['intencion']}: {d.get('accion') or d['estado']}" + (f" ({', '.join(detalle)})" if detalle else "")
              + (f". {marca}" if (marca := tecnica.texto(d.get("tecnica"))) else "") + f". {d.get('motivo') or 'Sin motivo'}"]
    if d["intencion"] == "COMPRA" and (alcanza := _alcance(d.get("alcance"))) != previos.get("alcance"):
        previos["alcance"] = alcanza
        lineas.append(f"  {alcanza}")
    # los motivos se repiten de un corte al otro: se escriben la primera vez y cuando cambian
    motivos = list(dict.fromkeys([*(d.get("fundamentos") or ()), *(d.get("motivos") or ())]))
    antes = previos.get(d["intencion"])
    nuevos, quitados = [m for m in motivos if m not in (antes or ())], [m for m in antes or () if m not in motivos]
    iguales = {_sin_numeros(m) for m in nuevos}  # la misma frase con otro precio alcanza con escribirla una vez
    quitados = [m for m in quitados if _sin_numeros(m) not in iguales]
    previos[d["intencion"]] = motivos
    if motivos and not nuevos and not quitados:
        lineas.append("  Motivos: los mismos del corte anterior.")
    elif motivos and antes and len(nuevos) + len(quitados) < len(motivos):
        if nuevos:
            lineas.append("  Cambia en los motivos: " + " ".join(nuevos))
        if quitados:
            lineas.append("  Ya no cuenta: " + " ".join(quitados))
    elif motivos:
        lineas.append("  Motivos: " + " ".join(motivos))
    if (t := d.get("tendencia")) and t != previos.get("tendencia"):  # se escribe la primera vez y cuando cambia
        previos["tendencia"] = t
        lineas.append(f"  Noticias desde este corte: {t['estado'].lower().replace('_', ' ')}" + (f", última «{t['titulo']}» del {t['fecha']}" if t.get("titulo") else "")
                      + (" (enlace sin comprobar)" if t.get("sin_comprobar") else ""))
    if d.get("noticias"):
        lineas.append(f"  Noticias: {d['noticias'] if isinstance(d['noticias'], str) else 'intervinieron en la decisión'}")
    return lineas


def _cancelada(o, suyas, propias):
    """Por qué se canceló una orden (decisión 214): la que la reemplazó o el motivo del corte que la canceló. None si no se canceló."""
    if o.get("state") != "CANCELADA":
        return None
    if o.get("cancelled"):  # decisión 298
        return f"Se canceló a las {o['cancelled']}"
    otra = next((x for x in suyas if x.get("replaces") == o["at"] and x["side"] == o["side"] and x["at"] > o["at"]), None)
    if otra:
        return f"Se canceló a las {otra['at']} para reemplazarla por la de {_precio(otra['target'])}"
    d = next((d for d in propias if d.get("accion") == "CANCELAR" and d["stamp"] > o["at"] and d["intencion"] == o["side"].upper()), None)
    if d and d.get("motivo"):
        return f"Se canceló a las {d['stamp']}: {d['motivo'].rstrip('.')}"
    return f"Era de {o['author']}: se canceló al cambiar de estrategia" if o.get("switched") else None


def _orden(o, cancelada=None):
    motivo = o.get("reason")
    if cancelada:
        motivo = f"{cancelada}." + (f" Cuando se creó: {motivo}" if motivo else "")
    hechas = ", ".join(f"{f.get('qty', '')} a {_precio(f['price'])}" for f in o.get("fills") or ())
    return (f"- {o['at']} {o['side']} {o['kind'].lower()} de {o.get('qty') or 1}" + (f" a {_precio(o['target'])}" if o.get("target") else "")
            + (f": {o['state']}" if o.get("state") else "") + (f" ({hechas})" if hechas else "")
            + (f". Técnica: {o['technique']}" if o.get("technique") else "") + (f". {motivo}" if motivo else ""))


def _leer(c, account, run, dia, estrategia):
    """Lo de la jornada que sirve para todas las empresas, o None si ese día no tiene cortes."""
    cortes = c.scalars(sa.select(sim_cuts.c.stamp).where(sim_cuts.c.run_id == run["id"], sim_cuts.c.stamp >= dia,
                                                        sim_cuts.c.stamp <= f"{dia} {HORA_CIERRE}").order_by(sim_cuts.c.stamp)).all()
    ultima = c.scalar(sa.select(sim_cuts.c.data).where(sim_cuts.c.run_id == run["id"], sim_cuts.c.stamp == cortes[-1])) if cortes else None
    if not ultima:
        return None
    config, en_uso = settings.values(c, account), ultima.get("strategy") or strategies.label(strategies.active(c, account, real=run.get("source") == "iol"))[0]
    opera = estrategia == en_uso
    if opera:
        lotes = {x["symbol"]: x.get("lots") or [] for x in ultima["assets"]}
        decisiones, proyecciones, ordenes = ultima.get("dayDecisions") or [], ultima.get("dayProjections") or [], ordenes_sin_iol(ultima["orders"], dia)
        conf = config_corte.en_vivo(c, run, dia, cortes[-1], ultima)
    else:
        visto = comparadas.leer(c, estrategia, dia, run["id"])
        if not visto["stamp"]:
            return None
        conf = config_corte.comparada(comparadas.ultima(c, estrategia, dia, run["id"]), visto["decisions"])
        decisiones, proyecciones, ordenes = visto["decisions"], visto["projections"], [o for o in visto["orders"] if o.get("day") == dia]
        lotes = {x["symbol"]: x.get("lots") or [] for x in visto["assets"]}
    if run.get("source") == "iol":
        decisiones, ordenes = sin_montos(decisiones), sin_montos(ordenes)
    # lo operado a mano no sale (decisión 150)
    a_mano = {o.get("pair") for o in (ultima["orders"] if opera else ()) if o.get("iol")}
    return {"dia": dia, "corte": cortes[-1], "ultima": ultima, "assets": ultima["assets"], "config": config, "conf": conf, "estrategia": estrategia, "en_uso": en_uso, "opera": opera,
            "ficha": strategies.load(estrategia), "lotes": lotes, "a_mano": a_mano, "decisiones": decisiones, "proyecciones": proyecciones, "ordenes": ordenes}


def _general(j, run, real):
    """Lo que vale para cualquier empresa: de dónde salen los precios, los parámetros y las reglas."""
    config, ficha, estrategia, conf = j["config"], j["ficha"], j["estrategia"], j["conf"]
    autores = [a["id"] for _, a in conf.tramos(config_corte.AUTOR)] if j["opera"] else []
    fichas = [ficha, *(strategies.load(i) for i in dict.fromkeys(autores) if i != estrategia and i in {x["id"] for x in strategies.available()})]
    guardado, version = (conf.tramos(config_corte.AUTOR) or [(None, {})])[-1][1], strategies.label(ficha)[1]
    otra = guardado.get("id") == estrategia and guardado.get("version") != version
    fuente = "precios reales de IOL" if real else "simulación con un día real ya grabado" if en_dias_reales(run, j["dia"]) else "simulación, precios inventados"
    return [f"Fuente: {fuente}. Importes en pesos por acción.",
              f"Estrategia: {estrategia}" + (", la que usa Broker." if j["opera"] else f", solo para comparar: Broker opera con {j['en_uso']}."),
              "Broker no envía órdenes a IOL: son propuestas." if real else "Las órdenes son simuladas.",
              *config_corte.texto(conf, config, fichas, real, aparte=not j["opera"]), *_reglas(ficha),
              *([f"Estas reglas son las de la versión {version}, la de ahora; el último corte se decidió con la {guardado.get('version')}."] if otra else [])]


def _empresa(j, a, real, autores):
    """Lo propio de una empresa: precios, técnicas, decisiones de cada corte y órdenes."""
    simbolo, dia, corte, ficha = a["symbol"], j["dia"], j["corte"], j["ficha"]
    config = j["conf"].en(corte[11:], j["config"])
    propias = [d for d in j["decisiones"] if d["symbol"] == simbolo]
    previstas = {p["stamp"]: p for p in j["proyecciones"] if p["symbol"] == simbolo}
    lineas = []
    fechas, cierres = a.get("annual_dates") or [], (a.get("annual") or [])[:-1]  # el último es el precio de hoy
    if cierres:
        con_fecha = fechas[-CIERRES:] if len(fechas) >= len(cierres) else []
        lineas += ["", f"CIERRES ANTERIORES (los últimos {min(CIERRES, len(cierres))}, del más viejo al más nuevo" + (f", del {con_fecha[0]} al {con_fecha[-1]}" if con_fecha else "") + ")",
                   " · ".join(map(_precio, cierres[-CIERRES:])),
                   f"En las {len(cierres)} ruedas guardadas: mínimo {_precio(min(cierres))}, máximo {_precio(max(cierres))}."]
    vista = periodos.agregar({"assets": [a]}, corte, config)["assets"][0]
    lineas += _periodo("CIERRES POR SEMANA", vista.get("weekly")) + _periodo("CIERRES POR MES", vista.get("monthly"))
    lineas += por_tecnica.empresa(autores, j, simbolo, _orden)
    lineas += ["", "PRECIOS DE HOY (hora | precio | mínimo | máximo | acciones operadas; barras de 5 minutos)", *_barras(a),
               "", f"LO QUE DIO CADA TÉCNICA A LAS {corte[11:]} (lo de 1D usa días cerrados y no cambia durante el día)", *_todas(_tecnicas(ficha, a, corte, config)),
               "", "DECISIONES POR CORTE (las técnicas se recalculan con los parámetros guardados en cada corte, o con los más cercanos si faltan; si no coinciden con el motivo, vale el motivo. «Podía comprar» se escribe la primera vez y cuando cambia, y cuenta hasta la cantidad máxima por compra. "
               "«Técnica» es la lectura del gráfico que decidió; «Regla», una norma del autor o de Broker. Entre corchetes, las técnicas del nivel 1 que la sostienen"
               + (")" if any(d.get("tecnica") for d in propias) or not propias else "; en esta jornada no quedaron guardadas)"),
               *([("En los motivos de una decisión, «mínimo previsto» es el soporte donde compraría y «máximo previsto», la resistencia donde vendería: "
                  "no son lo que se estima para el día.")] if any(p.get("rango") and p.get("autor") != "elder" for p in previstas.values()) else [])]
    previos = {}
    for hora in sorted({d["stamp"] for d in propias} | set(previstas)):
        otra = (previstas.get(hora) or {}).get("autor")
        lineas.append(hora + (f" (con {otra})" if otra and otra != j["estrategia"] else ""))
        for d in (d for d in propias if d["stamp"] == hora):
            if d.get("autor") not in (None, otra or j["estrategia"]):  # decisión 269
                lineas.append(f"  La que sigue es de {d['autor']}, que compró ese lote:")
            lineas += _decision(d, previos)
        lineas += _prevision(previstas.get(hora))
        if cinco := [t for r in _tecnicas(ficha, a, f"{dia} {hora}", j["conf"].en(hora, j["config"])) if r["marco"] == "5min" and r["resultado"] and (t := _resumen(r))]:
            lineas.append(f"  En 5 minutos: {'; '.join(cinco)}")
    if not propias and not previstas:
        lineas.append("Todavía no hay ninguna." if j["opera"] else "Broker todavía no recorrió el día con esta estrategia.")
    # lo que quedó de otros días explica por qué no se compra más o a qué precio se vende
    viejos = [x for x in j["lotes"].get(simbolo, ()) if x["day"] < dia and not x.get("iol") and x.get("pair") not in j["a_mano"]]
    if viejos:
        lineas += ["", "PROPUESTAS DE DÍAS ANTERIORES TODAVÍA ABIERTAS" if real else "COMPRADO EN DÍAS ANTERIORES Y TODAVÍA ABIERTO",
                   *(f"- {x['day']}: {x['qty']} a {_precio(x['price'])}, costo con comisión {_precio(x['cost'])} por acción" for x in viejos)]
    suyas = [o for o in j["ordenes"] if o["symbol"] == simbolo]
    lineas += ["", "PROPUESTAS DE HOY" if real else "ÓRDENES DE HOY", *([_orden(o, _cancelada(o, suyas, propias)) for o in suyas] or ["Ninguna."])]
    return lineas


def _titulo(a):
    return f"{a['name']} ({a['symbol']}), {a['kind']}"


def texto(c, account, run, dia, simbolo, estrategia, real):
    """La porción, o None si ese día no tiene cortes o la empresa no está en el último."""
    j = _leer(c, account, run, dia, estrategia)
    a = next((x for x in j["assets"] if x["symbol"] == simbolo), None) if j else None
    if not a:
        return None
    return "\n".join([f"Broker · {_titulo(a)} · {dia}, hasta las {j['corte'][11:]}", *_general(j, run, real),
                      *(news_free.en_texto(c, dia, [], news_free.rubros(c, account, [x["symbol"] for x in j["assets"]]), sola=simbolo) if real else []),
                      *_empresa(j, a, real, por_tecnica.autores(c, run, j, real))])


def todas(c, account, run, dia, estrategia, real):
    """(texto, cantidad de empresas) con todas las de la jornada, o None (decisión 188). Los parámetros y las reglas van una sola vez."""
    j = _leer(c, account, run, dia, estrategia)
    if not j or not j["assets"]:
        return None
    autores = por_tecnica.autores(c, run, j, real)
    empresas, n = sorted(j["assets"], key=lambda a: a["symbol"]), len(j["assets"])
    lineas = [f"Broker · Calibración de {n} empresa{'s' if n > 1 else ''} · {dia}, hasta las {j['corte'][11:]}", f"Empresas: {', '.join(a['symbol'] for a in empresas)}.",
              *_general(j, run, real), *(news_free.en_texto(c, dia, todos := [a["symbol"] for a in empresas], news_free.rubros(c, account, todos)) if real else []),  # decisión 258
              *por_tecnica.general(autores, j)]
    for i, a in enumerate(empresas, 1):
        lineas += ["", f"========== EMPRESA {i} DE {n}: {_titulo(a)} ==========", *_empresa(j, a, real, autores)]
    return "\n".join(lineas), n
