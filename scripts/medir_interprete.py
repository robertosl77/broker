r"""Mide la calidad de un intérprete del nivel 2 (y del proponente Python del nivel 3) contra lo que pasó DESPUÉS.

Recorre varios días, todas las empresas del escenario y varios cortes. En cada corte pide la proyección de COMPRA
y de VENTA y la compara con el resto real de la rueda. No abre la base ni envía órdenes.

  .venv\Scripts\python.exe -m scripts.medir_interprete
  .venv\Scripts\python.exe -m scripts.medir_interprete --interpretes mecanico,ollama --modelo granite4.2:8b --dias 3

Qué informa, por intérprete:
  - proyecciones con objetivo / total (las que quedan sin objetivo no sirven para operar);
  - error medio del mínimo (COMPRA) y del máximo (VENTA) contra el mínimo y el máximo reales del resto del día,
    en % del último precio (más chico es mejor);
  - mínimo alcanzado: en cuántos casos el precio real tocó el mínimo previsto (si no lo toca, la compra
    programada no se ejecuta);
  - acierto de dirección contra el cierre (ALCISTA / BAJISTA; NEUTRA no cuenta);
  - operaciones del proponente Python: compras ejecutadas, ganadas y resultado neto medio en % (comisiones de
    compra y venta incluidas; se vende en la salida prevista si llega, si no al cierre).
Referencias: «quieto» (el precio no se mueve: objetivo = último precio) y «azar» (solo la volatilidad, sin los
niveles de Murphy). Un intérprete que no le gana a «azar» no aporta lectura técnica.
Datos: el escenario de Broker es sintético (camino al azar), así que mide la mecánica y compara intérpretes
entre sí con la misma vara; no prueba capacidad de predicción en el mercado real (eso pide historia real)."""

import argparse
import json
import sys
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from statistics import mean

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from backend import scenario, settings
from backend.nivel1.ejecutor import ejecutar_estrategia
from backend.nivel2 import python as interprete_python
from backend.nivel2.interprete import INTERPRETES
from backend.nivel3 import proponente_python
from backend.nivel3.proponente import salida_prevista
from backend.simulation_inputs import ZONA, datos_nivel1


def args():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--interpretes", default="mecanico", help="Separados por coma: mecanico, prueba, ollama, gemini")
    p.add_argument("--desde", default="2026-11-02")
    p.add_argument("--dias", type=int, default=20, help="Días hábiles a recorrer")
    p.add_argument("--horas", default="11:00,11:30,12:00,12:30,13:00,13:30,14:00,14:30,15:00,15:30")
    p.add_argument("--modelo", help="Modelo de Ollama (con --interpretes ollama)")
    p.add_argument("--url", default="http://127.0.0.1:11434")
    p.add_argument("--timeout", type=int, default=600, help="Segundos máximos por consulta a Ollama")
    p.add_argument("--estrategia", default=str(RAIZ / "docs/estrategias/murphy.json"))
    p.add_argument("--salida", help="Guardar el detalle en un JSON")
    p.add_argument("--ejemplo", metavar="HH:MM", help="Antes del informe, mostrar qué diría Python en ese corte")
    p.add_argument("--exportar", metavar="ARCHIVO", help="Guardar las consultas que recibiría la IA (sin el futuro) y salir")
    p.add_argument("--respuestas", metavar="ARCHIVO",
                   help="Respuestas guardadas de otro intérprete (por ejemplo Claude); se mide como «guardado»")
    return p.parse_args()


def dias(desde, cantidad):
    d, out = date.fromisoformat(desde), []
    while len(out) < cantidad:
        if d.weekday() < 5:
            out.append(d.isoformat())
        d += timedelta(days=1)
    return out


def sin_niveles(entrada):
    """Referencia «azar»: el intérprete Python sin ningún nivel técnico (solo volatilidad)."""
    entrada = {**entrada, "parametros": {**(entrada.get("parametros") or {}), "objetivo_por_volatilidad": True}}
    original = interprete_python.niveles
    interprete_python.niveles = lambda tecnicas: []
    try:
        return interprete_python.interpretar(entrada)
    finally:
        interprete_python.niveles = original


