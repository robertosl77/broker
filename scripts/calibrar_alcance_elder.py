"""Compara rangos Elder en exportaciones de jornadas terminadas, sin IOL ni BD.

Uso: python -m scripts.calibrar_alcance_elder archivo.txt [archivo2.txt ...]
En 1.3 usa la comparación simétrica guardada. En un informe 1.2 de la
decisión 198 reconstruye el alcance simétrico solo si al menos un extremo
fue limitado; si ambos fueron el canal, el alcance original no es observable.
No se usa el futuro para generar pronósticos. Los extremos reales se emplean
solo para medirlos. No modifica los archivos.
"""
import argparse
import math
import re
from pathlib import Path
from statistics import mean
from decimal import Decimal

from backend.nivel2.elder import desplazar_alcance, sesgo_alcance

N = r"([\d.,]+)"


def centavos(x):
    return int(Decimal(x.replace(".", "").replace(",", ".")) * 100)


def comparar(texto):
    if not re.search(r"(?m)^Estrategia: elder\b", texto):
        raise ValueError("El informe no corresponde a Elder.")
    dia = re.search(r"(?m)^Broker · .*? (\d{4}-\d\d-\d\d),", texto)[1]
    precios = {h: centavos(c) for h, c in re.findall(r"(?m)^(\d\d:\d\d) \| " + N + r" \|", texto)}
    datos = {"intradiaria": {"marco": "5min", "barras": [
        {"t": f"{dia}T{h}:00-03:00", "c": p} for h, p in sorted(precios.items())]}}
    filas, excluidas = [], 0
    bloques = re.split(r"(?m)^(?=\d\d:\d\d\s*$)", texto.split("DECISIONES POR CORTE", 1)[1])
    for b in bloques:
        h = re.search(r"^(\d\d:\d\d)", b)
        f = re.search(r"Previsto: (\w+); mínimo " + N + r", máximo " + N, b)
        real = re.search(r"Desde el corte hasta el cierre: mínimo real " + N + r", máximo real " + N, b)
        if not (h and f and real):
            continue
        h, direccion = h[1], f[1]
        observado = tuple(map(centavos, f.groups()[1:]))
        realidad = tuple(map(centavos, real.groups()))
        sim = re.search(r"Con el alcance simétrico: mínimo " + N + r", máximo " + N, b)
        if sim:
            viejo, nuevo, origen = tuple(map(centavos, sim.groups())), observado, "registrado"
        else:
            canal = re.search(r"Con el cálculo anterior: mínimo " + N + r", máximo " + N, b)
            if not canal or h not in precios:
                excluidas += 1
                continue
            bajo, alto = map(centavos, canal.groups())
            p = precios[h]
            distancias = []
            if observado[0] > bajo and 0 < observado[0] <= p:
                distancias.append(math.log(p / observado[0]))
            if observado[1] < alto and observado[1] >= p > 0:
                distancias.append(math.log(observado[1] / p))
            if not distancias:
                excluidas += 1
                continue
            # Dos lados limitados aportan dos inferencias del mismo alcance log.
            # El redondeo a centavos introduce una pequeña aproximación.
            alcance = mean(distancias)
            marea = {"alcista": "SUBE", "bajista": "BAJA", "neutra": "PLANA"}.get(direccion)
            ajuste, _ = sesgo_alcance(datos, f"{dia}T{h}:00-03:00", marea)
            piso, techo = desplazar_alcance(p, alcance, ajuste)
            viejo, nuevo, origen = observado, (max(bajo, piso), min(alto, techo)), "reconstruido"
        filas.append({"dia": dia, "hora": h, "direccion": direccion, "origen": origen, "anterior": viejo,
                      "nuevo": nuevo, "real": realidad})
    return filas, excluidas


def errores(filas, clave):
    return tuple(mean(abs(f[clave][i] - f["real"][i]) / f["real"][i] * 100 for f in filas) for i in (0, 1))


def imprimir(filas, excluidas, titulo):
    print(f"{titulo}: {len(filas)} cortes comparables, {excluidas} no reconstruibles.")
    if filas:
        a, b = errores(filas, "anterior"), errores(filas, "nuevo")
        print(f"  MAE mínimo: {a[0]:.4f}% -> {b[0]:.4f}%; máximo: {a[1]:.4f}% -> {b[1]:.4f}%")
        print(f"  Promedio de ambos MAE: {mean(a):.4f}% -> {mean(b):.4f}%")
        print(f"  Origen: {', '.join(sorted({f['origen'] for f in filas}))}; fechas: {', '.join(sorted({f['dia'] for f in filas}))}.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archivos", nargs="+", type=Path)
    a = parser.parse_args()
    total, excluidas = [], 0
    for p in a.archivos:
        filas, n = comparar(p.read_text(encoding="utf-8-sig"))
        imprimir(filas, n, p.name)
        total.extend(filas)
        excluidas += n
    if len(a.archivos) > 1:
        imprimir(total, excluidas, "Total")


if __name__ == "__main__":
    main()
