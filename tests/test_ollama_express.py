"""Ollama express (decisión 155): motor de los niveles 2 y 3 con consulta y respuesta cortas. Sin un Ollama real; datos ficticios."""

from datetime import datetime

import pytest
from test_nivel1 import CORTE, INSTRUMENTO, datos
from test_nivel2 import cierres, solicitud
from test_nivel3 import CARTERA, CONFIG, nivel2

from backend import ollama_cliente, seguimiento, settings, store, strategies
from backend.nivel2 import express as n2
from backend.nivel2.proyector import calcular
from backend.nivel3 import decisor
from backend.nivel3 import express as n3
from backend.nivel4 import autorizador
from backend.simulation_inputs import HORA_CIERRE
from backend.store import accounts

AJUSTES = {"nivel2.interprete": "ollama_express", "nivel3.proponente": "ollama_express", "ollama.modelo": "m"}
LOTES = {"saldo_disponible": 0, "lotes": [{"id": 7, "cantidad": 2, "costo": 1800}]}


@pytest.fixture(autouse=True)
def limpio():
    n2._HECHAS.clear()


@pytest.fixture
def acc(db):
    store.initialize(db)
    with db.begin() as c:
        c.execute(accounts.insert().values(id="acc1", google_sub="acc1", email="a@example.test"))
    return "acc1"


def respuesta(principal="ALCISTA 11:30 9.60 | 15:00 10.80", estado="COMPLETO", usa="medias_moviles", invalida="abajo 9.40 | arriba -", motivo="Rebota."):
    return (f"ESTADO: {estado}\nCONFIANZA: MEDIA\nPRINCIPAL: {principal}\nALTERNATIVO: -\nINVALIDA: {invalida}\n"
            f"USA: {usa}\nMOTIVO: {motivo}")


def usar(monkeypatch, *textos):
    llamadas, cola = [], list(textos)

    def chat(config, sistema, usuario, esquema):
        llamadas.append((sistema, usuario, esquema))
        return (cola.pop(0) if len(cola) > 1 else cola[0]), {"modelo": "m", "segundos": 9.0, "tokens": {}}
    monkeypatch.setattr(ollama_cliente, "chat", chat)
    return llamadas


def proyectar(intencion="COMPRA", ultimo=1000):
    return calcular({**solicitud(datos(cierres(), ultimo=ultimo)), "intencion": intencion}, {"ollama.modelo": "m"}, "ollama_express")


def principal(salida):
    return next(e for e in salida["escenarios"] if e["principal"])


def test_una_sola_consulta_da_el_minimo_y_el_maximo(monkeypatch):
    llamadas = usar(monkeypatch, respuesta())
    compra, error, _ = proyectar()
    venta, error_v, _ = proyectar("VENTA")
    assert error is None and error_v is None and len(llamadas) == 1
    assert (principal(compra)["objetivo_precio"], principal(venta)["objetivo_precio"]) == (960, 1080)
    assert principal(compra)["precio_invalidacion"] == 940
    sistema, usuario, esquema = llamadas[0]
    assert esquema is None and isinstance(usuario, str) and HORA_CIERRE in sistema and "16:30" not in sistema
    assert "Reglas de la estrategia vigente" in sistema and "último 10.00" in usuario
    proyectar(ultimo=1001)
    assert len(llamadas) == 2  # otro precio es otra consulta


def test_lo_guardado_no_se_modifica_desde_afuera_y_un_error_se_vuelve_a_consultar(monkeypatch):
    llamadas = usar(monkeypatch, "cualquier cosa", respuesta())
    assert proyectar()[1]
    primera, error, _ = proyectar()
    assert error is None and len(llamadas) == 2
    principal(primera)["recorrido_temporal"].clear()
    assert len(principal(proyectar()[0])["recorrido_temporal"]) == 3 and len(llamadas) == 2


