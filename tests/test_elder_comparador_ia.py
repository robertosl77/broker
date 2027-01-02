"""La comparación pertenece a Elder y no a un motor concreto."""
import json
from datetime import datetime, timedelta

import pytest
import sqlalchemy as sa

from backend import gemini_cliente, ollama_cliente, settings, simulation, store, strategies
from backend.nivel2 import proyector
from backend.nivel2.elder import OSCILADORES
from backend.nivel3 import decisor, elder_comparador, elder_ia
from backend.intermediario import simulado
from test_auditoria_operativa import rueda, usuario
from test_elder import CONFIG, DIA, asset, datos_de

MOTORES = ("mecanico", "gemini", "ollama", "ollama_express")
CARTERA = {"saldo_disponible": 10_000_000, "lotes": [], "ordenes_pendientes": []}
INSTRUMENTO = {"simbolo": "X", "moneda": "ARS"}


def salida(solicitud, motor):
    o = solicitud["estrategia"]["configuracion"]["parametros"]["oscilador_principal"]
    corte = solicitud["corte"]
    fin = (datetime.fromisoformat(corte) + timedelta(minutes=5)).isoformat()
    escenario = {"principal": True, "oscilador_principal": o, "marea": "SUBE", "onda_activa": True,
                 "activa": True, "gatillo": 9900, "stop": 9700, "objetivo_precio": 9800,
                 "direccion": "ALCISTA", "fundamentos": [],
                 "recorrido_temporal": [{"tipo": "CORTE", "hora": corte, "precio": 9800},
                                        {"tipo": "EXTREMO", "hora": fin, "precio": 11000}]}
    if motor == "mecanico":
        escenario["rango_proyectado"] = {"minimo": 9800, "maximo": 11000}
    return {"estado": "COMPLETO", "motivo": None, "escenarios": [escenario],
            "interprete": {"nombre": motor, "version": "1"}}


def preparar_modelo(monkeypatch, n3, seleccion="elder_ray"):
    llamadas = []
    motivos = {o: f"Evaluación de {o}" for o in OSCILADORES}
    def modelo(config, sistema, datos, esquema):
        assert n3 != "mecanico"
        if n3 == "ollama_express":
            assert esquema is None
            datos = json.loads(datos)
            respuesta = "SELECCIONADA: " + (seleccion or "ESPERAR") + "\nMOTIVO: Comparación del motor\n" + "\n".join(
                f"{o.upper()}: {m}" for o,m in motivos.items())
        else:
            assert esquema == elder_ia.ESQUEMA
            respuesta = {"seleccionada": seleccion, "motivo": "Comparación del motor", "motivos": motivos}
        assert [f["oscilador"] for f in datos["alternativas"]] == list(OSCILADORES)
        assert "saldo_disponible" not in json.dumps(datos)
        llamadas.append(datos)
        return respuesta, {"modelo": "prueba"}
    monkeypatch.setattr(gemini_cliente, "chat", modelo if n3 == "gemini" else lambda *_: pytest.fail("Gemini no configurado"))
    monkeypatch.setattr(ollama_cliente, "chat", modelo if n3.startswith("ollama") else lambda *_: pytest.fail("Ollama no configurado"))
    return llamadas


def pedir(c, config, run="r", cartera=CARTERA, autor="elder", revision=None):
    estrategia = strategies.load(autor)
    datos, corte = datos_de(asset())
    base, tendencia = decisor.abrir(c, "a", intencion="COMPRA", instrumento=INSTRUMENTO,
                                    corte=corte, estrategia=estrategia, config=config, revision=revision)
    decisor.pedir(c, "a", base, tendencia, instrumento=INSTRUMENTO, datos=datos, cartera=cartera,
                  estrategia=estrategia, config=config, day=DIA, mode="simulacion", run_id=run, revision=revision)
    return base


