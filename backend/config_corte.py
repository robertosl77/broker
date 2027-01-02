"""La configuración que rigió en cada corte, para que la calibración no dependa de lo que se cree que estaba puesto (decisión 247).

`store_cut` guarda en cada corte `dayConfig`: los valores del primero del día y, después, solo lo que cambió. Acá se arma esa lista, se lee
y se escribe en la copia. Entra todo parámetro que no figure en `NO_DECIDEN`: uno nuevo se suma solo. Nunca el saldo ni nada de la
cuenta de IOL, ni claves ni direcciones."""

import sqlalchemy as sa

from . import ritmo, settings
from .nivel1.registro import TECNICAS
from .store import sim_audit
from .strategies import label

# lo que no cambia ninguna decisión
RETIRADO = "reemplazado"
NO_DECIDEN = {"grafico.ocultos", "nivel4.frecuencia_visual_cortes_min", "ollama.url",
              "nivel4.espera_sin_rueda_min", "nivel4.reconsulta_sin_rueda_min"}
CAPITAL = "simulador.capital_inicial"  # con precios de IOL no se usa: rige el saldo real, que no se comparte
AUTOR, DEL_JSON, EMPRESAS, RITMO = "autor", "autor.tecnicas", "empresas_en_seguimiento", "ritmo_efectivo"
RITMO_ORDENES = "ritmo_ordenes_efectivo"  # lo que no es un parámetro
PERDIDA_VIEJA = "nivel3.delta_perdida_diaria_empresa"  # rigió hasta la decisión 301; solo se lee de jornadas guardadas
IA = ("ollama", "ollama_express", "gemini")
MOTORES = {"mecanico": "mecánico", "ollama": "Ollama", "ollama_express": "Ollama express", "gemini": "Gemini"}

# el mismo orden de Parámetros; lo que no esté en ningún grupo sale en «Otros»
GRUPOS = (
    ("Nivel 4 · Cuidado del dinero", ("nivel3.cantidad_maxima_compra", "nivel4.suba_maxima_compra_pct", "nivel3.ganancia_minima_operacion", "nivel3.ganancia_minima_otro_dia", "nivel4.perdida_maxima_lote_pct", PERDIDA_VIEJA,
                                      "nivel3.comision_compra_pct", "nivel3.comision_venta_pct", "nivel3.comision_venta_intradia_pct",
                                      "nivel4.espera_apertura_min", CAPITAL, EMPRESAS)),
    ("Nivel 5 · Ritmo y ejecución", ("nivel4.frecuencia_cortes_min", RITMO, RITMO_ORDENES, "nivel4.cierre_sin_operaciones_min",
                                     "simulador.participacion_volumen_pct", "iol.empresas_maximo")),
    ("Niveles 2 y 3 · Motores", ("nivel2.interprete", "nivel3.proponente", "ollama.modelo", "ollama.contexto", "ollama.tiempo_maximo_s")),
    ("Noticias", ("noticias.si_faltan", "noticias.elementos_por_empresa", "noticias.frecuencia_incremental_min", "noticias.hora_inicio_incremental",
                  "noticias.hora_fin_incremental")),
)

DEL_AUTOR = {  # `configuracion.parametros` de cada estrategia
    "ratio_beneficio_riesgo_minimo": ("Ganancia mínima frente a lo que se arriesga", "a 1"),
    "comparacion_min_muestras": ("Muestras mínimas por alternativa Elder", "muestras"),
    "seleccion_onda": ("Selección de la segunda pantalla", ""),
    "riesgo_maximo_cuenta_pct": ("Riesgo máximo por operación", "% de la cuenta"),
    "perdida_maxima_mes_pct": ("Pérdida en el mes desde la que no compra más", "% de la cuenta"),
    "capital_maximo_operacion_pct": ("Plata máxima por operación", "% de la cuenta"),
    "stop_margen_pct": ("Stop debajo del último mínimo", "%"),
    "espera_compra_min": ("Espera propia para comprar", "minutos desde la apertura"),
    "salida_en_stop": ("Vende si el precio toca el stop", ""),
    "cerrar_en_el_dia": ("Vende todo antes del cierre", ""),
    "no_vender_perdiendo": ("No vende perdiendo", ""),
    "lotes_maximos": ("Compras abiertas a la vez por empresa", ""),
    "acciones_por_compra": ("Acciones por compra", ""),
    "delta_minimo_neto_por_unidad": ("Ganancia mínima que pide el autor", "centavos por acción"),
    "vender_mitad_en_el_primer_nivel": ("Vende la mitad en el primer nivel", ""),
    "solo_acciones_en_juego": ("Solo compra acciones en juego", ""),
    "exigir_noticia": ("Exige una noticia para comprar", ""),
}


