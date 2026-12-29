"""Noticias gratis en el grafo, en horario y sin IA (decisión 255, #20): cuándo se busca, qué queda guardado y cómo se muestra.

Las notas se guardan aparte de las versiones del grafo, que son lo único que leen los niveles 2 y 3 y el control de Aziz. Se suman al grafo
recién al mostrarlo: por eso no pueden influir en una compra ni en una venta, ni dan por cubierto el día anterior (I-040)."""

import hashlib
import logging
import threading
import time
from datetime import datetime, timedelta

import sqlalchemy as sa
from cryptography.fernet import InvalidToken

from . import listas, news, news_feeds, reposo
from .news_subgraph import resolve_entities
from .news_topics import NOMBRES, SIN_TEMA, explicar, tema
from .simulation import ZONE, clock_label
from .store import (
    accounts,
    audit,
    connect_insert,
    free_news_keys,
    free_news_notes,
    free_news_runs,
    transaction,
)

logger = logging.getLogger(__name__)
CIERRE = 1020  # 17:00: desde ahí no se busca más hasta la rueda siguiente
NOVEDADES = (615, *range(690, CIERRE, 60))  # 10:15, antes de que abra la rueda, y cada hora de 11:30 a 16:30
GRAFO = 525  # 8:45: con las tres búsquedas hechas, el grafo del día está armado
FUENTES = {  # horarios elegidos por el titular; Yahoo no tiene página de medios argentinos y GNews gratis llega con 12 h de atraso
    "gnews": ("GNews", (480,)), "ambito": ("Ámbito", (495, *NOVEDADES)), "yahoo": ("Yahoo", (510, *NOVEDADES)),
}
INTENTOS, REINTENTO = 3, 10 * 60  # por horario, y segundos entre uno y otro
COLGADA = 10 * 60  # segundos: una búsqueda que no terminó en este tiempo quedó cortada
ATRAS = timedelta(days=4)  # cubre el fin de semana; lo que ya estaba no se repite
MOSTRAR, POR_EMPRESA = timedelta(days=7), 10
CONSERVAR = timedelta(days=365)  # un año: la calibración de un día anterior también las lleva (decisión 258)
PAUSA = {"gnews": 1.2, "yahoo": 0.3}  # segundos entre pedidos: GNews gratis admite uno por segundo


# --- La clave de GNews ----------------------------------------------------------------------------------------------

def clave(c):
    fila = c.execute(sa.select(free_news_keys).where(free_news_keys.c.source == "gnews")).mappings().first()
    if not fila:
        return None
    try:
        return news.cipher().decrypt(fila["secret"].encode()).decode()
    except (InvalidToken, OSError, ValueError):
        return ""


def publica(c):
    """Lo que ve el dueño: el nombre y cómo termina, nunca la clave."""
    fila = c.execute(sa.select(free_news_keys).where(free_news_keys.c.source == "gnews")).mappings().first()
    return {"name": fila["name"], "ending": news.key_ending(fila["secret"])} if fila else None


def guardar_clave(db, account, nombre, nueva):
    """Cambia el nombre, la clave o las dos. Una clave nueva se comprueba antes con un pedido. Devuelve un aviso o «»."""
    aviso = ""
    with db.connect() as c:
        if not news.is_admin(c, account):
            raise PermissionError()
        if not nueva and not publica(c):
            raise ValueError("Pegá la clave de GNews.")
    if nueva:
        try:
            news_feeds.gnews(nueva, ("YPF",), datetime.now(ZONE) - ATRAS)
        except news_feeds.Bloqueo:
            aviso = "Se guardó sin comprobar: la red de esta PC no deja entrar a GNews."
        except news_feeds.Falla as e:
            if any(f"HTTP {x}" in str(e) for x in (400, 401)):
                raise ValueError("GNews rechazó la clave. Copiala de nuevo, completa.") from None
            aviso = f"Se guardó sin comprobar: {e}."
    with transaction(db) as c:
        valores = {"name": " ".join(nombre.split())}
        if nueva:
            valores |= {"secret": news.cipher(create=True).encrypt(nueva.encode()).decode(), "updated_at": int(time.time())}
        if not c.execute(free_news_keys.update().where(free_news_keys.c.source == "gnews").values(**valores)).rowcount:
            if not nueva:
                raise ValueError("Pegá la clave de GNews.")
            c.execute(free_news_keys.insert().values(source="gnews", **valores))
        audit(c, account, "Noticias", "Clave de GNews guardada" if nueva else "Nombre de la clave de GNews actualizado")
    return aviso


