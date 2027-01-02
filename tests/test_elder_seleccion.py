"""Selección por solicitud y reutilización por corte (#147). Datos sintéticos, sin servicios ni órdenes."""
from collections import Counter
from copy import deepcopy


from backend import settings, strategies
from backend.nivel1 import ejecutor
from backend.nivel2 import contrato, elder, proyector
from backend.nivel3 import decisor
from test_elder_n1_n2 import CORTE, datos

CONFIG = {"nivel2.interprete": "mecanico", "elder.oscilador": "williams_r"}


def solicitud(d, o="estocastico"):
    ficha = strategies.load("elder")
    ficha["configuracion"]["parametros"]["oscilador_principal"] = o
    return {"instrumento": {"simbolo": "X", "moneda": "ARS"}, "intencion": "COMPRA",
            "horizonte": "INTRADIA", "corte": CORTE, "estrategia": ficha, "datos": d}


def contar(monkeypatch):
    llamadas = Counter()
    real = ejecutor.ejecutar
    def ejecutar(s, marco):
        llamadas[s["tecnica"], marco] += 1
        return real(s, marco)
    monkeypatch.setattr(ejecutor, "ejecutar", ejecutar)
    return llamadas


def test_cuatro_solicitudes_siete_calculos_y_claves_independientes(monkeypatch):
    d, llamadas = datos(), contar(monkeypatch)
    cache = {}
    with ejecutor.recordar():
        for o in elder.OSCILADORES:
            s = solicitud(d, o)
            salida, error, codigo = proyector.calcular(s, CONFIG)
            assert not error, error
            escenario = salida["escenarios"][0]
            assert escenario["oscilador_principal"] == o
            assert escenario["pantallas"]["onda"]["tecnica"] == o
            assert all(t["tecnica"] not in set(elder.OSCILADORES) - {o}
                       for t in escenario["referencias_evidencia"])
            cache[proyector.clave(s)] = escenario
        assert len(cache) == 4
        assert len(llamadas) == sum(llamadas.values()) == 7
        # Una revisión de los datos del mismo corte no reutiliza las lecturas.
        cambiado = deepcopy(d)
        cambiado["ultimo"]["precio"] += 1
        proyector.calcular(solicitud(cambiado), CONFIG)
        assert sum(llamadas.values()) == 14
        # Solo un cambio de parámetro técnico fuerza su propio cálculo.
        proyector.calcular(solicitud(d), CONFIG | {"tecnica.estocastico.sobreventa": 10})
        assert sum(llamadas.values()) == 15
    assert ejecutor.RECORDADAS.get() is None


def test_n3_seleccion_temporal_sin_mutar_ficha():
    original = solicitud(datos(), "elder_ray")["estrategia"]
    copia = decisor.estrategia_proyeccion(original)
    assert copia["configuracion"]["parametros"]["oscilador_principal"] == "estocastico"
    assert original["configuracion"]["parametros"]["oscilador_principal"] == "elder_ray"
    murphy = strategies.load("murphy")
    assert decisor.estrategia_proyeccion(murphy) is murphy
    assert "elder.oscilador" not in settings.BY_KEY


def test_rechaza_respuesta_de_otro_oscilador_y_no_inventa_default():
    d = datos()
    s = solicitud(d, "elder_ray")
    salida, error, _ = proyector.calcular(s, CONFIG)
    assert not error
    assert "oscilador solicitado" in contrato.validar_salida(salida, solicitud(d, "williams_r"))
    s["estrategia"]["configuracion"]["parametros"].pop("oscilador_principal")
    salida, error, _ = proyector.calcular(s, CONFIG)
    assert not error and salida["estado"] == "INDETERMINADO"


def test_proyectar_no_recalcula_y_registra_evidencia_original(monkeypatch):
    d, llamadas = datos(), contar(monkeypatch)
    registros = []
    monkeypatch.setattr(settings, "values", lambda *_: CONFIG)
    monkeypatch.setattr(proyector.log, "record_level1", lambda c, a, resultados, **kw: registros.append(resultados))
    monkeypatch.setattr(proyector.log, "record", lambda *a, **kw: "r")
    s = solicitud(d, "elder_ray")
    salida = proyector.proyectar(None, "a", s, day=CORTE[:10], mode="simulacion")
    assert salida["estado"] != "ERROR"
    assert sum(llamadas.values()) == 7
    assert registros[-1] == salida["_evidencia_original"]
    previa = proyector.calcular(s, CONFIG)
    assert sum(llamadas.values()) == 14
    token = proyector.PRECALCULADAS.set({proyector.clave(s): previa})
    try:
        salida = proyector.proyectar(None, "a", s, day=CORTE[:10], mode="simulacion")
        assert sum(llamadas.values()) == 14
        assert registros[-1] == previa[0]["_evidencia_original"]
        otra = proyector.proyectar(None, "a", solicitud(d, "williams_r"), day=CORTE[:10], mode="simulacion")
        assert sum(llamadas.values()) == 21
        assert otra["escenarios"][0]["oscilador_principal"] == "williams_r"
    finally:
        proyector.PRECALCULADAS.reset(token)


def test_n3_pide_estocastico_aunque_el_json_o_ajuste_anterior_indique_otro(db, monkeypatch):
    from backend import store
    d = datos()
    s = solicitud(d, "elder_ray")
    config = CONFIG | {"nivel3.proponente": "mecanico"}
    monkeypatch.setattr(settings, "values", lambda *_: config)
    with db.begin() as c:
        c.execute(store.accounts.insert().values(id="a", google_sub="a", email="a@example.test"))
        base, tendencia = decisor.abrir(c, "a", intencion="COMPRA", instrumento=s["instrumento"],
                                      corte=CORTE, estrategia=s["estrategia"], config=config)
        proyeccion, _ = decisor.pedir(c, "a", base, tendencia, instrumento=s["instrumento"],
            datos=d, cartera={"saldo_disponible": 100000, "lotes": [], "ordenes_pendientes": []},
            estrategia=s["estrategia"], config=config, day=CORTE[:10], mode="simulacion")
    assert proyeccion["estado"] != "ERROR"
    assert proyeccion["escenarios"][0]["oscilador_principal"] == "estocastico"
    assert base["proyeccion"]["oscilador_principal"] == "estocastico"
    assert s["estrategia"]["configuracion"]["parametros"]["oscilador_principal"] == "elder_ray"
