r"""Simula varias semanas seguidas y genera un reporte HTML con cada compra, cuántos días se conservó y cómo terminó.

  .venv\Scripts\python.exe -m scripts.ver_semanas                      -> un año con Connors y precios al azar
  .venv\Scripts\python.exe -m scripts.ver_semanas --semanas 8 --estrategia murphy
  .venv\Scripts\python.exe -m scripts.ver_semanas --curva 4821         -> repite los mismos precios

«Nueva simulación» dura un solo día y no muestra una venta que llega días después (decisión 130). Usa el mismo corte de la aplicación
sobre una base en memoria: no toca la de Broker ni envía órdenes reales. Los precios son inventados, pero cada día sigue al anterior.
Usa los valores iniciales de los parámetros; `--caida` cambia el de la caída."""

import argparse
import html
import os
import uuid
from datetime import date, datetime, time, timedelta
from pathlib import Path
from random import Random, randrange

import sqlalchemy as sa

RAIZ = Path(__file__).resolve().parent.parent
CUENTA = "semanas"
HISTORIA = 249  # cierres diarios anteriores, como en el escenario de un día
SALTO, PASO = 0.010, 0.0033  # ESTIMADO: desvíos entre un cierre y la apertura, y cada 5 minutos (unos 3 % por día en total)
BARRAS = 73


def dias_habiles(desde, cantidad):
    out = []
    while len(out) < cantidad:
        if desde.weekday() < 5:
            out.append(desde)
        desde += timedelta(days=1)
    return out


def precios_al_azar(simbolo, inicial, dias, curva):
    """(cierres anteriores, [(precios de 5 minutos, volúmenes)] de cada día): un paseo al azar sin tendencia, un día detrás del otro."""
    rng = Random(f"semanas{simbolo}#{curva}")
    precio, cierres, ruedas = float(inicial), [], []
    diario = (SALTO ** 2 + (BARRAS - 1) * PASO ** 2) ** 0.5
    for _ in range(HISTORIA):
        precio *= 1 + rng.gauss(0, diario)
        cierres.append(round(precio))
    for _ in range(dias):
        precio *= 1 + rng.gauss(0, SALTO)
        rueda = [round(precio)]
        for _ in range(BARRAS - 1):
            precio *= 1 + rng.gauss(0, PASO)
            rueda.append(round(precio))
        ruedas.append((rueda, [rng.randint(100, 2400) for _ in rueda]))
    return cierres, ruedas