def borrar_clave(db, account):
    with transaction(db) as c:
        if not news.is_admin(c, account):
            raise PermissionError()
        c.execute(free_news_keys.delete().where(free_news_keys.c.source == "gnews"))
        audit(c, account, "Noticias", "Clave de GNews eliminada")


# --- Cuándo toca ----------------------------------------------------------------------------------------------------

def _corridas(c, dia, fuente):
    t = free_news_runs
    return [dict(r) for r in c.execute(sa.select(t).where(t.c.day == dia, t.c.source == fuente).order_by(t.c.at, t.c.id)).mappings()]


def _desde_la_clave(c, fuente):
    """Los intentos hechos con otra clave no cuentan: con una nueva se vuelve a buscar enseguida."""
    return (c.scalar(sa.select(free_news_keys.c.updated_at).where(free_news_keys.c.source == fuente)) or 0) if fuente == "gnews" else 0


def pendiente(c, fuente, now):
    """El horario que toca buscar ahora, o None. Si Broker se abrió tarde, el último que ya pasó."""
    minuto = now.hour * 60 + now.minute
    if not news.market_day(now.date()) or minuto >= CIERRE:
        return None
    if fuente == "gnews" and not clave(c):
        return None
    horario = max((h for h in FUENTES[fuente][1] if h <= minuto), default=None)
    if horario is None:
        return None
    ahora = int(now.timestamp())
    previas = [r for r in _corridas(c, now.date().isoformat(), fuente) if r["at"] >= _desde_la_clave(c, fuente)]
    if any(r["status"] == "running" and ahora - r["at"] < COLGADA for r in previas):
        return None
    previas = [r for r in previas if r["slot"] == horario]
    if any(r["status"] in ("ok", "warning") for r in previas) or len(previas) >= INTENTOS:
        return None
    return horario if not previas or ahora - previas[-1]["at"] >= REINTENTO else None


# --- Buscar ---------------------------------------------------------------------------------------------------------

def empresas(c):
    """{símbolo: (símbolo en EE. UU., nombres, argentina)} de lo que sigue cualquier cuenta: las notas son públicas."""
    salida = {}
    for account in c.scalars(sa.select(accounts.c.id)).all():
        for modo in ("real", "simulation"):
            for r in listas.leer(c, account, modo):
                salida.setdefault(r["symbol"], news_feeds.empresa(r["symbol"], r["name"], r["kind"]))
    return salida


def buscar(fuente, seguidas, desde, secreto=None, dormir=time.sleep):
    """([(símbolo, nota)], pedidos hechos, [fallas])."""
    notas, fallas = [], []
    if fuente == "ambito":
        partes = [(canal, lambda canal=canal: news_feeds.ambito(canal)) for canal in news_feeds.CANALES]
    elif fuente == "gnews":
        partes = [(s, lambda n=nombres: news_feeds.gnews(secreto, n, desde)) for s, (_, nombres, argentina) in seguidas.items() if argentina and nombres]
    else:
        partes = [(s, lambda u=afuera, n=nombres: news_feeds.yahoo(u, n, desde)) for s, (afuera, nombres, _) in seguidas.items() if afuera and nombres]
    for i, (parte, pedir) in enumerate(partes):
        if i:
            dormir(PAUSA.get(fuente, 0))
        try:
            traidas = pedir()
        except news_feeds.Falla as e:
            fallas.append(f"{parte}: {e}")
            if news_feeds.definitiva(str(e)):
                fallas += [f"{p}: {e}" for p, _ in partes[i + 1:]]
                break
            continue
        if fuente == "ambito":
            notas += [(s, n) for n in traidas if n["fecha"] >= desde for s, (_, nombres, _) in seguidas.items()
                      if news_feeds.nombra(nombres, n["titulo"] + " " + n["resumen"])]
        else:
            notas += [(parte, n) for n in traidas]
    return notas, len(partes), fallas


