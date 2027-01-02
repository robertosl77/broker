"""La simulación acelerada sin trabajo de más (decisión 310)."""

import threading

import sqlalchemy as sa

from backend import central_log as log
from backend import comparar_sim, news_free, rapido, store


def test_el_json_rapido_da_los_mismos_datos():
    x = {"ñ": [1, 2.5, None, True], 3: {"b": "«á»"}}
    assert rapido.leer(rapido.guardar(x)) == {"ñ": [1, 2.5, None, True], "3": {"b": "«á»"}}
    assert rapido.leer('{"a": NaN}')["a"] != 1  # guardado por una versión anterior
    assert rapido.leer(rapido.guardar({"a": 2**70})) == {"a": 2**70}  # lo que orjson no admite
    assert rapido.huella({"a": 1, "b": 2}) == rapido.huella({"b": 2, "a": 1}) != rapido.huella({"a": 1, "b": 3})


def test_la_consola_acelerada_muestra_lo_principal_y_el_registro_guarda_todo(db, capsys, monkeypatch):
    monkeypatch.delenv("BROKER_LOG_CONSOLE", raising=False)
    store.initialize(db)
    with db.begin() as c:
        c.execute(store.accounts.insert().values(id="a", google_sub="a", email="a@example.test"))
    token = log.RESUMIDA.set(True)
    try:
        for modo, esperado in (("1", "45"), ("todo", "145"), ("0", "")):
            monkeypatch.setenv("BROKER_LOG_CONSOLE", modo)
            with db.begin() as c:
                for nivel, tipo in (("1", log.RESULTADO), ("4", log.ORDEN), ("5", log.RESULTADO)):
                    log.record(c, "a", day="2026-12-21", mode="simulacion", level=nivel, component="prueba", kind=tipo, result="X",
                               reason=f"nivel {nivel}", cut="2026-12-21 11:00")
            salida = capsys.readouterr().out
            assert "".join(n for n in "145" if f"nivel {n}" in salida) == esperado
    finally:
        log.RESUMIDA.reset(token)
    with db.connect() as c:
        assert c.scalar(sa.select(sa.func.count()).select_from(store.central_log)) == 9


def test_con_la_simulacion_andando_la_comparacion_usa_menos_nucleos(monkeypatch):
    monkeypatch.setattr(comparar_sim.os, "cpu_count", lambda: 8)
    assert (len(comparar_sim.repartir()), len(comparar_sim.repartir(andando=True))) == (4, 2)
    assert {i for g in comparar_sim.repartir(andando=True) for i in g} == {i for g in comparar_sim.repartir() for i in g}


def test_las_fuentes_de_noticias_se_consultan_a_la_vez(db, monkeypatch):
    todas = threading.Barrier(len(news_free.FUENTES), timeout=5)  # de a una, la barrera vence y la pasada no las anota
    vistas = []

    def revisar(_, fuente):
        todas.wait()
        vistas.append(fuente)
    monkeypatch.setattr(news_free, "_revisar", revisar)
    news_free.pasada(db)
    assert sorted(vistas) == sorted(news_free.FUENTES)
