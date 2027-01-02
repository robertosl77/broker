"""El recorrido del nivel 4: le pide al nivel 3 qué haría el autor, aplica los controles de dinero, registra la decisión en el log
central (incluida la espera) y manda la orden aprobada. Nunca lanza.

En la decisión quedan por separado lo que pidió el autor (`propuesta_original`, o `salida_retenida` si era una venta obligada) y lo
que resolvió este nivel (`validacion`, `vetos`, `calculos`, `cantidad_validada`).

Estado: DECIDIDA (COMPRAR, VENDER o ESPERAR; al revisar una orden, MANTENER, MODIFICAR o CANCELAR), NO_EVALUABLE o INTERRUMPIDA."""

from .. import auditoria_operativa, costos, tecnica
from .. import central_log as log
from ..costos import pesos
from ..nivel3 import decisor as autor
from ..nivel3 import salidas
from ..nivel3.proponente import MOTORES_IA
from . import controles, juntas, limites, ordenes

CAUSA = {"STOP": "el precio tocó su stop", "TENDENCIA": "la hora se dio vuelta", "TENDENCIA_SEMANAL": "terminó la tendencia semanal", "FIN_DE_RUEDA": "termina la rueda"}


def autorizar(c, account_id, *, intencion, instrumento, corte, datos, cartera, estrategia, config, day, mode, proponente=None,
              intermediario=None, run_id=None, revision=None):
    """Una intención de una empresa en un corte. Sin `intermediario` es solo una opinión: no hay orden posible."""
    base, tendencia = autor.abrir(c, account_id, intencion=intencion, instrumento=instrumento, corte=corte, estrategia=estrategia,
                                  config=config, proponente=proponente, revision=revision)
    ultimo = (datos.get("ultimo") or {}).get("precio")

    def cerrar(proy=None, base=base):
        if intencion == "COMPRA":
            saldo = cartera["saldo_disponible"] + ((revision or {}).get("reservado") or 0)
            base["alcance_compra"] = controles.alcance(saldo, cartera.get("tope"), (base["propuesta_original"] or {}).get("precio") or ultimo, config)
        frenos = [v["codigo"] for v in base["vetos"]] or [r["codigo"] for r in [base.get("salida_retenida")] if r]
        auditoria_operativa.completar_decision(base)
        base["tecnica"] = tecnica.de(base, proy)  # decisión 282
        base["registro_id"] = log.record(
            c, account_id, day=day, mode=mode, level="4", component="nivel4", kind=log.DECISION, cut=corte, symbol=base["instrumento"],
            result=base["estado"], code=frenos[0] if frenos else None, reason=base["motivo"], strategy=base["estrategia"]["id"],
            strategy_version=base["estrategia"]["version"], origin_id=proy.get("registro_id") if proy else None, detail=base,
            technique=tecnica.para_log(base["tecnica"]))
        if run_id and not log.EN_SILENCIO.get():
            auditoria_operativa.guardar_decision(c, run_id, base, proy, datos, cartera, estrategia)

    def resolver(pedido, proy=None, prevista=None, base=base, junta=None):
        contexto = {**_contexto(cartera, estrategia, prevista, corte, revision), "junta": junta}
        (_revisar if revision else _aprobar)(base, pedido, contexto, config, revision)
        cerrar(proy, base)
        if intermediario and base["accion"] in ("COMPRAR", "VENDER") and base["cantidad_validada"]:
            ordenes.enviar(c, account_id, intermediario, run_id, base, ultimo, config, day, mode)
        elif intermediario and base["accion"] in ("MODIFICAR", "CANCELAR"):
            restante = ordenes.cancelar(c, account_id, intermediario, run_id, base, revision, day, mode)
            cantidad = min(base["cantidad_validada"], restante)
            if base["accion"] == "MODIFICAR" and cantidad > 0:
                base["cantidad_validada"] = cantidad
                ordenes.enviar(c, account_id, intermediario, run_id, base, ultimo, config, day, mode, reemplaza=revision["id"], lado=revision["lado"])
        return base

    def resolver_juntas(elegidas, proy=None, prevista=None):
        """Cada compra sale con su propia orden y su propio registro, en el mismo corte. Las demás decisiones van en `otras`."""
        fichas = [base, *(dict(base) for _ in elegidas[1:])]
        for ficha, (pedido, junta) in zip(fichas, elegidas, strict=True):
            ficha["propuesta_original"] = pedido
            resolver(pedido, proy, prevista, ficha, junta)
        base["otras"] = fichas[1:]
        return base

    retenida = None
    if intencion == "VENTA":  # decisión 127: el stop y el fin de la rueda no esperan una proyección
        lotes = cartera["lotes"] if not revision else [revision["lote"]] if revision.get("lote") else []
        if not revision and len(lotes) > 1 and limites.limite_perdida(config) == 0:  # solo entonces una salida obligada espera el mínimo
            elegidas = juntas.elegir(list(salidas.pedidas(estrategia, lotes, ultimo, corte, datos, config)), lotes, config, corte[:10], _delta_por_unidad(estrategia))
            if elegidas:
                return resolver_juntas(elegidas)
        obligada, retenida = salida_del_autor(estrategia, lotes, ultimo, corte, datos, config)
        if obligada:
            if revision:
                en_camino = revision["tipo"] == "INMEDIATA"
                obligada = {**obligada, **({"accion": "MANTENER", "motivo": "Se mantiene la venta inmediata: ya está en camino.",
                                            "tecnica": tecnica.EN_CAMINO}
                                           if en_camino else {"accion": "MODIFICAR"})}
            base["propuesta_original"] = obligada
            return resolver(obligada)
        if retenida:
            base["salida_retenida"] = retenida
    proy, prevista = autor.pedir(c, account_id, base, tendencia, instrumento=instrumento, datos=datos, cartera=cartera, estrategia=estrategia,
                                 config=config, day=day, mode=mode, proponente=proponente, run_id=run_id, revision=revision)
    if intencion == "VENTA" and not revision and not base["estado"]:
        elegidas = _elegir_lotes(base, proy, prevista, instrumento, datos, cartera, estrategia, config)
        if elegidas:
            return resolver_juntas(elegidas, proy, prevista)
    pedido = base["propuesta_original"]
    if base["estado"]:
        if retenida and base["estado"] == "NO_EVALUABLE" and pedido is None:  # sin proyección, lo que se sabe es que se retuvo la salida
            base["motivo"] = retenida["motivo"]
        cerrar(proy)
        return base
    if retenida and not revision and pedido["accion"] == "ESPERAR":
        pedido = base["propuesta_original"] = {**pedido, "motivo": retenida["motivo"]}
    return resolver(pedido, proy, prevista)


