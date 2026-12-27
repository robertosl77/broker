"""En la copia de la calibración, una orden cancelada dice por qué se canceló y cada técnica sale en su unidad (decisión 214). Datos ficticios."""

from backend.iol.porcion import _cancelada, _orden, _todas


def orden(at, target, state="CANCELADA", **extra):
    return {"at": at, "side": "Compra", "kind": "Programada", "qty": 2, "target": target, "state": state, "fills": [], "reason": f"Compra si sube a las {at}.", **extra}


def test_la_reemplazada_dice_por_cual_y_la_cancelada_dice_por_que():
    a, b, c = orden("11:10", 1000), orden("11:20", 990, replaces="11:10"), orden("11:50", 980, "EJECUTADA")
    suyas = [a, b, c]
    propias = [{"stamp": "11:20", "intencion": "COMPRA", "accion": "MODIFICAR", "motivo": "Siguió cayendo."},
               {"stamp": "11:30", "intencion": "VENTA", "accion": "CANCELAR", "motivo": "Otra cosa."},
               {"stamp": "11:40", "intencion": "COMPRA", "accion": "CANCELAR", "motivo": "La hora baja."}]
    textos = [_orden(o, _cancelada(o, suyas, propias)) for o in suyas]
    assert textos[0].endswith(": CANCELADA. Se canceló a las 11:20 para reemplazarla por la de 9,90. Cuando se creó: Compra si sube a las 11:10.")
    assert textos[1].endswith(": CANCELADA. Se canceló a las 11:40: La hora baja. Cuando se creó: Compra si sube a las 11:20.")
    assert textos[2].endswith(": EJECUTADA. Compra si sube a las 11:50.")


def test_sin_dato_queda_el_motivo_de_siempre():
    a = orden("11:10", 1000)
    assert _orden(a, _cancelada(a, [a], [])).endswith("CANCELADA. Compra si sube a las 11:10.")


def test_cada_tecnica_en_su_unidad():
    """Los osciladores van de 0 a 100; la fuerza de Elder-Ray es una diferencia de precios y se guarda en centavos."""
    divergencia = [{"direccion": "ALCISTA", "precio_primero": 100000, "precio_segundo": 99000, "oscilador_primero": 20.5, "oscilador_segundo": 31}]
    textos = _todas([{"tecnica": t, "marco": "10min", "resultado": r} for t, r in (
        ("estocastico", {"valor": 36.22, "anterior": 54.55, "d": 36.22, "divergencias": divergencia}),
        ("williams_r", {"valor": 55.56, "anterior": 54.55}),
        ("elder_ray", {"media": 2934222, "bull_power": -4222.21, "divergencias": divergencia}),
        ("vwap", {"valor": 2934222, "ultimo": 1}))])
    assert textos[0] == ("- estocastico 10min: valor 36,22, anterior 54,55, d 36,22, divergencias [direccion alcista, precio primero 1.000, "
                         "precio segundo 990, oscilador primero 20,50, oscilador segundo 31]")
    assert textos[1] == "- williams r 10min: valor 55,56, anterior 54,55"
    assert textos[2].startswith("- elder ray 10min: media 29.342,22, bull power -42,22, ") and "oscilador primero 0,20" in textos[2]
    assert textos[3] == "- vwap 10min: valor 29.342,22"