def simular(semanas=52, estrategia_id="connors", curva=0, desde=None, caida=None):
    """Recorre las ruedas una detrás de la otra con la misma cartera. Devuelve las operaciones y el saldo final."""
    from backend import cycle, settings, store, strategies
    from backend.intermediario import simulado
    from backend.scenario import ASSETS
    from backend.simulation_inputs import APERTURA, CIERRE

    db = sa.create_engine("sqlite://", poolclass=sa.pool.StaticPool, connect_args={"check_same_thread": False})
    store.initialize(db)
    with db.begin() as c:
        c.execute(store.accounts.insert().values(id=CUENTA, google_sub=CUENTA, email="semanas@example.test"))
    for clave, valor in {"nivel2.interprete": "mecanico", "nivel3.proponente": "mecanico",
                         **({} if caida is None else {"tecnica.caida_dia.caida_pct": caida})}.items():
        settings.save(db, CUENTA, clave, valor, lambda *_: True)
    dias = dias_habiles(desde or date(2026, 1, 5), semanas * 5)
    series = {s: precios_al_azar(s, inicial, len(dias), curva) for s, _, _, inicial in ASSETS}
    with db.begin() as c:
        run = uuid.uuid4().hex
        ancla = int(datetime.combine(dias[0], time(10, 30)).timestamp())
        c.execute(store.sim_runs.insert().values(id=run, account_id=CUENTA, real_anchor=ancla, virtual_anchor=ancla, curve=curva))
        config, estrategia = settings.values(c, CUENTA), strategies.load(estrategia_id)
        # las condiciones de compra de Connors dependen de los cierres anteriores: la empresa que a la mañana no las cumple, y no
        # tiene acciones sin vender, no puede operar en todo el día y no hace falta volver a mirarla
        diaria = estrategia["nivel_2"].get("modulo_mecanico") == "connors"
        for n, dia in enumerate(dias):
            mirar = set(series)
            for m in range(APERTURA + 10, CIERRE + 1, 10):
                i = (m - APERTURA) // 5 + 1
                assets = [{"symbol": s, "prices": ruedas[n][0][:i], "volume": ruedas[n][1][:i],
                           "annual": [*cierres, *(r[0][-1] for r in ruedas[:n])][-HISTORIA:] + [ruedas[n][0][i - 1]]}
                          for s, (cierres, ruedas) in series.items() if s in mirar]
                stamp = f"{dia} {m // 60:02d}:{m % 60:02d}"
                decisiones = cycle.run_cut(c, CUENTA, stamp, {"assets": assets, "available": 0}, estrategia, run_id=run)
                caida_critica = next((d for d in decisiones if d["estado"] == "INTERRUMPIDA"), None)
                if caida_critica:
                    raise RuntimeError(f"{stamp}: {caida_critica['motivo']}")
                if diaria:
                    mirar = {d["instrumento"] for d in decisiones if (d["proyeccion"] or {}).get("objetivo") is not None} or (
                        mirar if not decisiones else set())
                    if not mirar:
                        break
        lotes = [dict(r) for r in c.execute(sa.select(store.sim_lots).where(store.sim_lots.c.run_id == run)
                                            .order_by(store.sim_lots.c.id)).mappings()]
        ejecuciones = [dict(r) for r in c.execute(
            sa.select(store.sim_fills, store.sim_orders.c.lot_id).join(store.sim_orders, store.sim_orders.c.id == store.sim_fills.c.order_id)
            .where(store.sim_fills.c.run_id == run).order_by(store.sim_fills.c.id)).mappings()]
        efectivo, _, _ = simulado.saldo(c, run, config)
    ultimos = {s: ruedas[-1][0][-1] for s, (_, ruedas) in series.items()}
    orden = {d.isoformat(): i for i, d in enumerate(dias)}
    operaciones = []
    for lote in lotes:
        compras = [f for f in ejecuciones if f["lot_id"] == lote["id"] and f["side"] == "COMPRA"]
        ventas = [f for f in ejecuciones if f["lot_id"] == lote["id"] and f["side"] == "VENTA"]
        costo = sum(f["price"] * f["qty"] + f["fee"] for f in compras)
        cobrado = sum(f["price"] * f["qty"] - f["fee"] for f in ventas)
        abierto = lote["qty_remaining"]
        hasta = ventas[-1]["stamp"][:10] if ventas and not abierto else dias[-1].isoformat()
        operaciones.append({
            "simbolo": lote["symbol"], "compra": _cuando(compras[0]), "precio_compra": compras[0]["price"], "cantidad": lote["qty"],
            "venta": _cuando(ventas[-1]) if ventas and not abierto else None, "precio_venta": ventas[-1]["price"] if ventas else None,
            "ruedas": orden[hasta] - orden[compras[0]["stamp"][:10]], "costo": costo,
            # lo que sigue abierto se valúa al último precio, sin descontar la comisión de una venta que no existe
            "resultado": cobrado + abierto * ultimos[lote["symbol"]] - costo, "abierta": bool(abierto)})
    capital = config["simulador.capital_inicial"]
    return {"estrategia": estrategia["identificacion"]["autor"], "semanas": semanas, "curva": curva, "desde": dias[0].isoformat(),
            "hasta": dias[-1].isoformat(), "operaciones": operaciones, "capital": capital,
            "final": efectivo + sum(x["qty_remaining"] * ultimos[x["symbol"]] for x in lotes)}


def _cuando(ejecucion):
    """Día y hora de la barra en que se ejecutó (el corte la ve hasta diez minutos después)."""
    minutos = 630 + 5 * ejecucion["bar"]
    return f"{ejecucion['stamp'][:10]} {minutos // 60:02d}:{minutos % 60:02d}"


def _pesos(centavos):
    texto = f"{abs(centavos) / 100:,.2f}".translate(str.maketrans(",.", ".,"))
    return f"{'−' if centavos < 0 else ''}$ {texto}"


def _fecha(cuando):
    return f"{cuando[8:10]}/{cuando[5:7]} {cuando[11:]}".strip()


ESTILO = """:root{color-scheme:light dark}body{font:15px/1.45 system-ui,sans-serif;margin:0 auto;max-width:980px;padding:24px;
background:light-dark(#f6f8fb,#10151d);color:light-dark(#1b2430,#e6ebf2)}h1{font-size:22px;margin:0 0 4px}p{margin:4px 0 16px;
color:light-dark(#5a6675,#9aa7b8)}.t{display:flex;gap:12px;flex-wrap:wrap;margin:16px 0}.t div{background:light-dark(#fff,#19212c);
border-radius:10px;padding:10px 16px;min-width:120px}.t b{display:block;font-size:20px}.t span{font-size:13px;color:light-dark(#5a6675,#9aa7b8)}
.c{overflow-x:auto}table{border-collapse:collapse;width:100%;background:light-dark(#fff,#19212c);border-radius:10px}th,td{padding:8px 12px;
text-align:right;border-bottom:1px solid light-dark(#e6ebf1,#273140);white-space:nowrap;font-variant-numeric:tabular-nums}
th:first-child,td:first-child{text-align:left}th{font-size:13px;color:light-dark(#5a6675,#9aa7b8)}.g{color:light-dark(#0b7a5c,#4fd0a8)}
.p{color:light-dark(#b3303f,#ff8b97)}"""


