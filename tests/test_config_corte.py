"""Decisión 247: la calibración lleva la configuración que rigió en cada corte, no la de ahora. Datos ficticios."""

import pytest
import sqlalchemy as sa
from test_broker import browser, identity, login
from test_iol import CLAVE, DIA, art, base, iol, jornada_hasta  # noqa: F401 - la jornada con precios de IOL

from backend import config_corte, settings, strategies
from backend.api import create_app
from backend.iol import comparadas, cuentas, jornada, porcion, repaso
from backend.nivel4 import controles
from backend.store import account_settings, iol_accounts, sim_cuts, sim_runs
from backend.store import settings as tabla

GANANCIA, ESPERA = "nivel3.ganancia_minima_operacion", "nivel4.espera_apertura_min"


def poner(db, clave, valor):
    with db.begin() as c:
        t, quien = (account_settings, {"account_id": "acc1"}) if clave in settings.USUARIO else (tabla, {"updated_by": "acc1"})
        c.execute(t.delete().where(t.c.key == clave))
        c.execute(t.insert().values(key=clave, value=valor, updated_at=0, **quien))


def copia(db, estrategia=None):
    with db.connect() as c:
        estrategia = estrategia or strategies.label(strategies.active(c, "acc1"))[0]
        run = jornada.rueda(c, "acc1")
        return porcion.texto(c, "acc1", run, DIA, "AAPL", estrategia, real=True), porcion.todas(c, "acc1", run, DIA, estrategia, real=True)[0], repaso.archivo(c, "acc1", run, DIA)


@pytest.fixture
def media_rueda(base, iol):  # noqa: F811
    """Con un cambio a las 11:05 y otro después del último corte."""
    cuentas.conectar(base, "acc1", "usuario", CLAVE, art("10:00:00"))
    poner(base, GANANCIA, 1000)
    jornada_hasta(iol, base, "11:02:05")
    poner(base, GANANCIA, 30000)
    jornada_hasta(iol, base, "11:22:05", desde="11:03:05")
    poner(base, GANANCIA, 77700)
    poner(base, ESPERA, 45)
    return base


def test_dice_desde_que_corte_rigio_cada_valor_y_no_el_de_ahora(media_rueda):
    una, todas, archivo = copia(media_rueda)
    for texto in (una, todas):
        assert "- Ganancia mínima en el día: 10 pesos por venta desde las 10:30; 300 pesos por venta desde las 11:10\n" in texto
        assert "Cambiaron durante la rueda: Ganancia mínima en el día (11:10)." in texto
        assert "777 pesos" not in texto and "- Espera tras la apertura antes de decidir: 10 minutos\n" in texto
        assert "NO QUEDÓ GUARDADO" not in texto and "[1]" not in texto
    guardado = archivo["configuracion"]
    assert archivo["parametros"][GANANCIA] == 30000 and guardado["sin_dato_guardado"] == {}
    assert [(x["corte"], x["valores"].get(GANANCIA)) for x in guardado["desde_cada_corte"]] == [("10:30", 1000), ("11:10", 30000)]
    assert guardado["desde_cada_corte"][1]["valores"] == {GANANCIA: 30000}  # del segundo, solo lo que cambió


def test_lleva_el_nivel_4_completo_sin_nada_de_la_cuenta(media_rueda):
    texto, _, archivo = copia(media_rueda)
    grupo = texto[texto.index("Nivel 4 · Cuidado del dinero:"):texto.index("Nivel 5 · ")]
    for clave in ("nivel3.cantidad_maxima_compra", GANANCIA, "nivel4.perdida_maxima_lote_pct", "nivel3.comision_compra_pct",
                  "nivel3.comision_venta_pct", "nivel3.comision_venta_intradia_pct", ESPERA):
        assert f"- {settings.BY_KEY[clave][1]}: " in grupo
    assert "- Máximo de plata por empresa: partes iguales entre " in grupo and "- Espera propia para comprar: " in texto
    with media_rueda.connect() as c:
        ultima = c.scalar(sa.select(sim_cuts.c.data).order_by(sim_cuts.c.stamp.desc()).limit(1))
    plano = str(ultima["dayConfig"]) + str(archivo["configuracion"]) + str(archivo["parametros"]) + texto[:texto.index("REGLAS DE LA ESTRATEGIA")]
    assert not any(x in plano for x in ("iol.saldo", "iol.costos", "iol.en_espera", "ollama.url", "127.0.0.1", CLAVE, "example.test", "capital_inicial", "Capital inicial"))


def test_una_jornada_vieja_dice_lo_que_no_quedo_guardado(media_rueda):
    """Los cortes anteriores a la decisión 247: lo que quedó con cada decisión se usa; lo demás no se inventa."""
    with media_rueda.begin() as c:
        for stamp, data in c.execute(sa.select(sim_cuts.c.stamp, sim_cuts.c.data)).all():
            c.execute(sim_cuts.update().where(sim_cuts.c.stamp == stamp).values(data={k: v for k, v in data.items() if k != "dayConfig"}))
    texto, _, archivo = copia(media_rueda)
    assert "- Ganancia mínima en el día: 10 pesos por venta desde las 10:40; 300 pesos por venta desde las 11:10\n" in texto
    antes, faltan = texto[:texto.index("REGLAS DE LA ESTRATEGIA")].split("NO QUEDÓ GUARDADO")
    assert "Espera tras la apertura" not in antes and "- Espera tras la apertura antes de decidir: hoy 45 minutos" in faltan
    assert "- Máximo de plata por empresa\n" in faltan
    assert archivo["configuracion"]["sin_dato_guardado"][ESPERA] == [["10:40", "11:20"]]


