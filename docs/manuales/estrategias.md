# Estrategias y vigencias

Estado: primera entrega (decisiones 59, 62, 127 y 130, issue #51).

## Qué hace
Cada cuenta tiene una sola estrategia vigente y la elige ella (decisión 168). Quien todavía no eligió usa la que regía para todos. Cada autor tiene su template en `docs/estrategias` (hoy, Murphy, Aziz, Connors, Elder y Roberto IA). Cambiar de estrategia cierra la anterior y abre la nueva con su fecha de inicio; el historial se conserva. Cada corte de la simulación usa la estrategia vigente de su cuenta y la deja anotada en el log central, con su versión.

## Cómo probar
1. Iniciar sesión en Broker con cualquier cuenta.
2. Abrir «Parámetros › Estrategia y plazo».
3. Verificar que figura Murphy como vigente «por defecto» y que el historial está vacío.
4. Elegir el autor y el plazo, y tocar «Usar esta estrategia». Los plazos marcados «(versión 2)» todavía no se pueden elegir.
5. Verificar que aparece «desde» con fecha y hora y una fila vigente en el historial.
6. Con otra cuenta, abrir el mismo bloque y comprobar que el cambio de la primera no la afectó y que puede elegir la suya.
7. Para probar un cambio entre dos estrategias, copiar `murphy.json` a otro nombre dentro de `docs/estrategias`, cambiar su `identificacion.nombre` y reiniciar Broker. Verificar que el cambio cierra la fila anterior y abre la nueva.
8. Prueba automática: `python3 -m pytest -q tests/test_strategies.py`.

## Cambiar de autor con algo abierto (decisión 269)
Ejemplo ficticio. A las 11:30, con Elder, hay 1 CSCO comprada con stop en $ 412 y una compra de YPFD que espera a $ 67. Se pasa a Murphy:

| Qué pasa después | Qué hace Broker |
|---|---|
| YPFD llega a $ 67 | No compra: se canceló a las 11:30 |
| CSCO baja a $ 412 | Salta el stop de Elder |
| Elder daría la señal de venta de CSCO | Vende Elder |
| Aparece una compra nueva | La decide Murphy |

El límite de pérdida y la ganancia mínima mandan sobre todos los autores. Una venta programada sigue, con el autor del lote. Lo comprado a mano en IOL sin propuesta de Broker lo mira el autor en uso.

Para probarlo: en Simulación, con Elder, esperar a tener una compra hecha y otra que espera; elegir Murphy en Parámetros. La que esperaba pasa a «Cancelada». Al tocar la otra, dice «Elder», y la sigue vendiendo Elder. Código: `strategies.quien_cuida` y `repartir`, `simulado.retirar_compras`, `cycle.py`; el autor de cada orden está en `broker_sim_orders.strategy`. Prueba: `tests/test_autor_del_lote.py`.

## Estrategias cargadas (decisión 124)
| Archivo | Qué es |
|---|---|
| `murphy.json` | Solo lo que dice Murphy. Es la que rige si no se elige otra. |
| `aziz.json` | Andrew Aziz, para comprar y vender en el día (decisión 127). Borrador, elegible. Detalle en [motor mecánico](interprete_python.md#aziz-operar-en-el-día). |
| `connors.json` | Larry Connors, para comprar una caída y esperar el rebote (decisión 130). **Borrador hecho con un resumen, no con el libro.** Elegible. Detalle en [motor mecánico](interprete_python.md#connors-comprar-la-caída-y-esperar-el-rebote). |
| `elder.json` | Alexander Elder, «Triple pantalla», hecha con el libro completo (decisión 191). Elegible en la intradiaria. Detalle en [motor mecánico](interprete_python.md#elder-triple-pantalla) y [base intradiaria](../estrategias/elder.md). |
| `roberto_ia.json` | «Roberto IA»: espera el menor precio, vuelve a comprar si sigue bajando y vende cada lote ganando al menos $ 50 (decisión 190). Borrador, elegible. Detalle en [motor mecánico](interprete_python.md#roberto-ia-esperar-el-menor-precio). |

Lo que no diga el libro no se agrega a `murphy.json` ni al motor para Murphy: va en «Roberto IA».

## Noticias (decisiones 187 y 189)
| Estrategia | Noticias |
|---|---|
| Murphy | No las usa: el precio ya las refleja. |
| Aziz | Las exige: noticia propia de la empresa, del día o del día anterior. |
| Connors | No las usa por ahora; a revisar con el libro completo. |
| Elder | No las usa: el método es solo de precios. |
| Roberto IA | Ante una mala noticia no deja de comprar: rige la misma espera del menor precio (decisión 190). |

Con cualquier estrategia, cada corte muestra si las noticias van a favor o en contra de la empresa. Detalle en [noticias](noticias.md#tendencia-de-noticias-en-cada-corte-decisión-189).

## Plazo (decisión 127)
Cada estrategia declara en `configuracion.plazos` para qué plazos sirve: `id` (INTRADIA, CORTO, MEDIANO o LARGO), `ajuste` (RECOMENDADO o POSIBLE), `motivo` y `referencia`. El plazo elegido queda en la vigencia y en el historial. Broker hoy opera solo INTRADIA; una estrategia puede habilitar otro con `operativo: true` (Connors, CORTO).

También declara cada cuánto hay que mirar, en `configuracion.frecuencias` (decisión 261): `decidir_min` (1, 2, 5 o más minutos; órdenes y stops se miran con cada precio, decisión 266), `barras_min` (la barra más fina con que entra: 2 en Elder, 1 en Aziz; decisión 262), `origen`, `motivo` y `referencia`. Al elegir el autor se impone sola, en Real; en Simulación, nunca menos de 5 minutos. Si el libro no lo dice, `origen` va en `POR_DEFECTO` con el valor que fijó el titular y `barras_min` en `null` (decisión 265). Parámetros › Ritmo y ejecución muestra siempre la que rige.

| Estrategia | Intradiaria | Corto | Mediano | Largo |
|---|---|---|---|---|
| Murphy | Posible | Posible | Recomendado | Posible |
| Aziz | Recomendado | – | – | – |
| Connors (borrador) | – | Recomendado | – | – |
| Elder | Posible | Recomendado (versión 2) | – | – |
| Roberto IA | Recomendado | – | – | – |
