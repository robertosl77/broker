"""Exporta lo que decidió Broker para una empresa en un corte, para analizarlo (solo lectura).

Toma del registro central la última decisión del nivel 3 de ese corte (compra y venta, si hubo) y la
proyección del nivel 2 en la que se apoyó: escenarios, recorrido previsto, objetivo, fundamentos, noticias
usadas, propuesta del nivel 3, controles de Python y vetos. No escribe en la base ni consulta a ninguna IA.
No incluye claves; la configuración se omite. Con datos ficticios de la simulación.

Uso (desde la raíz):  .venv\\Scripts\\python.exe -m scripts.exportar_corte GGAL 10:50 [AAAA-MM-DD]
Sin fecha usa el último día registrado. Deja el archivo corte-GGAL-1050.json en la raíz del proyecto."""

import json
import sys
from pathlib import Path

import sqlalchemy as sa

from backend.config import load_local_env
from backend.store import central_log, connect


def exportar(c, simbolo, hora, dia=None):
    t = central_log.c
    dia = dia or c.scalar(sa.select(sa.func.max(t.day)).where(t.symbol == simbolo, t.level == "3"))
    filas = [dict(r) for r in c.execute(sa.select(central_log).where(
        t.symbol == simbolo, t.day == dia, t.level == "3", t.kind == "DECISION",
        t.cut.like(f"%T{hora}%")).order_by(t.id)).mappings()]
    ultimas = {}
    for f in filas:  # si hubo varias simulaciones ese día, queda la última de cada intención
        ultimas[(f["detail"] or {}).get("intencion")] = f
    salida = {"simbolo": simbolo, "dia": dia, "hora": hora, "decisiones": []}
    for f in ultimas.values():
        detalle = dict(f["detail"] or {})
        detalle.pop("configuracion", None)
        nivel2 = c.execute(sa.select(central_log).where(t.id == f["origin_id"])).mappings().first() if f["origin_id"] else None
        incidencias = [dict(r) for r in c.execute(sa.select(central_log).where(
            t.origin_id.in_([f["id"]] + ([f["origin_id"]] if f["origin_id"] else [])),
            t.kind == "INCIDENCIA")).mappings()]
        salida["decisiones"].append({
            "corte": f["cut"], "resultado": f["result"], "codigo": f["code"], "motivo": f["reason"],
            "nivel3": detalle,
            "nivel2": None if not nivel2 else {"resultado": nivel2["result"], "motivo": nivel2["reason"],
                                               **(nivel2["detail"] or {})},
            "incidencias": [{"codigo": i["code"], "motivo": i["reason"]} for i in incidencias],
        })
    return salida


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 1
    load_local_env()
    simbolo, hora = sys.argv[1].upper(), sys.argv[2]
    with connect().connect() as c:
        datos = exportar(c, simbolo, hora, sys.argv[3] if len(sys.argv) > 3 else None)
    if not datos["decisiones"]:
        print(f"No hay decisiones de {simbolo} a las {hora} el {datos['dia']}.")
        return 1
    archivo = Path(f"corte-{simbolo}-{hora.replace(':', '')}.json")
    archivo.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Listo: {archivo.resolve()}")
    for d in datos["decisiones"]:
        print(f"  {d['nivel3'].get('intencion')}: {d['resultado']} · {d['motivo']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
