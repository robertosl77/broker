"""La parte de la calibración que compara a todos los autores por técnica (decisión 282): el que opera y los que solo se comparan.

Sale de lo que cada uno ya dejó guardado; no recorre ni decide nada. Cada venta lleva la técnica con que se compró y la técnica con que
se vendió, y lo que quedó sin vender se cuenta aparte: si no, un autor que nunca vende perdiendo parecería ganar siempre. Las compras y
ventas que el titular hizo a mano en IOL no entran (decisión 150)."""

from collections import Counter

from .. import strategies, tecnica
from ..simulation_inputs import indice_barra, precio_actual
from . import comparadas
from .cuentas import elegibles
from .repaso import sin_montos

SIN_GUARDAR = "técnica no guardada"


def _plata(centavos):
    signo = "−" if centavos < 0 else "+" if centavos else ""
    return f"{signo}$ {abs(round(centavos / 100)):,}".replace(",", ".")


def _precio_en(a, stamp, corte):
    """El último precio de la empresa en el corte de ese autor, que puede venir atrás del que opera."""
    if stamp >= corte:
        return precio_actual(a)
    faltan = set(a.get("missing") or ())
    return next((a["prices"][i] for i in range(min(indice_barra(stamp), len(a["prices"]) - 1), -1, -1) if i not in faltan), None)


def autores(c, run, j, real):
    """Lo de cada autor hasta el día de la calibración: {id, hasta, opera, ordenes, decisiones, lotes}. `hasta` None: no hay datos."""
    salida = []
    for ident in elegibles(not real):
        if ident == j["en_uso"]:
            propias, a_mano = j["ultima"], {(o["symbol"], o.get("pair")) for o in j["ultima"]["orders"] if o.get("iol")}
            uno = {"hasta": j["corte"], "ordenes": propias["orders"], "decisiones": propias.get("dayDecisions") or [], "assets": propias["assets"]}
        else:
            visto, a_mano = comparadas.leer(c, ident, j["dia"], run["id"]), set()
            uno = {"hasta": visto["stamp"], "ordenes": visto["orders"], "decisiones": visto["decisions"], "assets": visto["assets"]}
        lotes = [{**x, "symbol": a["symbol"]} for a in uno.pop("assets") for x in a.get("lots") or () if not x.get("iol") and (a["symbol"], x.get("pair")) not in a_mano]
        uno["ordenes"] = [o for o in uno["ordenes"] if (o["symbol"], o.get("pair")) not in a_mano and o.get("author") in (None, ident)]
        compradas = _compras(uno["ordenes"])  # un lote que compró otro autor (decisión 269) no es suyo
        lotes = [x for x in lotes if (x["symbol"], x.get("pair")) in compradas]
        uno["decisiones"] = [d for d in uno["decisiones"] if d.get("autor") in (None, ident)]
        if real:
            uno["ordenes"] = sin_montos(uno["ordenes"])
        salida.append({"id": ident, "opera": ident == j["en_uso"], "lotes": lotes, **uno})
    return salida


def _compras(ordenes):
    """{(empresa, número de lote): técnica con que se compró}."""
    return {(o["symbol"], o["pair"]): o.get("technique") or SIN_GUARDAR for o in ordenes if o["side"] == "Compra" and o.get("fills")}


def resultados(autor, assets, corte, dia=None):
    """{técnica de compra: {vendidas, ganando, neto, salidas, abiertas, valor}}. Con `dia`, solo lo comprado o vendido ese día."""
    compro, filas, por_simbolo = _compras(autor["ordenes"]), {}, {a["symbol"]: a for a in assets}

    def fila(clave):
        return filas.setdefault(compro.get(clave, SIN_GUARDAR), {"vendidas": 0, "ganando": 0, "neto": 0, "salidas": Counter(), "abiertas": 0, "valor": 0})
    for o in autor["ordenes"]:
        if o["side"] == "Venta" and o.get("fills") and o.get("net") is not None and dia in (None, o.get("day")):
            f = fila((o["symbol"], o.get("pair")))
            f["vendidas"], f["ganando"], f["neto"] = f["vendidas"] + 1, f["ganando"] + (o["net"] > 0), f["neto"] + o["net"]
            f["salidas"][o.get("technique") or SIN_GUARDAR] += 1
    for x in autor["lotes"]:
        a = por_simbolo.get(x["symbol"])
        if dia not in (None, x["day"]) or not a or not a["prices"] or (precio := _precio_en(a, autor["hasta"], corte)) is None:
            continue
        f = fila((x["symbol"], x.get("pair")))
        f["abiertas"], f["valor"] = f["abiertas"] + 1, f["valor"] + (precio - x["cost"]) * x["qty"]
    return filas


