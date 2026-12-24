"""Seguimiento de la proyección de la hora siguiente (decisión 121)."""

from backend import seguimiento

Z = "-03:00"


def h(hhmm):
    return f"2026-12-18T{hhmm}:00{Z}"


RECORRIDO = [{"hora": h("13:00"), "precio": 1000, "tipo": "CORTE"},
             {"hora": h("13:20"), "precio": 960, "tipo": "MINIMO"},
             {"hora": h("14:40"), "precio": 1120, "tipo": "SALIDA"}]


def test_tramo_cada_5_minutos_hasta_la_hora_siguiente_interpolando():
    t = seguimiento.tramo(RECORRIDO, h("13:00"))
    assert [p["hora"] for p in t][:3] == ["13:00", "13:05", "13:10"] and t[-1]["hora"] == "14:00"
    assert len(t) == 13
    assert t[4] == {"hora": "13:20", "precio": 960}
    assert t[-1]["precio"] == 960 + round(160 * 40 / 80)  # 14:00, a mitad de camino entre 13:20 y 14:40


def test_tramo_no_pasa_del_cierre_y_sin_futuro_no_hay_tramo():
    tarde = [{"hora": h("17:30"), "precio": 1000}, {"hora": h("18:00"), "precio": 1010}]
    assert seguimiento.tramo(tarde, h("17:30"))[-1]["hora"] == "18:00"
    assert seguimiento.tramo([{"hora": h("13:00"), "precio": 1000}], h("13:00")) == []


def decision(intencion, recorrido=RECORRIDO, simbolo="X"):
    return {"symbol": simbolo, "intencion": intencion, "corte": h("13:00"), "recorrido": recorrido,
            "interprete": "mecanico", "direccion": "NEUTRA", "motivos": ["porque sí"]}


def test_una_proyeccion_por_empresa_prefiere_la_de_compra():
    venta = [RECORRIDO[0], {"hora": h("13:30"), "precio": 1050, "tipo": "MAXIMO"}]
    ps = seguimiento.del_corte([decision("VENTA", venta), decision("COMPRA"), decision("COMPRA", None, "Y")], "2026-12-18 13:00")
    assert len(ps) == 1 and ps[0]["intencion"] == "COMPRA" and ps[0]["stamp"] == "13:00"
    assert ps[0]["motivos"] == ["porque sí"] and ps[0]["evaluacion"] is None


def test_minimo_y_maximo_aunque_caigan_despues_de_la_hora():
    p = seguimiento.del_corte([decision("COMPRA")], "2026-12-18 13:00", "aziz")[0]
    assert (p["autor"], p["minimo"], p["maximo"]) == ("aziz", {"hora": "13:20", "precio": 960}, {"hora": "14:40", "precio": 1120})
    assert p["linea"][-1] == p["maximo"] and p["puntos"][-1]["hora"] == "14:00"  # se dibuja entera, se mide la primera hora
    venta = {"recorrido": [RECORRIDO[0], RECORRIDO[2]], "falta": None}
    p = seguimiento.proyeccion("X", "murphy", h("13:00"), "2026-12-18 13:00", {"falta": "Sin soporte."}, venta)
    assert p["minimo"] is None and p["maximo"]["precio"] == 1120 and p["falta"] == "Sin soporte."


def test_el_resumen_no_mezcla_autores():
    ps = seguimiento.del_corte([decision("COMPRA")], "2026-12-18 13:00", "aziz")
    assert seguimiento.actualizar(ps, [{"symbol": "X", "prices": precios_hasta("14:30")}], "murphy")[1] == {}


def precios_hasta(hhmm, valor=1000):
    n = (int(hhmm[:2]) * 60 + int(hhmm[3:]) - 630) // 5 + 1
    return [valor] * n