def _del_autor(ident, version, parametros, config):
    """Los números propios del autor, sin los que ya reemplaza un valor de Parámetros."""
    def rige(k):
        # Solo al reconstruir un corte antiguo: entonces mandaba el selector guardado.
        if k == "oscilador_principal" and config.get("elder.oscilador") is not None:
            return False
        return not any(k == f"{t}_{p}" and config.get(clave) is not None for clave in settings.BY_KEY if clave.startswith("tecnica.")
                       for _, t, p in [clave.split(".")])
    return {"id": ident, "version": version, "parametros": {k: v for k, v in (parametros or {}).items() if rige(k)}}


def valores(config, estrategia, empresas, con_iol, relojes=None):
    """Todo lo que influye en ese corte."""
    from .nivel3.decisor import estrategia_proyeccion, usa_comparador_elder
    estrategia = estrategia_proyeccion(estrategia)
    propios = (estrategia.get("configuracion") or {}).get("parametros") or {}
    if usa_comparador_elder(estrategia, config):
        propios = {k: v for k,v in propios.items() if k != "oscilador_principal"} | {"seleccion_onda": "automática por decisión"}

    fijos = {f"{t['id']}.{k}": v for t in (estrategia.get("nivel_1") or {}).get("tecnicas") or [] for k, v in (t.get("parametros") or {}).items()
             if f"tecnica.{t['id']}.{k}" not in settings.BY_KEY}
    return {**{k: config.get(k) for k in settings.BY_KEY if k not in NO_DECIDEN and not (con_iol and k == CAPITAL)},
            AUTOR: _del_autor(*label(estrategia), propios, config),
            DEL_JSON: fijos, EMPRESAS: empresas, **dict(zip((RITMO, RITMO_ORDENES), relojes or (ritmo.simulada(config),) * 2, strict=True))}


def sumar(historial, hora, nuevos):
    """El historial del día con este corte: solo agrega lo que cambió."""
    vigentes = {k: v for x in historial or () for k, v in x["values"].items()}
    cambios = {k: v for k, v in nuevos.items() if k not in vigentes or vigentes[k] != v}
    if vigentes.get("elder.oscilador") is not None and "elder.oscilador" not in nuevos:
        # Una jornada que cruza la actualización no arrastra el selector retirado.
        cambios["elder.oscilador"] = None
    if PERDIDA_VIEJA in vigentes and PERDIDA_VIEJA not in nuevos and vigentes[PERDIDA_VIEJA] != RETIRADO:
        cambios[PERDIDA_VIEJA] = RETIRADO
    return [*(historial or ()), {"stamp": hora, "values": cambios}] if cambios else list(historial or ())


class Guardada:
    """Lo que se sabe de cada corte de una jornada. `cortes`: {hora: valores}; `decidieron`: las horas con decisiones."""

    def __init__(self, cortes, decidieron):
        self.cortes, self.decidieron = dict(sorted(cortes.items())), sorted(decidieron)
        self.ultima = {k: v for x in self.cortes.values() for k, v in x.items()}

    def en(self, hora, actuales):
        """Para recalcular una técnica: lo guardado en ese corte y, si falta, lo último guardado o lo de ahora."""
        return {**actuales, **self.ultima, **self.cortes.get(hora, {})}

    def tramos(self, clave):
        """[(desde qué corte, valor)] de los cortes en que se guardó."""
        salida = []
        for hora, x in self.cortes.items():
            if clave in x and (not salida or salida[-1][1] != x[clave]):
                salida.append((hora, x[clave]))
        return salida

    def faltan(self, clave):
        """[(primer corte, último corte)] que decidieron y no guardaron ese dato."""
        salida, seguido = [], False
        for hora in self.decidieron:
            falta = clave not in self.cortes.get(hora, {})
            if falta and seguido:
                salida[-1][1] = hora
            elif falta:
                salida.append([hora, hora])
            seguido = falta
        return [tuple(x) for x in salida]

    def para_archivo(self, real):
        """Para «Descargar jornada»: qué rigió desde cada corte y de qué cortes no quedó el dato."""
        historial = []
        for hora, x in self.cortes.items():
            historial = sumar(historial, hora, {k: v for k, v in x.items() if not (real and k == CAPITAL)})
        claves = [k for k in (*settings.BY_KEY, AUTOR, DEL_JSON, EMPRESAS, RITMO, RITMO_ORDENES) if k not in NO_DECIDEN and not (real and k == CAPITAL)]
        return {"desde_cada_corte": [{"corte": x["stamp"], "valores": x["values"]} for x in historial],
                "sin_dato_guardado": {k: [list(t) for t in f] for k in claves if (f := self.faltan(k))}}