def quieto(entrada):
    p = entrada["ultimo"]["precio"]
    return {"estado": "PARCIAL", "escenarios": [{"principal": True, "direccion": "NEUTRA", "objetivo_precio": p,
                                                 "recorrido_temporal": [{"precio": p, "tipo": "CORTE"}]}]}


def clave(entrada):
    return f"{entrada['corte'][:16]} {entrada['instrumento']['simbolo']} {entrada['intencion']}"


def exportar(entrada, consultas):
    """La consulta exacta que recibiría Ollama o Gemini (instrucciones y datos hasta el corte, nada posterior)."""
    def captura(config, sistema, usuario, esquema):
        consultas.append({"id": clave(entrada), "sistema": sistema, "usuario": usuario, "esquema": esquema})
        raise LookupError("exportada")
    try:
        INTERPRETES["ollama"][0](entrada, chat=captura)
    except LookupError:
        pass
    return {"escenarios": []}


def guardada(entrada, respuestas):
    """Interpreta con una respuesta ya guardada, con las mismas conversiones y controles que Ollama."""
    respuesta = respuestas.get(clave(entrada))
    if respuesta is None:
        raise KeyError("Sin respuesta guardada para " + clave(entrada))
    return INTERPRETES["ollama"][0](entrada, chat=lambda *_: (respuesta, {}))


def operar(salida_proy, ultimo, futuro, config, estrategia):
    """Compra que propone el proponente Python y su resultado con el resto real del día (o None si espera)."""
    escenario = next((e for e in salida_proy.get("escenarios") or [] if e.get("principal")), None)
    if not escenario or escenario.get("objetivo_precio") is None:
        return None
    entrada = {"intencion": "COMPRA", "ultimo": ultimo, "proyeccion": salida_proy, "lotes": [],
               "salida_prevista": salida_prevista(escenario), "cartera": {"saldo_disponible": 10**12},
               "config": config, "estrategia": estrategia}
    prop = proponente_python.proponer(entrada)
    if prop.get("accion") != "COMPRAR":
        return {"accion": "ESPERAR", "motivo": prop.get("motivo")}
    limite = prop["precio"]
    i = next((k for k, p in enumerate(futuro) if p <= limite), None) if prop["modalidad"] == "PROGRAMADA" else -1
    if i is None:
        return {"accion": "COMPRAR", "ejecutada": False}
    compra = ultimo if i == -1 else limite
    resto = futuro[i + 1:] if i >= 0 else futuro
    objetivo = entrada["salida_prevista"]
    venta = objetivo if any(p >= objetivo for p in resto) else (resto[-1] if resto else compra)
    cc = config["nivel3.comision_compra_pct"] / 100
    cv = (config.get("nivel3.comision_venta_intradia_pct") or config["nivel3.comision_venta_pct"]) / 100
    neto = (venta * (1 - cv) - compra * (1 + cc)) / (compra * (1 + cc)) * 100
    return {"accion": "COMPRAR", "ejecutada": True, "neto_pct": neto}


