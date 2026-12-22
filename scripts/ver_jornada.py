r"""Simula una jornada completa con el motor mecánico y genera un reporte HTML para mirarla corte por corte.

  .venv\Scripts\python.exe -m scripts.ver_jornada                      -> la jornada de hoy
  .venv\Scripts\python.exe -m scripts.ver_jornada --fecha 2026-12-21   -> la de otro día
  .venv\Scripts\python.exe -m scripts.ver_jornada --estrategia aziz   -> con otra estrategia (por defecto, Murphy)
  .venv\Scripts\python.exe -m scripts.ver_jornada --curva 4821   -> la curva de una simulación de Broker (decisión 126)
  .venv\Scripts\python.exe -m scripts.ver_jornada --cada 2   -> con cortes cada 2 minutos (Broker usa 10)

Usa el mismo corte de la aplicación (niveles 1 a 4, controles e intermediario simulado) sobre una base en memoria:
no toca la base de Broker ni envía órdenes reales. La curva simulada depende de la fecha y del número de
curva: con los mismos dos da siempre la misma jornada, en cualquier PC. El número de la simulación en curso se ve en
Broker, junto a «Nueva simulación»; sin número, es la curva propia de la fecha. Los parámetros son los
valores iniciales de la aplicación, no los que cada uno haya cambiado, para que todos vean los mismos números."""

import argparse
import json
import os
from datetime import date, datetime, time
from pathlib import Path

import sqlalchemy as sa

RAIZ = Path(__file__).resolve().parent.parent
PLANTILLA = Path(__file__).with_suffix(".html")
CUENTA = "jornada"
EXTREMOS = {"MINIMO", "SALIDA"}
VIVAS = {"PENDIENTE", "PARCIAL"}  # estados de una orden que todavía puede ejecutarse


def que_paso(futuro, compra, salida, stop):
    """Qué hizo el precio después del corte. `futuro`: cierres de 5 minutos posteriores, hasta el fin de la rueda.

    CUMPLIDA: tocó el precio de compra y después la salida prevista. NO_LLEGO: tocó la compra, pero no la salida.
    NO_BAJO: nunca tocó la compra. `toco_stop` avisa si, comprado, cayó al stop antes de llegar a la salida."""
    i = next((k for k, p in enumerate(futuro) if p <= compra), None)
    if i is None:
        return {"resultado": "NO_BAJO", "compra_en": None, "salida_en": None, "toco_stop": False}
    j = next((k for k in range(i + 1, len(futuro)) if futuro[k] >= salida), None)
    hasta = len(futuro) if j is None else j
    return {"resultado": "NO_LLEGO" if j is None else "CUMPLIDA", "compra_en": i, "salida_en": j,
            "toco_stop": stop is not None and any(p <= stop for p in futuro[i:hasta])}


def _tecnicas(registros):
    return {f"{r['technique']} {(r['detail'] or {}).get('marco')}": r["detail"].get("resultado")
            for r in registros if r["level"] == "1" and r["kind"] == "RESULTADO" and (r["detail"] or {}).get("resultado")}


def _corte(decision, registros, precios, indice, config, parametros):
    """Todo lo que se muestra de un corte de una empresa: proyección, cuentas, decisión y qué pasó después."""
    from backend.nivel3.proponente_python import beneficio_y_riesgo, comisiones
    detalle = next((r["detail"] for r in registros if r["level"] == "2" and r["kind"] == "RESULTADO"
                    and (r["detail"] or {}).get("intencion") == "COMPRA"), None) or {}
    escenario = next((e for e in detalle.get("escenarios") or [] if e.get("principal")), {})
    recorrido = [{"hora": p["hora"][11:16], "precio": p["precio"], "tipo": p["tipo"]}
                 for p in escenario.get("recorrido_temporal") or []]
    fila = {"hora": decision["corte"][11:16], "i": indice, "precio": precios[indice], "accion": decision["accion"],
            "estado": decision["estado"], "motivo": decision["motivo"], "direccion": escenario.get("direccion"),
            "recorrido": recorrido, "fundamentos": escenario.get("fundamentos") or [], "cuentas": None, "despues": None}
    puntos = {p["tipo"]: p["precio"] for p in recorrido}
    stop = escenario.get("precio_invalidacion")
    if EXTREMOS <= puntos.keys() and stop is not None:
        compra, salida = min(precios[indice], puntos["MINIMO"]), puntos["SALIDA"]
        con_comisiones = bool(parametros.get("comisiones_en_beneficio_riesgo"))
        beneficio, riesgo = beneficio_y_riesgo(compra, salida, stop, config, con_comisiones)
        c_compra, c_venta = comisiones(config)
        minimo_ratio = parametros.get("ratio_beneficio_riesgo_minimo")
        venta_minima = None if minimo_ratio is None else round(
            (compra * (1 + c_compra) + minimo_ratio * riesgo) / (1 - c_venta) if con_comisiones
            else compra + minimo_ratio * riesgo)
        fila["cuentas"] = {"compra": compra, "salida": salida, "stop": stop, "beneficio": round(beneficio),
                           "riesgo": round(riesgo), "ratio": round(beneficio / riesgo, 2) if riesgo > 0 else None,
                           "bruto": salida - compra, "comisiones": round(compra * c_compra + salida * c_venta),
                           "venta_minima": venta_minima}
        fila["despues"] = que_paso(precios[indice + 1:], compra, salida, stop)
    return fila


