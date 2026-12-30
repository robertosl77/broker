r"""Compara los motores de Broker en los mismos casos: mecánico, Ollama express y Ollama, y un Ollama que razona antes de contestar.

  .venv\Scripts\python.exe -m scripts.comparar_motores                     -> con los precios de IOL que guardó Broker
  .venv\Scripts\python.exe -m scripts.comparar_motores --broker ..\broker  -> desde otra carpeta, con los precios de esa instalación
  .venv\Scripts\python.exe -m scripts.comparar_motores --simulado          -> con días simulados
  .venv\Scripts\python.exe -m scripts.comparar_motores --jornada C:\...\jornada.json   -> con archivos de «Descargar jornada» de otra PC

Cada caso es una empresa en un corte. El motor recibe solo lo que se sabía a esa hora y se lo compara con lo que hizo el precio
hasta el cierre. Usa los motores de `backend/` tal como los usa Broker, con las reglas de la estrategia activa y sin noticias, para
que todos partan de la misma información. Primero corren el mecánico y express en todos los casos; después, los dos lentos en los
que entren en `--minutos`. Va guardando: si se corta, el mismo comando sigue donde estaba.

Lee la base de Broker sin escribirla, no envía órdenes y no guarda saldos ni tenencias. El precio de una sola rueda no alcanza para
dar por bueno a un motor: las empresas suben y bajan juntas."""

import argparse
import json
import os
import socket
import sqlite3
import sys
from datetime import datetime
from pathlib import Path
from random import Random
from time import monotonic

import requests
import sqlalchemy as sa
from dotenv import dotenv_values

from backend import ollama_cliente, scenario, seguimiento, settings, store, strategies
from backend.config import puerto_local
from backend.iol import mercado
from backend.nivel2 import express, proyector
from backend.nivel3 import decisor
from backend.simulation_inputs import (
    BARRAS_POR_RUEDA,
    HORA_CIERRE,
    ZONA,
    datos_nivel1,
    indice_barra,
)

RAIZ = Path(__file__).resolve().parent.parent
RAPIDOS, LENTOS = ("mecanico", "ollama_express"), ("ollama", "ollama_razonado")
NOMBRES = {"mecanico": "Mecánico", "ollama_express": "Ollama express", "ollama": "Ollama", "ollama_razonado": "Ollama con razonamiento"}
DIAS_SIMULADOS = ("2026-12-15", "2026-12-16", "2026-12-17")
LOTE = {"id": 1, "cantidad": 1}