def correr(db, fuente, now, dormir=time.sleep):
    """Hace la búsqueda que toque y anota cómo salió. La red se usa sin tener tomada la base."""
    dia, inicio = now.date().isoformat(), int(now.timestamp())
    with transaction(db) as c:
        horario = pendiente(c, fuente, now)
        if horario is None:
            return None
        secreto, seguidas = clave(c) if fuente == "gnews" else None, empresas(c)
        t = free_news_runs
        fila = c.execute(t.insert().values(day=dia, source=fuente, slot=horario, at=inicio, status="running", detail="", found=0, new=0)).inserted_primary_key[0]
    try:
        notas, pedidos, fallas = buscar(fuente, seguidas, now - ATRAS, secreto, dormir)
        estado = "ok" if not fallas else "error" if len(fallas) >= pedidos else "warning"
        detalle = "" if not fallas else fallas[0].split(": ", 1)[1] if estado == "error" else f"faltó {', '.join(f.split(':')[0] for f in fallas)}"
    except Exception as e:  # noqa: BLE001 - una fuente gratuita no puede frenar nada
        logger.warning("Noticias gratis: %s interrumpida (%s)", fuente, type(e).__name__)
        notas, estado, detalle = [], "error", "la búsqueda se interrumpió"
    with transaction(db) as c:
        nuevas = 0
        for simbolo, n in notas:
            nuevas += c.execute(connect_insert(c)(free_news_notes).values(
                symbol=simbolo, digest=hashlib.sha256(n["url"].encode()).hexdigest(), source=fuente, title=n["titulo"], medium=n["medio"], url=n["url"],
                summary=n["resumen"], published_at=int(n["fecha"].timestamp()), found_at=inicio,
            ).on_conflict_do_nothing(index_elements=[free_news_notes.c.symbol, free_news_notes.c.digest])).rowcount
        c.execute(free_news_notes.delete().where(free_news_notes.c.published_at < int((now - CONSERVAR).timestamp())))
        c.execute(t.update().where(t.c.id == fila).values(status=estado, detail=detalle[:255], found=len(notas), new=nuevas))
    print(f"Noticias: {FUENTES[fuente][0]} de las {clock_label(horario)}: " + (f"{nuevas} nuevas." if estado != "error" else f"no se pudo ({detalle})."), flush=True)
    return estado


def mirar(db):
    def ciclo():
        while True:
            for fuente in FUENTES:
                try:
                    correr(db, fuente, datetime.now(ZONE))
                except Exception as exc:  # noqa: BLE001 - se vuelve a intentar en la próxima pasada
                    logger.warning("Noticias gratis sin revisar (%s)", type(exc).__name__)
            reposo.dormir(20)
    hilo = threading.Thread(target=ciclo, daemon=True, name="noticias-gratis")
    hilo.start()
    return hilo


# --- Lo que se ve ---------------------------------------------------------------------------------------------------

def _cuantas(n):
    return "ninguna nueva" if not n else "1 nueva" if n == 1 else f"{n} nuevas"


