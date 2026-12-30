"""Los problemas que hay AHORA para obtener datos, para la pestaña «Alertas» (decisión 232).

Las alertas del corte cuentan lo que pasó en ese análisis y quedan con él. Estas se leen en cada consulta de estado, aunque no haya cortes,
y desaparecen solas cuando la fuente vuelve a contestar. Una por fuente, con todas sus empresas juntas. No deciden nada: solo avisan."""

import sqlalchemy as sa

from . import listas, ritmo, strategies
from .store import history_imports

NOMBRADAS = 3  # empresas que se nombran; el resto se cuenta


def _lista(simbolos):
    if len(simbolos) <= NOMBRADAS + 1:
        return " y ".join([", ".join(simbolos[:-1]), simbolos[-1]]) if simbolos[1:] else simbolos[0]
    return f"{', '.join(simbolos[:NOMBRADAS])} y {len(simbolos) - NOMBRADAS} más"


def vigentes(c, account, modo, real, noticias):
    """[{source, text}]. `real` y `noticias` son los estados que ya arma la consulta de estado."""
    salida = []
    if modo == "real" and real["connected"] and real["phase"] == "error":
        salida.append({"source": "IOL", "text": real["text"]})
    autor = strategies.active(c, account)
    reglas, fija = ritmo.de(c, account, autor), ritmo.del_autor(autor)
    if modo == "real" and fija and fija.get("origen") == "AUTOR" and ritmo.datos(reglas) > fija["decidir_min"]:  # decisión 261: lo que el autor pide y Broker no le está dando
        salida.append({"source": "Precios", "text": (
            f"{autor['identificacion']['autor']} necesita precios cada {ritmo.texto(fija['decidir_min'])} y hoy llegan cada {ritmo.texto(ritmo.datos(reglas))}. "
            "Se cambia en Parámetros › Ritmo y ejecución › Actualización de datos de IOL.")})
    t, siguen = history_imports.c, [r["symbol"] for r in listas.leer(c, account, modo)]
    fallan = set(c.scalars(sa.select(t.symbol).where(t.symbol.in_(siguen), t.status == "error")))
    if fallan:
        salida.append({"source": "Yahoo", "text": (
            f"No se pudieron actualizar los días anteriores de {_lista([s for s in siguen if s in fallan])}. Yahoo no respondió, o la red de "
            "esta PC no permite entrar. Broker usa lo que ya tiene guardado y vuelve a probar solo.")})
    flujos = (noticias.get("research") or {}).get("flows", {}).values()
    if noticias["configured"] and (noticias["status"] == "warning" or any(f["failed"] for f in flujos)):
        motivo = f" {noticias['detail']}" if noticias["status"] == "warning" and noticias["detail"] else ""
        salida.append({"source": "Noticias", "text": f"No se pudieron traer todas las noticias.{motivo} Broker usa las que ya tiene."})
    return salida