def _ordenes(simbolo, vistas):
    """Las órdenes de una empresa en toda la rueda: cuándo se puso cada una, a qué precio y cómo terminó.

    `fin` es la hora en que se ejecutó o, si no, la del corte en que dejó de estar pendiente. `cambiada`: otra orden la
    reemplazó con un precio nuevo (decisión 106)."""
    cortes = sorted(vistas)
    def propias(stamp):
        return [o for o in vistas[stamp]["orders"] if o["symbol"] == simbolo]
    finales = propias(cortes[-1])
    cambiadas = {(o["side"], o["pair"], o["replaces"]) for o in finales if o["replaces"]}
    salida = []
    for n, o in enumerate(finales):  # el panel las devuelve siempre en el orden en que se crearon
        fin = o["fill"]
        if fin is None and o["state"] not in VIVAS:
            fin = next((s[11:] for s in cortes if len(propias(s)) > n and propias(s)[n]["state"] not in VIVAS), None)
        salida.append({"lado": o["side"], "modalidad": o["kind"], "hora": o["at"], "precio": o["target"], "lote": o["pair"],
                       "cantidad": o["qty"], "estado": o["state"], "fin": fin, "reemplaza": o["replaces"],
                       "cambiada": (o["side"], o["pair"], o["at"]) in cambiadas,
                       "ejecuciones": [{"i": f["bar"], "hora": f["at"], "precio": f["price"], "cantidad": f["qty"]}
                                       for f in o["fills"]]})
    return salida