def paso(c, fuente, now):
    """Un círculo de la línea de tiempo, con los estados y colores de siempre (decisión 95)."""
    nombre, horarios = FUENTES[fuente]
    ahora, minuto = int(now.timestamp()), now.hour * 60 + now.minute
    base = {"key": fuente, "label": nombre, "planned": clock_label(horarios[0]), "actual": None, "status": "pending", "next": None}
    if not news.market_day(now.date()):
        return {**base, "detail": "Hoy no hay rueda: no se buscan noticias."}
    sin_clave = fuente == "gnews" and not clave(c)
    siguiente = None if sin_clave else next((clock_label(h) for h in horarios if h > minuto), None)
    corridas = _corridas(c, now.date().isoformat(), fuente)
    if not corridas:
        detalle = ("Falta la clave de GNews. El dueño la carga en Parámetros › Noticias." if sin_clave else
                   "Hoy no se buscó: Broker estuvo apagado durante la rueda." if minuto >= CIERRE else
                   "Todavía no se buscó." if minuto < horarios[0] else "Se busca en instantes.")
        return {**base, "detail": detalle, "next": siguiente}
    ultima = corridas[-1]
    base |= {"actual": f"{datetime.fromtimestamp(ultima['at'], ZONE):%H:%M}", "next": siguiente}
    if ultima["status"] == "running" and ahora - ultima["at"] < COLGADA:
        return {**base, "status": "running", "detail": "Buscando noticias."}
    total = " Hoy: " + "; ".join(
        f"{datetime.fromtimestamp(r['at'], ZONE):%H:%M}, {_cuantas(r['new']) if r['status'] in ('ok', 'warning') else 'no se pudo'}"
        for r in corridas) + "." if len(corridas) > 1 else ""
    if ultima["status"] == "ok":
        return {**base, "status": "ok", "detail": f"Conectó bien: {_cuantas(ultima['new'])}.{total}"}
    if ultima["status"] == "warning":
        return {**base, "status": "warning", "detail": f"Conectó, pero {ultima['detail']}. Trajo {_cuantas(ultima['new'])}.{total}"}
    motivo = ultima["detail"] or "la búsqueda se interrumpió"
    # ámbar: se reintenta solo; rojo: en este horario no va a volver a probar
    intentos = sum(r["slot"] == ultima["slot"] and r["at"] >= _desde_la_clave(c, fuente) for r in corridas)
    insiste = not sin_clave and minuto < CIERRE and intentos < INTENTOS
    return {**base, "status": "warning" if insiste else "error",
            "detail": f"No se pudo: {motivo}.{' Vuelve a probar en unos minutos.' if insiste else ''}{total}"}


def pasos(c, now):
    return [paso(c, fuente, now) for fuente in FUENTES]


def _y(nombres):
    return " y ".join(filter(None, [", ".join(nombres[:-1]), nombres[-1]]))


