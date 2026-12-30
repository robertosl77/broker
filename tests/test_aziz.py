"""Estrategia de Andrew Aziz (decisión 127): técnicas del nivel 1, estrategias que se cumplen, reglas de compra y venta,
stop, cierre en el día y plazo de cada estrategia."""

import json
from datetime import date, datetime, timedelta

import pytest
import sqlalchemy as sa
from test_news_cycle import setup as news_setup  # noqa: F401

from backend import costos, scenario, settings, store, strategies
from backend.nivel1.contrato import MARCO_DATOS
from backend.nivel1.ejecutor import ejecutar, ejecutar_estrategia
from backend.nivel2 import aziz, contrato
from backend.nivel2.proyector import calcular
from backend.nivel3 import (
    proponente_aziz,
    proponente_python,
    salidas,
)
from backend.nivel4 import autorizador, controles, limites
from scripts.ver_jornada import simular

AZIZ, MURPHY = strategies.load("aziz"), strategies.load("murphy")
# sin límite de pérdida diaria: las reglas del libro tal cual. El límite, que manda por encima (decisión 216), se prueba con `CERO`
CONFIG = {d[0]: d[4] for d in settings.DEFINITIONS} | {"nivel2.interprete": "mecanico", "nivel3.proponente": "mecanico", limites.CLAVE_PERDIDA: None} | {"nivel3.ganancia_minima_operacion": 5000, "nivel3.ganancia_minima_otro_dia": None}  # una sola ganancia mínima
CERO = CONFIG | {limites.CLAVE_PERDIDA: 0}
DIA = "2026-12-21"


def hora(i):
    return (datetime.fromisoformat(f"{DIA}T10:30:00-03:00") + timedelta(minutes=5 * i)).isoformat()


def datos(cierres, volumen=None, anual=None):
    volumen = volumen or [100] * len(cierres)
    anual = anual or [10000 + 100 * (i % 2) for i in range(60)]
    previo = date.fromisoformat(DIA) - timedelta(days=len(anual))
    return {"ultimo": {"precio": cierres[-1], "hora": hora(len(cierres) - 1)},
            "intradiaria": {"marco": "5min", "barras": [{"t": hora(i), "c": c, "v": v}
                                                        for i, (c, v) in enumerate(zip(cierres, volumen, strict=True))]},
            "anual": {"marco": "1D", "barras": [{"t": (previo + timedelta(days=i)).isoformat(), "c": c, "v": 9000}
                                                for i, c in enumerate(anual)]}}


def tecnica(nombre, cierres, parametros=None, marco="5min", **k):
    r = ejecutar({"tecnica": nombre, "parametros": parametros or {}, "corte": hora(len(cierres) - 1),
                  "datos": datos(cierres, **k)}, marco)
    return r["resultado"] or r["codigo"]


# --- nivel 1

def test_vwap_pondera_por_volumen():
    r = tecnica("vwap", [10000, 10200], volumen=[300, 100])
    assert r["valor"] == 10050 and r["posicion"] == "ARRIBA"
    assert tecnica("vwap", [10000, 10200], volumen=[0, 0]) == "SIN_VOLUMEN"


def test_vwap_usa_el_precio_tipico_si_hay_maximo_y_minimo_y_empieza_de_cero_cada_dia():
    d = datos([10000])
    d["intradiaria"]["barras"][0].update(h=10300, l=9900)
    d["intradiaria"]["barras"].insert(0, {"t": "2026-12-20T16:30:00-03:00", "c": 99999, "v": 5000})
    r = ejecutar({"tecnica": "vwap", "parametros": {}, "corte": hora(0), "datos": d}, "5min")
    assert r["resultado"]["valor"] == 10067  # (10300 + 9900 + 10000) / 3


def test_medias_intradia_informa_las_que_alcanzan_y_la_tendencia():
    p = {"exponenciales": [9, 20], "simples": [50, 200]}
    r = tecnica("medias_intradia", [10000 + 10 * i for i in range(30)], p)
    assert [m["periodo"] for m in r["medias"]] == [9, 20] and [f["periodo"] for f in r["faltan"]] == [50, 200]
    assert r["tendencia"] == "ALCISTA"
    assert tecnica("medias_intradia", [10000 - 10 * i for i in range(30)], p)["tendencia"] == "BAJISTA"
    assert tecnica("medias_intradia", [10000] * 5, p) == "COBERTURA_INSUFICIENTE"


