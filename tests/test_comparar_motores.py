"""La comparación de motores (decisión 161): lee la base de Broker sin tocarla y mide a todos con la misma vara. Sin Ollama; datos ficticios."""

import hashlib
import json

import pytest
import sqlalchemy as sa

from backend import ollama_cliente, settings, store
from backend.iol import mercado
from backend.nivel2 import express
from scripts import comparar_motores as cm

DIA, OTRO = "2026-12-21", "2026-12-22"


@pytest.fixture
def instalacion(tmp_path):
    """Una carpeta de Broker con una rueda completa y otra que quedó por la mitad."""
    archivo = tmp_path / "broker" / "broker-demo.db"
    archivo.parent.mkdir()
    db = sa.create_engine(f"sqlite:///{archivo.as_posix()}")
    with db.connect() as c:
        c.exec_driver_sql("PRAGMA journal_mode=WAL")
    store.initialize(db)
    with db.begin() as c:
        c.execute(store.market_daily.insert(), [{"symbol": s, "day": f"2026-{m:02d}-{d:02d}", "close": 100_000 + 40 * (m * 28 + d) + (d % 5) * 300, "volume": 9000, "fetched": DIA}
                                                for s in ("GGAL", "EDN") for m in range(3, 12) for d in range(1, 29)])
        c.execute(store.market_ticks.insert(), [
            {"symbol": s, "day": dia, "second": mercado.DESDE + 300 * i + 5, "price": 113_000 + (i % 12) * 60 - i * 5, "volume": 100 * (i + 1), "open_price": 113_000}
            for s in ("GGAL", "EDN") for dia, barras in ((DIA, 91), (OTRO, 40)) for i in range(barras)])
        c.execute(store.accounts.insert().values(id="a", google_sub="a", email="secreto@example.test"))
        c.execute(store.settings.insert(), [{"key": k, "value": v, "updated_at": 0, "updated_by": "a"} for k, v in
                                            (("ollama.modelo", "modelo-x"), ("nivel2.interprete", "mecanico"), ("nivel3.proponente", "mecanico"))])
    db.dispose()
    return archivo.parent


def huella(archivo):
    return hashlib.sha256(archivo.read_bytes()).hexdigest()


def falso(consultas):
    def chat(config, sistema, usuario, esquema, *, post=None):
        consultas.append((usuario, esquema, post))
        if esquema is not None and "tecnicas" not in usuario:
            return {"accion": "ESPERAR", "modalidad": None, "precio": None, "cantidad": 0, "lote": None, "motivo": "Espero.", "fundamentos": []}, {}
        if esquema is not None:
            p, corte = usuario["ultimo"]["precio"], usuario["corte"]
            compra = usuario["intencion"] == "COMPRA"
            fin = round(p * (1.01 if compra else 0.99), 2)
            return {"estado": "COMPLETO", "motivo": None, "escenarios": [{
                "id": "p", "principal": True, "direccion": "ALCISTA" if compra else "BAJISTA", "objetivo_precio": p, "momento_objetivo": None,
                "recorrido_temporal": [{"hora": corte, "precio": p, "tipo": "CORTE"}, {"hora": corte[:11] + "17:30:00-03:00", "precio": fin, "tipo": "PUNTO"}],
                "incertidumbre": "media", "fundamentos": ["curva"], "invalidacion": []}]}, {}
        if "Técnicas:" not in usuario:
            return "ACCION: VENDER\nMODALIDAD: INMEDIATA\nPRECIO: -\nCANTIDAD: 1\nLOTE: 1\nMOTIVO: Ya." if "intención VENTA" in usuario else \
                "ACCION: ESPERAR\nMODALIDAD: -\nPRECIO: -\nCANTIDAD: 0\nLOTE: -\nMOTIVO: Espero.", {}
        p = float(usuario.split("último ")[1].split()[0])
        return (f"ESTADO: COMPLETO\nCONFIANZA: MEDIA\nPRINCIPAL: ALCISTA 16:30 {p * .999:.2f} | 17:30 {p * 1.01:.2f}\nALTERNATIVO: -\n"
                "INVALIDA: abajo - | arriba -\nUSA: curva\nMOTIVO: Rebota."), {}
    return chat


def test_compara_los_cuatro_en_los_mismos_casos_y_sigue_donde_estaba(instalacion, tmp_path, monkeypatch, capsys):
    consultas, salida = [], tmp_path / "sale.json"
    monkeypatch.setattr(ollama_cliente, "chat", falso(consultas))
    monkeypatch.setattr(cm, "comprobar_ollama", lambda config: None)
    antes = huella(instalacion / "broker-demo.db")
    orden = ["--broker", str(instalacion), "--horas", "11:30,14:00", "--estrategia", "murphy", "--salida", str(salida)]
    cm.main(orden)
    datos = json.loads(salida.read_text(encoding="utf-8"))
    assert datos["corrida"]["dias"] == [DIA] and datos["corrida"]["modelo"] == "modelo-x"  # la rueda a medias no se usa
    assert len(datos["filas"]) == 4 * 4 and {f["motor"] for f in datos["filas"]} == set(cm.NOMBRES)
    assert not [f["errores"] for f in datos["filas"] if f["errores"]]
    comunes = datos["informe"]["casos_comunes"]
    assert all(r["casos"] == 4 for r in comunes.values())
    assert comunes["ollama"]["contradictorios"] == 4 and comunes["ollama_express"]["contradictorios"] == 0
    assert comunes["ollama_express"]["ventas_a_tiempo"] == "0 de 4"  # vendió en el momento sin haber llegado al máximo
    # express y el que razona comparten la consulta, pero cada uno la hace: una por caso
    razonadas = [x for x in consultas if x[2] is cm.razonando]
    assert len(razonadas) == 4 and all(x[1] is None for x in razonadas)
    assert huella(instalacion / "broker-demo.db") == antes
    assert "secreto" not in salida.read_text(encoding="utf-8")
    n = len(consultas)
    cm.main(orden)
    assert len(consultas) == n and "ya hay 16" in capsys.readouterr().out
    assert not express._HECHAS


