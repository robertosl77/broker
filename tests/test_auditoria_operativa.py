"""Trazabilidad original, compactación, separación de corridas y fills (sin IOL real)."""
import sqlalchemy as sa
from test_broker import login
from test_elder import CONFIG, DIA, ELDER, asset, datos_de, decidir, lote, BAJA

from backend import auditoria_operativa as audit, central_log, panel_simulado, settings, store
from backend.nivel2.proyector import PRECALCULADAS, calcular, clave
from backend.nivel4 import autorizador


def rueda(c, account, run):
    c.execute(store.sim_runs.insert().values(id=run, account_id=account, real_anchor=0, virtual_anchor=0))
    return {"id": run, "account_id": account}


def usuario(c, account):
    c.execute(store.accounts.insert().values(id=account, google_sub=account, email=account+"@example.test"))


def snapshot(c, run, stamp, ds, **kw):
    datos = {"strategy": "elder", "dayCuts": [{"stamp": stamp[11:], "strategy": "elder"}],
             "dayDecisions": ds, "assets": [], "initial": 100000, "cash": 100000, "available": 100000,
             "reserved": 0, "fees": 0, "realized": 0, "openResult": 0, **kw}
    c.execute(store.sim_cuts.insert().values(run_id=run, stamp=stamp, data=datos))


def test_reglas_de_compra_no_inventan_evaluaciones():
    espera = decidir(asset(horas=BAJA))
    assert espera["accion"] == "ESPERAR" and espera["regla_determinante"] == "marea"
    assert espera["auditoria_reglas"]["D1"]["estado"] == "NO_CUMPLE"
    assert espera["auditoria_reglas"]["G1"]["estado"] == "NO_EVALUADO"
    assert espera["auditoria_reglas"]["saldo"]["estado"] == "NO_EVALUADO"
    g1 = decidir(asset(), lotes=[lote(9800, 9700)])
    assert g1["regla_determinante"] == "G1"
    assert g1["auditoria_reglas"]["G1"]["lotes_evaluados"][0]["umbral_usado"] == 9800
    compra = decidir(asset())
    assert compra["accion"] == "COMPRAR" and compra["precio"] == 9801
    assert compra["auditoria_reglas"]["R1"]["estado"] == "CUMPLE"


def test_evidencia_original_del_precalculo_sobrevive_a_compactacion(db, monkeypatch):
    datos, corte = datos_de(asset())
    solicitud = {"intencion": "COMPRA", "horizonte": "INTRADIA", "corte": corte,
                 "instrumento":{"simbolo":"X","moneda":"ARS"}, "datos":datos, "estrategia":ELDER}
    salida, error, codigo = calcular(solicitud, CONFIG)
    assert not error and salida["_evidencia_original"]
    # N1 del precálculo usó los parámetros originales, no los actuales.
    cambiado = CONFIG | {"tecnica.estocastico.sobreventa": 10}
    monkeypatch.setattr(settings, "values", lambda c, a=None: cambiado)
    stamp = corte[:10]+" "+corte[11:16]
    with db.begin() as c:
        usuario(c,"a")
        r = rueda(c,"a","r")
        token = PRECALCULADAS.set({clave(solicitud): (salida, error, codigo)})
        try:
            d = autorizador.autorizar(c, "a", intencion="COMPRA", instrumento=solicitud["instrumento"], corte=corte, datos=datos,
                cartera={"saldo_disponible": 100000, "lotes": [], "ordenes_pendientes": []}, estrategia=ELDER,
                config=cambiado, day=DIA, mode="simulacion", run_id="r")
        finally:
            PRECALCULADAS.reset(token)
        snapshot(c,"r",stamp,[{**panel_simulado.resumen_decisiones([d])[0],"stamp":stamp[11:],"autor":"elder"}])
        audit.guardar_corte(c,"r",corte,"elder","test",{"resultado":"COMPLETO","evaluadas":1,"previstas":1})
        c.execute(store.central_log.delete())  # retención de log no afecta el registro compacto
        original = audit.corte(c,r,DIA,stamp,"X","elder")["decisiones"][0]
        assert original["origen"] == "original" and original["nivel1"]
        t = next(t for t in original["nivel1"] if t["tecnica"]=="estocastico")
        previo = next(t for t in salida["_evidencia_original"] if t["tecnica"]=="estocastico")
        assert t["parametros"] == previo["parametros"] and t["resultado"] == previo["resultado"]
        assert original["nivel2"]["escenario"]["gatillo"] == 9801
        assert original["precio_observado"]["precio"] == 9800
        assert audit.informe(c,r)["resumen"]["evaluaciones"] == 1
        assert audit.corte(c,r,DIA,stamp,"X","murphy")["decisiones"] == []