def test_evaluacion_parcial_y_completa():
    p = seguimiento.del_corte([decision("COMPRA")], "2026-12-18 13:00")[0]
    assert seguimiento.evaluar(p, precios_hasta("13:00")) is None  # todavía no pasó nada
    parcial = seguimiento.evaluar(p, precios_hasta("13:20"))
    assert parcial["evaluados"] == 4 and not parcial["completa"] and parcial["direccion_acertada"] is None
    assert parcial["error_medio_pct"] == round((1 + 2 + 3 + 4) / 4, 2)
    sube = precios_hasta("13:00") + [1010] * 12
    completa = seguimiento.evaluar(p, sube)
    assert completa["completa"] and completa["hasta"] == "14:00"
    assert completa["direccion_acertada"] is True  # previó 1000 → 1040 y el precio subió a 1010
    baja = precios_hasta("13:00") + [990] * 12
    assert seguimiento.evaluar(p, baja)["direccion_acertada"] is False


def test_resumen_por_empresa_solo_con_las_completas():
    ps = seguimiento.del_corte([decision("COMPRA")], "2026-12-18 13:00")
    _, resumen = seguimiento.actualizar(ps, [{"symbol": "X", "prices": precios_hasta("13:30")}])
    assert resumen == {}
    _, resumen = seguimiento.actualizar(ps, [{"symbol": "X", "prices": precios_hasta("14:30")}])
    assert resumen["X"]["evaluadas"] == 1 and resumen["X"]["error_medio_pct"] > 0


def test_la_rueda_guarda_y_evalua_las_proyecciones(db, monkeypatch):
    from datetime import datetime, time, timedelta

    from backend import settings, simulation, store
    from backend.store import accounts, sim_cuts, state
    from backend.worker import ZONE, tick

    store.initialize(db)
    with db.begin() as c:
        c.execute(accounts.insert().values(id="acc1", google_sub="acc1", email="a@example.test"))
    settings.save(db, "acc1", "nivel4.espera_apertura_min", 0, lambda *_: True)
    monkeypatch.setattr(settings, "values", lambda c, account_id=None, _v=settings.values: {
        **_v(c, account_id), "nivel2.interprete": "mecanico", "nivel3.proponente": "mecanico"})
    inicio = datetime(2026, 12, 18, 10, 30, tzinfo=ZONE)
    with db.begin() as c:
        simulation.start(c, "acc1", time(13, 0), inicio, day=datetime(2026, 12, 18).date())
        c.execute(state.insert().values(account_id="acc1", paused=False, revision=0))
    for k in range(15):  # 13:00 a 14:10 en hora virtual
        tick(db, inicio + timedelta(minutes=5 * k), "acc1")
    with db.begin() as c:
        ultimo = c.execute(sim_cuts.select().order_by(sim_cuts.c.stamp.desc())).mappings().first()["data"]
    proyecciones = ultimo["dayProjections"]
    assert proyecciones and {p["stamp"] for p in proyecciones} >= {"13:00"}
    primera = next(p for p in proyecciones if p["stamp"] == "13:00")
    # decisión 183: con Murphy hay mínimo y máximo hasta el cierre, sin recorrido ni hora siguiente
    assert primera["interprete"] == "mecanico" and primera["motivos"] and primera["rango"] and primera["evaluacion"] is None
    assert primera["puntos"] == [] and primera["minimo"]["hora"] == primera["maximo"]["hora"] == "18:00"
    assert primera["extremos"]["barras"] == 14 and not primera["extremos"]["completa"] and primera["extremos"]["anterior"]


def previa(minimo, maximo):
    punto = lambda p, hora: {"hora": hora, "precio": p} if p else None
    return {"symbol": "X", "stamp": "13:00", "puntos": [{"hora": "13:00", "precio": 1000}], "linea": [], "falta": "algo",
            "motivos": ["Mínimo previsto $ 9,00: nivel.", "Después del mínimo, suba prevista hasta $ 11,00: nivel.", "Tendencia 1W."],
            "minimo": punto(minimo, "17:55"), "maximo": punto(maximo, "18:00")}