def leer(historial, cuts, decidieron, tecnicos=None, ultimo=None, originales=None):
    """`cuts`: las horas de todos los cortes. `tecnicos` y `originales`: lo que se guardaba antes de la decisión 247, los parámetros
    técnicos del último corte y los de cada decisión en vivo; completan los cortes que no tienen `historial`."""
    cortes = {h: dict(x) for h, x in (originales or {}).items()}
    if tecnicos and ultimo:
        cortes[ultimo] = {**cortes.get(ultimo, {}), **tecnicos}
    if historial:
        vigentes, pendientes = {}, list(historial)
        for hora in sorted({*cuts, *decidieron, *(x["stamp"] for x in historial)}):
            while pendientes and pendientes[0]["stamp"] <= hora:
                vigentes = {**vigentes, **pendientes.pop(0)["values"]}
            if vigentes:
                cortes[hora] = vigentes
    return Guardada(cortes, decidieron)


def de_la_evidencia(c, run, dia, hasta=None):
    """{hora: valores} de las decisiones en vivo (`auditoria_operativa`), que ya guardaban parte de la configuración."""
    q = sa.select(sa.func.min(sim_audit.c.id)).where(sim_audit.c.run_id == run["id"], sim_audit.c.kind == "DECISION", sim_audit.c.stamp >= dia,
                                                     sim_audit.c.stamp < f"{dia} {hasta or '24'}").group_by(sim_audit.c.stamp)
    filas = c.execute(sa.select(sim_audit.c.stamp, *(sim_audit.c.data[k] for k in ("parametros", "parametros_autor", "estrategia", "comparacion_elder")))
                      .where(sim_audit.c.id.in_(q)))
    salida = {}
    for stamp, parametros, propios, estrategia, comparacion in filas:
        if comparacion and propios:
            propios = {k: v for k,v in propios.items() if k != "oscilador_principal"} | {"seleccion_onda": "automática por decisión"}
        config = {k: v for k, v in (parametros or {}).items() if (k in settings.BY_KEY or k in ("elder.oscilador", PERDIDA_VIEJA)) and k not in NO_DECIDEN}
        salida[stamp[11:]] = {**config, **({AUTOR: _del_autor(estrategia.get("id"), estrategia.get("version"), propios, config)} if estrategia else {})}
    return salida


def en_vivo(c, run, dia, corte, ultima):
    """La de lo que Broker decidió en vivo. `ultima`: lo guardado en `corte`, el último del día."""
    historial, decididos = ultima.get("dayConfig") or [], {d["stamp"] for d in ultima.get("dayDecisions") or ()}
    primero = historial[0]["stamp"] if historial else None
    originales = de_la_evidencia(c, run, dia, primero) if not primero or any(h < primero for h in decididos) else {}
    return leer(historial, {x["stamp"] for x in ultima.get("dayCuts") or ()}, decididos, ultima.get("graphConfig"), corte[11:], originales)


def comparada(fila, decisiones):
    """La del recorrido aparte de una estrategia que solo se compara. `fila`: su último corte guardado."""
    datos = fila.data if fila else {}
    return leer(datos.get("dayConfig"), (), {d["stamp"] for d in decisiones}, datos.get("graphConfig"), fila.stamp[11:] if fila else None)


