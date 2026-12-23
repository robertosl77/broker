"""«Copiar»: la jornada de una sola empresa según una estrategia, en texto, para pegarla en un chat (decisión 176).

Sale de los mismos datos que «Descargar jornada» (`repaso.archivo`) y deja afuera lo mismo: saldo, tenencias, operaciones de IOL y datos
de la cuenta. Es texto y no JSON porque pesa menos y se lee sin explicación. Los importes van en pesos."""

import re

import sqlalchemy as sa

from .. import settings, strategies
from ..simulation_inputs import APERTURA, HORA_CIERRE
from ..store import sim_cuts
from . import comparadas
from .repaso import ordenes_sin_iol

CIERRES = 60  # ruedas anteriores: alcanza para las medias de 20 y 50 días sin llevar el año entero
MOTORES = {"mecanico": "mecánico", "ollama": "Ollama", "ollama_express": "Ollama express", "gemini": "Gemini"}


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


def _prevision(p):
    if not p:
        return []
    partes = [f"{nombre} {_precio(p[k]['precio'])} a las {p[k]['hora']}" for k, nombre in (("minimo", "mínimo"), ("maximo", "máximo")) if p.get(k)]
    lineas = [f"  Previsto: {p['direccion'].lower() if p.get('direccion') else 'sin dirección'}" + (f"; {', '.join(partes)}" if partes else "")
              + (" (la completó el motor mecánico, no intervino)" if p.get("referencia") else "") + (f". Falta: {p['falta']}" if p.get("falta") else "")]
    e = p.get("evaluacion") or {}
    if e.get("completa"):
        lineas.append(f"  Pasó: error medio {_numero(e['error_medio_pct'])} %, dirección {'acertada' if e['direccion_acertada'] else 'errada'}")
    return lineas


def _sin_numeros(texto):
    return re.sub(r"[\d.,]+", "#", texto)


def _decision(d, previos):
    detalle = [f"{t} {v}" for t, v in (("límite", _precio(d["limite"]) if d.get("limite") else None), ("cantidad", d.get("cantidad") or None)) if v]
    lineas = [f"- {d['intencion']}: {d.get('accion') or d['estado']}" + (f" ({', '.join(detalle)})" if detalle else "") + f". {d.get('motivo') or 'Sin motivo'}"]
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
    if d.get("noticias"):
        lineas.append(f"  Noticias: {d['noticias'] if isinstance(d['noticias'], str) else 'intervinieron en la decisión'}")
    return lineas


def _orden(o):
    hechas = ", ".join(f"{f.get('qty', '')} a {_precio(f['price'])}" for f in o.get("fills") or ())
    return (f"- {o['at']} {o['side']} {o['kind'].lower()} de {o.get('qty') or 1}" + (f" a {_precio(o['target'])}" if o.get("target") else "")
            + (f": {o['state']}" if o.get("state") else "") + (f" ({hechas})" if hechas else "") + (f". {o['reason']}" if o.get("reason") else ""))