def reporte(datos):
    ops = datos["operaciones"]
    vendidas = [o for o in ops if not o["abierta"]]

    def color(valor):
        return "g" if valor > 0 else "p" if valor < 0 else ""

    def signo(o):
        return f"{100 * o['resultado'] / o['costo']:+.2f} %".replace(".", ",").replace("-", "−")
    filas = "".join(
        f"<tr><td>{html.escape(o['simbolo'])}</td><td>{_fecha(o['compra'])}</td><td>{_pesos(o['precio_compra'])}</td>"
        + (f"<td>{_fecha(o['venta'])}</td><td>{_pesos(o['precio_venta'])}</td>" if not o["abierta"] else "<td>Sin vender</td><td>—</td>")
        + f"<td>{o['ruedas']}</td><td class='{color(o['resultado'])}'>{_pesos(o['resultado'])}</td>"
          f"<td class='{color(o['resultado'])}'>{signo(o)}</td></tr>" for o in ops)
    total = datos["final"] - datos["capital"]
    tarjetas = [("Compras", len(ops)), ("Vendidas", len(vendidas)), ("Sin vender", len(ops) - len(vendidas)),
                ("Resultado de las vendidas", _pesos(sum(o["resultado"] for o in vendidas))),
                ("Resultado total", _pesos(total))]
    return (f"<!doctype html><html lang='es'><meta charset='utf-8'><meta name='viewport' content='width=device-width'><title>Broker · varias semanas</title>"
            f"<style>{ESTILO}</style><h1>{html.escape(datos['estrategia'])}: {datos['semanas']} semanas seguidas</h1>"
            f"<p>Precios inventados, del {_fecha(datos['desde'])} al {_fecha(datos['hasta'])}. Curva {datos['curva']}. Comisiones incluidas; "
            "el resultado total cuenta lo que quedó sin vender al último precio.</p><div class='t'>"
            + "".join(f"<div><b>{v}</b><span>{k}</span></div>" for k, v in tarjetas) + "</div><div class='c'><table><thead><tr><th>Empresa</th>"
            "<th>Compra</th><th>Precio</th><th>Venta</th><th>Precio</th><th>Días de rueda</th><th>Resultado</th><th>%</th></tr></thead>"
            f"<tbody>{filas or '<tr><td colspan=8>No compró nada en estas semanas.</td></tr>'}</tbody></table></div></html>")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--semanas", type=int, default=52, help="Semanas seguidas, de 1 a 52 (por defecto, 52)")
    p.add_argument("--estrategia", default="connors", help="Archivo de docs/estrategias, sin .json")
    p.add_argument("--curva", type=int, help="Repite los precios de ese número (por defecto, otros cada vez)")
    p.add_argument("--caida", type=float, help="Caída del día que pide Connors, en %% (por defecto, 5)")
    p.add_argument("--salida", help="Archivo HTML a generar (por defecto, reportes/semanas.html)")
    a = p.parse_args()
    if not 1 <= a.semanas <= 52:
        p.error("--semanas va de 1 a 52")
    os.environ.setdefault("BROKER_LOG_CONSOLE", "0")
    print(f"Simulando {a.semanas} semanas; tarda uno o dos minutos...", flush=True)
    datos = simular(a.semanas, a.estrategia, randrange(1, 10_000) if a.curva is None else a.curva, caida=a.caida)
    destino = Path(a.salida) if a.salida else RAIZ / "reportes" / "semanas.html"
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(reporte(datos), encoding="utf-8")
    for o in datos["operaciones"]:
        fin = f"vendió {_fecha(o['venta'])} a {_pesos(o['precio_venta'])}" if not o["abierta"] else "sin vender"
        print(f"  {o['simbolo']:<5} compró {_fecha(o['compra'])} a {_pesos(o['precio_compra'])}, {fin}: {_pesos(o['resultado'])}")
    print(f"\n{len(datos['operaciones'])} compras. Reporte: {destino}")


if __name__ == "__main__":
    main()