def test_si_empieza_a_guardarse_a_mitad_de_la_rueda_marca_los_cortes_sin_dato(media_rueda):
    with media_rueda.begin() as c:
        ultimo, data = c.execute(sa.select(sim_cuts.c.stamp, sim_cuts.c.data).order_by(sim_cuts.c.stamp.desc()).limit(1)).one()
        todo = {k: v for x in data["dayConfig"] for k, v in x["values"].items()}
        c.execute(sim_cuts.update().where(sim_cuts.c.stamp == ultimo).values(data={**data, "dayConfig": [{"stamp": "11:20", "values": todo}]}))
    texto, *_ = copia(media_rueda)
    assert "- Espera tras la apertura antes de decidir: 10 minutos [1]" in texto
    assert "[1] Sin dato guardado en los cortes de las 10:40 a las 11:10: no se sabe qué valor regía ahí." in texto
    assert "300 pesos por venta desde las 11:10\n" in texto


def test_la_que_solo_se_compara_lleva_la_de_su_recorrido(media_rueda):
    mirador = comparadas.Comparadas(media_rueda, "acc1")
    while mirador.paso():
        pass
    with media_rueda.connect() as c:
        otra = next(i for i in cuentas.elegibles() if i != strategies.label(strategies.active(c, "acc1"))[0])
    texto, *_ = copia(media_rueda, otra)
    assert "Esta estrategia no opera" in texto and "- Ganancia mínima en el día: 777 pesos por venta\n" in texto
    assert f"Números propios de {otra} " in texto and "- Intérprete del nivel 2: mecánico" in texto


def test_la_pantalla_no_recibe_la_configuracion_del_dueno(media_rueda, monkeypatch):
    monkeypatch.setenv("BROKER_GOOGLE_CLIENT_ID", "123-test.apps.googleusercontent.com")
    monkeypatch.setenv("BROKER_ORIGIN", "http://localhost:8000")
    with browser(create_app(media_rueda, identity)) as api:
        cuenta = login(api)
        with media_rueda.begin() as c:  # la rueda pasa a la cuenta que ingresó
            for t in (iol_accounts, sim_runs):
                c.execute(t.update().where(t.c.account_id == "acc1").values(account_id=cuenta))
            rueda = c.scalar(sa.select(iol_accounts.c.run_id))
        jornada_, corte = api.get("/api/iol/journey", params={"day": DIA}), api.get("/api/cut", params={"stamp": f"{DIA} 11:20", "runId": rueda})
        assert (jornada_.status_code, corte.status_code) == (200, 200)
        for visto in (jornada_.json()["data"], corte.json()):
            assert visto["dayCuts"] and "dayConfig" not in visto
        archivo = api.get("/api/iol/export", params={"day": DIA}).json()
        assert archivo["configuracion"]["desde_cada_corte"][0]["corte"] == "10:30"


def test_todo_parametro_sale_en_la_copia_o_esta_descartado_a_proposito():
    """Uno nuevo no puede quedar afuera sin que alguien lo decida."""
    fichas = [strategies.load(s["id"]) for s in strategies.available()]
    config = {k: d[4] for k, d in settings.BY_KEY.items()} | {"nivel2.interprete": "ollama"}
    conf = config_corte.leer([{"stamp": "10:30", "values": config_corte.valores(config, fichas[0], 17, False)}], {"10:30"}, {"10:30"})
    texto = "\n".join(config_corte.texto(conf, config, fichas, real=False))
    for k, (_, nombre, *_) in settings.BY_KEY.items():
        assert (nombre + ":" in texto) == (k not in config_corte.NO_DECIDEN), k
    assert "Otros:" not in texto and "Capital inicial de la simulación: 100.000 pesos" in texto and "1/17" in texto


def test_cambio_de_estrategia_en_la_rueda():
    config = {k: d[4] for k, d in settings.BY_KEY.items()}
    murphy, elder = strategies.load("murphy"), strategies.load("elder")
    historial = config_corte.sumar([], "10:30", config_corte.valores(config, murphy, 3, True))
    assert config_corte.sumar(historial, "10:40", config_corte.valores(config, murphy, 3, True)) == historial
    historial = config_corte.sumar(historial, "11:00", config_corte.valores(config, elder, 3, True))
    texto = "\n".join(config_corte.texto(config_corte.leer(historial, {"10:30", "10:40", "11:00"}, {"10:40", "11:00"}), config, [elder, murphy], real=True))
    assert "- Estrategia que decidió: murphy, versión " in texto and "elder, versión " in texto and ", desde las 11:00:" in texto
    assert "- Pérdida en el mes desde la que no compra más: 6 % de la cuenta" in texto
    assert "selección de la segunda pantalla: automática por decisión" in texto.lower()


