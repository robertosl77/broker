"""Parámetros de las técnicas del nivel 1 en la pantalla de Parámetros (decisión 113)."""

import pytest

from backend import settings


def test_tecnicas_tienen_los_valores_iniciales_de_murphy_y_son_del_sistema():
    inicial = {k: d[4] for k, d in settings.BY_KEY.items() if k.startswith("tecnica.")}
    assert inicial["tecnica.medias_moviles.periodos"] == [20, 50]
    assert (inicial["tecnica.rsi.periodo"], inicial["tecnica.rsi.sobreventa"], inicial["tecnica.rsi.sobrecompra"]) == (14, 30, 70)
    assert (inicial["tecnica.macd.rapida"], inicial["tecnica.macd.lenta"], inicial["tecnica.macd.senal"]) == (12, 26, 9)
    assert inicial["tecnica.confirmacion_volumen.dias"] == 20
    assert (inicial["tecnica.soporte_resistencia.tolerancia_pct"], inicial["tecnica.soporte_resistencia.toques"]) == (1.0, 2)
    assert (inicial["tecnica.tendencia.ventana"], inicial["tecnica.tendencia.cantidad"]) == (5, 2)
    assert all(settings.scope(k) == "sistema" for k in inicial)


def test_lista_de_periodos_se_valida_y_ordena():
    tipo = settings.BY_KEY["tecnica.medias_moviles.periodos"][3]
    assert settings._coerce(tipo, [50, 20, 20]) == [20, 50]
    for malo in ([], [0], [20, True], "20,50", [1, 2, 3, 4, 5, 6], [251]):
        with pytest.raises(ValueError):
            settings._coerce(tipo, malo)


def test_ocultos_del_grafico_son_preferencia_del_usuario_y_arrancan_vacios():
    assert settings.scope("grafico.ocultos") == "usuario" and settings.BY_KEY["grafico.ocultos"][4] == []
    tipo = settings.BY_KEY["grafico.ocultos"][3]
    assert settings._coerce(tipo, ["volumen", "medias", "medias"]) == ["medias", "volumen"]
    with pytest.raises(ValueError):
        settings._coerce(tipo, ["otra"])
