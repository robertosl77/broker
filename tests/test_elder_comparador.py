"""Comparador N3 y evidencia contrafactual prospectiva, sin servicios ni órdenes reales."""
from datetime import datetime, timedelta

import sqlalchemy as sa

from backend import settings, store, strategies
from backend.nivel2.elder import OSCILADORES
from backend.nivel3 import decisor, elder_comparador as comp
from backend.nivel4 import autorizador
from test_auditoria_operativa import rueda, usuario
from test_elder import CONFIG, DIA, asset, datos_de


CORTE = "2026-12-14T11:00:00-03:00"
PLAN = {"lado": "COMPRA", "entrada": 1000, "objetivo": 1200, "stop": 900,
        "cantidad": 2, "comision_compra_pct": 1, "comision_venta_pct": 1,
        "ganancia_potencial": 356, "perdida_potencial": 238}


def barras(corte, precios):
    inicio = datetime.fromisoformat(corte)
    return {"X": {"intradiaria": {"barras": [{"t": (inicio+timedelta(minutes=5*i)).isoformat(), "c": p}
                for i, p in enumerate(precios, 1)]}}}


def test_muestras_prospectivas_no_superpuestas_y_sin_mezclar_corridas(db):
    with db.begin() as c:
        usuario(c, "a")
        rueda(c,"a","r")
        rueda(c,"a","otra")
        e = comp.evidencia(c,"r","f","X","COMPRA","elder_ray",CORTE,PLAN,1)
        assert e["muestras"] == 0 and e["esperanza_neta"] is None
        datos = barras(CORTE, [1000, 1200] + [1020]*10)
        comp.resolver(c,"r","2026-12-14T11:55:00-03:00",datos)
        repetida = comp.evidencia(c,"r","f","X","COMPRA","elder_ray","2026-12-14T11:55:00-03:00",PLAN,1)
        assert repetida["muestra_id"] is None and repetida["muestras"] == 0
        comp.resolver(c,"r","2026-12-14T12:00:00-03:00",datos)
        muestra = c.execute(sa.select(store.elder_muestras)).mappings().one()
        assert muestra["neto"] == 356 and muestra["factor"] == 1
        vista = comp.evidencia(c,"r","f","X","COMPRA","elder_ray","2026-12-14T12:00:00-03:00",PLAN,1)
        assert vista["muestras"] == 1 and vista["esperanza_neta"] == 356
        assert vista["frecuencia_ganancia"] == 1
        for run,firma,osc in [("otra","f","elder_ray"),("r","distinta","elder_ray"),("r","f","williams_r")]:
            e = comp.evidencia(c,run,firma,"X","COMPRA",osc,"2026-12-14T12:00:00-03:00",PLAN,1)
            assert e["muestras"] == 0 and e["esperanza_neta"] is None


def test_muestra_incompleta_y_sin_entrada_no_inventan_ganancias(db):
    with db.begin() as c:
        usuario(c,"a"); rueda(c,"a","r")
        for osc in ("elder_ray","williams_r"):
            comp.evidencia(c,"r","f","X","COMPRA",osc,CORTE,PLAN,1)
        comp.resolver(c,"r","2026-12-14T12:00:00-03:00",barras(CORTE,[999]*11))
        assert set(c.scalars(sa.select(store.elder_muestras.c.estado))) == {"OMITIDA"}
        assert comp.resultado(PLAN,[990]*12) == (0,"SIN_ENTRADA")
        assert comp.resultado(PLAN,[1250]*12) == (0,"GATILLO_SOBREPASADO")
        assert comp.resultado(PLAN,[1000, 900]+[1010]*10)[0] == -238


def test_seleccion_y_descartes_explicitos():
    fichas = [{"oscilador": o,"elegible": True,"plan": PLAN,"esperanza_neta": None} for o in OSCILADORES]
    i, _, espera = comp.elegir(fichas)
    assert fichas[i]["oscilador"] == "estocastico" and not espera
    fichas[0]["esperanza_neta"] = -100
    fichas[1]["esperanza_neta"] = 125
    fichas[2]["esperanza_neta"] = 100
    fichas[3]["elegible"] = False
    i, motivo, espera = comp.elegir(fichas)
    assert fichas[i]["oscilador"] == "elder_ray" and not espera
    comp.descartar(fichas,i,motivo,espera)
    assert sum(f["seleccionada"] for f in fichas) == 1
    assert all(f["resolucion"] for f in fichas)
    fichas[1]["esperanza_neta"] = fichas[2]["esperanza_neta"] = 0
    assert comp.elegir(fichas)[2]