def _elegir_lotes(base, proy, prevista, instrumento, datos, cartera, estrategia, config):
    """El autor pide vender un lote por corte, el más barato. Acá se le pregunta también por los demás y se comparan las alternativas:
    las compras que juntas llegan a la ganancia mínima salen en este corte (decisión 284, las devuelve); si no, la primera que llega
    sola (decisión 279). Si ninguna puede, queda el primer pedido con su motivo. A una IA que eligió un lote que puede venderse solo no
    se le agregan otros."""
    contexto = _contexto(cartera, estrategia, prevista, base["corte"], None)

    def freno(pedido):
        return next(iter(controles.controlar(pedido, contexto, config)["vetos"]), None)

    pedidos, lotes, pedido = [], cartera["lotes"], base["propuesta_original"]
    while pedido.get("evaluable") and pedido["accion"] == "VENDER":
        if not pedidos and ((veto := freno(pedido)) and veto["codigo"] not in (limites.PIERDE, limites.GANA_POCO)
                            or not veto and base["proponente"]["nombre"] in MOTORES_IA):
            return []
        pedidos.append(pedido)
        lotes = [x for x in lotes if x["id"] != pedido["lote"]]
        if not lotes:
            break
        pedido = autor.con_otros_lotes(pedido, base, proy, instrumento, datos, {**cartera, "lotes": lotes}, estrategia, config)
    if elegidas := juntas.elegir(pedidos, cartera["lotes"], config, base["corte"][:10], _delta_por_unidad(estrategia)):
        return elegidas
    frenados = []
    for pedido in pedidos:
        veto = freno(pedido)
        if not veto:
            if frenados:
                base["propuesta_original"], base["lotes_frenados"] = pedido, frenados
            break
        if veto["codigo"] not in (limites.PIERDE, limites.GANA_POCO):
            break
        frenados.append({"lote": pedido["lote"], "codigo": veto["codigo"]})
    return []


