"""Diagnóstico de Elder N2, línea base e6490d1 y regresión de su corrección. Sin IOL, IA remota, BD ni órdenes.
Reproduce el comportamiento observado, incluso las brechas; no certifica rentabilidad.
PYTHONPATH=. python scripts/auditar_elder_n2.py
"""
import json
from collections import Counter
from copy import deepcopy
from datetime import datetime
from pathlib import Path

from backend import scenario, seguimiento, velas
from backend.nivel1.ejecutor import ejecutar_estrategia
from backend.nivel2 import contrato, elder, express, interprete
from backend.nivel2.python import interpretar, al_alcance
from backend.nivel3.proponente import salida_prevista
from backend.simulation_inputs import datos_nivel1, hasta_el_cierre

ROOT = Path(__file__).resolve().parents[1]
ESTRATEGIA = json.loads((ROOT / "docs/estrategias/elder.json").read_text())
CORTE = "2026-12-21T14:00:00-03:00"
OSC = tuple(elder.OSCILADORES)


def entrada_n2(datos, corte, resultados, oscilador, intencion="COMPRA"):
    return {"intencion": intencion, "horizonte": "INTRADIA", "corte": corte,
            "instrumento": {"simbolo": "FICTICIO"}, "ultimo": datos["ultimo"],
            "tecnicas": [t for t in resultados if t["estado"] == "VALIDO"], "datos": datos,
            "config": {}, "modulo": "elder",
            "parametros": {**ESTRATEGIA["configuracion"]["parametros"], "oscilador_principal": oscilador}}


def fixture():
    a = scenario.snapshot("2026-12-21 14:00", scripted=False, curva=7)["assets"][0]
    d = datos_nivel1(a, "2026-12-21 14:00")
    p = d["ultimo"]["precio"]
    def t(nombre, marco, resultado):
        return {"tecnica": nombre, "marco": marco, "estado": "VALIDO", "resultado": resultado}
    r = [
        t("marea", "60min", {"marea": "SUBE", "indicador": "ema", "periodo": 13, "media": p,
                             "marea_ema": "SUBE", "marea_macd": "BAJA"}),
        t("estocastico", "10min", {"k": 20.0, "d": 25.0, "zona": "SOBREVENTA", "divergencias": []}),
        t("elder_ray", "10min", {"bear_power": -50, "bull_power": 100, "retroceso": True, "divergencias": []}),
        t("williams_r", "10min", {"valor": 95.0, "zona": "SOBREVENTA", "divergencias": []}),
        t("indice_fuerza", "10min", {"valor": -100.0, "fuente_volumen": "SIMULADO", "retroceso": True,
                                    "nuevo_minimo": False, "divergencias": []}),
        t("barra_previa", "10min", {"gatillo": p + 101, "stop": p - 101, "minimo": p-100, "maximo": p+100}),
        t("canal", "10min", {"abajo": p - 500, "arriba": p + 2000, "media": p+750})]
    return d, r


def caso(datos, resultados, oscilador="estocastico", intencion="COMPRA", corte=CORTE):
    e = entrada_n2(datos, corte, resultados, oscilador, intencion)
    out = interpretar(e)
    error = contrato.validar_salida(out, e)
    assert error is None, error
    return out, (out["escenarios"][0] if out["escenarios"] else {})


def con(r, nombre, **campos):
    rs = deepcopy(r)
    next(t for t in rs if t["tecnica"] == nombre)["resultado"].update(campos)
    return rs


def sin(r, nombre):
    return [t for t in r if t["tecnica"] != nombre]


def puerta(e):
    return e.get("marea") == "SUBE" and bool(e.get("activa")) and bool(e.get("gatillo"))