def linea(c, now, con_ia):
    """Las tres búsquedas y, después, si con ellas se armó hoy el grafo (decisión 256). `con_ia` es el paso que ya armaba news_step."""
    tres = pasos(c, now)
    if not news.market_day(now.date()):
        return [*tres, con_ia]
    usadas = {f: p for f, p in zip(FUENTES, tres) if f != "gnews" or clave(c)}
    dia, cerro = now.date().isoformat(), now.hour * 60 + now.minute >= CIERRE
    corridas = {f: _corridas(c, dia, f) for f in usadas}
    buenas = {f: [r for r in rs if r["status"] in ("ok", "warning")] for f, rs in corridas.items()}
    conectaron = [FUENTES[f][0] for f in usadas if buenas[f]]
    faltan = [f for f in usadas if not buenas[f]]
    nuevas = _cuantas(sum(r["new"] for rs in buenas.values() for r in rs))
    if not faltan:
        estado, detalle = "ok", f"Armado hoy con {_y(conectaron)}: {nuevas}."
    elif any(usadas[f]["status"] == "running" for f in faltan):
        estado, detalle = "running", "Armando el grafo de hoy."
    elif not cerro and any(not corridas[f] for f in faltan):
        estado = "pending"
        detalle = f"Todavía no está completo: ya buscó en {_y(conectaron)} y falta {_y([FUENTES[f][0] for f in faltan])}." if conectaron else "Hoy todavía no se armó."
    elif conectaron:
        estado, detalle = "warning", f"Armado hoy solo con {_y(conectaron)}: {nuevas}. No se pudo con {_y([FUENTES[f][0] for f in faltan])}."
    elif any(corridas.values()):
        insiste = any(usadas[f]["status"] == "warning" for f in faltan)
        estado, detalle = "warning" if insiste else "error", "Hoy no se armó: ninguna fuente conectó." + (" Vuelve a probar en unos minutos." if insiste else "")
    else:
        estado, detalle = "pending", "Hoy no se armó: Broker estuvo apagado durante la rueda."
    if "gnews" not in usadas:
        detalle += " GNews no participa: falta su clave."
    ultima = max((r["at"] for rs in buenas.values() for r in rs), default=None)
    return [*tres, {**con_ia, "planned": clock_label(GRAFO), "status": estado,
                    "actual": f"{datetime.fromtimestamp(ultima, ZONE):%H:%M}" if ultima else None,
                    "detail": f"{detalle} Búsqueda con IA: {con_ia['detail']}",
                    "next": min((p["next"] for p in usadas.values() if p["next"]), default=None)}]


def alertas(c, now):
    """Para «Alertas»: las fuentes que hoy fallaron en su última búsqueda."""
    return [{"source": p["label"], "text": f"Noticias de {p['label']}. {p['detail']}"} for p in pasos(c, now) if p["status"] in ("warning", "error")]


def del_dia(c, dia, simbolos):
    """Lo de ese día para la calibración (decisión 258): cada búsqueda y las notas nuevas de esas empresas, con las palabras que decidieron el
    tema. Se explica con la lista de palabras de ahora, igual que en el grafo."""
    inicio = datetime.fromisoformat(dia).replace(tzinfo=ZONE)
    desde, hasta = (int(d.timestamp()) for d in (inicio, inicio + timedelta(days=1)))
    t, notas = free_news_notes, {}
    for f in c.execute(sa.select(t).where(t.c.symbol.in_(list(simbolos)), t.c.found_at >= desde, t.c.found_at < hasta)
                       .order_by(t.c.found_at, t.c.source, t.c.published_at.desc(), t.c.digest, t.c.symbol)).mappings():
        if f["digest"] in notas:
            notas[f["digest"]]["empresas"].append(f["symbol"])
            continue
        valor, palabras, lugar, otros = explicar(f["title"], f["summary"])
        notas[f["digest"]] = {
            "empresas": [f["symbol"]], "fuente": FUENTES[f["source"]][0], "hora": f"{datetime.fromtimestamp(f['found_at'], ZONE):%H:%M}",
            "publicada": f"{datetime.fromtimestamp(f['published_at'], ZONE):%Y-%m-%d %H:%M}", "medio": f["medium"], "titulo": f["title"], "resumen": f["summary"],
            "enlace": f["url"], "tema": valor, "palabras": palabras, "decidio": lugar, "otros_temas": [{"tema": v, "palabras": p} for v, p in otros]}
    return {"busquedas": [{"fuente": FUENTES[f][0], "hora": f"{datetime.fromtimestamp(r['at'], ZONE):%H:%M}", "estado": r["status"], "detalle": r["detail"], "nuevas": r["new"]}
                          for f in FUENTES for r in _corridas(c, dia, f)], "notas": list(notas.values())}