def salida_del_autor(estrategia, lotes, ultimo, corte, datos=None, config=None):
    """(la venta obligada que se puede hacer ahora, la primera que un límite retiene). Con varios lotes sale uno por corte, y uno
    retenido no tapa a los demás (decisión 227)."""
    retenida, delta = None, _delta_por_unidad(estrategia)
    por_id = {x["id"]: x for x in lotes or []}
    for pedido in salidas.pedidas(estrategia, lotes, ultimo, corte, datos, config):
        neto, costo = costos.neto_venta(por_id[pedido["lote"]], pedido["cantidad"], ultimo, config or {}, corte[:10])[:2]
        freno = limites.freno(neto, costo, pedido["cantidad"], config, delta, obligada=True,
                              neto_completo=controles.neto_completo(por_id[pedido["lote"]], pedido["cantidad"], ultimo, config or {}, corte[:10]),
                              de_hoy=(de_hoy := costos.comprado_hoy(por_id[pedido["lote"]], corte[:10]) or bool(delta)))
        if not freno:
            return pedido, None
        retenida = retenida or {"lote": pedido["lote"], "salida": pedido["salida_obligada"], "neto": neto, "costo": costo,
                                "limite": limites.limite_perdida(config), "codigo": freno, "tecnica": pedido.get("tecnica"),
                                "motivo": _por_que_se_retiene(pedido, neto, costo, freno, config, delta, de_hoy)}
    return None, retenida


def _por_que_se_retiene(pedido, neto, costo, freno, config, delta, de_hoy=True):
    """El motivo dice las dos cosas: qué quería el autor y qué límite lo frenó."""
    autor_dice, limite = f"La estrategia vendería porque {CAUSA[pedido['salida_obligada']]}, pero ", limites.limite_perdida(config)
    if freno == limites.GANA_POCO:
        minimo = costos.ganancia_minima(config, delta, pedido["cantidad"], de_hoy)
        return f"{autor_dice}quedarían {pesos(neto)} con las comisiones y tu ganancia mínima es {pesos(minimo)} por venta{'' if de_hoy else ' para lo comprado otro día'}. Se conserva."
    if limite == 0:
        return f"{autor_dice}perdería {pesos(-neto)} con las comisiones y tu pérdida máxima es 0 %: no se vende perdiendo. Se conserva."
    return (f"{autor_dice}perdería {pesos(-neto)} con las comisiones, el {limites.pct(-neto / costo * 100)} de lo que costó, y tu máximo por lote "
            f"es {limites.pct(limite)}. Se conserva.")


def _delta_por_unidad(estrategia):
    """La ganancia mínima que pide la propia estrategia (I-034): `configuracion.parametros.delta_minimo_neto_por_unidad`, centavos."""
    return salidas.parametros(estrategia).get("delta_minimo_neto_por_unidad")