def test_descarta_lo_que_queda_fuera_de_la_rueda_y_lo_dice(monkeypatch):
    usar(monkeypatch, respuesta(f"BAJISTA {CORTE[11:16]} 10.00 | 12:00 9.70 | 18:30 9.00", usa="la luna"))
    e = principal(proyectar()[0])
    assert e["objetivo_precio"] == 970 and "descartó 2" in e["incertidumbre"]
    assert any("no citó" in f for f in e["fundamentos"])


@pytest.mark.parametrize("texto", [
    respuesta("ALCISTA 15:00 10.80 | 11:30 9.60"), respuesta("ALCISTA 15:00 1080"), respuesta("ALCISTA 18:30 10.80"),
    respuesta("SUBE 15:00 10.80"), respuesta("ALCISTA"), respuesta("ALCISTA 15:00 nan"), respuesta(motivo=""), "{}"])
def test_una_respuesta_invalida_interrumpe(monkeypatch, texto):
    usar(monkeypatch, texto)
    salida, error, _ = proyectar()
    assert error and not (salida or {}).get("escenarios")


def test_indeterminado_no_inventa_precios(monkeypatch):
    usar(monkeypatch, respuesta("<ALCISTA> <HH:MM>", estado="INDETERMINADO", motivo="Señales opuestas."))
    salida, error, _ = proyectar()
    assert error is None and salida["estado"] == "INDETERMINADO" and salida["escenarios"] == []


def decidir(db, acc, intencion="COMPRA", cartera=None):
    with db.begin() as c:
        return autorizador.autorizar(c, acc, intencion=intencion, instrumento=INSTRUMENTO, corte=CORTE,
                               datos=datos([100 + i for i in range(60)], ultimo=1000), cartera=cartera or CARTERA,
                               estrategia=strategies.load("murphy"), config={**CONFIG, **AJUSTES}, day="2026-12-18", mode="simulacion")


def propuesta(accion, modalidad, precio, cantidad, lote="-"):
    return f"ACCION: {accion}\nMODALIDAD: {modalidad}\nPRECIO: {precio}\nCANTIDAD: {cantidad}\nLOTE: {lote}\nMOTIVO: Precio previsto."


def test_nivel_3_compra_en_el_minimo_y_sin_datos_de_dinero(db, acc, monkeypatch):
    nivel2(monkeypatch, objetivo=950, salida=1100)
    llamadas = usar(monkeypatch, propuesta("COMPRAR", "PROGRAMADA", "9.50", 1))
    r = decidir(db, acc)
    assert (r["accion"], r["precio_limite"], r["proponente"]["nombre"]) == ("COMPRAR", 950, "ollama_express")
    sistema, usuario, esquema = llamadas[0]
    assert esquema is None and "minimo_previsto 9.50" in usuario and "retrocesos" in sistema
    assert "saldo" not in usuario.lower()  # decisión 89


def test_nivel_3_vende_programada_si_el_maximo_no_llego(db, acc, monkeypatch):
    nivel2(monkeypatch, objetivo=1100)
    llamadas = usar(monkeypatch, propuesta("VENDER", "PROGRAMADA", "11.00", 2, 7))
    r = decidir(db, acc, "VENTA", LOTES)
    assert r["propuesta_original"]["modalidad"] == "PROGRAMADA" and r["precio_limite"] == 1100
    assert "todavía NO llegó" in llamadas[0][1]


def test_nivel_3_respuesta_rota_es_error():
    for texto in ({}, propuesta("COMPRAR", "PROGRAMADA", "nueve", 1), propuesta("COMPRAR", "PROGRAMADA", "9.50", "una")):
        with pytest.raises(ValueError):
            n3.leer(texto)