def argumentos(lista=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--broker", type=Path, default=RAIZ, help="Carpeta de la instalación de Broker cuyos precios se usan")
    p.add_argument("--simulado", action="store_true")
    p.add_argument("--jornada", type=Path, nargs="+", help="Archivos de «Descargar jornada»: traen los precios sin cuentas, claves ni saldos")
    p.add_argument("--dias", help="Separados por coma; si falta, las últimas ruedas completas guardadas (hasta 3)")
    p.add_argument("--horas", default="11:30,13:00,14:30,16:00")
    p.add_argument("--estrategia", help="Si falta, la activa en Broker")
    p.add_argument("--motores", default=",".join(RAPIDOS + LENTOS))
    p.add_argument("--modelo", help="Si falta, el de Parámetros o granite4.2:8b")
    p.add_argument("--minutos", type=float, default=90, help="Tiempo para los dos motores lentos")
    p.add_argument("--salida", type=Path, default=Path("comparacion_motores.json"))
    return p.parse_args(lista)


# --- Datos ---------------------------------------------------------------------------------------------------------

def archivo_de_base(carpeta):
    """El SQLite que usa esa instalación, según su .env."""
    url, env = os.getenv("BROKER_DEMO_DB"), carpeta / ".env"
    if env.exists():
        for linea in env.read_text(encoding="utf-8-sig").splitlines():
            clave, _, valor = linea.partition("=")
            if clave.strip() == "BROKER_DEMO_DB" and valor.strip():
                url = valor.strip().strip("\"'")
    if not url:
        return carpeta / "broker-demo.db"
    if not url.startswith("sqlite:///"):
        raise SystemExit("La base de Broker no es SQLite: esta prueba todavía no la puede leer. Usá --simulado.")
    return (carpeta / url.removeprefix("sqlite:///")).resolve()


def copiar_precios(archivo):
    """(copia en memoria, cuenta conectada a IOL o None). Copia solo precios, empresas, parámetros y estrategia activa. El original se
    abre en modo de solo lectura."""
    memoria = sa.create_engine("sqlite://", poolclass=sa.pool.StaticPool, connect_args={"check_same_thread": False})
    store.initialize(memoria)
    origen = sqlite3.connect(f"{archivo.as_uri()}?mode=ro", uri=True, timeout=60)
    origen.row_factory = sqlite3.Row
    try:
        with memoria.begin() as c:
            for tabla in (store.market_ticks, store.market_daily, store.watchlist, store.account_companies, store.settings, store.strategy_terms):
                presentes = {f["name"] for f in origen.execute(f'PRAGMA table_info("{tabla.name}")')}
                columnas = [x.name for x in tabla.columns if x.name in presentes]
                if not columnas:
                    continue
                filas = [dict(f) for f in origen.execute(f'SELECT {", ".join(columnas)} FROM "{tabla.name}"')]
                if tabla is store.settings:
                    filas = [{**f, "value": json.loads(f["value"]) if isinstance(f["value"], str) else f["value"]} for f in filas if f["key"] in settings.BY_KEY]
                c.execute(tabla.delete())
                if filas:
                    c.execute(tabla.insert(), filas)
        hay = origen.execute("SELECT 1 FROM sqlite_master WHERE name = 'broker_iol_accounts'").fetchone()
        cuenta = origen.execute("SELECT account_id FROM broker_iol_accounts WHERE secret != '' ORDER BY account_id LIMIT 1").fetchone() if hay else None
    finally:
        origen.close()
    return memoria, cuenta["account_id"] if cuenta else None


def leer_jornadas(archivos):
    """(foto, días completos, parámetros, estrategia) de los archivos de «Descargar jornada». Rigen los de la última."""
    jornadas = {}
    for archivo in archivos:
        try:
            j = json.loads(archivo.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as e:
            raise SystemExit(f"No pude leer {archivo}: {e}") from e
        if not isinstance(j, dict) or j.get("formato") != "broker-jornada-1" or j.get("fuente"):
            raise SystemExit(f"{archivo} no es un archivo de «Descargar jornada» con precios reales.")
        jornadas[j["dia"]] = j

    def foto(stamp):
        """Los precios hasta ese corte, sin nada posterior."""
        n = indice_barra(stamp) + 1
        return {"assets": [{**a, **{k: (a.get(k) or [])[:n] for k in ("prices", "volume", "volume_day", "lows", "highs")}, "annual_version": "iol",
                            "missing": [i for i in a.get("missing") or () if i < n], "stale": n - 1 in (a.get("missing") or ())}
                           for a in jornadas[stamp[:10]]["precios"] if a.get("prices") and a.get("annual")]}
    completas = sorted(d for d, j in jornadas.items() if any(len(a.get("prices") or ()) >= BARRAS_POR_RUEDA - 2 for a in j["precios"]))
    ultima = jornadas[max(jornadas)]
    por_corte = ultima.get("estrategia_por_corte") or {}
    return foto, completas, ultima.get("parametros") or {}, por_corte[max(por_corte)] if por_corte else None


def dias_completos(c):
    """Las ruedas guardadas que llegaron al cierre."""
    ultimos = c.execute(sa.select(store.market_ticks.c.day, sa.func.max(store.market_ticks.c.second)).group_by(store.market_ticks.c.day)).all()
    return sorted(d for d, s in ultimos if s >= mercado.HASTA - 600)


def armar_casos(foto, dias, horas):
    """Una empresa en un corte, con lo que se sabía a esa hora (`datos`) y lo que pasó después (`resto`)."""
    casos = []
    for dia in dias:
        final = {a["symbol"]: a for a in foto(f"{dia} {HORA_CIERRE}")["assets"]}
        for hora in horas:
            stamp = f"{dia} {hora}"
            for a in foto(stamp)["assets"]:
                n, z = len(a["prices"]), final.get(a["symbol"])
                if a.get("stale") or z is None or n >= len(z["prices"]):
                    continue
                barras = [i for i in range(n, len(z["prices"])) if i not in (z.get("missing") or ())]
                if len(barras) < 0.8 * (BARRAS_POR_RUEDA - n):
                    continue  # le falta demasiado para saber qué hizo el precio
                precios = z["prices"]
                resto = [((z.get("lows") or precios)[i] or precios[i], (z.get("highs") or precios)[i] or precios[i], precios[i]) for i in barras]
                casos.append({"dia": dia, "hora": hora, "empresa": a["symbol"], "ultimo": a["prices"][-1], "datos": datos_nivel1(a, stamp),
                              "resto": resto, "precios": precios})
    return casos


# --- Motores -------------------------------------------------------------------------------------------------------

def razonando(url, json, timeout):
    """El mismo pedido, dejando que el modelo piense antes de contestar. Si no lo admite, falla: no se mide otra cosa en su lugar."""
    return requests.post(url, json={**json, "think": True}, timeout=timeout)


def correr(motor, caso, estrategia, config):
    """Las proyecciones de compra y venta de ese motor y, salvo el que razona, lo que propone hacer el nivel 3."""
    interno = "ollama_express" if motor == "ollama_razonado" else motor
    original, consultas = ollama_cliente.chat, []

    def chat(*a):
        texto, meta = original(*a, **({"post": razonando} if motor == "ollama_razonado" else {}))
        consultas.append(meta)
        return texto, meta
    express._HECHAS.clear()  # el que razona usa la misma consulta: no puede recibir la respuesta guardada de express
    corte, inicio = f"{caso['dia']}T{caso['hora']}:00{ZONA}", monotonic()
    instrumento, salidas, errores, nivel3 = {"simbolo": caso["empresa"], "moneda": "ARS"}, {}, [], {}
    ollama_cliente.chat = chat
    try:
        for intencion in ("COMPRA", "VENTA"):
            salida, error, _ = proyector.calcular({"intencion": intencion, "horizonte": "INTRADIA", "corte": corte, "instrumento": instrumento,
                                                   "datos": caso["datos"], "estrategia": estrategia}, config, interno)
            if error:
                errores.append(f"nivel 2 {intencion}: {error}")
                continue
            salidas[intencion] = salida
            if motor == "ollama_razonado" or salida["estado"] == "INDETERMINADO":
                continue
            lotes = [{**LOTE, "costo": caso["ultimo"]}] if intencion == "VENTA" else []
            cartera = {"saldo_disponible": 10 * caso["ultimo"], "lotes": lotes, "ordenes_pendientes": []}
            propuesta, error = decisor.proponer(interno, decisor.entrada_proponente(
                intencion, instrumento, corte, caso["datos"], salida, cartera, estrategia, config))
            if error:
                errores.append(f"nivel 3 {intencion}: {error}")
            else:
                nivel3[intencion] = {k: propuesta.get(k) for k in ("accion", "modalidad", "precio", "motivo")}
    finally:
        ollama_cliente.chat = original
        express._HECHAS.clear()
    return {"segundos": round(monotonic() - inicio, 1), "consultas": consultas, "errores": errores, "nivel3": nivel3,
            **medir(caso, corte, salidas, interno, nivel3)}


# --- Medidas -------------------------------------------------------------------------------------------------------

def _pct(a, b, base):
    return round((a - b) / base * 100, 3)


def seguir(minimo, maximo, resto):
    """Qué dejaba hacerle caso: comprar si el precio llega al mínimo previsto y vender en el máximo previsto o, si no llega, al
    cierre. En % y sin comisiones. None si no se llegaba a comprar."""
    entrada = next((i for i, (bajo, _, _) in enumerate(resto) if bajo <= minimo), None)
    if entrada is None:
        return None
    vendida = any(alto >= maximo for _, alto, _ in resto[entrada + 1:])
    return _pct(maximo if vendida else resto[-1][2], minimo, minimo)


def medir(caso, corte, salidas, motor, nivel3):
    def parte(salida):
        e = next((x for x in (salida or {}).get("escenarios") or [] if x.get("principal")), None)
        return {"recorrido": e["recorrido_temporal"], "direccion": e["direccion"], "motivos": e["fundamentos"]} if e else {"falta": (salida or {}).get("motivo")}
    # lo mismo que se dibuja en la pantalla: de ahí salen el mínimo, el máximo y la hora siguiente
    p = seguimiento.proyeccion(caso["empresa"], "", corte, f"{caso['dia']} {caso['hora']}", parte(salidas.get("COMPRA")), parte(salidas.get("VENTA")), motor)
    ultimo, resto = caso["ultimo"], caso["resto"]
    bajo, alto, cierre = min(ultimo, *(x[0] for x in resto)), max(ultimo, *(x[1] for x in resto)), resto[-1][2]
    minimo, maximo = (p[k]["precio"] if p[k] else None for k in ("minimo", "maximo"))
    hora = seguimiento.evaluar(p, caso["precios"]) if p["puntos"] else None
    quieta = seguimiento.evaluar({"puntos": [{**x, "precio": ultimo} for x in p["puntos"]]}, caso["precios"]) if p["puntos"] else None
    direcciones = {e["direccion"] for s in salidas.values() for e in s.get("escenarios") or [] if e.get("principal")}
    reglas = {}
    for intencion, extremo in (("COMPRA", minimo), ("VENTA", maximo)):
        n3 = nivel3.get(intencion) or {}
        if n3.get("accion") in ("COMPRAR", "VENDER") and extremo is not None:
            llego = ultimo <= extremo if intencion == "COMPRA" else ultimo >= extremo
            reglas[intencion] = n3["modalidad"] != "INMEDIATA" or llego  # inmediata sin haber llegado: compra cara o vende antes de tiempo
    return {"minimo": minimo, "maximo": maximo, "direccion": p["direccion"], "falta": p["falta"], "linea": p["linea"], "motivos": p["motivos"],
            "real": {"ultimo": ultimo, "minimo": bajo, "maximo": alto, "cierre": cierre},
            "error_minimo": None if minimo is None else abs(_pct(minimo, bajo, ultimo)),
            "error_maximo": None if maximo is None else abs(_pct(maximo, alto, ultimo)),
            "quieto_minimo": abs(_pct(ultimo, bajo, ultimo)), "quieto_maximo": abs(_pct(ultimo, alto, ultimo)),
            "error_hora": hora and hora["error_medio_pct"], "quieto_hora": quieta and quieta["error_medio_pct"],
            "direccion_cierre": None if p["direccion"] not in ("ALCISTA", "BAJISTA") or cierre == ultimo else (p["direccion"] == "ALCISTA") == (cierre > ultimo),
            "contradictorio": {"ALCISTA", "BAJISTA"} <= direcciones, "orden_a_tiempo": reglas,
            "resultado": seguir(minimo, maximo, resto) if None not in (minimo, maximo) else None}


def _media(xs):
    xs = [x for x in xs if x is not None]
    return round(sum(xs) / len(xs), 2) if xs else None


def resumir(filas):
    """{motor: medidas} de esas filas."""
    salida = {}
    for motor in dict.fromkeys(f["motor"] for f in filas):
        fs = [f for f in filas if f["motor"] == motor]
        direcciones = [f["direccion_cierre"] for f in fs if f["direccion_cierre"] is not None]
        ventas = [f["orden_a_tiempo"]["VENTA"] for f in fs if "VENTA" in f["orden_a_tiempo"]]
        salida[motor] = {"casos": len(fs), "con_error": sum(bool(f["errores"]) for f in fs),
                         "con_minimo_y_maximo": sum(None not in (f["minimo"], f["maximo"]) for f in fs),
                         **{k: _media(f[k] for f in fs) for k in ("error_minimo", "error_maximo", "error_hora", "resultado", "segundos")},
                         # suponer que el precio no se mueve, en los mismos casos en que el motor dio un valor
                         "quieto_minimo": _media(f["quieto_minimo"] for f in fs if f["minimo"] is not None),
                         "quieto_maximo": _media(f["quieto_maximo"] for f in fs if f["maximo"] is not None),
                         "quieto_hora": _media(f["quieto_hora"] for f in fs),
                         "compras_logradas": sum(f["resultado"] is not None for f in fs),
                         "direccion": f"{sum(direcciones)} de {len(direcciones)}", "ve_subas": sum(f["direccion"] == "ALCISTA" for f in fs),
                         "ve_bajas": sum(f["direccion"] == "BAJISTA" for f in fs), "contradictorios": sum(f["contradictorio"] for f in fs),
                         "ventas_a_tiempo": f"{sum(ventas)} de {len(ventas)}"}
    return salida


def cara_a_cara(filas, uno, otro):
    """Solo los casos en que los dos dieron el valor: diferencia media (negativa = `uno` se equivoca menos) y cuántas veces ganó."""
    por_caso = {}
    for f in filas:
        por_caso.setdefault((f["dia"], f["hora"], f["empresa"]), {})[f["motor"]] = f
    salida = {}
    for medida in ("error_minimo", "error_maximo", "error_hora"):
        pares = [(x[uno][medida], x[otro][medida]) for x in por_caso.values()
                 if uno in x and otro in x and None not in (x[uno][medida], x[otro][medida])]
        if pares:
            salida[medida] = {"casos": len(pares), "diferencia": round(sum(a - b for a, b in pares) / len(pares), 3),
                              "gana": sum(a < b for a, b in pares), "pierde": sum(a > b for a, b in pares)}
    return salida


def informe(filas):
    motores = list(dict.fromkeys(f["motor"] for f in filas))
    claves = [{(f["dia"], f["hora"], f["empresa"]) for f in filas if f["motor"] == m} for m in motores]
    comunes = set.intersection(*claves) if claves else set()
    return {"todos": resumir(filas), "casos_comunes": resumir([f for f in filas if (f["dia"], f["hora"], f["empresa"]) in comunes]),
            "cara_a_cara": {f"{a} contra {b}": cara_a_cara(filas, a, b) for i, b in enumerate(motores) for a in motores[i + 1:]}}


# --- Corrida -------------------------------------------------------------------------------------------------------

def puerto_de_broker(carpeta):
    """El puerto de esa instalación, según su .env (decisión 178)."""
    env = carpeta / ".env"
    try:
        return puerto_local(dotenv_values(env, encoding="utf-8-sig").get("BROKER_ORIGIN") if env.exists() else None)
    except ValueError:  # Broker tampoco abre con esa dirección
        return puerto_local()


def broker_usa_ollama(config, puerto):
    """Broker abierto y con Ollama elegido: competirían por el mismo modelo."""
    if not any(str(config.get(k)).startswith("ollama") for k in ("nivel2.interprete", "nivel3.proponente")):
        return False
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", puerto)) == 0


def comprobar_ollama(config):
    url = (config["ollama.url"] or "http://127.0.0.1:11434").rstrip("/")
    try:
        nombres = {m["name"] for m in requests.get(url + "/api/tags", timeout=10).json()["models"]}
    except (requests.RequestException, ValueError, KeyError) as e:
        raise SystemExit(f"Ollama no responde en {url}. Abrilo y volvé a correr el mismo comando.") from e
    if not {config["ollama.modelo"], config["ollama.modelo"] + ":latest"} & nombres:
        raise SystemExit(f"Ollama no tiene el modelo {config['ollama.modelo']}. Tiene: {', '.join(sorted(nombres)) or 'ninguno'}.")


def main(lista=None):
    a = argumentos(lista)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    motores = [m for m in RAPIDOS + LENTOS if m in a.motores.split(",")]
    archivo = archivo_de_base(a.broker.resolve())
    cuenta = None
    if archivo.exists():  # con --simulado o --jornada, de acá salen solo los parámetros
        memoria, cuenta = copiar_precios(archivo)
    elif a.simulado or a.jornada:
        memoria = sa.create_engine("sqlite://", poolclass=sa.pool.StaticPool, connect_args={"check_same_thread": False})
        store.initialize(memoria)
    else:
        raise SystemExit(f"No encuentro los precios guardados por Broker en {archivo}. Indicá su carpeta con --broker.")
    with memoria.connect() as c:
        config = settings.values(c)
        propia = None
        if a.jornada:
            foto, completos, parametros, propia = leer_jornadas(a.jornada)
            config.update({k: v for k, v in parametros.items() if k in settings.BY_KEY})
        elif a.simulado:
            foto, completos = (lambda s: scenario.snapshot(s, scripted=False)), list(DIAS_SIMULADOS)
        else:
            foto, completos = (lambda s: mercado.snapshot(c, s, cuenta)), dias_completos(c)[-3:]
        estrategia = strategies.load(a.estrategia or propia) if a.estrategia or propia else strategies.active(c, cuenta)
        dias = a.dias.split(",") if a.dias else completos
        if not dias:
            raise SystemExit("No hay ninguna rueda completa de IOL. Se puede traer de otra PC con --jornada, o probar con --simulado.")
        casos = armar_casos(foto, dias, a.horas.split(","))
    if not casos:
        raise SystemExit("No hay casos con precios suficientes en esos días y horas.")
    config = {**config, "ollama.modelo": a.modelo or config["ollama.modelo"] or "granite4.2:8b"}
    if any(m != "mecanico" for m in motores):
        if broker_usa_ollama(config, puerto_de_broker(a.broker.resolve())):
            raise SystemExit("Broker está abierto y usando Ollama: se estorbarían. Cerralo, o elegí otro motor en Parámetros, y volvé a correr.")
        comprobar_ollama(config)
    config["ollama.tiempo_maximo_s"] = max(600, config["ollama.tiempo_maximo_s"] or 0)  # acá interesa la calidad: no cortar al más lento
    # ajustes de la corrida: si cambian, lo guardado no se mezcla
    corrida = {"formato": "broker-motores-1", "precios": "simulados" if a.simulado else "IOL", "dias": dias, "horas": a.horas,
               "estrategia": strategies.label(estrategia)[0], "modelo": config["ollama.modelo"], "contexto": config["ollama.contexto"]}
    filas = []
    if a.salida.exists():
        previo = json.loads(a.salida.read_text(encoding="utf-8"))
        if previo.get("corrida") == corrida:
            filas = previo["filas"]
            print(f"Sigo la corrida anterior: ya hay {len(filas)} resultados.")
        else:
            a.salida.replace(a.salida.with_name(f"{a.salida.stem}_{datetime.now():%Y%m%d_%H%M%S}.json"))
    hechos = {(f["dia"], f["hora"], f["empresa"], f["motor"]) for f in filas}

    def guardar():
        temporal = a.salida.with_suffix(".tmp")
        temporal.write_text(json.dumps({"corrida": corrida, "informe": informe(filas), "filas": filas}, ensure_ascii=False, indent=1), encoding="utf-8")
        temporal.replace(a.salida)

    def hacer(caso, motor, avance):
        clave = (caso["dia"], caso["hora"], caso["empresa"], motor)
        if clave in hechos:
            return
        fila = {"dia": clave[0], "hora": clave[1], "empresa": clave[2], "motor": motor, **correr(motor, caso, estrategia, config)}
        filas.append(fila)
        guardar()
        if motor != "mecanico":
            print(f"{avance} · {NOMBRES[motor]} · {caso['empresa']} {caso['dia']} {caso['hora']} · {fila['segundos']:.0f} s"
                  + (f" · {fila['errores'][0][:110]}" if fila["errores"] else ""), flush=True)

    Random(7).shuffle(casos)  # si se corta, lo hecho queda repartido entre empresas y horas
    print(f"{len(casos)} casos de {', '.join(dias)} con la estrategia {corrida['estrategia']} y el modelo {corrida['modelo']}.", flush=True)
    try:
        for motor in (m for m in motores if m in RAPIDOS):
            for i, caso in enumerate(casos, 1):
                hacer(caso, motor, f"{i} de {len(casos)}")
        limite, lentos = monotonic() + a.minutos * 60, [m for m in motores if m in LENTOS]
        for i, caso in enumerate(casos if lentos else (), 1):
            if monotonic() >= limite:
                break
            for motor in lentos:
                hacer(caso, motor, f"Quedan {max(0, (limite - monotonic()) / 60):.0f} min · caso {i}")
    except KeyboardInterrupt:
        print("Cortado. Lo hecho quedó guardado; el mismo comando sigue desde acá.")
    guardar()
    imprimir(informe(filas))
    print(f"\nListo. Subí este archivo: {a.salida.resolve()}")


def imprimir(datos):
    for titulo, clave in (("Todos los casos de cada motor", "todos"), ("Solo los casos que hicieron todos", "casos_comunes")):
        print(f"\n{titulo} (error en %, entre paréntesis suponer que el precio no se mueve)")
        for motor, r in datos[clave].items():
            print(f"  {NOMBRES[motor]}: {r['casos']} casos, {r['con_minimo_y_maximo']} con mínimo y máximo · mínimo {r['error_minimo']} ({r['quieto_minimo']})"
                  f" · máximo {r['error_maximo']} ({r['quieto_maximo']}) · hora siguiente {r['error_hora']} ({r['quieto_hora']})"
                  f" · dirección {r['direccion']} · {r['segundos']} s por empresa · {r['con_error']} con error")


if __name__ == "__main__":
    main()