def test_cierre_anterior_marca_rojo_y_verde():
    assert tecnica("cierre_anterior", [9900], marco="1D", anual=[9000, 10000])["color"] == "ROJO"
    assert tecnica("cierre_anterior", [10100], marco="1D", anual=[9000, 10000])["valor"] == 10000


def test_rango_de_apertura_y_ruptura_reciente():
    p = {"minutos": 15, "atr_dias": 14}
    base = [10000, 10020, 9990, 10010]  # 10:30 a 10:45
    r = tecnica("rango_apertura", base + [10015, 10030], p)
    assert (r["maximo"]["valor"], r["minimo"]["valor"], r["ruptura"], r["reciente"]) == (10020, 9990, "ARRIBA", True)
    assert r["rango_valido"] and r["atr"]["valor"] == 100
    assert not tecnica("rango_apertura", base + [10030, 10040, 10050], p)["reciente"]  # ya pasó: no se persigue
    assert tecnica("rango_apertura", base, p) == "COBERTURA_INSUFICIENTE"


def test_patron_abcd():
    p = {"barras_sosten": 2}
    r = tecnica("patron_abcd", [10000, 10200, 10400, 10300, 10200, 10210, 10220], p)
    assert r["estado"] == "SOSTENIDO" and [r[k]["valor"] for k in "abc"] == [10000, 10400, 10200]
    assert tecnica("patron_abcd", [10000, 10200, 10400, 10300, 10200], p)["estado"] == "FORMANDOSE"
    assert tecnica("patron_abcd", [10000, 10200, 10400, 10100, 9990, 10010, 10020], p)["estado"] == "SIN_PATRON"  # perdió A


def test_accion_en_juego():
    p = {"brecha_pct": 2, "volumen_relativo": 1, "dias": 20}
    r = tecnica("accion_en_juego", [10300, 10300], p, volumen=[300, 300], anual=[10000] * 30)
    assert r["brecha_apertura_pct"] == 3 and r["volumen_relativo"] == 3 and r["en_juego"]
    assert not tecnica("accion_en_juego", [10100, 10100], p, volumen=[300, 300], anual=[10000] * 30)["en_juego"]


def test_ninguna_tecnica_mira_despues_del_corte():
    cierres = [10000 + 60 * ((i * 7) % 11) for i in range(40)]
    completos = datos(cierres)
    recortados = datos(cierres[:25])
    completos["ultimo"] = recortados["ultimo"]
    assert ejecutar_estrategia(AZIZ, hora(24), {"simbolo": "X"}, completos, CONFIG) == \
        ejecutar_estrategia(AZIZ, hora(24), {"simbolo": "X"}, recortados, CONFIG)


# --- nivel 2

def proyectar(cierres, intencion="COMPRA", **k):
    # en juego: abre 3 % o más por encima del cierre anterior y opera más que lo habitual
    k = {"volumen": [200] * len(cierres), "anual": [9600 + 100 * (i % 2) for i in range(60)]} | k
    sol = {"intencion": intencion, "horizonte": "INTRADIA", "corte": hora(len(cierres) - 1),
           "instrumento": {"simbolo": "X"}, "datos": datos(cierres, **k), "estrategia": AZIZ}
    salida, motivo, _ = calcular(sol, CONFIG)
    assert motivo is None and contrato.validar_salida(salida, sol) is None
    return salida


ABCD = [10000, 10100, 10200, 10300, 10400, 10500, 10450, 10350, 10250, 10240, 10245, 10250]


def test_abcd_cumplido_compra_cerca_de_c_con_meta_en_b():
    e = proyectar(ABCD)["escenarios"][0]
    assert e["jugada"]["id"] == "E1" and e["jugada"]["nivel"] == 10240 and e["jugada"]["meta"] == 10500
    assert e["objetivo_precio"] == 10250 and e["precio_invalidacion"] == round(10240 * .996) and e["direccion"] == "ALCISTA"