# --- en la copia ---------------------------------------------------------------------------------------
def _numero(x):
    return f"{x:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".").removesuffix(",00")


def _valor(clave, unidad, v):
    if isinstance(v, bool):
        return "sí" if v else "no"
    if v == RETIRADO:
        return "reemplazado por la pérdida máxima por lote"
    if v is None:
        return "sin límite" if clave in ("nivel4.perdida_maxima_lote_pct", PERDIDA_VIEJA, "nivel4.suba_maxima_compra_pct") else "sin definir"
    if clave in ("nivel2.interprete", "nivel3.proponente"):
        return MOTORES.get(v, v)
    if clave == EMPRESAS:
        return f"partes iguales entre {v}: 1/{v} del saldo más lo invertido (el importe no se escribe porque deja ver el saldo; en cada corte dice cuántas acciones entraban)"
    if clave.startswith("noticias.") and isinstance(v, str):
        return v
    if unidad.startswith("centavos"):
        return f"{_numero(v / 100)} pesos{unidad.removeprefix('centavos')}"
    if isinstance(v, list):
        texto = ", ".join(map(str, v))
    else:
        texto = str(v).replace("_", " ") if isinstance(v, str) else f"{v:g}".replace(".", ",")
    return texto + (f" {unidad}" if unidad and not isinstance(v, str) else "")


def _usa(fichas, conf, config, real):
    """Qué claves cuentan para esos autores y motores."""
    tecnicas = [t for f in fichas for t in (f.get("nivel_1") or {}).get("tecnicas") or []]
    ids, autores = {t["id"] for t in tecnicas}, {label(f)[0] for f in fichas}
    prestados = {f"tecnica.{otra}.{k}" for t in tecnicas  # decisión 115: la ventana de la tendencia la usan otras
                 for otra, k in (getattr(TECNICAS.get(t.get("modulo_ref") or t["id"]), "COMPARTIDOS", None) or {}).values()}
    motores = {v for k in ("nivel2.interprete", "nivel3.proponente") for v in (*(x for _, x in conf.tramos(k)), config.get(k))}

    def cuenta(k):
        if k in NO_DECIDEN or (real and k == CAPITAL):
            return False
        if k.startswith("tecnica."):
            return k.split(".")[1] in ids or k in prestados
        if k.startswith(("elder.", "roberto.")):
            return any(a and a.startswith(k.split(".")[0]) for a in autores)
        if k.startswith("ollama."):
            return bool(motores & {"ollama", "ollama_express"})
        if k == "noticias.elementos_por_empresa":
            return bool(motores & set(IA))
        return True
    return cuenta