def main():
    a = args()
    estrategia = json.loads(Path(a.estrategia).read_text(encoding="utf-8"))
    config = {d[0]: d[4] for d in settings.DEFINITIONS}
    if a.modelo:
        config.update({"ollama.modelo": a.modelo, "ollama.url": a.url, "ollama.tiempo_maximo_s": a.timeout})
    funciones = {"quieto": quieto, "azar": sin_niveles}
    for nombre in a.interpretes.split(","):
        funciones[nombre] = INTERPRETES[nombre][0]
    consultas = []
    if a.exportar:
        funciones = {"exportar": lambda entrada: exportar(entrada, consultas)}
    if a.respuestas:
        guardadas = json.loads(Path(a.respuestas).read_text(encoding="utf-8"))
        funciones[guardadas.get("interprete", "guardado")] = lambda entrada: guardada(entrada, guardadas["respuestas"])
    if a.ejemplo:
        ejemplo(dias(a.desde, 1)[0], a.ejemplo, estrategia, config)
    filas = []
    for dia in dias(a.desde, a.dias):
        final = {x["symbol"]: x["prices"] for x in scenario.snapshot(f"{dia} 18:00", scripted=False)["assets"]}
        for hora in a.horas.split(","):
            stamp, corte = f"{dia} {hora}", f"{dia}T{hora}:00{ZONA}"
            for asset in scenario.snapshot(stamp, scripted=False)["assets"]:
                datos = datos_nivel1(asset, stamp)
                ultimo = datos["ultimo"]["precio"]
                futuro = final[asset["symbol"]][len(asset["prices"]):]
                if not futuro:
                    continue
                validas = [r for r in ejecutar_estrategia(estrategia, corte, {"simbolo": asset["symbol"]}, datos, config)
                           if r["estado"] == "VALIDO"]
                for nombre, funcion in funciones.items():
                    fila = {"dia": dia, "hora": hora, "simbolo": asset["symbol"], "interprete": nombre, "ultimo": ultimo,
                            "min_real": min(futuro), "max_real": max(futuro), "cierre": futuro[-1]}
                    for intencion in ("COMPRA", "VENTA"):
                        entrada = {"intencion": intencion, "horizonte": "INTRADIA", "corte": corte,
                                   "instrumento": {"simbolo": asset["symbol"]}, "ultimo": datos["ultimo"],
                                   "tecnicas": validas, "datos": datos, "config": config,
                                   "parametros": estrategia["configuracion"]["parametros"],
                                   "reglas": [r.get("descripcion") for r in estrategia["nivel_2"]["reglas"]],
                                   "instrucciones": estrategia["nivel_2"].get("instrucciones_ollama")}
                        try:
                            salida = funcion(entrada)
                        except Exception as e:  # noqa: BLE001 - una falla cuenta como proyección sin objetivo
                            salida = {"escenarios": [], "error": f"{type(e).__name__}: {e}"}
                        e = next((x for x in salida.get("escenarios") or [] if x.get("principal")), {})
                        fila[intencion] = {"objetivo": e.get("objetivo_precio"), "direccion": e.get("direccion"),
                                           "error": salida.get("error")}
                        if intencion == "COMPRA" and nombre not in ("quieto",):
                            fila["operacion"] = operar(salida, ultimo, futuro, config, estrategia)
                    filas.append(fila)
    if a.exportar:
        Path(a.exportar).write_text(json.dumps(consultas, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"{len(consultas)} consultas guardadas en {a.exportar}")
        return
    informe(filas, list(funciones))
    if a.salida:
        Path(a.salida).write_text(json.dumps(filas, ensure_ascii=False, indent=1), encoding="utf-8")


def ejemplo(dia, hora, estrategia, config):
    """Qué proyecta y qué decide Python en un corte, empresa por empresa, y qué pasó después."""
    from backend.nivel2.python import pesos
    stamp, corte = f"{dia} {hora}", f"{dia}T{hora}:00{ZONA}"
    final = {x["symbol"]: x["prices"] for x in scenario.snapshot(f"{dia} 18:00", scripted=False)["assets"]}
    print(f"EJEMPLO: corte {hora} del {dia} (escenario de prueba)\n")
    for asset in scenario.snapshot(stamp, scripted=False)["assets"]:
        datos = datos_nivel1(asset, stamp)
        ultimo = datos["ultimo"]["precio"]
        futuro = final[asset["symbol"]][len(asset["prices"]):]
        validas = [r for r in ejecutar_estrategia(estrategia, corte, {"simbolo": asset["symbol"]}, datos, config)
                   if r["estado"] == "VALIDO"]
        print(f"{asset['symbol']}  precio {pesos(ultimo)}")
        for intencion in ("COMPRA", "VENTA"):
            salida = interprete_python.interpretar({
                "intencion": intencion, "horizonte": "INTRADIA", "corte": corte, "instrumento": {"simbolo": asset["symbol"]},
                "ultimo": datos["ultimo"], "tecnicas": validas, "datos": datos, "config": config,
                "parametros": estrategia["configuracion"]["parametros"]})
            e = next(iter(salida["escenarios"]), None)
            if not e:
                print(f"  {intencion}: {salida['motivo']}")
                continue
            hora_obj = (e["momento_objetivo"] or "")[11:16]
            texto = f"  {intencion}: {'mínimo' if intencion == 'COMPRA' else 'máximo'} previsto {pesos(e['objetivo_precio'])} a las {hora_obj}"
            if intencion == "COMPRA":
                sp = salida_prevista(e)
                texto += f", salida prevista {pesos(sp)}" if sp else ""
            print(texto + f"  (dirección {e['direccion'].lower()})")
            print(f"           {e['fundamentos'][0]}")
            if intencion == "COMPRA":
                op = operar(salida, ultimo, futuro, config, estrategia) or {}
                prop = proponente_python.proponer({
                    "intencion": "COMPRA", "ultimo": ultimo, "proyeccion": salida, "lotes": [],
                    "salida_prevista": salida_prevista(e), "cartera": {"saldo_disponible": 10**12},
                    "config": config, "estrategia": estrategia})
                print(f"           Decisión: {prop['accion']} - {prop['motivo']}")
                if op.get("ejecutada"):
                    print(f"           Resultado hipotético: {op['neto_pct']:+.2f} % neto")
        if futuro:
            print(f"  Lo que pasó después: mínimo {pesos(min(futuro))}, máximo {pesos(max(futuro))}, cierre {pesos(futuro[-1])}\n")
    print("-" * 100 + "\n")


def informe(filas, nombres):
    print(f"{len({(f['dia'], f['hora'], f['simbolo']) for f in filas})} cortes x empresa\n")
    print(f"{'intérprete':<10} {'con obj.':>9} {'err. mín':>9} {'err. máx':>9} {'mín toc.':>9} {'dirección':>10} "
          f"{'compras':>8} {'ejec.':>6} {'ganadas':>8} {'neto %':>7}")
    for n in nombres:
        fs = [f for f in filas if f["interprete"] == n]
        con = [f for f in fs if f["COMPRA"]["objetivo"] is not None and f["VENTA"]["objetivo"] is not None]
        err_min = [abs(f["COMPRA"]["objetivo"] - f["min_real"]) / f["ultimo"] * 100 for f in con]
        err_max = [abs(f["VENTA"]["objetivo"] - f["max_real"]) / f["ultimo"] * 100 for f in con]
        toca = [f["min_real"] <= f["COMPRA"]["objetivo"] for f in con]
        dirs = [(f["COMPRA"]["direccion"] == "ALCISTA") == (f["cierre"] > f["ultimo"]) for f in fs
                if f["COMPRA"]["direccion"] in ("ALCISTA", "BAJISTA") and f["cierre"] != f["ultimo"]]
        ops = [f.get("operacion") or {} for f in fs]
        compras = [o for o in ops if o.get("accion") == "COMPRAR"]
        ejec = [o for o in compras if o.get("ejecutada")]
        gan = [o for o in ejec if o["neto_pct"] > 0]

        def pct(xs):
            return f"{mean(xs):.2f}" if xs else "-"
        print(f"{n:<10} {len(con):>4}/{len(fs):<4} {pct(err_min):>9} {pct(err_max):>9} "
              f"{(f'{100 * sum(toca) / len(toca):.0f} %' if toca else '-'):>9} "
              f"{(f'{100 * sum(dirs) / len(dirs):.0f} % ({len(dirs)})' if dirs else '-'):>10} "
              f"{len(compras):>8} {len(ejec):>6} {len(gan):>8} {pct([o['neto_pct'] for o in ejec]):>7}")
    for n in nombres:
        errores = Counter(f[i]["error"] for f in filas if f["interprete"] == n for i in ("COMPRA", "VENTA") if f[i]["error"])
        for texto, veces in errores.most_common(3):
            print(f"\n{n}: {veces} consultas fallaron: {texto}")
    print("\ncon obj.: proyecciones con objetivo. err. mín / máx: distancia media (% del precio) entre lo previsto y el")
    print("mínimo / máximo real del resto del día (menos es mejor). mín toc.: veces que el precio real llegó al mínimo")
    print("previsto. dirección: aciertos contra el cierre. compras / ejec. / ganadas / neto %: lo que decidió el nivel 3")
    print("Python y su resultado medio con comisiones. quieto = suponer que el precio no se mueve; azar = solo volatilidad.")


if __name__ == "__main__":
    main()