def test_sin_estrategia_cumplida_proyecta_y_explica_que_falta():
    e = proyectar([10500, 10480, 10470, 10440, 10420, 10400, 10380, 10350, 10340, 10320, 10300, 10280, 10260, 10230])["escenarios"][0]
    assert "jugada" not in e and "No se cumple ninguna estrategia" in e["espera"]
    assert e["direccion"] == "BAJISTA" and e["objetivo_precio"] < 10230


@pytest.mark.parametrize("cambio", [{"volumen": [90] * len(ABCD)}, {"anual": [9990 + 20 * (i % 2) for i in range(60)]}])
def test_si_no_esta_en_juego_no_hay_compra_aunque_se_cumpla_el_abcd(cambio):
    e = proyectar(ABCD, **cambio)["escenarios"][0]  # sin volumen, o sin salto de apertura
    assert "jugada" not in e and "No es una acción en juego" in e["espera"]
    assert "No es una acción en juego" in proponer({**entrada(), "proyeccion": {"escenarios": [e]}})["motivo"]


@pytest.mark.parametrize(("cierres", "frena"), [
    ([10100, 10010, 10020], True), ([10100, 9950, 10020], False), ([10100, 10080, 10090], False), ([10010, 10030, 10005], False),
    ([10100, 10010, 10041], False)])  # ya se alejó del nivel: no se persigue
def test_un_nivel_frena_si_lo_toco_no_lo_perdio_dejo_de_bajar_y_sigue_cerca(cierres, frena):
    assert aziz.frena_en(10000, cierres, 0.004) is frena


def test_venta_trae_los_niveles_de_menor_a_mayor():
    e = proyectar(ABCD, "VENTA")["escenarios"][0]
    assert e["niveles_siguientes"] == sorted(e["niveles_siguientes"]) and e["objetivo_precio"] == e["niveles_siguientes"][0] > 10250


def test_modulo_desconocido_es_una_falla_y_murphy_no_usa_el_de_aziz():
    otra = json.loads(json.dumps(AZIZ))
    otra["nivel_2"]["modulo_mecanico"] = "nadie"
    sol = {"intencion": "COMPRA", "horizonte": "INTRADIA", "corte": hora(11), "instrumento": {"simbolo": "X"},
           "datos": datos(ABCD), "estrategia": otra}
    assert "nadie" in calcular(sol, CONFIG)[1]
    assert not {"modulo_mecanico"} & (set(MURPHY["nivel_2"]) | set(MURPHY["nivel_3"]))
    assert not {"salida_en_stop", "cerrar_en_el_dia"} & set(MURPHY["configuracion"]["parametros"])


# --- nivel 3

def entrada(intencion="COMPRA", ultimo=10000, meta=10100, stop=9960, jugada=True, lotes=(), pendientes=(), saldo=10_000_000,
            corte="12:00", maxima=1, niveles=(10100, 10300), revision=None):
    e = {"id": "p", "principal": True, "objetivo_precio": ultimo if intencion == "COMPRA" else niveles[0], "fundamentos": []}
    if intencion == "VENTA":
        e["niveles_siguientes"] = list(niveles)
    elif jugada:
        e["jugada"] = {"id": "E6", "nombre": "VWAP", "nivel": 10000, "meta": meta, "stop": stop, "ratio": 0}
    return {"intencion": intencion, "ultimo": ultimo, "corte": f"{DIA}T{corte}:00-03:00", "proyeccion": {"escenarios": [e]},
            "lotes": list(lotes), "cartera": {"saldo_disponible": saldo, "ordenes_pendientes": list(pendientes)},
            "config": {**CONFIG, "nivel3.cantidad_maxima_compra": maxima}, "estrategia": AZIZ, "revision": revision}


def lote(ident=1, cantidad=1, costo=9900, **k):
    return {"id": ident, "cantidad": cantidad, "costo": costo * cantidad, "comprada": cantidad, "restante": cantidad,
            "entrada": costo, "stop": 9800, **k}


proponer = proponente_python.proponer


def test_compra_inmediata_con_2_a_1_y_deja_el_stop():
    p = proponer(entrada())
    assert (p["accion"], p["modalidad"], p["precio"], p["stop"]) == ("COMPRAR", "INMEDIATA", 10000, 9960)
    assert (p["meta"], p["jugada"]) == (10100, "E6")