def test_el_minimo_y_el_maximo_se_limitan_a_lo_alcanzable():
    """Decisión 183: un nivel que el precio puede alcanzar queda; uno más lejos se cambia por el borde. Propuesta 192: si falta
    un solo lado se muestra el borde y se dice por qué; sin ninguno de los dos no se inventa nada."""
    q = seguimiento.limitar(previa(985, 1200), (980, 1020), h("13:00"), 1000)
    assert (q["minimo"]["precio"], q["maximo"]["precio"]) == (985, 1020) and q["falta"] is None
    assert q["anterior"] == {"minimo": {"hora": "17:55", "precio": 985}, "maximo": {"hora": "18:00", "precio": 1200}}
    assert q["linea"] == [{"hora": "13:00", "precio": 1000}] and q["puntos"] == []
    assert "el soporte más cercano, al alcance" in q["motivos"][0] and "La resistencia más cercana, $ 12,00, queda más lejos" in q["motivos"][1] and q["motivos"][2:] == ["Tendencia 1W."]
    sin = seguimiento.limitar(previa(985, None), (980, 1020), h("13:00"), 1000)
    assert (sin["minimo"]["precio"], sin["maximo"]["precio"], sin["falta"]) == (985, 1020, None) and sin["anterior"]["maximo"] is None
    assert "No hay una resistencia por encima" in sin["motivos"][1]
    nada = seguimiento.limitar(previa(None, None), (980, 1020), h("13:00"), 1000)
    assert nada["minimo"] is nada["maximo"] is None and nada["falta"] == "algo"
    igual = previa(985, 1200)
    assert seguimiento.limitar(igual, None, h("13:00"), 1000) is igual  # los demás autores no cambian


def test_se_miden_los_dos_calculos_sobre_la_misma_rueda():
    q = seguimiento.limitar(previa(900, 1200), (980, 1020), h("13:00"), 1000)
    precios = precios_hasta("13:00") + [1000, 1010]
    n = len(precios)
    a = {"symbol": "X", "prices": precios, "lows": [500] * (n - 2) + [990, None], "highs": [2000] * (n - 2) + [1000, 1010]}
    e = seguimiento.medir_extremos(q, a)  # solo lo que pasó después del corte
    assert (e["real_minimo"], e["real_maximo"], e["barras"], e["completa"]) == (990, 1010, 2, False)
    assert (e["minimo_pct"], e["maximo_pct"], e["minimo_desvio_pct"], e["maximo_desvio_pct"]) == (1.01, 0.99, -1.01, 0.99)
    assert e["anterior"] == {"minimo_pct": 9.09, "maximo_pct": 18.81, "minimo_desvio_pct": -9.09, "maximo_desvio_pct": 18.81}
    seguimiento.actualizar([q], [a])
    assert q["extremos"] == e and seguimiento.medidas([q]) == []  # todavía no pasó una hora
    a["prices"] = precios + [1000] * (91 - n)
    seguimiento.actualizar([q], [a])
    assert q["extremos"]["completa"] and seguimiento.medidas([q]) == [q["extremos"]]


def test_solo_murphy_se_limita_y_nada_de_esto_decide():
    from backend import strategies
    from backend.nivel2.python import al_alcance
    datos = {"intradiaria": {"marco": "5min", "barras": [{"t": h(f"{10 + (30 + 5 * i) // 60}:{(30 + 5 * i) % 60:02d}"), "c": 1000 + 5 * (i % 2)} for i in range(31)]}}
    piso, techo = al_alcance(strategies.load("murphy"), datos, h("13:00"), 1000)
    assert 960 < piso < 1000 < techo < 1040
    tarde = al_alcance(strategies.load("murphy"), datos, h("17:30"), 1000)
    assert piso < tarde[0] and tarde[1] < techo  # cuanto menos falta, menos puede recorrer
    assert al_alcance(strategies.load("murphy"), datos, h("18:00"), 1000) is None
    for otra in set(strategies_ids()) - {"murphy"}:
        assert al_alcance(strategies.load(otra), datos, h("13:00"), 1000) is None


def strategies_ids():
    from backend.iol.cuentas import elegibles
    return elegibles()


def test_corte_fuera_de_la_grilla_sigue_en_las_barras():
    t = seguimiento.tramo(RECORRIDO, h("12:59"))
    assert [p["hora"] for p in t][:3] == ["12:59", "13:00", "13:05"] and t[-1]["hora"] == "13:55"