def rubros(c, account, simbolos):
    """{rubro: [símbolos]} según las uniones empresa–sector que la IA o una carga a mano dejaron en el grafo de la cuenta. Broker no guarda
    el rubro de cada empresa: donde el grafo no lo dice, falta, y no se supone."""
    from . import news_external

    grafo = news.graph(c, account)
    if not grafo:
        return {}
    sectores = {n["id"]: n["label"] for n in grafo["nodes"] if n.get("kind") == "sector"}
    nombres, salida = news_external.empresas(c, account), {}
    for s in simbolos:
        propios = set(resolve_entities(grafo, s, nombres.get(s, s)))
        for e in grafo["edges"]:
            sector = e["to"] if e["from"] in propios else e["from"] if e["to"] in propios else None
            if sector in sectores and s not in salida.setdefault(sectores[sector], []):
                salida[sectores[sector]].append(s)
    return salida


def _nota_en_texto(n):
    tema_ = "" if n["tema"] == SIN_TEMA else (
        f"{NOMBRES[n['tema']]}, por «{n['palabras']}»{' en el resumen' if n['decidio'] == 'resumen' else ''}"
        + "".join(f"; también coincidía {NOMBRES[o['tema']]}, por «{o['palabras']}»" for o in n["otros_temas"]) + " | ")
    corto = n["resumen"][:200] if n["tema"] == SIN_TEMA or n["decidio"] == "resumen" else ""  # solo donde ayuda a ver qué se escapó
    return f"- {n['hora']} {n['fuente']} | {', '.join(n['empresas'])} | {tema_}{n['titulo']} ({n['medio'] or 'sin medio'}, {n['publicada']})" + (f" Resumen: {corto}" if corto else "")


def en_texto(c, dia, simbolos, rubros_=None, sola=None):
    """La misma información, para «Copiar» y «Calibración». Con `sola`, las notas de esa empresa y, aparte, las de las otras de su rubro."""
    rubros_ = rubros_ or {}
    if sola:
        propios = {r: [s for s in ss if s != sola] for r, ss in rubros_.items() if sola in ss}
        hermanas = sorted({s for ss in propios.values() for s in ss})
        simbolos = [sola]
    d = del_dia(c, dia, simbolos)
    lineas = ["", "NOTICIAS GRATUITAS DE ESE DÍA (no cambian compras ni ventas; el tema se reconoce por palabras, sin IA, y puede estar mal)"]
    for nombre, _ in FUENTES.values():
        hechas = [b for b in d["busquedas"] if b["fuente"] == nombre]
        lineas.append(f"Búsquedas de {nombre}: " + ("; ".join(
            f"{b['hora']} " + (f"FALLÓ ({b['detalle'] or 'se interrumpió'})" if b["estado"] == "error" else "quedó sin terminar" if b["estado"] == "running"
                               else _cuantas(b["nuevas"]) + (f", INCOMPLETA ({b['detalle']})" if b["estado"] == "warning" else "")) for b in hechas)
            if hechas else "ninguna") + ".")
    con, sin = ([n for n in d["notas"] if (n["tema"] == SIN_TEMA) == falta] for falta in (False, True))
    lineas += [f"Con tema ({len(con)}):", *map(_nota_en_texto, con), f"Sin clasificar ({len(sin)}):", *map(_nota_en_texto, sin)]
    if not sola:
        sin_rubro = [s for s in simbolos if not any(s in ss for ss in rubros_.values())]
        return [*lineas, "Rubros según el grafo: " + ("; ".join(f"{r}: {', '.join(ss)}" for r, ss in sorted(rubros_.items())) or "ninguno") + "."
                + (f" Sin rubro conocido: {', '.join(sin_rubro)}." if sin_rubro else "")]
    if not propios:
        return [*lineas, f"Del mismo rubro: no se sabe, el grafo no dice el rubro de {sola}."]
    suyas = {n["enlace"] for n in d["notas"]}
    otras = [n for n in del_dia(c, dia, hermanas)["notas"] if n["enlace"] not in suyas] if hermanas else []
    return [*lineas, f"Del mismo rubro, según el grafo ({', '.join(sorted(propios))}; otras empresas seguidas: {', '.join(hermanas) or 'ninguna'}) ({len(otras)}):",
            *(_nota_en_texto(n) + (" [sin clasificar]" if n["tema"] == SIN_TEMA else "") for n in otras)]