def texto(c, account, run, dia, simbolo, estrategia, real):
    """La porción, o None si ese día no tiene cortes o la empresa no está en el último."""
    cortes = c.scalars(sa.select(sim_cuts.c.stamp).where(sim_cuts.c.run_id == run["id"], sim_cuts.c.stamp >= dia,
                                                        sim_cuts.c.stamp <= f"{dia} {HORA_CIERRE}").order_by(sim_cuts.c.stamp)).all()
    ultima = c.scalar(sa.select(sim_cuts.c.data).where(sim_cuts.c.run_id == run["id"], sim_cuts.c.stamp == cortes[-1])) if cortes else None
    a = next((x for x in ultima["assets"] if x["symbol"] == simbolo), None) if ultima else None
    if not a:
        return None
    config, en_uso = settings.values(c, account), strategies.label(strategies.active(c, account))[0]
    opera = estrategia == en_uso
    if opera:
        decisiones, proyecciones, ordenes = ultima.get("dayDecisions") or [], ultima.get("dayProjections") or [], ordenes_sin_iol(ultima["orders"], dia)
        motores = [MOTORES.get(config.get(k), config.get(k)) for k in ("nivel2.interprete", "nivel3.proponente")]
    else:
        visto = comparadas.leer(c, estrategia, dia, run["id"])
        decisiones, proyecciones, ordenes = visto["decisions"], visto["projections"], [o for o in visto["orders"] if o.get("day") == dia]
        motores = [MOTORES["mecanico"]] * 2
    propias = [d for d in decisiones if d["symbol"] == simbolo]
    previstas = {p["stamp"]: p for p in proyecciones if p["symbol"] == simbolo}
    # solo las técnicas que usa ese autor; son las mismas que muestra Parámetros
    usa = {t["id"] for t in (strategies.load(estrategia).get("nivel_1") or {}).get("tecnicas") or []}
    parametros = [(k, etiqueta, unidad) for k, etiqueta, unidad, *_ in settings.DEFINITIONS
                  if k.startswith(("nivel3.", "nivel4.")) and k != "nivel3.proponente" or k.startswith("tecnica.") and k.split(".")[1] in usa]

    def valor(k, unidad):
        v = config.get(k)
        if unidad.startswith("centavos"):
            return f"{_precio(v)} pesos{unidad.removeprefix('centavos')}"
        return ("sin definir" if v is None else ", ".join(map(str, v)) if isinstance(v, list) else str(v).replace(".", ",")) + (f" {unidad}" if unidad else "")
    fuente = "precios reales de IOL" if real else "simulación con un día real ya grabado" if run.get("replay") else "simulación, precios inventados"
    lineas = [f"Broker · {a['name']} ({simbolo}), {a['kind']} · {dia}, hasta las {cortes[-1][11:]}",
              f"Fuente: {fuente}. Importes en pesos por acción.",
              f"Estrategia: {estrategia}" + (", la que usa Broker." if opera else f", solo para comparar: Broker opera con {en_uso}."),
              f"Motores: nivel 2 {motores[0]}, nivel 3 {motores[1]}.",
              "Broker no envía órdenes a IOL: son propuestas." if real else "Las órdenes son simuladas.",
              "", "PARÁMETROS", *(f"- {k.split('.')[1].replace('_', ' ') + ', ' if k.startswith('tecnica.') else ''}{etiqueta}: {valor(k, unidad)}" for k, etiqueta, unidad in parametros)]
    fechas, cierres = a.get("annual_dates") or [], (a.get("annual") or [])[:-1]  # el último es el precio de hoy
    if cierres:
        con_fecha = fechas[-CIERRES:] if len(fechas) >= len(cierres) else []
        lineas += ["", f"CIERRES ANTERIORES (los últimos {min(CIERRES, len(cierres))}, del más viejo al más nuevo" + (f", del {con_fecha[0]} al {con_fecha[-1]}" if con_fecha else "") + ")",
                   " · ".join(map(_precio, cierres[-CIERRES:])),
                   f"En las {len(cierres)} ruedas guardadas: mínimo {_precio(min(cierres))}, máximo {_precio(max(cierres))}."]
    lineas += ["", "PRECIOS DE HOY (hora | precio | mínimo | máximo | acciones operadas; barras de 5 minutos)", *_barras(a), "", "DECISIONES POR CORTE"]
    previos = {}
    for hora in sorted({d["stamp"] for d in propias} | set(previstas)):
        otra = (previstas.get(hora) or {}).get("autor")
        lineas.append(hora + (f" (con {otra})" if otra and otra != estrategia else ""))
        for d in (d for d in propias if d["stamp"] == hora):
            lineas += _decision(d, previos)
        lineas += _prevision(previstas.get(hora))
    if not propias and not previstas:
        lineas.append("Todavía no hay ninguna." if opera else "Broker todavía no recorrió el día con esta estrategia.")
    suyas = [o for o in ordenes if o["symbol"] == simbolo]
    lineas += ["", "PROPUESTAS DE HOY" if real else "ÓRDENES DE HOY", *(map(_orden, suyas) if suyas else ["Ninguna."])]
    return "\n".join(lineas)
