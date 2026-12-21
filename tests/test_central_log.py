"""Log central: incidencias del nivel 1 (técnica de referencia: medias móviles). Datos ficticios."""

import pytest
import sqlalchemy as sa
from test_nivel1 import CORTE, datos, pedir

from backend import central_log as log
from backend.store import accounts, central_log

DAY = "2026-12-18"


@pytest.fixture
def acc(db):
    from backend import store
    store.initialize(db)
    with db.begin() as c:
        for ident in ("acc1", "acc2"):
            c.execute(accounts.insert().values(id=ident, google_sub=ident, email=f"{ident}@example.test"))
    return "acc1"


def run(c, acc, results, cut=CORTE):
    return log.record_level1(c, acc, results, day=DAY, mode="simulacion", cut=cut, strategy="murphy", strategy_version="0.1.0")


def test_toda_tecnica_deja_resultado_y_solo_las_fallidas_u_omitidas_dejan_incidencia(db, acc):
    bien = pedir({"periodos": [2]}, datos([100, 200, 300]))
    mal = pedir({}, datos([100, 200, 300]))
    with db.begin() as c:
        inc = run(c, acc, [bien, mal])
        assert len(inc) == 1
        todo = log.query(c, acc, day=DAY)
        assert [r["kind"] for r in todo] == ["RESULTADO", "RESULTADO", "INCIDENCIA"]
        i = todo[-1]
        assert i["code"] == "PARAMETRO_AUSENTE" and i["followup"] == "ABIERTA" and i["origin_id"] == todo[1]["id"]
        assert i["technique"] == "medias_moviles" and i["symbol"] == "EDN" and i["strategy"] == "murphy"
        assert i["detail"]["parametros"] == {} and i["severity"] is None
        assert todo[0]["detail"]["resultado"]["ultimo"] == 1000  # lo que se calculó queda para calibrar


def test_resolver_no_borra_la_causa_y_pending_excluye_resueltas_sin_perderlas(db, acc):
    with db.begin() as c:
        (inc,) = run(c, acc, [pedir({}, datos([1, 2, 3]))])
        log.follow(c, acc, inc, log.EN_REVISION, "Se revisa la estrategia")
        assert log.query(c, acc, kind="INCIDENCIA")[0]["followup"] == "EN_REVISION"
        log.follow(c, acc, inc, log.RESUELTA, "Se declaró el parámetro")
        assert log.query(c, acc, kind="INCIDENCIA")[0]["followup"] == "RESUELTA"
        assert log.query(c, acc, kind="INCIDENCIA")[0]["reason"].startswith("Falta el parámetro")
        assert not [r for r in log.query(c, acc, pending=True) if r["kind"] == "INCIDENCIA"]
        assert len(log.query(c, acc, kind="SEGUIMIENTO")) == 2


def test_filtros_por_dia_codigo_y_tecnica(db, acc):
    with db.begin() as c:
        run(c, acc, [pedir({"periodos": [50]}, datos([100] * 5)), pedir({}, datos([1]), tecnica="patrones_precio")])
        log.record_level1(c, acc, [pedir({}, datos([1]))], day="2026-12-19", mode="simulacion", cut=CORTE)
        assert len(log.query(c, acc, day=DAY, kind="INCIDENCIA")) == 2
        assert len(log.query(c, acc, code="COBERTURA_INSUFICIENTE", kind="INCIDENCIA")) == 1
        assert len(log.query(c, acc, code="TECNICA_NO_REGISTRADA", day=DAY)) == 2  # resultado + incidencia
        assert len(log.query(c, acc, day="2026-12-19", kind="INCIDENCIA")) == 1


def test_una_cuenta_no_ve_el_log_de_otra(db, acc):
    with db.begin() as c:
        run(c, acc, [pedir({}, datos([1]))])
        assert log.query(c, "acc2") == []


def test_follow_de_algo_que_no_es_incidencia_falla(db, acc):
    with db.begin() as c:
        run(c, acc, [pedir({"periodos": [2]}, datos([1, 2, 3]))])
        rid = c.scalar(sa.select(central_log.c.id))
        with pytest.raises(ValueError):
            log.follow(c, acc, rid, log.RESUELTA, "x")


def test_cada_evento_sale_por_la_consola_y_se_puede_apagar(db, acc, capsys, monkeypatch):
    with db.begin() as c:
        run(c, acc, [pedir({"periodos": [2]}, datos([100, 200, 300])), pedir({}, datos([1]))])
    salida = capsys.readouterr().out
    assert "corte 11:20 N1 EDN RESULTADO medias_moviles VALIDO" in salida and '"medias"' in salida
    assert "INCIDENCIA medias_moviles OMITIDO PARAMETRO_AUSENTE - Falta el parámetro" in salida
    monkeypatch.setenv("BROKER_LOG_CONSOLE", "0")
    with db.begin() as c:
        run(c, acc, [pedir({}, datos([1]))])
    assert capsys.readouterr().out == ""