@pytest.mark.parametrize(("cambios", "motivo"), [
    ({"meta": 10079}, "2 a 1"), ({"jugada": False}, "estrategia"), ({"corte": "17:30"}, "poca rueda"),
    ({"lotes": [lote(costo=10100)]}, "promedia a la baja"), ({"lotes": [lote(1), lote(2)]}, "agregó una vez"),
    ({"saldo": 5000}, "saldo")])
def test_cuando_no_compra(cambios, motivo):
    p = proponer(entrada(**cambios))
    assert p["accion"] == "ESPERAR" and motivo in p["motivo"]


def test_no_arriesga_mas_del_2_por_ciento_de_la_cuenta():
    # cuenta de $ 10.000 (1.000.000): 2 % = 20.000 centavos; arriesga 400 por acción → 50 acciones
    assert proponer(entrada(saldo=1_000_000, maxima=90, stop=9600, meta=11000))["cantidad"] == 50


def test_vende_la_mitad_en_el_primer_nivel_y_el_resto_en_el_siguiente():
    p = proponer(entrada("VENTA", lotes=[lote(cantidad=5)]))
    assert (p["cantidad"], p["precio"], p["modalidad"]) == (3, 10100, "PROGRAMADA")
    pendiente = {"id": 7, "lado": "VENTA", "limite": 10100, "lote": lote(cantidad=3)}
    p = proponer(entrada("VENTA", lotes=[lote(cantidad=2, comprada=5, restante=5)], pendientes=[pendiente]))
    assert (p["cantidad"], p["precio"]) == (2, 10300)


def test_con_una_accion_vende_entera_y_nunca_pone_la_meta_bajo_el_costo():
    p = proponer(entrada("VENTA", lotes=[lote(costo=10150)]))
    assert (p["cantidad"], p["precio"]) == (1, 10300)
    assert proponer(entrada("VENTA", lotes=[lote(costo=10400)]))["accion"] == "ESPERAR"


def test_revision_de_una_venta_sigue_a_su_nivel():
    orden = {"id": 7, "lado": "VENTA", "tipo": "PROGRAMADA", "cantidad": 1, "limite": 10110, "lote": lote()}
    assert proponer(entrada("VENTA", pendientes=[orden], revision=orden))["accion"] == "MANTENER"
    orden["limite"] = 10250
    p = proponer(entrada("VENTA", pendientes=[orden], revision=orden))
    assert (p["accion"], p["precio"], p["cantidad"]) == ("MODIFICAR", 10100, 1)


def test_la_meta_fijada_al_comprar_no_se_mueve():
    fijo = lote(meta=10200, jugada="E6")
    assert proponer(entrada("VENTA", lotes=[fijo]))["precio"] == 10200  # aunque ahora haya un nivel antes, en 10100
    orden = {"id": 7, "lado": "VENTA", "tipo": "PROGRAMADA", "cantidad": 1, "limite": 10200, "lote": fijo}
    assert proponer(entrada("VENTA", pendientes=[orden], revision=orden))["accion"] == "MANTENER"
    p = proponer(entrada("VENTA", ultimo=10250, lotes=[fijo]))  # ya la pasó: vende enseguida, al precio de ahora
    assert (p["modalidad"], p["precio"], p["cantidad"]) == ("INMEDIATA", 10250, 1)


def test_con_meta_fija_vende_la_mitad_ahi_y_el_resto_en_el_nivel_que_sigue():
    p = proponer(entrada("VENTA", lotes=[lote(cantidad=5, meta=10100, jugada="E6")]))
    assert (p["cantidad"], p["precio"]) == (3, 10100)
    vendida = lote(cantidad=2, meta=10100, jugada="E6", comprada=5, restante=2)
    assert proponer(entrada("VENTA", lotes=[vendida]))["precio"] == 10300
    assert proponer(entrada("VENTA", lotes=[lote(cantidad=5, meta=10100, jugada="E8")]))["cantidad"] == 5  # rojo a verde: todo


def test_la_compra_por_media_movil_no_tiene_meta_y_no_tapa_a_otro_lote():
    media = lote(1, meta=10100, jugada="E5", costo=9800)
    assert "Se deja correr" in proponer(entrada("VENTA", lotes=[media]))["motivo"]
    assert proponer(entrada("VENTA", lotes=[media, lote(2, meta=10100, jugada="E6")]))["lote"] == 2


