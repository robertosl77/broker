"""Nivel 3: reúne los datos, pide la proyección al nivel 2, recibe la propuesta, aplica los controles de Python
y registra todo en el log central, incluida la espera. Nunca lanza.

Estado de la decisión (se registran por separado, como piden las bases):
  DECIDIDA      hubo evaluación; la acción puede ser COMPRAR, VENDER o ESPERAR (fundada)
  NO_EVALUABLE  evaluación imposible (evidencia insuficiente); impide la orden dependiente
  INTERRUMPIDA  falló una dependencia crítica (nivel 2); el nivel 4 detiene el corte
Este nivel todavía no envía órdenes: no hay intermediario conectado."""

from .. import central_log as log
from ..nivel2.proyector import proyectar
from ..strategies import label
from . import controles
from .proponente import PROPONENTES

PROPONENTE_ACTIVO = "prueba"  # pendiente (#38, #55): elegirlo desde la aplicación junto con Ollama


def _delta_por_unidad(estrategia):
    """El delta es de la estrategia (I-034): `configuracion.parametros.delta_minimo_neto_por_unidad`, centavos."""
    return ((estrategia.get("configuracion") or {}).get("parametros") or {}).get("delta_minimo_neto_por_unidad")


def decidir(c, account_id, *, intencion, instrumento, corte, datos, cartera, estrategia, config,
            day, mode, proponente=None, intermediario=None, run_id=None):
    nombre = proponente or PROPONENTE_ACTIVO
    funcion, version = PROPONENTES[nombre]
    ident, ver = label(estrategia)
    simbolo = instrumento["simbolo"]
    base = {"intencion": intencion, "instrumento": simbolo, "corte": corte,
            "proponente": {"nombre": nombre, "version": version}, "estrategia": {"id": ident, "version": ver},
            "estado": None, "accion": None, "motivo": None, "propuesta_original": None,
            "cantidad_propuesta": None, "cantidad_validada": None, "precio_limite": None,
            "validacion": None, "vetos": [], "calculos": {}, "proyeccion": None, "configuracion": config}

    def cerrar(decision, proy=None, severidad=None):
        origin = proy.get("registro_id") if proy else None
        decision["registro_id"] = log.record(c, account_id, day=day, mode=mode, level="3", component="nivel3", kind=log.DECISION,
                   cut=corte, symbol=simbolo, result=decision["estado"],
                   code=decision["vetos"][0]["codigo"] if decision["vetos"] else None,
                   reason=decision["motivo"], strategy=ident, strategy_version=ver, origin_id=origin,
                   severity=severidad, detail=decision)
        return decision

    if not config.get("nivel3.horizonte_intradia"):
        base.update(estado="NO_EVALUABLE", motivo="El horizonte intradiario no está habilitado para operar.",
                    vetos=[{"codigo": "HORIZONTE_NO_HABILITADO", "motivo": "Habilitarlo en la aplicación."}])
        return cerrar(base)
    proy = proyectar(c, account_id, {"intencion": intencion, "horizonte": "INTRADIA", "corte": corte,
                                     "instrumento": instrumento, "datos": datos, "estrategia": estrategia},
                     day=day, mode=mode)
    principal = next((e for e in proy.get("escenarios") or [] if e.get("principal")), None)
    base["proyeccion"] = {"registro_id": proy.get("registro_id"), "estado": proy["estado"],
                          "interprete": proy["interprete"],
                          # valor estimado de la acción para esta intención (se muestra en el corte, decisión 83)
                          "objetivo": principal.get("objetivo_precio") if principal else None,
                          "direccion": principal.get("direccion") if principal else None,
                          "momento": principal.get("momento_objetivo") if principal else None,
                          "incertidumbre": principal.get("incertidumbre") if principal else None,
                          "fundamentos": (principal.get("fundamentos") or [])[:3] if principal else []}
    if proy["estado"] == "ERROR":
        base.update(estado="INTERRUMPIDA", motivo="Falló el nivel 2: " + (proy["motivo"] or ""),
                    incidencia_id=proy.get("incidencia_id"))
        return cerrar(base, proy)
    if proy["estado"] == "INDETERMINADO":
        base.update(estado="NO_EVALUABLE", motivo="El nivel 2 no pudo proyectar: " + (proy["motivo"] or "evidencia insuficiente."))
        return cerrar(base, proy)
    ultimo = (datos.get("ultimo") or {}).get("precio")
    try:
        propuesta = funcion({"intencion": intencion, "ultimo": ultimo, "proyeccion": proy, "lotes": cartera["lotes"]})
    except Exception as e:  # el proponente falló: crítico, igual que el nivel 2 (I-040)
        incidencia = log.record(c, account_id, day=day, mode=mode, level="3", component="nivel3", kind=log.INCIDENCIA,
                                cut=corte, symbol=simbolo, result="ERROR", code="PROPONENTE_FALLO", severity="CRITICA",
                                reason=f"{type(e).__name__}: {e}", strategy=ident, strategy_version=ver,
                                origin_id=proy.get("registro_id"))
        base.update(estado="INTERRUMPIDA", motivo=f"Falló el proponente: {type(e).__name__}: {e}", incidencia_id=incidencia)
        return cerrar(base, proy)
    base["propuesta_original"] = propuesta
    if not propuesta.get("evaluable"):
        base.update(estado="NO_EVALUABLE", motivo=propuesta["motivo"])
        return cerrar(base, proy)
    escenario = next(e for e in proy["escenarios"] if e["principal"])
    veredicto = controles.controlar(
        propuesta, {"objetivo": escenario["objetivo_precio"], "saldo": cartera["saldo_disponible"],
                    "lotes": cartera["lotes"], "delta_por_unidad": _delta_por_unidad(estrategia),
                    "mercado_abierto": cartera.get("mercado_abierto", True),
                    "ordenes_pendientes": cartera.get("ordenes_pendientes", [])}, config)
    vetada = veredicto["validacion"] == "VETADA"
    base.update(estado="DECIDIDA", accion="ESPERAR" if vetada else propuesta["accion"],
                motivo=(veredicto["vetos"][0]["motivo"] if vetada else propuesta["motivo"]),
                cantidad_propuesta=propuesta["cantidad"], cantidad_validada=veredicto["cantidad_validada"],
                precio_limite=propuesta["precio"], validacion=veredicto["validacion"],
                vetos=veredicto["vetos"], calculos=veredicto["calculos"])
    cerrar(base, proy)
    if intermediario and base["accion"] in ("COMPRAR", "VENDER") and base["cantidad_validada"]:
        _enviar_orden(c, account_id, intermediario, run_id, base, corte, ultimo, config, day, mode, ident, ver, simbolo)
    return base