def test_informe_legacy_y_fills_parciales_no_mezcla_ruedas_ni_dias(db):
    with db.begin() as c:
        usuario(c,"a")
        a,b = rueda(c,"a","r1"),rueda(c,"a","r2")
        stamp = "2026-12-14 11:00"
        d = {"symbol":"X","stamp":"11:00","intencion":"COMPRA","estado":"DECIDIDA","accion":"ESPERAR",
             "motivo":"Sin señal","autor":"elder","orden":None}
        snapshot(c,"r1",stamp,[d])
        snapshot(c,"r1","2026-12-15 11:00",[],cash=99000,available=99000,fees=10)
        snapshot(c,"r2",stamp,[{**d,"motivo":"Otra rueda"}])
        oid = c.execute(store.sim_orders.insert().values(run_id="r1",account_id="a",symbol="X",side="COMPRA",
              kind="PROGRAMADA",qty=3,filled_qty=3,reserved=0,state="EJECUTADA",created_stamp="2026-12-14 10:40",
              created_index=0,processed_index=1,limit_price=1000)).inserted_primary_key[0]
        for when,qty in (("2026-12-14 10:50",1),("2026-12-15 10:55",2)):
            c.execute(store.sim_fills.insert().values(run_id="r1",order_id=oid,stamp=when,bar=1,side="COMPRA",qty=qty,price=1000,fee=10))
        informe = audit.informe(c,a)
        assert informe["resumen"]["evaluaciones"] == 1
        assert informe["cobertura"]["solo_resumen"] == 1
        assert informe["resumen"]["ordenes_nuevas"] == 1 and informe["resumen"]["ordenes_con_ejecucion"] == 1
        assert informe["resumen"]["ejecuciones"] == 2 and informe["resumen"]["compradas"] == 3
        assert informe["resumen"]["comisiones_ejecuciones"] == 20
        assert "Otra rueda" not in str(informe)
        assert audit.informe(c,b)["resumen"]["ejecuciones"] == 0
        uno = audit.informe(c,a,"2026-12-14","2026-12-14")
        assert uno["ordenes"][0]["filled"] == 1
        assert uno["ordenes"][0]["state"] == "PARCIAL_ESTADO_FINAL_NO_GUARDADO"
        assert uno["resumen"]["ejecuciones"] == 1
        assert audit.corte(c,a,"2026-12-14",stamp,"X","elder")["decisiones"][0]["origen"] == "resumen_guardado"


def test_api_no_admite_otra_corrida(api, db):
    account = login(api)
    with db.begin() as c:
        r = rueda(c,account,"audit-propia")
        usuario(c,"otro")
        otra = rueda(c,"otro","audit-otra")
        c.execute(store.sim_active.delete().where(store.sim_active.c.account_id==account))
        c.execute(store.sim_active.insert().values(account_id=account,run_id=r["id"]))
        for run in [r,otra]:
            snapshot(c,run["id"],"2026-12-14 11:00",[])
    assert api.get("/api/simulation/audit",params={"runId":r["id"]}).status_code == 200
    assert api.get("/api/simulation/audit",params={"runId":otra["id"]}).status_code == 404
    assert api.get("/api/simulation/audit",params={"runId":r["id"],"desde":"mal"}).status_code == 400
    assert api.get("/api/iol/decision-audit",params={"runId":otra["id"],"day":"2026-12-14","stamp":"2026-12-14 11:00","symbol":"X","strategy":"elder"}).status_code == 404


def test_resumen_legacy_recupera_solo_log_enlazado_por_orden(db):
    with db.begin() as c:
        usuario(c,"a")
        r = rueda(c,"a","r")
        stamp, cut = "2026-12-14 11:00", "2026-12-14T11:00:00-03:00"
        comum = dict(day="2026-12-14",mode="simulacion",cut=cut,symbol="X",strategy="elder",strategy_version="v")
        n2 = central_log.record(c,"a",level="2",component="nivel2",kind="RESULTADO",result="COMPLETO",
            detail={"escenarios":[{"principal":True,"direccion":"ALCISTA","objetivo_precio":10300,"fundamentos":[],"gatillo":10100,"recorrido_temporal":[{"tipo":"CORTE","precio":10000,"hora":cut}]}]},**comum)
        oid = central_log.record(c,"a",level="3",component="nivel3",kind="DECISION",result="DECIDIDA",
            detail={"estrategia":{"id":"elder","version":"v"},"precio_limite":10100,"proyeccion":{"registro_id":n2}},**comum)
        order = c.execute(store.sim_orders.insert().values(run_id="r",account_id="a",symbol="X",side="COMPRA",
            kind="AL_SUBIR",qty=1,filled_qty=0,reserved=0,state="PENDIENTE",created_stamp=stamp,decision_id=oid,
            created_index=0,processed_index=0,limit_price=10100)).inserted_primary_key[0]
        snapshot(c,"r",stamp,[{"symbol":"X","stamp":"11:00","intencion":"COMPRA","estado":"DECIDIDA","accion":"COMPRAR",
                               "motivo":"gatillo","autor":"elder","orden":order}])
        d=audit.corte(c,r,"2026-12-14",stamp,"X","elder")["decisiones"][0]
        assert d["origen"]=="log_vinculado" and d["precio_observado"]["precio"]==10000
        assert d["nivel1"] is None and d["nivel2"]["registro_id"]==n2 and d["ordenes"][0]["id"]==order