def diagnostico():
    d, r = fixture()
    p = d["ultimo"]["precio"]
    casos = []
    def registrar(id, esperado, observado, conforme):
        casos.append({"id": id, "esperado": esperado, "observado": observado, "conforme": bool(conforme)})

    # Reglas de Triple Pantalla. Las entradas están en centavos, no se emiten órdenes.
    matrix = {}
    for direccion in ("SUBE", "BAJA", "PLANA"):
        _, e = caso(d, con(r, "marea", marea=direccion))
        matrix[direccion] = {"onda": e["onda_activa"], "puerta": puerta(e)}
    registrar("A01_MAREA", "Solo SUBE permite nueva entrada", matrix,
              [v["puerta"] for v in matrix.values()] == [True, False, False])
    rm = con(r, "marea", indicador="macd", marea="BAJA", histograma=-50.5)
    _, e = caso(d, rm)
    registrar("A02_SELECCION_MAREA", "N2 respeta MACD aunque EMA suba", e["marea"], e["marea"] == "BAJA")

    neutral = con(r, "estocastico", k=50.0, d=50.0, zona="MEDIA")
    votos = {o: puerta(caso(d, neutral, o)[1]) for o in OSC}
    registrar("A03_OSCILADOR_EXCLUSIVO", "Estocástico neutral no es rescatado por los demás", votos,
              list(votos.values()) == [False, True, True, True])
    _, e = caso(d, r)
    registrar("A04_ESTOCASTICO", "Retroceso válido con marea ascendente", puerta(e), puerta(e))
    _, e = caso(d, con(r, "elder_ray", retroceso=False), "elder_ray")
    registrar("A05_ELDER_RAY", "Bear no asciende: no activar aunque otros osciladores lo hagan", puerta(e), not puerta(e))
    _, e = caso(d, con(r, "indice_fuerza", nuevo_minimo=True), "indice_fuerza")
    registrar("A06_FUERZA_EXTREMO", "Nuevo mínimo veta entrada", puerta(e), not puerta(e))
    s, e = caso(d, sin(r, "indice_fuerza"), "indice_fuerza")
    registrar("A07_FUERZA_OMITIDA", "PARCIAL y no sustituir alternativa ausente", [s["estado"], puerta(e)],
              s["estado"] == "PARCIAL" and not puerta(e))
    _, e = caso(d, r)
    registrar("A08_GATILLO", "Transferir máximo + tick y stop de N1", [e["gatillo"]-p, e["stop"]-p],
              e["gatillo"] == p+101 and e["stop"] == p-101)
    for o in ("estocastico", "indice_fuerza"):
        rs = (con(r, o, zona="SOBRECOMPRA", k=75.0, d=75.0) if o == "estocastico" else con(r, o, valor=100.0, retroceso=False))
        _, v = caso(d, rs, o, "VENTA")
        registrar("A09_SALIDA_"+o.upper(), "Señal discrecional habilitada (E:43, p.243)",
                  bool(v.get("tomar_ganancia")), bool(v.get("tomar_ganancia")))
    for antiguedad in (0, 1):
        rs = con(neutral, "estocastico", divergencias=[{"direccion": "ALCISTA", "antiguedad_barras": antiguedad, "fuerte": True}])
        _, e = caso(d, rs)
        registrar("A10_DIVERGENCIA_"+str(antiguedad), "Nueva sí; vieja no",
                  puerta(e), puerta(e) == (antiguedad == 0))

    # Brechas detectadas. Conforme=False significa que el criterio esperado no se satisface.
    rs = con(r, "williams_r", valor=65.0, zona="MEDIA",
             divergencias=[{"direccion": "ALCISTA", "antiguedad_barras": 0,
                            "fuerte": False, "oscilador_primero": 80, "oscilador_segundo": 65}])
    _, e = caso(d, rs, "williams_r")
    registrar("B01_WILLIAMS_DIVERGENCIA", "E:29 requiere extremo inicial fuera de banda y segundo dentro",
              {"activa": e["activa"], "fuerte": False}, not puerta(e))
    s, e = caso(d, sin(r, "marea"))
    registrar("B02_ESTADO_MAREA", "Marea ausente: señal operable inequívocamente falsa",
              {"estado": s["estado"], "activa": e["activa"], "puerta": puerta(e)}, not e["activa"])
    s, sin_canal = caso(d, sin(r, "canal"))
    registrar("B03_CANAL_AUSENTE", "Se conservan pantallas de entrada; rango puede quedar indeterminado",
              {"estado":s["estado"],"activa":sin_canal["activa"],"objetivo":sin_canal["objetivo_precio"]},
              s["estado"] == "PARCIAL" and puerta(sin_canal) and sin_canal["objetivo_precio"] is None)
    quieto = deepcopy(d)
    for serie in ("intradiaria", "anual"):
        for b in quieto[serie]["barras"]:
            b["c"] = p
    s, sin_sigma = caso(quieto, r)
    registrar("B04_SIGMA_CERO", "Pantallas válidas no necesitan volatilidad para establecer gatillo",
              {"estado":s["estado"],"activa":sin_sigma["activa"],"objetivo":sin_sigma["objetivo_precio"]},
              s["estado"] == "PARCIAL" and puerta(sin_sigma) and sin_sigma["objetivo_precio"] is None)
    _, e = caso(d, r, corte="2026-12-21T17:55:00-03:00")
    hs = [x["hora"] for x in e["recorrido_temporal"]]
    registrar("B05_CRONOLOGIA", "No proyectar mínimo y máximo distintos a la misma hora",
              hs, len(set(hs)) == len(hs))
    # El objetivo de compra del contrato NO es el gatillo operativo de Elder.
    # Decisiones 197/198 limitan solo la presentación; esta brecha ilustra la
    # diferencia semántica, no una operación incorrecta ni un incumplimiento del límite visual.
    _, e = caso(d, r)
    registrar("B06_CANAL_VS_FUTURO", "No afirmar que se recorrerán ambos límites del canal",
              {"minimo_rel": e["objetivo_precio"]-p, "salida_rel": salida_prevista(e)-p,
               "gatillo_rel": e["gatillo"]-p, "tipos": [x["tipo"] for x in e["recorrido_temporal"]]},
              len(e["recorrido_temporal"]) == 1)
    # El límite de alcance visual es posterior a N2 y no corrige el neto informativo de N3.
    _, v = caso(d, r, intencion="VENTA")
    rec = lambda x: {"recorrido": x["recorrido_temporal"], "direccion": x["direccion"], "motivos": x["fundamentos"]}
    visual = seguimiento.proyeccion("FICTICIO","elder",CORTE,"2026-12-21 14:00",rec(e),rec(v))
    lim = seguimiento.limitar(visual, (p-100,p+200), CORTE,p)
    registrar("B07_ALCANCE_VISUAL", "Diferenciar límite de canal bruto y extremo estimado, incluso en la salida N2",
              {"salida_n2_rel": salida_prevista(e)-p, "maximo_visual_rel": lim["maximo"]["precio"]-p,
               "dibuja_trayectoria": bool(lim["puntos"])},
              salida_prevista(e) == lim["maximo"]["precio"])
    # Contrato IA: no consultar proveedores; reproducir la salida que el formato permite.
    ai = entrada_n2(d, CORTE, r, "estocastico")
    bruto = {"estado":"COMPLETO","motivo":"Prueba sintética","principal":{"direccion":"ALCISTA",
              "puntos":[{"h":"14:10","p":(p+100)/100}]},"alternativos":[],"confianza":"MEDIA",
              "invalida_abajo":None,"invalida_arriba":None,"usa":["marea 60min"]}
    generico = express._armar(bruto, ["marea 60min"], ai)["COMPRA"]
    campos = ("marea","activa","gatillo","stop","tomar_ganancia")
    salida = elder.integrar_proyeccion_ia(ai, generico, "ollama_express")
    esc = salida["escenarios"][0]
    esperado = elder.interpretar(ai)["escenarios"][0]
    registrar("B08_CONTRATO_IA", "Pantallas determinísticas incorporadas al contrato final; crudo genérico rechazado",
              {"faltan_final":[k for k in campos if k not in esc],
               "crudo_rechazado":bool(contrato.validar_salida(generico,ai)),
               "validador_final":contrato.validar_salida(salida,ai)},
              all(k in esc and esc[k]==esperado[k] for k in campos) and
              bool(contrato.validar_salida(generico,ai)) and contrato.validar_salida(salida,ai) is None)
    # Conversión de precios por técnica; sin llamar ningún modelo.
    conv = lambda n, r: interprete.resultado_a_pesos(n,r,elder=True)
    convertido = {**conv("marea",{"media":10000,"histograma":25.5}),
                  **conv("barra_previa",{"gatillo":10001,"stop":9999}),
                  **conv("canal",{"abajo":9800,"arriba":10200}),
                  **conv("estocastico",{"k":25.5})}
    registrar("B09_UNIDADES_IA", "Precios en pesos; osciladores conservan su escala",
              convertido, convertido == {"media":100.0,"gatillo":100.01,"stop":99.99,"abajo":98.0,"arriba":102.0,"histograma":0.255,"k":25.5})
    agrupadas = velas.agrupar([100,101,None],[99,100,None],[101,102,None],2)
    registrar("B10_COBERTURA_BARRA", "No declarar completa una barra de 10 min con cierre de 5 min ausente",
              agrupadas, not agrupadas)
    _, e = caso(d, con(r,"marea",marea="BAJA"),"estocastico")
    registrar("B11_EVIDENCIA", "Distinguir indicadores decisivos y alternativas informativas",
              {"referencias": [x["tecnica"] for x in e["referencias_evidencia"]],
               "alternativas":list(e["pantallas"]["alternativas"])},
              not any(x["tecnica"] in e["pantallas"]["alternativas"] for x in e["referencias_evidencia"]))
    return casos


