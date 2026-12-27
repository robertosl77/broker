"""Recepción de datos independiente de la agenda de análisis."""
from datetime import datetime, timedelta
from backend.iol import ritmo_datos


def test_online_y_consultas_periodicas():
    inicio = datetime(2026, 12, 14, 11, 0, 5)
    modos = {"online": 1, "1": 1, "5": 5, "10": 10}
    for modo, periodo in modos.items():
        assert ritmo_datos.cada(modo) == periodo
        assert ritmo_datos.usa_stream(modo) == (modo == "online")
        ventanas = {ritmo_datos.turno(inicio + timedelta(minutes=i), modo) for i in range(21)}
        assert len(ventanas) == 20 // periodo + 1


def test_cambio_de_modo_y_dia():
    inicio = datetime(2026, 12, 14, 11, 0)
    assert ritmo_datos.turno(inicio, "online") != ritmo_datos.turno(inicio, "1")
    assert ritmo_datos.turno(inicio, "5") == ritmo_datos.turno(inicio + timedelta(minutes=4), "5")
    assert ritmo_datos.turno(inicio, "5") != ritmo_datos.turno(inicio + timedelta(minutes=5), "5")
    assert ritmo_datos.turno(inicio, "10") != ritmo_datos.turno(inicio + timedelta(days=1), "10")