# --- stop y fin de la rueda

def test_el_stop_sigue_al_vwap_o_a_la_media_y_en_un_soporte_queda_fijo():
    cierres = [10000 + 20 * i for i in range(20)]
    d, corte = datos(cierres), hora(19)
    vwap = tecnica("vwap", cierres)["valor"]
    media = tecnica("medias_intradia", cierres, {"exponenciales": [9, 20], "simples": [50, 200]})["medias"][0]["valor"]
    def sale(jugada, ultimo, **k):
        r = autorizador.salida_del_autor(AZIZ, [lote(jugada=jugada, **k)], ultimo, corte, d, CONFIG)[0]
        return bool(r) and r["salida_obligada"] == "STOP"
    for jugada, linea in (("E6", vwap), ("E8", vwap), ("E9", vwap), ("E5", media)):
        piso = round(linea * .996)
        assert sale(jugada, piso - 1) and not sale(jugada, piso), jugada
    assert not sale("E7", 9800) and sale("E7", 9799) and not sale("E1", 9800)
    assert not sale(None, 9800)
    assert autorizador.salida_del_autor(AZIZ, [lote(jugada="E6")], 9799, corte, {}, CONFIG)[0]["salida_obligada"] == "STOP"  # sin datos, el de la compra


# --- fin de la rueda

def test_salida_obligada_por_stop_y_por_fin_de_rueda_solo_en_aziz():
    doce, tarde = f"{DIA}T12:00:00-03:00", f"{DIA}T17:40:00-03:00"
    assert autorizador.salida_del_autor(AZIZ, [lote()], 9799, doce)[0]["salida_obligada"] == "STOP"
    assert autorizador.salida_del_autor(AZIZ, [lote()], 9800, doce)[0] is None
    assert autorizador.salida_del_autor(AZIZ, [lote()], 9900, tarde)[0]["salida_obligada"] == "FIN_DE_RUEDA"
    assert autorizador.salida_del_autor(MURPHY, [lote()], 100, tarde)[0] is None  # los lotes esperan (decisión 108)


def test_vendida_la_mitad_el_stop_sube_al_precio_de_entrada():
    assert salidas.stop_vigente(lote(cantidad=2, comprada=5, restante=2)) == 9900
    assert salidas.stop_vigente(lote(cantidad=2, comprada=5, restante=5)) == 9800  # la otra mitad solo está programada


def test_la_ganancia_minima_no_frena_el_stop_pero_si_una_venta_comun():
    venta = {"accion": "VENDER", "precio": 9700, "cantidad": 1, "lote": 1}
    contexto = {"lotes": [lote()], "dia": DIA}
    assert controles.controlar(venta, contexto, CONFIG)["vetos"][0]["codigo"] == "DELTA_INSUFICIENTE"
    assert controles.controlar({**venta, "salida_obligada": "STOP"}, contexto, CONFIG)["validacion"] == "APROBADA"


def test_con_limite_cero_ni_el_stop_ni_el_fin_de_rueda_venden_perdiendo():  # decisiones 216 y 229
    doce, tarde = f"{DIA}T12:00:00-03:00", f"{DIA}T17:40:00-03:00"
    pierde = -costos.neto_venta(lote(), 1, 9700, CERO, DIA)[0]
    assert pierde > 0
    for corte in (doce, tarde):
        for balance in (None, 0, pierde, 100 * pierde):
            assert autorizador.salida_del_autor(AZIZ, [lote()], 9700, corte, config=CERO, balance=balance)[0] is None
    r = autorizador.salida_del_autor(AZIZ, [lote()], 9700, doce, config=CERO, balance=100 * pierde)[1]
    assert (r["lote"], r["salida"], r["neto"], r["limite"]) == (1, "STOP", -pierde, 0) and "tocó su stop" in r["motivo"]
    con_limite = CONFIG | {limites.CLAVE_PERDIDA: pierde}
    assert autorizador.salida_del_autor(AZIZ, [lote()], 9700, doce, config=con_limite)[0] is None  # sin resultado confirmado no se arriesga
    assert autorizador.salida_del_autor(AZIZ, [lote()], 9700, doce, config=con_limite, balance=0)[0]["salida_obligada"] == "STOP"
    assert autorizador.salida_del_autor(AZIZ, [lote()], 9700, doce, config=con_limite, balance=0)[1] is None
    assert autorizador.salida_del_autor(AZIZ, [lote()], 9700, tarde, config=con_limite, balance=0)[0] and not autorizador.salida_del_autor(
        AZIZ, [lote()], 9700, tarde, config=con_limite, balance=-1)[0]
    assert autorizador.salida_del_autor(AZIZ, [lote()], 9700, doce, config=CONFIG)[1] is None  # sin límite, vende como dice el libro