def test_dice_cuantas_acciones_alcanzaban_sin_dejar_ver_el_saldo(media_rueda):
    """Decisión 248."""
    texto, _, archivo = copia(media_rueda)
    maximo = settings.BY_KEY["nivel3.cantidad_maxima_compra"][4]
    assert f"Podía comprar: {maximo} o más por el saldo; {maximo} o más por el máximo de la empresa." in texto
    compras = [d for d in archivo["decisiones"] if d["intencion"] == "COMPRA"]
    assert compras and all(d["alcance"]["alcanza"] <= maximo and set(d["alcance"]) == {"precio", "maximo", "alcanza", "empresa"} for d in compras)


def test_el_alcance_cuenta_la_comision_y_se_corta_en_la_cantidad_maxima():
    config = {"nivel3.comision_compra_pct": 1, "nivel3.cantidad_maxima_compra": 10}
    assert controles.alcance(30_300, (50_000, 9_000), 10_000, config) == {"precio": 10_000, "maximo": 10, "alcanza": 3, "empresa": 4}
    assert controles.alcance(30_299, None, 10_000, config)["alcanza"] == 2
    assert controles.alcance(10**9, (10**9, 0), 10_000, config) == {"precio": 10_000, "maximo": 10, "alcanza": 10, "empresa": 10}
    assert controles.alcance(0, (100, 50), 10_000, config)["empresa"] == 0 and controles.alcance(5, None, None, config) is None
    assert porcion._alcance(controles.alcance(30_300, (10**9, 0), 10_000, config)) == "Podía comprar: 3 por el saldo; 10 o más por el máximo de la empresa."
    assert "no quedó guardado" in porcion._alcance(None)


def test_los_motivos_salen_sin_el_importe_del_maximo_por_empresa():
    config = {"nivel3.comision_compra_pct": 0, "nivel3.comision_venta_pct": 0, "nivel3.cantidad_maxima_compra": 50}
    pedido = {"accion": "COMPRAR", "precio": 1_000, "cantidad": 50}
    lleno = controles.controlar(pedido, {"saldo": 10**9, "tope": (1_234_567, 1_234_000)}, config)["vetos"][0]["motivo"]
    ajuste = controles.controlar(pedido, {"saldo": 10**9, "tope": (20_300, 0)}, config)["calculos"]["ajuste"]
    assert "12.345,67" in lleno and "203,00" in ajuste
    limpios = repaso.sin_montos([{"motivo": lleno}, {"reason": ajuste}])
    assert limpios == [{"motivo": "Esta empresa ya tiene lo que le toca: no entra otra acción."},
                       {"reason": "Se compran 20 y no 50: no entran más en el máximo para cada empresa."}]


def test_selector_elder_historico_no_se_arrastra_a_cortes_nuevos():
    ficha = strategies.load("elder")
    config = {k: d[4] for k, d in settings.BY_KEY.items()}
    nuevo = config_corte.valores(config, ficha, 3, True)
    previo = {**nuevo, "elder.oscilador": "elder_ray",
              config_corte.AUTOR: {**nuevo[config_corte.AUTOR],
                  "parametros": {k: v for k, v in nuevo[config_corte.AUTOR]["parametros"].items() if k != "oscilador_principal"}}}
    h = config_corte.sumar([], "11:00", previo)
    h = config_corte.sumar(h, "11:02", nuevo)
    conf = config_corte.leer(h, {"11:00", "11:02"}, {"11:00", "11:02"})
    assert conf.tramos("elder.oscilador") == [("11:00", "elder_ray"), ("11:02", None)]
    assert conf.cortes["11:02"][config_corte.AUTOR]["parametros"]["seleccion_onda"] == "automática por decisión"
    texto = "\n".join(config_corte.texto(conf, config, [ficha], real=True))
    assert "elder ray desde las 11:00; no aplica; rige N3 desde las 11:02" in texto


def test_una_jornada_guardada_antes_del_porcentaje_conserva_su_limite_en_pesos(media_rueda):  # decisión 300
    vieja, nueva = config_corte.PERDIDA_VIEJA, "nivel4.perdida_maxima_lote_pct"
    historial = config_corte.sumar([{"stamp": "10:30", "values": {vieja: 5000}}], "11:00", {nueva: 1.5})
    assert historial[1]["values"] == {nueva: 1.5, vieja: config_corte.RETIRADO} and config_corte.sumar(historial, "11:10", {nueva: 1.5}) == historial
    conf = config_corte.leer(historial, {"10:30", "11:00"}, {"10:30", "11:00"})
    texto = "\n".join(config_corte.texto(conf, {nueva: 1.5}, [strategies.load("elder")], False))
    assert "50 pesos por empresa y día desde las 10:30; reemplazado por la pérdida máxima por lote desde las 11:00" in texto
    assert "- Pérdida máxima por lote: 1,5 % de lo que costó" in texto