def texto(conf, actuales, fichas, real, aparte=False):
    """Las líneas de la copia. `actuales`: los valores de ahora, que solo se escriben aparte y como referencia; `fichas`: las
    estrategias que decidieron ese día; `aparte`: la estrategia se recorre después, solo para comparar."""
    cuenta, notas, sin_dato, cambios = _usa(fichas, conf, actuales, real), {}, [], []
    propias = {EMPRESAS: ("Máximo de plata por empresa", ""), RITMO: ("Cada cuánto decide de verdad, según datos y motor", "minutos"),
               RITMO_ORDENES: ("Cada cuánto cumple órdenes y stops de verdad", "minutos"),
               **({PERDIDA_VIEJA: ("Delta de pérdida diaria por empresa", "centavos por empresa y día")} if conf.tramos(PERDIDA_VIEJA) else {})}

    def linea(clave, nombre, escribir, vigente=None):
        tramos, faltan = conf.tramos(clave), conf.faltan(clave)
        if not tramos:
            sin_dato.append(f"- {nombre}" + (f": hoy {escribir(vigente)}" if clave in actuales else ""))
            return None
        if len(tramos) > 1:
            cambios.append(f"{nombre} ({', '.join(h for h, _ in tramos[1:])})")
        dicho = escribir(tramos[0][1]) if len(tramos) == 1 else "; ".join(f"{escribir(v)} desde las {h}" for h, v in tramos)
        marca = ""
        if faltan:
            marca = f" [{notas.setdefault(tuple(faltan), len(notas) + 1)}]"
        return f"- {nombre}: {dicho}{marca}"

    def grupo(titulo, filas):
        filas = [x for x in filas if x]
        return [f"{titulo}:", *filas] if filas else []

    def parametro(k):
        nombre, unidad = propias.get(k) or settings.BY_KEY[k][1:3]
        if k.startswith("tecnica."):
            nombre = f"{k.split('.')[1].replace('_', ' ')}, {nombre}"
        return linea(k, nombre, lambda v: _valor(k, unidad, v), actuales.get(k))
    agrupadas = {k for _, claves in GRUPOS for k in claves}
    decidio, *autores = _autores(conf, linea) or [None]
    cuerpo = [decidio] if decidio else []
    for titulo, claves in GRUPOS:
        cuerpo += grupo(titulo, [parametro(k) for k in claves if k in propias or k in settings.BY_KEY and cuenta(k)])
    cuerpo += autores
    if cuenta("elder.oscilador") and conf.tramos("elder.oscilador"):
        cuerpo += grupo("Configuración histórica de Elder (selector anterior)",
                        [linea("elder.oscilador", "Oscilador de la segunda pantalla",
                               lambda v: _valor("elder.oscilador", "", v) if v is not None else "no aplica; rige N3")])
    cuerpo += grupo("Ajustes del autor en Parámetros", [parametro(k) for k in settings.BY_KEY if k.startswith(("elder.", "roberto.")) and cuenta(k)])
    cuerpo += grupo("Nivel 1 · Técnicas", [parametro(k) for k in settings.BY_KEY if k.startswith("tecnica.") and cuenta(k)])
    cuerpo += grupo("Otros", [parametro(k) for k in settings.BY_KEY
                              if k not in agrupadas and not k.startswith(("elder.", "roberto.", "tecnica.")) and cuenta(k)])
    lineas = ["", "PARÁMETROS Y LÍMITES QUE INFLUYEN EN LAS DECISIONES (los guardados en cada corte, no los de ahora)"]
    if aparte:
        lineas.append("Esta estrategia no opera: Broker recorre el día aparte, así que son los valores con que se hizo ese recorrido.")
    lineas.append(f"Cambiaron durante la rueda: {'; '.join(cambios)}." if cambios else
                  "Ninguno cambió durante la rueda." if not notas and not sin_dato else "No consta ningún cambio en lo que quedó guardado.")
    lineas += cuerpo
    for faltan, n in notas.items():
        lineas.append(f"[{n}] Sin dato guardado en los cortes {_rangos(faltan)}: no se sabe qué valor regía ahí.")
    if sin_dato:
        lineas += ["NO QUEDÓ GUARDADO en ningún corte de esta jornada. Lo que dice «hoy» es el valor actual, solo de referencia; puede no ser el que regía:", *sin_dato]
    return lineas


def _rangos(faltan):
    return ", ".join(f"de las {a}" if a == b else f"de las {a} a las {b}" for a, b in faltan)


def _autores(conf, linea):
    """Los números que cada estrategia trae en su ficha y que no se tocan desde Parámetros."""
    tramos = conf.tramos(AUTOR)
    if not tramos:
        linea(AUTOR, "Números propios del autor", str)
        return []
    lineas = [linea(AUTOR, "Estrategia que decidió", lambda v: f"{v['id']}, versión {v['version']}")]
    for i, (hora, a) in enumerate(tramos):
        lineas.append(f"Nivel 3 · Números propios de {a['id']} {a['version']}" + (f", desde las {hora}" if len(tramos) > 1 else "") + ":")
        for k, v in {**a["parametros"], "espera_compra_min": a["parametros"].get("espera_compra_min")}.items():
            nombre, unidad = DEL_AUTOR.get(k, (k.replace("_", " ").capitalize(), ""))
            lineas.append(f"- {nombre}: " + ("no tiene, rige la espera general" if k == "espera_compra_min" and v is None else _valor(k, unidad, v)))
        fijos = next((x.get(DEL_JSON) for h, x in conf.cortes.items() if h >= hora and x.get(AUTOR) == a and x.get(DEL_JSON)), None)
        for k, v in (fijos or {}).items():
            tecnica, dato = k.split(".", 1)
            lineas.append(f"- {tecnica.replace('_', ' ')}, {dato.replace('_', ' ')}: {_valor(k, '', v)}")
    return lineas