def _contexto(cartera, estrategia, prevista, corte, revision):
    """Lo que miran los controles. Al revisar una orden, como si no existiera: su saldo reservado vuelve a estar disponible y una venta
    solo puede usar su lote (decisión 106)."""
    saldo, lotes, pendientes = cartera["saldo_disponible"], cartera["lotes"], cartera.get("ordenes_pendientes", [])
    if revision:
        pendientes = [o for o in pendientes if o.get("id") != revision["id"]]
        if revision["lado"] == "COMPRA":
            saldo += revision.get("reservado") or 0
        else:
            lotes = [revision["lote"]] if revision.get("lote") else []
    return {"objetivo": prevista, "saldo": saldo, "lotes": lotes, "ordenes_pendientes": pendientes,
            "delta_por_unidad": _delta_por_unidad(estrategia), "mercado_abierto": cartera.get("mercado_abierto", True),
            "dia": corte[:10], "tope": cartera.get("tope"),
            "exige_stop": not revision and bool(salidas.parametros(estrategia).get("salida_en_stop"))}


def _aprobar(base, pedido, contexto, config, _):
    """Una operación nueva."""
    veredicto = controles.controlar(pedido, contexto, config)
    vetada = veredicto["validacion"] == "VETADA"
    base.update(estado="DECIDIDA", accion="ESPERAR" if vetada else pedido["accion"],
                motivo=(veredicto["vetos"][0]["motivo"] if vetada else " ".join(filter(None, (pedido["motivo"], veredicto["calculos"].get("ajuste"))))),
                cantidad_propuesta=pedido["cantidad"], precio_limite=pedido["precio"], **veredicto)


def _revisar(base, pedido, contexto, config, revision):
    """Decisión 106. MODIFICAR se prevalida con los controles de siempre. Si no pasa, la orden queda como está: no se cancela una orden
    válida para no poder reemplazarla. Si pasa, la orden nueva es por lo que quedaba como máximo (nunca se aumenta la cantidad)."""
    base.update(estado="DECIDIDA", accion=pedido["accion"], motivo=pedido["motivo"], validacion="APROBADA",
                cantidad_propuesta=pedido.get("cantidad") or 0, cantidad_validada=0)
    compra = revision["lado"] == "COMPRA"
    if pedido["accion"] == "MANTENER" and compra and (sin_ganancia := _dejo_de_cubrir(revision, contexto, config)):
        _cancelar_sin_ganancia(base, sin_ganancia)
    if pedido["accion"] != "MODIFICAR":
        return
    veredicto = controles.controlar({**pedido, "accion": "COMPRAR" if compra else "VENDER"}, contexto, config)
    if compra and veredicto["validacion"] == "VETADA" and (sin_ganancia := _dejo_de_cubrir(revision, contexto, config)):
        _cancelar_sin_ganancia(base, sin_ganancia)
    elif veredicto["validacion"] == "VETADA":
        base.update(accion="MANTENER", validacion="VETADA", vetos=veredicto["vetos"], calculos=veredicto["calculos"],
                    motivo="Se mantiene la orden: el cambio propuesto no pasa los controles. " + veredicto["vetos"][0]["motivo"])
    else:
        base.update(cantidad_validada=min(veredicto["cantidad_validada"], revision["cantidad"]),
                    precio_limite=pedido["precio"], validacion=veredicto["validacion"], calculos=veredicto["calculos"])


def _dejo_de_cubrir(orden, contexto, config):
    """El veredicto si la compra que espera, al precio que ya tiene, no cubre las comisiones con lo que se prevé ahora (decisión 309).
    None si las cubre, si no hay con qué medirlo o si es inmediata y ya está en camino."""
    if orden["tipo"] == "INMEDIATA" or not orden.get("limite"):
        return None
    veredicto = controles.controlar({"accion": "COMPRAR", "precio": orden["limite"], "cantidad": orden["cantidad"]}, contexto, config)
    return veredicto if [v["codigo"] for v in veredicto["vetos"]] == [limites.NO_CUBRE] else None


def _cancelar_sin_ganancia(base, veredicto):
    base.update(accion="CANCELAR", validacion="VETADA", vetos=veredicto["vetos"], calculos=veredicto["calculos"],
                motivo="Se cancela la orden. " + veredicto["vetos"][0]["motivo"])