def test_con_la_jornada_descargada_en_otra_pc_da_los_mismos_casos(instalacion, tmp_path):
    memoria, _ = cm.copiar_precios(instalacion / "broker-demo.db")
    claves = ("symbol", "prices", "volume", "missing", "annual", "annual_dates", "annual_volume", "annual_volume_source", "older_closes", "volume_day", "lows", "highs", "previas")
    with memoria.connect() as c:
        directos = cm.armar_casos(lambda s: mercado.snapshot(c, s), [DIA], ["11:30", "14:00"])
        jornada = {"formato": "broker-jornada-1", "dia": DIA, "parametros": {"nivel4.espera_apertura_min": 5, "otra": 1},
                   "estrategia_por_corte": {"10:40": "murphy", "18:00": "aziz"},
                   "precios": [{k: a.get(k) for k in claves} for a in mercado.snapshot(c, f"{DIA} 18:00")["assets"]]}
    archivo = tmp_path / "jornada.json"
    archivo.write_text(json.dumps(jornada), encoding="utf-8")
    foto, dias, parametros, estrategia = cm.leer_jornadas([archivo])
    traidos = cm.armar_casos(foto, dias, ["11:30", "14:00"])
    assert dias == [DIA] and estrategia == "aziz" and parametros["nivel4.espera_apertura_min"] == 5
    assert [(x["empresa"], x["hora"], x["datos"], x["precios"]) for x in traidos] == [(x["empresa"], x["hora"], x["datos"], x["precios"]) for x in directos]
    salida = tmp_path / "j.json"
    cm.main(["--broker", str(tmp_path), "--jornada", str(archivo), "--motores", "mecanico", "--salida", str(salida)])
    assert json.loads(salida.read_text(encoding="utf-8"))["corrida"]["estrategia"] == "aziz"
    for mala in ({}, {**jornada, "fuente": "simulación"}):
        archivo.write_text(json.dumps(mala), encoding="utf-8")
        with pytest.raises(SystemExit):
            cm.leer_jornadas([archivo])


def test_medidas_de_un_caso():
    corte = f"{DIA}T14:00:00-03:00"
    resto = [(990, 1005, 1000), (970, 1000, 980), (985, 1030, 1020), (1010, 1015, 1010)]
    caso = {"dia": DIA, "hora": "14:00", "empresa": "X", "ultimo": 1000, "resto": resto, "precios": [1000] * 43 + [x[2] for x in resto]}

    def salida(*puntos):
        return {"escenarios": [{"principal": True, "direccion": "ALCISTA", "fundamentos": [],
                                "recorrido_temporal": [{"hora": corte, "precio": 1000}] + [{"hora": f"{DIA}T{h}:00-03:00", "precio": p} for h, p in puntos]}]}
    s = salida(("14:10", 980), ("14:15", 1030))
    m = cm.medir(caso, corte, {"COMPRA": s, "VENTA": s}, "ollama_express", {"VENTA": {"accion": "VENDER", "modalidad": "INMEDIATA"}})
    assert (m["minimo"], m["maximo"], m["error_minimo"], m["error_maximo"]) == (980, 1030, 1.0, 0.0)
    assert (m["quieto_minimo"], m["quieto_maximo"]) == (3.0, 3.0) and m["direccion_cierre"] is True
    assert m["orden_a_tiempo"] == {"VENTA": False} and m["resultado"] == round(50 / 980 * 100, 3)
    assert cm.seguir(900, 1030, resto) is None  # nunca llegó a ese precio
    assert cm.seguir(970, 2000, resto) == round((1010 - 970) / 970 * 100, 3)  # no llegó al máximo: sale al cierre


def test_el_que_razona_no_se_degrada_en_silencio(monkeypatch):
    enviados = []

    class R:
        status_code, text = 400, "model does not support thinking"
    monkeypatch.setattr(cm.requests, "post", lambda url, json, timeout: (enviados.append(json["think"]), R())[1])
    with pytest.raises(ollama_cliente.OllamaError):
        ollama_cliente.chat({"ollama.modelo": "m"}, "s", "u", None, post=cm.razonando)
    assert enviados == [True, True]


def test_no_compite_con_broker_si_usa_ollama(monkeypatch):
    class Abierto:
        def __enter__(self): return self
        def __exit__(self, *_): return False
        def settimeout(self, _): pass
        def connect_ex(self, _): return 0
    monkeypatch.setattr(cm.socket, "socket", Abierto)
    assert cm.broker_usa_ollama({"nivel2.interprete": "ollama_express"}, 8000)
    assert not cm.broker_usa_ollama({"nivel2.interprete": "mecanico", "nivel3.proponente": "mecanico"}, 8000)


def test_base_segun_el_env(tmp_path, monkeypatch):
    monkeypatch.delenv("BROKER_DEMO_DB", raising=False)
    assert cm.archivo_de_base(tmp_path) == tmp_path / "broker-demo.db"
    (tmp_path / ".env").write_text("BROKER_DEMO_DB=sqlite:///datos/otra.db\n", encoding="utf-8")
    assert cm.archivo_de_base(tmp_path) == (tmp_path / "datos" / "otra.db").resolve()
    assert "ollama.modelo" in settings.BY_KEY
