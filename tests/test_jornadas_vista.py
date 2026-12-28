"""Persistencia de jornadas y aislamiento de ruedas (SQLite)."""
import sqlalchemy as sa
from backend import jornadas_vista
from backend.iol import comparadas
from backend.store import sim_cuts, sim_strategy_cuts


def test_jornadas_recuperan_solo_rueda_y_fecha_seleccionadas():
    db=sa.create_engine("sqlite://")
    sim_cuts.create(db)
    with db.begin() as c:
        for run,stamp in [("uno","2026-12-14 18:00"),("uno","2026-12-15 11:00"),("otro","2026-12-14 17:00")]:
            c.execute(sim_cuts.insert().values(run_id=run,stamp=stamp,data={"strategy":"elder","dayCuts":[{"stamp":"11:10","strategy":"elder"}],"dayDecisions":[{"stamp":"11:20"}]}))
        assert [x["day"] for x in jornadas_vista.dias(c,"uno")]==["2026-12-15","2026-12-14"]
        filas=jornadas_vista.cortes(c,"uno","2026-12-14")
        assert jornadas_vista.marcas(filas)==["2026-12-14 18:00","2026-12-14 11:20","2026-12-14 11:10"]
        assert not jornadas_vista.cortes(c,"otro","2026-12-15")


def test_comparadas_conserva_decisiones_y_proyecciones_al_cambiar_dia():
    db=sa.create_engine("sqlite://")
    sim_strategy_cuts.create(db)
    def vista(n):
        return {"decisions":[{"symbol":"TEST","accion":str(n)}],"orders":[],"dayProjections":[{"stamp":"11:10","precio":n}],"assets":[]}
    medida={"del_dia":0,"compras":0,"ventas":0}
    with db.begin() as c:
        for n,stamp in enumerate(["2026-12-14 11:10","2026-12-14 18:00","2026-12-15 11:10"]):
            comparadas.guardar(c,"elder",stamp,vista(n),medida,"uno")
        viejo=comparadas.leer(c,"elder","2026-12-14","uno")
        assert viejo["stamp"]=="2026-12-14 18:00"
        assert [d["stamp"] for d in viejo["decisions"]]==["11:10","18:00"]
        assert viejo["projections"]==[{"stamp":"11:10","precio":1}]
        assert c.scalar(sa.select(sa.func.count()).select_from(sim_strategy_cuts))==2
        comparadas.guardar(c,"elder","2026-12-14 18:00",vista(99),medida,"uno")
        assert comparadas.leer(c,"elder","2026-12-14","uno")==viejo
        assert comparadas.leer(c,"elder","2026-12-14","otro")["stamp"] is None
