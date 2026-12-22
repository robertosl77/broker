r"""Comparación de calidad: flujo actual contra flujo express, con los mismos datos y los mismos cortes.

Corre el diagnóstico (ollama real, datos ficticios) una vez por corte y flujo, y después mide contra lo que
el escenario ficticio hizo REALMENTE en el resto del día. No abre la base ni envía órdenes.

  .venv\Scripts\python.exe -m scripts.comparar_calidad --empresas 3 --horas 11:30,14:00

Qué compara, por empresa y corte:
  - validez: respuesta aceptada por los validadores (un rechazo es una falla de calidad, no un empate);
  - estado y objetivos: mínimo previsto (compra) y máximo previsto (venta);
  - error del mínimo y del máximo contra el mínimo y el máximo reales del resto del día (% del último precio);
  - dirección: la del escenario principal contra el cierre real (16:30) respecto del último precio;
  - coherencia: el motivo menciona sobrecompra o sobreventa del RSI sin que el RSI esté en esa zona;
  - decisión del nivel 3 y su resultado hipotético (compra: si se ejecutaba y cuánto subía después).
Los datos son un escenario sintético (camino aleatorio): sirve para comparar los dos flujos entre sí con la
misma vara, no para afirmar capacidad de predicción real (eso es I-069 con datos históricos).
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path


def args():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--empresas", type=int, default=3)
    p.add_argument("--horas", default="11:30,14:00")
    p.add_argument("--dia", default="2026-12-18")
    p.add_argument("--dias", help="Varios días separados por coma (cada día es otro escenario ficticio)")
    p.add_argument("--flujos", default="actual,express")
    p.add_argument("--perfil", default="sin-noticias")
    p.add_argument("--timeout", type=int, default=180)
    p.add_argument("--modelo", default="granite4.2:8b")
    p.add_argument("--salida", default="comparacion_calidad.json")
    p.add_argument("--inventario", action="store_true", help="Prueba del script sin Ollama (respuestas ficticias)")
    p.add_argument("--desde-archivo", help="No consulta a Ollama: recalcula el informe desde un JSON anterior")
    return p.parse_args()


def _pct(a, b, base):
    return None if a is None or b is None or not base else round(abs(a - b) / base * 100, 2)


def futuro(dia, hora, simbolo):
    from backend.scenario import snapshot
    corte = snapshot(f"{dia} {hora}", scripted=False)["assets"]
    total = snapshot(f"{dia} 16:30", scripted=False)["assets"]
    a = next(x for x in corte if x["symbol"] == simbolo)
    b = next(x for x in total if x["symbol"] == simbolo)
    n = len(a["prices"])
    resto = b["prices"][n:]
    return {"ultimo": a["prices"][-1], "resto": resto, "cierre": b["prices"][-1]}


def zonas_rsi(dia, hora, simbolo):
    from backend.nivel1.ejecutor import ejecutar_estrategia
    from backend.scenario import snapshot
    from backend.simulation_inputs import datos_nivel1
    estrategia = json.loads(Path("docs/estrategias/murphy.json").read_text(encoding="utf-8"))
    asset = next(x for x in snapshot(f"{dia} {hora}", scripted=False)["assets"] if x["symbol"] == simbolo)
    corte = f"{dia}T{hora}:00-03:00"
    res = ejecutar_estrategia(estrategia, corte, {"simbolo": simbolo, "moneda": "ARS"}, datos_nivel1(asset, f"{dia} {hora}"))
    return {r["resultado"].get("zona") for r in res if r["tecnica"] == "rsi" and r["estado"] == "VALIDO"}


def textos(proy):
    salida = [str(proy.get("motivo") or "")]
    for e in proy.get("escenarios") or []:
        salida += [str(x) for x in e.get("fundamentos") or []] + [str(e.get("incertidumbre") or "")]
    return " ".join(salida).lower()


NEGACIONES = re.compile(r"\b(sin|no|ni|alejad\w*|lejos|l[ií]mite|umbral\w*|ausencia|cercano|debajo|tocar)\b")


def afirma(texto, palabra):
    """True si el texto dice que el RSI ESTÁ en esa zona. «sin sobrecompra», «no en sobreventa», «alejado de
    sobrecompra» o «límite de sobrecompra» no cuentan (la primera versión las contaba: falsos positivos)."""
    for m in re.finditer(palabra, texto):
        previo = re.split(r"[.;:]", texto[max(0, m.start() - 40):m.start()])[-1]
        if not NEGACIONES.search(previo):
            return True
    return False


def evaluar_compra(prop, fut):
    """Resultado hipotético de una compra: se ejecuta si el precio llega al límite; después, la mejor suba."""
    if not prop or prop.get("accion") != "COMPRAR":
        return None
    precio, resto = prop["precio"], fut["resto"]
    if prop.get("modalidad") == "INMEDIATA":
        indice = -1
    else:
        indice = next((i for i, p in enumerate(resto) if p <= precio), None)
        if indice is None:
            return {"ejecutada": False}
    despues = resto[indice + 1:] if indice + 1 < len(resto) else []
    return {"ejecutada": True, "suba_maxima_pct": round((max(despues) - precio) / precio * 100, 2) if despues else 0.0}


def cumple_regla_n3(prop, objetivo, ultimo):
    """Regla vigente del nivel 3: inmediata al último precio si ya llegó al objetivo; si no, programada en el
    objetivo. None si no hay orden que evaluar (esperar es válido)."""
    if not prop or objetivo is None or prop.get("accion") not in ("COMPRAR", "VENDER"):
        return None
    llego = ultimo <= objetivo if prop["accion"] == "COMPRAR" else ultimo >= objetivo
    return (prop.get("modalidad"), prop.get("precio")) == (("INMEDIATA", ultimo) if llego else ("PROGRAMADA", objetivo))


def informe(datos):
    filas = []
    for corrida in datos["corridas"]:
        hora, flujo, contenido = corrida["hora"], corrida["flujo"], corrida["contenido"]
        dia = corrida.get("dia") or datos["dia"]
        por_empresa = {}
        for r in contenido.get("resultados", []):
            por_empresa.setdefault(r["empresa"], {})[r["intencion"]] = r
        errores, defectos = {}, {}
        for m in contenido.get("metricas", []):
            if m.get("estado") == "ERROR":
                errores.setdefault(m["empresa"], []).append(m.get("error"))
            if m.get("nivel") == "DEFECTO_SEMANTICO":
                defectos.setdefault(m["empresa"], []).extend(m.get("defectos") or [])
        segundos = {e["empresa"]: e["segundos"] for g in contenido.get("grupos", []) for e in g.get("empresas", [])}
        for simbolo in sorted(set(por_empresa) | set(errores) | set(segundos)):
            fut = futuro(dia, hora, simbolo)
            real_min, real_max = min(fut["resto"] or [fut["ultimo"]]), max(fut["resto"] or [fut["ultimo"]])
            fila = {"dia": dia, "hora": hora, "flujo": flujo, "empresa": simbolo, "segundos": segundos.get(simbolo),
                    "valida": simbolo in por_empresa and not errores.get(simbolo), "errores": errores.get(simbolo),
                    "defectos": sorted(set(defectos.get(simbolo, []))),
                    "real_min": real_min, "real_max": real_max, "ultimo": fut["ultimo"], "cierre": fut["cierre"]}
            zonas = zonas_rsi(dia, hora, simbolo)
            for intencion, extremo in (("COMPRA", "min"), ("VENTA", "max")):
                r = por_empresa.get(simbolo, {}).get(intencion)
                if not r:
                    continue
                proy = r["proyeccion"]
                principal = next((e for e in proy.get("escenarios") or [] if e.get("principal")), None)
                objetivo = principal.get("objetivo_precio") if principal else None
                fila[f"estado_{intencion.lower()}"] = proy.get("estado")
                fila[f"objetivo_{extremo}"] = objetivo
                fila[f"error_{extremo}_pct"] = _pct(objetivo, real_min if extremo == "min" else real_max, fut["ultimo"])
                fila.setdefault("direcciones", []).append(principal.get("direccion") if principal else None)
                texto = textos(proy)
                fila.setdefault("contradicciones", [])
                for palabra, zona in (("sobrecompra", "SOBRECOMPRA"), ("sobreventa", "SOBREVENTA")):
                    if afirma(texto, palabra) and zona not in zonas and palabra not in fila["contradicciones"]:
                        fila["contradicciones"].append(palabra)
                prop = r.get("propuesta") or {}
                fila[f"n3_{intencion.lower()}"] = prop.get("accion") or ("NO_EVALUABLE" if prop else None)
                fila[f"n3_{intencion.lower()}_cumple_regla"] = cumple_regla_n3(prop, objetivo, fut["ultimo"])
                if intencion == "COMPRA":
                    fila["compra_resultado"] = evaluar_compra(prop, fut)
            # vara mínima: suponer que el precio no se mueve del último valor
            fila["error_min_sin_mover_pct"] = _pct(fut["ultimo"], real_min, fut["ultimo"])
            fila["error_max_sin_mover_pct"] = _pct(fut["ultimo"], real_max, fut["ultimo"])
            fila["direcciones_opuestas"] = len({x for x in fila.get("direcciones", []) if x}) > 1
            cambio = fut["cierre"] - fut["ultimo"]
            real = "ALCISTA" if cambio > 0 else "BAJISTA" if cambio < 0 else "NEUTRA"
            fila["direccion_real"] = real
            # una por proyección: el flujo actual hace dos (compra y venta) y pueden no coincidir
            fila["direccion_aciertos"] = sum(d == real for d in fila.get("direcciones", []) if d)
            fila["direccion_evaluadas"] = sum(1 for d in fila.get("direcciones", []) if d)
            filas.append(fila)
    resumen = {}
    for flujo in {f["flujo"] for f in filas}:
        fs = [f for f in filas if f["flujo"] == flujo]
        def media(clave, fs=fs):
            v = [f[clave] for f in fs if f.get(clave) is not None]
            return round(sum(v) / len(v), 2) if v else None
        compras = [f["compra_resultado"] for f in fs if f.get("compra_resultado")]
        resumen[flujo] = {
            "casos": len(fs), "validos": sum(f["valida"] for f in fs),
            "con_objetivo_compra": sum(f.get("objetivo_min") is not None for f in fs),
            "con_objetivo_venta": sum(f.get("objetivo_max") is not None for f in fs),
            "error_medio_minimo_pct": media("error_min_pct"), "error_medio_maximo_pct": media("error_max_pct"),
            "direccion_aciertos": sum(f.get("direccion_aciertos", 0) for f in fs),
            "direccion_evaluadas": sum(f.get("direccion_evaluadas", 0) for f in fs),
            "error_minimo_sin_mover_pct": media("error_min_sin_mover_pct"),
            "error_maximo_sin_mover_pct": media("error_max_sin_mover_pct"),
            "direcciones_opuestas": sum(bool(f.get("direcciones_opuestas")) for f in fs),
            **{f"n3_{i}_cumple_regla": f"{sum(f.get(f'n3_{i}_cumple_regla') is True for f in fs)} de "
                                       f"{sum(f.get(f'n3_{i}_cumple_regla') is not None for f in fs)}"
               for i in ("compra", "venta")},
            "contradicciones": sum(bool(f.get("contradicciones")) for f in fs),
            "con_defectos_semanticos": sum(bool(f.get("defectos")) for f in fs),
            "compras_propuestas": len(compras), "compras_ejecutadas": sum(c["ejecutada"] for c in compras),
            "suba_media_tras_compra_pct": (round(sum(c["suba_maxima_pct"] for c in compras if c["ejecutada"]) /
                                           max(1, sum(c["ejecutada"] for c in compras)), 2) if compras else None),
            "segundos_medios_por_empresa": media("segundos")}
    return filas, resumen


def main():
    a = args()
    raiz = Path.cwd()
    sys.path.insert(0, str(raiz))
    if a.desde_archivo:
        datos = json.loads(Path(a.desde_archivo).read_text(encoding="utf-8"))
    else:
        datos = {"dia": a.dia, "corridas": []}
        dias = [d.strip() for d in (a.dias or a.dia).split(",") if d.strip()]
        for dia, hora in [(d, h.strip()) for d in dias for h in a.horas.split(",") if h.strip()]:
            for flujo in [f.strip() for f in a.flujos.split(",") if f.strip()]:
                with tempfile.TemporaryDirectory() as tmp:
                    archivo = Path(tmp) / "salida.json"
                    print(f"{dia} {hora} · flujo {flujo} · {a.empresas} empresas…", flush=True)
                    cmd = [sys.executable, "-m", "scripts.diagnostico_ollama_broker", "--empresas", str(a.empresas),
                           "--perfil", a.perfil, "--flujo", flujo, "--hora", hora, "--dia", dia,
                           "--timeout", str(a.timeout), "--modelo", a.modelo, "--salida", str(archivo),
                           "--validacion", "produccion"]
                    if a.inventario:
                        cmd.append("--inventario")
                    # sin consola, Windows escribe en cp1252 y el diagnóstico fallaba al imprimir «→»
                    entorno = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
                    subprocess.run(cmd, stdout=subprocess.DEVNULL, check=False, env=entorno)
                    contenido = json.loads(archivo.read_text(encoding="utf-8")) if archivo.exists() else {}
                datos["corridas"].append({"dia": dia, "hora": hora, "flujo": flujo, "contenido": contenido})
    filas, resumen = informe(datos)
    Path(a.salida).write_text(json.dumps({**datos, "filas": filas, "resumen": resumen}, ensure_ascii=False, indent=2),
                              encoding="utf-8")
    print("\nPor empresa y corte:")
    for f in filas:
        print(json.dumps({k: f.get(k) for k in ("dia", "hora", "flujo", "empresa", "valida", "estado_compra", "direcciones",
                                                "direccion_real", "error_min_pct", "error_max_pct", "n3_compra",
                                                "n3_venta", "n3_venta_cumple_regla", "compra_resultado", "contradicciones", "defectos", "segundos")},
                         ensure_ascii=False))
    print("\nResumen (menor error y más aciertos = mejor):")
    for flujo, r in sorted(resumen.items()):
        print(flujo, json.dumps(r, ensure_ascii=False))
    print(f"\nDetalle completo en {a.salida}")


if __name__ == "__main__":
    main()