def barrido():
    """Prueba de integridad en 264 cortes/activos (3 curvas x 2 activos x 44 cortes), no backtest."""
    total = Counter()
    for curva in (7, 23, 623):
        for min_corte in range(640, 1080, 10):
            stamp = f"2026-12-21 {min_corte//60:02}:{min_corte%60:02}"
            corte = stamp.replace(" ", "T")+":00-03:00"
            for a in scenario.snapshot(stamp, scripted=False, curva=curva, empresas=scenario.ASSETS[:2])["assets"]:
                total["cortes_activos"] += 1
                d = datos_nivel1(a, stamp)
                r = ejecutar_estrategia(ESTRATEGIA, corte, {"simbolo": a["symbol"]}, d)
                with hasta_el_cierre(a):
                    for o in OSC:
                        for i in ("COMPRA","VENTA"):
                            entrada = entrada_n2(d,corte,r,o,i)
                            s = interpretar(entrada)
                            total["interpretaciones"] += 1
                            total[s["estado"]] += 1
                            total[f"{o}:{s['estado']}"] += 1
                            if contrato.validar_salida(s,entrada):
                                total["errores_contrato"] += 1
                            if s["escenarios"] and i == "COMPRA":
                                e = s["escenarios"][0]
                                if puerta(e):
                                    total["puertas_compra"] += 1
                                if e.get("onda_activa") and e.get("marea") != "SUBE":
                                    total["onda_activa_con_marea_no_alcista"] += 1
                                if e.get("activa") and e.get("marea") != "SUBE":
                                    total["puerta_activa_con_marea_no_alcista"] += 1
                                if s["estado"] == "PARCIAL" and puerta(e):
                                    total["puertas_en_parcial"] += 1
                                if e["estado_pantallas"] == "PARCIAL" and puerta(e):
                                    total["puertas_con_pantallas_parciales"] += 1
                                if o == "estocastico":
                                    alcance = al_alcance(ESTRATEGIA,d,corte,d["ultimo"]["precio"])
                                    if alcance:
                                        total["alcance_evaluable"] += 1
                                        if e["objetivo_precio"] < alcance[0]:
                                            total["piso_canal_mas_lejos"] += 1
                                        if salida_prevista(e) > alcance[1]:
                                            total["techo_canal_mas_lejos"] += 1
    for k in ("errores_contrato", "puertas_en_parcial", "puerta_activa_con_marea_no_alcista", "puertas_con_pantallas_parciales"):
        total.setdefault(k, 0)
    return dict(total)


if __name__ == "__main__":
    casos = diagnostico()
    print(json.dumps({"casos":casos, "resumen":{"conformes":sum(c["conforme"] for c in casos),
                     "brechas":sum(not c["conforme"] for c in casos)}, "barrido": barrido()}, ensure_ascii=False, indent=2))