@pytest.mark.parametrize("al_reves", [False, True])
def test_un_lote_que_pierde_no_traba_la_venta_de_otro_que_gana(al_reves):  # decisión 227
    db = sa.create_engine("sqlite://", poolclass=sa.pool.StaticPool, connect_args={"check_same_thread": False})
    store.initialize(db)
    pierde, gana = lote(), lote(2, costo=4000)
    enviadas = []

    class Intermediario:
        enviar = staticmethod(lambda c, a, r, orden, config: enviadas.append(orden["lot_id"]) or 1)

    def decidir(c, lotes, balance=0):
        return autorizador.autorizar(c, "a", intencion="VENTA", instrumento={"simbolo": "EDN", "moneda": "ARS"}, corte=f"{DIA}T17:40:00-03:00",
                               datos=datos([10000, 9900]), cartera={"lotes": lotes, "saldo_disponible": 10**7, "ordenes_pendientes": [],
                                                                   "balance_empresa_dia": balance},
                               estrategia=AZIZ, config=CERO, day=DIA, mode="simulacion", intermediario=Intermediario)
    with db.begin() as c:
        c.execute(store.accounts.insert().values(id="a", google_sub="a", email="a@example.test"))
        d = decidir(c, [gana, pierde] if al_reves else [pierde, gana])
        assert d["accion"] == "VENDER" and enviadas == [2]
        solo = decidir(c, [pierde])  # el que pierde se conserva, y queda escrito qué quería el autor y qué lo frenó
        assert solo["accion"] != "VENDER" and enviadas == [2] and solo["salida_retenida"]["salida"] == "FIN_DE_RUEDA"
        assert "límite de pérdida diaria" in solo["motivo"]
        assert "DELTA_PERDIDA_DIARIA" in c.scalars(sa.select(store.central_log.c.code)).all()
        assert decidir(c, [pierde], balance=10**6)["accion"] != "VENDER" and enviadas == [2]  # decisión 229


@pytest.mark.parametrize("ganancia", [None, 0, 10000])
def test_con_limite_cero_los_controles_no_dejan_pasar_una_venta_que_deja_el_dia_en_rojo(ganancia):
    config, contexto = CERO | {"nivel3.ganancia_minima_operacion": ganancia}, {"lotes": [lote()], "dia": DIA, "balance_empresa_dia": 0}
    empate = costos.precio_minimo(lote(), CERO, DIA, 0)
    justo = costos.precio_minimo(lote(), config, DIA, costos.ganancia_minima(config))
    venta = {"accion": "VENDER", "precio": justo, "cantidad": 1, "lote": 1, "salida_obligada": "STOP"}
    assert controles.controlar(venta, contexto, config)["validacion"] == "APROBADA"
    if ganancia:  # decisión 229: con límite 0 el stop también espera la ganancia mínima
        assert controles.controlar({**venta, "precio": empate}, contexto, config)["vetos"][0]["codigo"] == "DELTA_INSUFICIENTE"
    assert controles.controlar({**venta, "precio": empate - 2}, contexto, config)["vetos"][0]["codigo"] == "DELTA_PERDIDA_DIARIA"


def con_valores(monkeypatch, **valores):
    """`simular` arma su propia base con los valores iniciales de Parámetros: se cambian ahí."""
    cambios = {f"nivel3.{k}": v for k, v in valores.items()}
    monkeypatch.setattr(settings, "DEFINITIONS", [(*d[:4], cambios.get(d[0], d[4]), d[5]) for d in settings.DEFINITIONS])