def test_n3_cuatro_llamadas_n4_y_auditoria_escribe_espera(db, monkeypatch):
    d, corte = datos_de(asset())
    config = CONFIG | {"nivel2.interprete":"mecanico","nivel3.proponente":"mecanico"}
    monkeypatch.setattr(settings,"values",lambda *_: config)
    estrategia = strategies.load("elder")
    llamadas = []
    real = decisor.proyectar
    def proyectar(c,a,s,**kw):
        llamadas.append(s["estrategia"]["configuracion"]["parametros"]["oscilador_principal"])
        return real(c,a,s,**kw)
    monkeypatch.setattr(decisor,"proyectar",proyectar)
    with db.begin() as c:
        usuario(c,"a"); rueda(c,"a","r")
        res = autorizador.autorizar(c,"a",intencion="COMPRA",instrumento={"simbolo":"X","moneda":"ARS"},
              corte=corte,datos=d,cartera={"saldo_disponible":0,"lotes":[],"ordenes_pendientes":[]},
              estrategia=estrategia,config=config,day=DIA,mode="simulacion",run_id="r")
        assert llamadas == list(OSCILADORES)
        assert res["accion"] == "ESPERAR"
        comp_log = c.scalar(sa.select(store.sim_audit.c.data))["comparacion_elder"]
        assert len(comp_log["alternativas"]) == 4
        assert all(f["resolucion"] for f in comp_log["alternativas"])
        assert comp_log["decision_final"]["accion"] == "ESPERAR"
        assert c.scalar(sa.select(sa.func.count()).select_from(store.sim_orders)) == 0


def test_n3_usa_alternativa_calibrada_sin_cambiar_contrato(db, monkeypatch):
    d, corte = datos_de(asset())
    config = CONFIG | {"nivel2.interprete":"mecanico","nivel3.proponente":"mecanico"}
    estrategia = strategies.load("elder")
    votos = {"estocastico":-10, "elder_ray":30, "williams_r":20, "indice_fuerza":10}
    def proy(c,a,s,**kw):
        o = s["estrategia"]["configuracion"]["parametros"]["oscilador_principal"]
        return {"estado":"COMPLETO","interprete":{"nombre":"mecanico","version":"1"},
                "registro_id":None,"escenarios":[{"principal":True,"oscilador_principal":o,
                "rango_proyectado":{"minimo":900,"maximo":1200},"recorrido_temporal":[{"tipo":"SALIDA","precio":1200}]}]}
    def propuesta(nombre,entrada):
        return {"evaluable":True,"accion":"COMPRAR","modalidad":"AL_SUBIR","precio":1000,"cantidad":1,
                "stop":900,"motivo":"Señal sintética", "lote":None},None
    def evidencia(c,run,firma,simbolo,lado,osc,corte,p,minimo):
        return {"muestras":minimo,"esperanza_neta":votos[osc]}
    monkeypatch.setattr(decisor,"proyectar",proy)
    monkeypatch.setattr(decisor,"proponer",propuesta)
    monkeypatch.setattr(comp,"evidencia",evidencia)
    with db.begin() as c:
        usuario(c,"a"); rueda(c,"a","r")
        instrumento = {"simbolo":"X","moneda":"ARS"}
        base,tend = decisor.abrir(c,"a",intencion="COMPRA",instrumento=instrumento,corte=corte,estrategia=estrategia,config=config)
        p,_ = decisor.pedir(c,"a",base,tend,instrumento=instrumento,datos=d,
            cartera={"saldo_disponible":100000,"lotes":[],"ordenes_pendientes":[]},estrategia=estrategia,config=config,
            day=DIA,mode="simulacion",run_id="r")
        assert base["comparacion_elder"]["seleccionada"] == "elder_ray"
        assert base["proyeccion"]["oscilador_principal"] == "elder_ray"
        assert p["escenarios"][0]["oscilador_principal"] == "elder_ray"
        assert base["propuesta_original"]["accion"] == "COMPRAR"


def test_config_corte_no_presenta_respaldo_como_eleccion_fija():
    from backend import config_corte
    ficha = strategies.load("elder")
    config = CONFIG | {"nivel2.interprete":"mecanico","nivel3.proponente":"mecanico"}
    autor = config_corte.valores(config,ficha,2,False)[config_corte.AUTOR]["parametros"]
    assert "oscilador_principal" not in autor and "automática" in autor["seleccion_onda"]
    assert autor["comparacion_min_muestras"] == ficha["configuracion"]["parametros"]["comparacion_min_muestras"]


def test_respaldo_conserva_venta_al_techo_sin_riesgo_estimable():
    fichas = [{"oscilador":o,"elegible":False} for o in OSCILADORES]
    fichas[0]["respaldo_valido"] = True
    assert comp.elegir(fichas)[0] == 0 and not comp.elegir(fichas)[2]
