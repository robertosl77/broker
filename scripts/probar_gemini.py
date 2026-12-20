"""Prueba aislada: ¿qué responde Gemini, y en cuánto tiempo, con la misma consulta que se le hace a Ollama?

Idea I-065 (para la versión 2). NO cambia el funcionamiento de Broker: no escribe en la base, no crea cortes ni
órdenes. Arma la consulta del nivel 2 y la del nivel 3 de un corte simulado para las 5 empresas, exactamente
como para Ollama (mismas instrucciones, mismo esquema, mismas validaciones), y se las manda a Gemini con la
clave ya guardada en «Grafo de noticias». Imprime la respuesta y los segundos de cada consulta.

Uso (desde la raíz):  .venv\\Scripts\\python.exe -m scripts.probar_gemini [HH:MM] [--ollama]
Con --ollama hace además la misma consulta a Ollama para comparar tiempos.
Cada corrida usa unas 10 consultas de la cuota de Gemini, que es por proyecto (no por clave) y la comparte
con la carga de noticias. Datos ficticios de la simulación."""

import json
import sys
import time

import requests

from backend import settings, strategies
from backend.config import load_local_env
from backend.news import candidates, cipher
from backend.nivel2 import contrato
from backend.nivel2 import interprete as n2
from backend.nivel3 import proponente as n3
from backend.nivel3.decisor import entrada_proponente
from backend.scenario import snapshot
from backend.simulation_inputs import ZONA, datos_nivel1
from backend.store import connect, initialize


def chat_gemini(key, model):
    """Misma firma que ollama_cliente.chat: (config, sistema, usuario, esquema) → (json, meta)."""
    def chat(config, sistema, usuario, esquema):
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        cuerpo = {"systemInstruction": {"parts": [{"text": sistema}]},
                  "contents": [{"role": "user", "parts": [{"text": json.dumps(usuario, ensure_ascii=False)}]}],
                  "generationConfig": {"temperature": 0, "responseMimeType": "application/json",
                                       "responseJsonSchema": esquema}}
        inicio = time.monotonic()
        r = requests.post(url, headers={"x-goog-api-key": key}, json=cuerpo, timeout=120)
        if r.status_code == 400 and "responseJsonSchema" in r.text:
            # versión de la API sin esquema JSON: se pide JSON y el esquema va en las instrucciones
            cuerpo["generationConfig"].pop("responseJsonSchema")
            cuerpo["systemInstruction"]["parts"][0]["text"] += "\nEsquema JSON de la respuesta:\n" + json.dumps(esquema)
            r = requests.post(url, headers={"x-goog-api-key": key}, json=cuerpo, timeout=120)
        segundos = round(time.monotonic() - inicio, 1)
        if r.status_code != 200:
            raise RuntimeError(f"Gemini respondió {r.status_code}: {r.text[:300]}")
        datos = r.json()
        texto = "".join(p.get("text", "") for p in datos["candidates"][0]["content"]["parts"] if not p.get("thought"))
        uso = datos.get("usageMetadata") or {}
        return json.loads(texto), {"modelo": model, "segundos": segundos,
                                   "tokens": {"entrada": uso.get("promptTokenCount"), "salida": uso.get("candidatesTokenCount")}}
    return chat


def medir(nombre, funcion):
    inicio = time.monotonic()
    try:
        resultado = funcion()
        return resultado, None, round(time.monotonic() - inicio, 1)
    except Exception as e:  # noqa: BLE001 - es una prueba: se informa y se sigue con la próxima
        return None, f"{type(e).__name__}: {e}", round(time.monotonic() - inicio, 1)


def main():
    load_local_env()
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    con_ollama = "--ollama" in sys.argv
    hora = args[0] if args else "11:00"
    db = connect()
    initialize(db)
    with db.connect() as c:
        filas = candidates(c)
        config = settings.values(c)
        estrategia = strategies.active(c)
    if not filas or filas[0]["provider"] != "GEMINI":
        print("No hay una conexión de Gemini activa en «Grafo de noticias». Configurala primero.")
        return 1
    key = cipher().decrypt(filas[0]["secret"].encode()).decode()
    modelo = filas[0]["model"]
    gemini = chat_gemini(key, modelo)
    dia = time.strftime("%Y-%m-%d")
    stamp = f"{dia} {hora}"
    corte = f"{dia}T{hora}:00{ZONA}"
    print(f"Prueba Gemini ({modelo}) vs mismo pedido que a Ollama · corte simulado {hora} · intención COMPRA\n")
    totales = {"gemini": 0.0, "ollama": 0.0}
    for asset in snapshot(stamp, scripted=False)["assets"]:
        datos = datos_nivel1(asset, stamp)
        solicitud = {"intencion": "COMPRA", "horizonte": "INTRADIA", "corte": corte,
                     "instrumento": {"simbolo": asset["symbol"], "moneda": "ARS"}, "datos": datos, "estrategia": estrategia}
        from backend.nivel1.ejecutor import ejecutar_estrategia
        validas = [r for r in ejecutar_estrategia(estrategia, corte, solicitud["instrumento"], datos) if r["estado"] == "VALIDO"]
        entrada2 = {"intencion": "COMPRA", "horizonte": "INTRADIA", "corte": corte, "instrumento": solicitud["instrumento"],
                    "ultimo": datos.get("ultimo"), "tecnicas": validas,
                    "instrucciones": (estrategia.get("nivel_2") or {}).get("instrucciones_ollama"),
                    "reglas": [r.get("descripcion") for r in (estrategia.get("nivel_2") or {}).get("reglas") or []],
                    "datos": datos, "config": config}
        motores = [("gemini", gemini)] + ([("ollama", None)] if con_ollama else [])
        for nombre, chat in motores:
            proy, error, seg2 = medir("n2", lambda chat=chat, entrada2=entrada2: n2.ollama(entrada2, **({"chat": chat} if chat else {})))
            invalido = error or contrato.validar_salida(proy, solicitud)
            linea = f"{asset['symbol']:5} {nombre:6} N2 {seg2:5.1f} s"
            if invalido:
                print(linea, "· ERROR:", invalido)
                totales[nombre] += seg2
                continue
            principal = n3.principal(proy) or {}
            obj = principal.get("objetivo_precio")
            print(linea, f"· {proy['estado']} {principal.get('direccion')} mínimo {n3.pesos(obj) if obj else '—'}"
                         f" (último {n3.pesos(datos['ultimo']['precio'])}) · {(proy.get('motivo') or '')[:110]}")
            cartera = {"saldo_disponible": config.get("simulador.capital_inicial") or 0, "lotes": [], "ordenes_pendientes": []}
            entrada3 = entrada_proponente("COMPRA", solicitud["instrumento"], corte, datos, proy, cartera, estrategia, config)
            prop, error, seg3 = medir("n3", lambda chat=chat, entrada3=entrada3: n3.ollama(entrada3, **({"chat": chat} if chat else {})))
            totales[nombre] += seg2 + seg3
            if error:
                print(f"{'':5} {nombre:6} N3 {seg3:5.1f} s · ERROR: {error}")
            else:
                precio = n3.pesos(prop["precio"]) if prop.get("precio") else "—"
                print(f"{'':5} {nombre:6} N3 {seg3:5.1f} s · {prop.get('accion', 'NO EVALUABLE')} {prop.get('modalidad') or ''} {precio} · {prop['motivo'][:110]}")
        print()
    print("Total del corte (5 empresas, solo compras): " + " · ".join(f"{k} {v:.0f} s" for k, v in totales.items() if k == "gemini" or con_ollama))
    return 0


if __name__ == "__main__":
    sys.exit(main())