def test_con_limite_cero_una_jornada_nunca_deja_una_empresa_en_rojo_y_puede_dejar_acciones(monkeypatch):
    con_valores(monkeypatch, delta_perdida_diaria_empresa=0)
    abiertas = 0
    for curva in range(1, 7):
        for e in simular(date.fromisoformat(DIA), "aziz", curva=curva)["empresas"]:
            compras, ventas = ([f for o in e["ordenes"] if o["lado"] == lado for f in o["ejecuciones"]] for lado in ("Compra", "Venta"))
            sin_vender = sum(f["cantidad"] for f in compras) - sum(f["cantidad"] for f in ventas)
            abiertas += sin_vender
            if ventas and not sin_vender:
                assert sum(f["precio"] * f["cantidad"] for f in ventas) > sum(f["precio"] * f["cantidad"] for f in compras)
    assert abiertas


def test_sin_stop_no_compra_si_la_estrategia_lo_exige():
    compra = {"accion": "COMPRAR", "precio": 10000, "cantidad": 1}
    contexto = {"saldo": 10_000_000, "exige_stop": True, "objetivo": 10300}
    assert controles.controlar(compra, contexto, CONFIG)["vetos"][0]["codigo"] == "SIN_STOP"
    assert controles.controlar({**compra, "stop": 9900}, contexto, CONFIG)["validacion"] == "APROBADA"


@pytest.mark.parametrize("cantidad", [1, 7])
def test_jornadas_completas_compra_corta_perdidas_y_no_deja_nada_abierto(monkeypatch, cantidad):
    con_valores(monkeypatch, cantidad_maxima_compra=cantidad, delta_perdida_diaria_empresa=None)  # el libro tal cual
    compradas = perdidas = 0
    for curva in range(1, 7):
        movidas = scenario.en_juego(DIA, curva)
        for e in simular(date.fromisoformat(DIA), "aziz", curva=curva)["empresas"]:
            assert not e["ordenes"] or e["simbolo"] in movidas  # regla 7: nunca compra una acción que no está en juego
            total = dict.fromkeys(("Compra", "Venta"), 0)
            for o in e["ordenes"]:
                assert o["modalidad"] == "Inmediata" or o["lado"] == "Venta"
                total[o["lado"]] += sum(f["cantidad"] for f in o["ejecuciones"])
            assert total["Compra"] == total["Venta"], (curva, e["simbolo"])
            compradas += total["Compra"]
            perdidas += any("cayó por debajo del stop" in c["motivo"] for c in e["cortes"]) or any(
                o["lado"] == "Venta" and o["modalidad"] == "Inmediata" and o["hora"] < "17:40" for o in e["ordenes"])
    assert compradas and perdidas


# --- plazo de cada estrategia

@pytest.fixture
def api(news_setup, monkeypatch):  # noqa: F811
    monkeypatch.setenv("BROKER_AI_ADMIN_EMAILS", "approved@example.test")
    return news_setup[3]


def test_cada_estrategia_dice_para_que_plazo_sirve(api):
    por_id = {s["id"]: {p["id"]: p for p in s["plazos"]} for s in api.get("/api/strategies").json()["available"]}
    assert por_id["murphy"]["MEDIANO"]["recomendado"] and not por_id["murphy"]["MEDIANO"]["disponible"]
    assert por_id["murphy"]["INTRADIA"]["disponible"] and not por_id["murphy"]["INTRADIA"]["recomendado"]
    assert list(por_id["aziz"]) == ["INTRADIA"] and por_id["aziz"]["INTRADIA"]["recomendado"]


def test_se_elige_con_su_plazo_y_solo_los_disponibles(api):
    def elegir(**k):
        return api.post("/api/strategies/activate", json=k)
    assert elegir(id="murphy", horizon="MEDIANO").status_code == 400  # versión 2
    assert elegir(id="aziz", horizon="LARGO").status_code == 400
    r = elegir(id="aziz", horizon="INTRADIA").json()
    assert r["active"]["id"] == "aziz" and r["active"]["horizon"] == "INTRADIA" and r["history"][0]["horizon"] == "INTRADIA"
    assert elegir(id="aziz").status_code == 409