@pytest.mark.parametrize("n2", MOTORES)
@pytest.mark.parametrize("n3", MOTORES)
def test_matriz_motores(db, monkeypatch, n2, n3):
    config = CONFIG | {"nivel2.interprete": n2, "nivel3.proponente": n3}
    monkeypatch.setattr(settings, "values", lambda *_: config)
    llamadas = []
    def proyectar(c, a, s, **kw):
        llamadas.append(s["estrategia"]["configuracion"]["parametros"]["oscilador_principal"])
        return salida(s, n2)
    monkeypatch.setattr(decisor, "proyectar", proyectar)
    modelo = preparar_modelo(monkeypatch, n3)
    with db.begin() as c:
        usuario(c, "a"); rueda(c, "a", "r")
        base = pedir(c, config)
        comp = base["comparacion_elder"]
        assert llamadas == list(OSCILADORES)
        assert comp["motor"] == n3 and len(comp["alternativas"]) == 4
        assert comp["seleccionada"] == ("estocastico" if n3 == "mecanico" else "elder_ray")
        assert base["proyeccion"]["interprete"]["nombre"] == n2
        assert len(modelo) == (0 if n3 == "mecanico" else 1)
        assert all(f["resolucion"] for f in comp["alternativas"])
        assert all(f["plan"]["fuente_rango"] == ("rango_n2" if n2 == "mecanico" else "recorrido_n2") for f in comp["alternativas"])
        assert c.scalar(sa.select(sa.func.count()).select_from(store.sim_orders)) == 0


@pytest.mark.parametrize("n2", ["mecanico", "gemini"])
def test_precalculo_con_ia_n3_sin_repetir_consultas(db, monkeypatch, n2):
    config = CONFIG | {"nivel2.interprete": n2, "nivel3.proponente": "ollama",
                       "nivel4.espera_apertura_min": 0}
    monkeypatch.setattr(settings, "values", lambda *_: config)
    calculos = []
    def calcular(s, config, *args, **kwargs):
        calculos.append(proyector.clave(s))
        return salida(s, n2), None, "SALIDA_INVALIDA"
    monkeypatch.setattr(proyector, "calcular", calcular)
    monkeypatch.setattr(simulado, "cartera", lambda *_: CARTERA)
    modelo = preparar_modelo(monkeypatch, "ollama")
    with db.begin() as c:
        usuario(c, "a"); rueda(c, "a", "r")
    _, corte = datos_de(asset())
    cache = simulation.precalcular(db, "a", corte[:16].replace("T", " "), "r",
                            data={"assets": [asset()]}, estrategia=strategies.load("elder"), sigue=lambda: True)
    assert len(calculos) == 4 and len(modelo) == 1
    with db.connect() as c:
        assert c.scalar(sa.select(sa.func.count()).select_from(store.elder_muestras)) == 0
    token = proyector.PRECALCULADAS.set(cache)
    try:
        with db.begin() as c:
            base = pedir(c, config)
            assert base["proponente"]["precalculada"] is True
            assert base["comparacion_elder"]["seleccionada"] == "elder_ray"
    finally:
        proyector.PRECALCULADAS.reset(token)
    assert len(calculos) == 4 and len(modelo) == 1


@pytest.mark.parametrize("seleccion,estado", [(None,None), ("inventado","INTERRUMPIDA")])
def test_espera_y_respuesta_invalida(db, monkeypatch, seleccion, estado):
    config = CONFIG | {"nivel2.interprete": "mecanico", "nivel3.proponente": "gemini"}
    monkeypatch.setattr(decisor, "proyectar", lambda c,a,s,**kw: salida(s,"mecanico"))
    modelo = preparar_modelo(monkeypatch, "gemini", seleccion)
    with db.begin() as c:
        usuario(c,"a"); rueda(c,"a","r")
        base = pedir(c, config)
        assert len(modelo) == 1
        assert base["estado"] == estado
        assert base["comparacion_elder"]["seleccionada"] is None
        assert all(f["resolucion"] for f in base["comparacion_elder"]["alternativas"])
        if estado is None:
            assert base["propuesta_original"]["accion"] == "ESPERAR"


def test_autores_restantes_no_entran_al_comparador():
    for autor in ("murphy", "aziz", "connors"):
        ficha = strategies.load(autor)
        assert not decisor.usa_comparador_elder(ficha)
        assert len(decisor.variantes_proyeccion(ficha)) == 1
