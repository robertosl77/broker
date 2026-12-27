"""Cadencia de recepción de cotizaciones; no agenda cortes de análisis."""

CLAVE = "nivel4.frecuencia_datos_iol"
MODOS = ("online", "1", "5", "10")


def usa_stream(modo):
    return modo == "online"


def cada(modo):
    """Online mantiene la consulta por minuto como respaldo; los demás son consultas periódicas."""
    return 1 if usa_stream(modo) else int(modo)


def turno(now, modo):
    """Identifica una ventana de consulta civil. Cambiar el modo abre una nueva ventana."""
    minuto = now.hour * 60 + now.minute
    return now.date(), modo, minuto // cada(modo)