def _cuenta(n, una, varias):
    return f"{n} {una if n == 1 else varias}"


def _lineas(filas):
    salida = []
    for nombre, f in sorted(filas.items(), key=lambda x: -(x[1]["neto"] + x[1]["valor"])):
        partes = []
        if f["vendidas"]:
            como = ", ".join(f"{t} ({n})" for t, n in f["salidas"].most_common())
            partes.append(f"{_cuenta(f['vendidas'], 'venta', 'ventas')}, {f['ganando']} ganando, {_plata(f['neto'])}; vendió con: {como}")
        if f["abiertas"]:
            partes.append(f"{_cuenta(f['abiertas'], 'compra', 'compras')} sin vender, a precio de ahora {_plata(f['valor'])}")
        salida.append(f"  · Compró con {nombre}: {'. '.join(partes)}")
    return salida


def _estado(autor, corte):
    if not autor["hasta"]:
        return "todavía no hay datos de este día"
    return ("el que opera" if autor["opera"] else "comparado") + (f", va por las {autor['hasta'][11:]}" if autor["hasta"] < corte else "")


def general(lista, j):
    """Un cuadro por autor, para ver de un vistazo qué técnica rindió."""
    dia, corte = j["dia"], j["corte"]
    lineas = ["", ("TODOS LOS AUTORES, POR TÉCNICA DE COMPRA (con los mismos precios. Las ventas ya descuentan las comisiones; lo que está sin vender, "
                   "no descuenta la de venta. Los comparados deciden siempre con el motor mecánico. No incluye lo operado a mano en IOL)")]
    for autor in lista:
        lineas.append(f"- {strategies.load(autor['id'])['identificacion']['autor']} ({_estado(autor, corte)})")
        if not autor["hasta"]:
            continue
        hoy, todo = resultados(autor, j["assets"], corte, dia), resultados(autor, j["assets"], corte)
        lineas += [" Comprado o vendido hoy:", *_lineas(hoy)] if hoy else [" Hoy no compró ni vendió."]
        desde = min((o["day"] for o in autor["ordenes"] if o.get("fills")), default=dia)
        if desde < dia:
            lineas += [f" Desde el {desde}:", *_lineas(todo)]
    return lineas


def _esperas(decisiones):
    """Qué lo frenó a comprar durante el día, de lo más repetido a lo menos."""
    cuenta, marcas = Counter(), {}
    for d in decisiones:
        if d["intencion"] != "COMPRA" or d.get("accion") not in (None, "ESPERAR") or not (m := d.get("tecnica")):
            continue
        clave = (m["nombre"], m["tipo"], m.get("freno"))  # la misma regla puede apoyarse en otro nivel de un corte al otro: se juntan
        junta = marcas.setdefault(clave, {**m, "nivel1": [], "faltan": []})
        for k in ("nivel1", "faltan"):
            junta[k] = list(dict.fromkeys([*junta[k], *(m.get(k) or ())]))
        cuenta[clave] += 1
    return " · ".join(f"{tecnica.texto(marcas[k])} ({n})" for k, n in cuenta.most_common())


def empresa(lista, j, simbolo, orden):
    """En una empresa, lo que hizo cada uno. `orden`: cómo se escribe una orden. Las del autor de la copia están más abajo, enteras."""
    lineas = ["", "LO QUE HIZO CADA AUTOR HOY EN ESTA EMPRESA (entre paréntesis, en cuántos cortes)"]
    for autor in lista:
        titulo = f"- {strategies.load(autor['id'])['identificacion']['autor']} ({_estado(autor, j['corte'])})"
        if not autor["hasta"]:
            lineas.append(titulo)
            continue
        hechas = [o for o in autor["ordenes"] if o["symbol"] == simbolo and o.get("day") == j["dia"] and o.get("fills")]
        esperas = _esperas([d for d in autor["decisiones"] if d["symbol"] == simbolo])
        lineas.append(f"{titulo}: " + ("sin compras ni ventas" if not hechas else "sus órdenes están más abajo" if autor["id"] == j["estrategia"] else f"{len(hechas)} con ejecución")
                      + (f". No compró por: {esperas}" if esperas else ""))
        if autor["id"] != j["estrategia"]:
            compro = _compras(autor["ordenes"])
            for o in hechas:
                neto = f" Dejó {_plata(o['net'])}; se había comprado con {compro.get((simbolo, o.get('pair')), SIN_GUARDAR)}." if o["side"] == "Venta" and o.get("net") is not None else ""
                lineas.append("  " + orden(o) + neto)
    return lineas