def _enviar_orden(c, account_id, intermediario, run_id, decision, corte, ultimo, config, day, mode, ident, ver, simbolo):
    """Solo con una decisión aprobada o ajustada: el intermediario reserva y recibe la orden; el nivel 3 la registra."""
    original = decision["propuesta_original"]
    orden = {"symbol": simbolo, "side": "COMPRA" if decision["accion"] == "COMPRAR" else "VENTA",
             "kind": original["modalidad"], "limit_price": decision["precio_limite"],
             "qty": decision["cantidad_validada"], "lot_id": original.get("lote"),
             "decision_id": decision["registro_id"], "stamp": f"{corte[:10]} {corte[11:16]}", "precio_referencia": ultimo}
    decision["orden_id"] = intermediario.enviar(c, account_id, run_id, orden, config)
    log.record(c, account_id, day=day, mode=mode, level="3", component="nivel3", kind=log.ORDEN, cut=corte,
               symbol=simbolo, result="ENVIADA", origin_id=decision["registro_id"], strategy=ident,
               strategy_version=ver, reason=f"{orden['side']} {orden['kind']} {orden['qty']} a {orden['limit_price']}",
               detail={"orden": decision["orden_id"], **{k: orden[k] for k in ("side", "kind", "limit_price", "qty", "lot_id")}})