def simular(dia, estrategia_id="murphy", cada=10, curva=0):
    """Recorre la rueda completa del día con esa estrategia y devuelve los datos del reporte.

    `cada`: minutos entre cortes. La curva tiene un precio cada 5 minutos: con cortes más seguidos, los que caen entre
    dos precios ven el último conocido."""
    from backend import settings, simulation, store, strategies
    from backend.simulation_inputs import APERTURA, CIERRE, indice_barra

    db = sa.create_engine("sqlite://", poolclass=sa.pool.StaticPool, connect_args={"check_same_thread": False})
    store.initialize(db)
    with db.begin() as c:
        c.execute(store.accounts.insert().values(id=CUENTA, google_sub=CUENTA, email="jornada@example.test"))
    for clave in ("nivel2.interprete", "nivel3.proponente"):
        settings.save(db, CUENTA, clave, "mecanico", lambda *_: True)
    plazos = {s["id"]: [p["id"] for p in s["plazos"] if p["disponible"]] for s in strategies.available()}.get(estrategia_id)
    strategies.activate(db, CUENTA, estrategia_id, lambda *_: True, (plazos or ["INTRADIA"])[0])  # solo en esta base en memoria
    with db.begin() as c:
        inicio = datetime.combine(dia, time(APERTURA // 60, APERTURA % 60), simulation.ZONE)
        run = simulation.start(c, CUENTA, inicio.time(), inicio, day=dia, curve=curva)
        for m in range(APERTURA + 10, CIERRE + 1, cada):
            simulation.store_cut(c, run, datetime.combine(dia, time(m // 60, m % 60), simulation.ZONE))
        config = settings.values(c, CUENTA)
        estrategia = strategies.active(c)
        vistas = dict(c.execute(sa.select(store.sim_cuts.c.stamp, store.sim_cuts.c.data)
                                .where(store.sim_cuts.c.run_id == run["id"])).all())
        registros = {}
        for r in c.execute(sa.select(store.central_log).where(store.central_log.c.account_id == CUENTA)
                           .order_by(store.central_log.c.id)).mappings():
            registros.setdefault((r["symbol"], (r["cut"] or "")[11:16]), []).append(r)

    parametros = (estrategia.get("configuracion") or {}).get("parametros") or {}
    final = vistas[f"{dia} {CIERRE // 60:02d}:{CIERRE % 60:02d}"]
    empresas = []
    for a in final["assets"]:
        simbolo, cortes, tecnicas = a["symbol"], [], {}
        for stamp in sorted(vistas):
            # una sola decisión de compra por empresa y corte: la nueva o la revisión de la pendiente (I-030)
            d = next((d for d in vistas[stamp]["decisions"] if d["symbol"] == simbolo and d["intencion"] == "COMPRA"), None)
            if d is None:
                continue
            propios = registros.get((simbolo, stamp[11:]), [])
            cortes.append(_corte(d, propios, a["prices"], indice_barra(stamp), config, parametros))
            tecnicas = tecnicas or _tecnicas(propios)  # las diarias son iguales en toda la rueda
        empresas.append({"simbolo": simbolo, "nombre": a["name"], "precios": a["prices"], "anual": a["annual"],
                         "tecnicas": {k: v for k, v in tecnicas.items() if k.endswith(" 1D")},
                         "cortes": cortes, "ordenes": _ordenes(simbolo, vistas)})
    return {"fecha": dia.isoformat(), "apertura": APERTURA, "cada": cada, "curva": curva, "ratio_minimo": parametros.get("ratio_beneficio_riesgo_minimo"),
            "estrategia": estrategia["identificacion"]["nombre" if estrategia_id == "roberto_ia" else "autor"],
            "con_comisiones": bool(parametros.get("comisiones_en_beneficio_riesgo")), "empresas": empresas,
            "comision_compra_pct": config["nivel3.comision_compra_pct"],
            "comision_venta_pct": config["nivel3.comision_venta_intradia_pct"]}


def reporte(datos):
    # «</» dentro de un texto cerraría el <script> donde viajan los datos
    return PLANTILLA.read_text(encoding="utf-8").replace("__DATOS__", json.dumps(datos, ensure_ascii=False).replace("</", "<\\/"))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--fecha", type=date.fromisoformat, default=date.today(), help="AAAA-MM-DD (por defecto, hoy)")
    p.add_argument("--estrategia", default="murphy", help="Archivo de docs/estrategias, sin .json (murphy, aziz, connors, roberto_ia)")
    p.add_argument("--curva", type=int, default=0, help="Número de curva de una simulación de Broker (por defecto, la de la fecha)")
    p.add_argument("--cada", type=int, choices=(1, 2, 5, 10), default=10, help="Minutos entre cortes (por defecto, 10)")
    p.add_argument("--salida", help="Archivo HTML a generar (por defecto, reportes/jornada-FECHA.html)")
    a = p.parse_args()
    os.environ.setdefault("BROKER_LOG_CONSOLE", "0")  # miles de líneas del log taparían el resultado
    datos = simular(a.fecha, a.estrategia, a.cada, a.curva)
    destino = Path(a.salida) if a.salida else RAIZ / "reportes" / f"jornada-{a.fecha}.html"
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(reporte(datos), encoding="utf-8")
    print(f"Jornada {a.fecha} con la estrategia {datos['estrategia']}: qué habría pasado con cada proyección de compra\n")
    for e in datos["empresas"]:
        hechas = [x["despues"]["resultado"] for x in e["cortes"] if x["despues"]]
        puestas = [o for o in e["ordenes"] if not o["reemplaza"]]  # cambiarle el precio a una orden no es otra orden
        lados = " · ".join(f"{t}s: {sum(o['lado'] == t for o in puestas)} (ejecutadas: "
                           f"{sum(o['lado'] == t and bool(o['ejecuciones']) for o in e['ordenes'])})" for t in ("Compra", "Venta"))
        print(f"  {e['simbolo']:<5} {len(e['cortes'])} cortes · proyección cumplida en {hechas.count('CUMPLIDA')} · "
              f"{lados}")
    print(f"\nReporte: {destino}")


if __name__ == "__main__":
    main()