def test_cliente_en_modo_texto():
    enviados = []

    class R:
        status_code = 200

        def json(self):
            return {"message": {"content": "<think>x</think>ESTADO: COMPLETO"}, "eval_count": 3}

    def post(url, json, timeout):
        enviados.append(json)
        return R()
    texto, meta = ollama_cliente.chat({"ollama.modelo": "m"}, "s", "hola", None, post=post)
    assert texto == "ESTADO: COMPLETO" and meta["tokens"]["salida"] == 3
    assert "format" not in enviados[0] and enviados[0]["messages"][1]["content"] == "hola" and enviados[0]["keep_alive"] == "15m"


def test_es_una_opcion_mas_y_no_cambia_la_elegida(db, acc):
    with db.connect() as c:
        assert settings.values(c, acc)["nivel2.interprete"] != "ollama_express"
    for clave in ("nivel2.interprete", "nivel3.proponente"):
        settings.save(db, acc, clave, "ollama_express", lambda *_: True)
    with db.connect() as c:
        config = settings.values(c, acc)
    assert config["nivel2.interprete"] == config["nivel3.proponente"] == "ollama_express"
    assert not decisor.usa_noticias(config)


@pytest.mark.parametrize("puntos,minimo,maximo", [
    ([("11:30", 960), ("15:00", 1080)], 960, 1080), ([("12:00", 970), ("17:00", 940)], 940, 1000), ([("12:00", 1050)], 1000, 1050)])
def test_la_pantalla_siempre_tiene_minimo_y_maximo(puntos, minimo, maximo):
    dia = CORTE[:10]
    recorrido = [{"hora": CORTE, "precio": 1000}] + [{"hora": f"{dia}T{h}:00-03:00", "precio": p} for h, p in puntos]
    d = {"symbol": "GGAL", "corte": CORTE, "recorrido": recorrido, "intencion": "COMPRA", "interprete": "ollama_express", "motivos": []}
    p = seguimiento.del_corte([d], f"{dia} {CORTE[11:16]}", "aziz")[0]
    assert (p["minimo"]["precio"], p["maximo"]["precio"]) == (minimo, maximo)


def test_precalculo_una_consulta_de_nivel_2_por_empresa_y_fuera_del_corte(db, acc, monkeypatch):
    from backend import simulation
    from backend.store import sim_lots, state
    settings.save(db, acc, "nivel4.espera_apertura_min", 0, lambda *_: True)
    monkeypatch.setattr(settings, "values", lambda c, account_id=None, _v=settings.values: {**_v(c, account_id), **AJUSTES})
    llamadas = []

    def chat(config, sistema, usuario, esquema):
        nivel = "n2" if "Técnicas:" in usuario else "n3"
        llamadas.append((nivel, usuario.split(" ")[0]))
        if nivel == "n2":
            p = float(usuario.split("último ")[1].split()[0])
            return respuesta(f"ALCISTA 12:00 {p * .99:.2f} | 15:00 {p * 1.02:.2f}", invalida="abajo - | arriba -"), {}
        return propuesta("ESPERAR", "-", "-", 0), {}
    monkeypatch.setattr(ollama_cliente, "chat", chat)
    real = datetime(2026, 12, 18, 13, 0, tzinfo=simulation.ZONE)
    with db.begin() as c:
        run = simulation.start(c, acc, datetime(2026, 12, 18, 10, 30).time(), real, day=real.date())
        c.execute(state.insert().values(account_id=acc, paused=False, revision=0))
        columnas = {x.name for x in sim_lots.columns if not x.nullable and x.default is None and x.server_default is None}
        c.execute(sim_lots.insert().values(**{**{k: 0 for k in columnas if k != "id"}, "run_id": run["id"], "symbol": "GGAL",
                                              "qty": 1, "qty_remaining": 1}))
    simulation.precalcular(db, acc, "2026-12-18 10:30", run["id"])
    assert sorted(s for n, s in llamadas if n == "n2") == sorted({s for n, s in llamadas if n == "n2"})
    assert [s for n, s in llamadas if n == "n3"].count("GGAL") == 2  # venta y compra