_JUNTOS = {}  # {(base, cuenta): (marca, grafo)}: la pantalla lo pide cada pocos segundos y rara vez cambia


def en_el_grafo(c, account, base, now=None):
    """El grafo de la cuenta con las notas gratis de sus empresas, solo para mirar. Sin notas, el mismo que había."""
    from . import news_external

    now = now or datetime.now(ZONE)
    seguidas = news_external.empresas(c, account)
    t = free_news_notes
    filas = c.execute(sa.select(t).where(t.c.symbol.in_(list(seguidas)), t.c.published_at >= int((now - MOSTRAR).timestamp()))
                      .order_by(t.c.published_at.desc(), t.c.digest)).mappings().all()
    if not filas:
        return base
    marca = (base and (base.get("generatedAt"), len(base["nodes"]), len(base["edges"]), len(base["sources"])), len(filas),
             max(f["found_at"] for f in filas), filas[0]["digest"], filas[-1]["digest"], tuple(seguidas.items()))
    llave = (str(c.engine.url), account)
    if llave in _JUNTOS and _JUNTOS[llave][0] == marca:
        return _JUNTOS[llave][1]
    nodos, aristas, fuentes, lugar, cuantas = {}, [], [], {}, {}
    for f in filas:
        simbolo = f["symbol"]
        if cuantas.get(simbolo, 0) >= POR_EMPRESA:
            continue
        cuantas[simbolo] = cuantas.get(simbolo, 0) + 1
        nombre = FUENTES[f["source"]][0]
        if f["digest"] not in lugar:
            lugar[f["digest"]] = len(fuentes)
            fuentes.append({"title": f"{f['medium'] or nombre}: {f['title']}", "url": f["url"], "origin": "gratuita", "feed": nombre, "publishedAtBasis": "declared",
                            "publishedAt": datetime.fromtimestamp(f["published_at"], ZONE).date().isoformat()})
            nodos[f["digest"]] = {"id": f["digest"], "label": f["title"], "kind": "noticia", "detail": f["summary"] or f"Publicada por {f['medium'] or nombre}.",
                                  "eventDate": None, "validFrom": None, "validTo": None, "confirmation": None, "incorporatedAt": f["found_at"], "sources": [lugar[f["digest"]]],
                                  "topic": tema(f["title"], f["summary"])}  # decisión 257: de qué trata; no lo usa ninguna estrategia
        if simbolo not in nodos:
            # si el grafo ya conoce a la empresa con otro nombre, la nota va a ese nodo y no a uno repetido
            conocida = next((n for i in resolve_entities(base, simbolo, seguidas[simbolo]) for n in base["nodes"] if n["id"] == i), None) if base else None
            nodos[simbolo] = {"id": simbolo, "label": conocida["label"] if conocida else seguidas[simbolo], "kind": "empresa", "sources": [],
                              "detail": conocida["detail"] if conocida else seguidas[simbolo], "incorporatedAt": f["found_at"]}
        nodos[simbolo]["sources"].append(lugar[f["digest"]])
        aristas.append({"from": f["digest"], "to": simbolo, "label": "menciona a", "sources": [lugar[f["digest"]]]})
    junto = news.merge_graph(base, {"nodes": list(nodos.values()), "edges": aristas, "sources": fuentes})
    junto = {**(base or {"model": "Fuentes gratuitas, sin IA", "provider": "GRATIS"}), **{k: junto[k] for k in (
        "nodes", "edges", "sources", "evidence", "impacts", "corporateEvents")}}
    junto["generatedAt"] = max(junto.get("generatedAt") or 0, max(f["found_at"] for f in filas))
    _JUNTOS[llave] = (marca, junto)
    return junto