def test_una_base_anterior_recibe_las_columnas_nuevas():
    db = sa.create_engine("sqlite://", poolclass=sa.pool.StaticPool)
    store.initialize(db)
    with db.begin() as c:
        for tabla, columna in (("broker_sim_orders", "stop_price"), ("broker_sim_lots", "stop_price"), ("broker_strategy_terms", "horizon"),
                               ("broker_sim_orders", "target_price"), ("broker_sim_lots", "target_price"),
                               ("broker_sim_orders", "play"), ("broker_sim_lots", "play")):
            c.execute(sa.text(f"ALTER TABLE {tabla} DROP COLUMN {columna}"))
    store.initialize(db)
    with db.connect() as c:
        for tabla in ("broker_sim_orders", "broker_sim_lots"):
            assert {"stop_price", "target_price", "play"} <= {x["name"] for x in sa.inspect(c).get_columns(tabla)}
        assert "horizon" in {x["name"] for x in sa.inspect(c).get_columns("broker_strategy_terms")}


def test_la_estrategia_solo_declara_tecnicas_registradas_en_marcos_validos():
    from backend.nivel1.registro import TECNICAS
    for t in AZIZ["nivel_1"]["tecnicas"]:
        assert set(t["marcos"]) <= set(TECNICAS[t["modulo_ref"]].MARCOS) & set(MARCO_DATOS)
    assert proponente_aziz.SIN_TIEMPO > salidas.ULTIMAS_BARRAS  # nunca se compra cuando ya se está vendiendo todo


# --- decisión 134: el stop se mira en cada barra de 5 minutos

@pytest.mark.parametrize("programada", [False, True])
def test_el_stop_se_mira_tambien_en_la_barra_entre_dos_cortes(programada, cada_10):
    from backend import cycle
    from backend.intermediario import simulado
    db = sa.create_engine("sqlite://", poolclass=sa.pool.StaticPool, connect_args={"check_same_thread": False})
    store.initialize(db)
    precios = [10000] * 7 + [9700, 9900]  # 11:05 pierde el stop de 9.800; a las 11:10 ya volvió
    a = {"symbol": "EDN", "name": "Edenor", "prices": precios, "volume": [10000] * 9, "annual": [10000 + 10 * (i % 3) for i in range(250)],
         "annual_volume": [100000] * 250}
    with db.begin() as c:
        c.execute(store.accounts.insert().values(id="a", google_sub="a", email="a@example.test"))
        c.execute(store.sim_runs.insert().values(id="r", account_id="a", real_anchor=0, virtual_anchor=0))
        config = settings.values(c, "a") | {limites.CLAVE_PERDIDA: None}
        orden = {"symbol": "EDN", "side": "COMPRA", "kind": "INMEDIATA", "limit_price": 10000, "qty": 1, "stamp": f"{DIA} 10:40",
                 "precio_referencia": 10000, "stop": 9800, "meta": 10900, "jugada": "E7"}
        simulado.enviar(c, "a", "r", orden, config)
        simulado.procesar(c, "a", "r", f"{DIA} 10:50", {"EDN": {"prices": precios, "volume": a["volume"]}}, config)
        lote_id = c.scalar(sa.select(store.sim_lots.c.id))
        if programada:
            simulado.enviar(c, "a", "r", {**orden, "side": "VENTA", "kind": "PROGRAMADA", "limit_price": 10900, "lot_id": lote_id,
                                          "stamp": f"{DIA} 11:00", "stop": None}, config)
        cycle.vigilar_stops(c, "a", f"{DIA} 11:10", [a], MURPHY, config, "simulacion", "r")
        ventas = sa.select(store.sim_orders).where(store.sim_orders.c.side == "VENTA", store.sim_orders.c.kind == "INMEDIATA")
        assert not c.execute(ventas).all()  # Murphy no vende por stop (decisión 108)
        for _ in range(2):  # repetirlo no duplica la venta
            cycle.vigilar_stops(c, "a", f"{DIA} 11:10", [a], AZIZ, config, "simulacion", "r")
        venta, = c.execute(ventas).mappings().all()
        assert venta["created_stamp"] == f"{DIA} 11:05"
        simulado.procesar(c, "a", "r", f"{DIA} 11:10", {"EDN": {"prices": precios, "volume": a["volume"]}}, config)
        assert c.scalar(sa.select(store.sim_lots.c.qty_remaining)) == 0
        assert c.scalar(sa.select(store.sim_fills.c.price).where(store.sim_fills.c.side == "VENTA")) == 9900
