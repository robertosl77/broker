# Nivel 4 · Cuidado del dinero

[Decisión 230](../decisiones.md) · [Ficha I-086](../fichas/capa_cuidado_dinero.md) · [Issue #117](https://github.com/robertosl77/broker/issues/117)

## Qué hace

El nivel 3 dice qué quiere hacer el autor. El nivel 4 (`backend/nivel4/`) decide si tus límites de dinero lo permiten: aprueba el pedido, lo achica o lo retiene. Es el único lugar donde existen esos límites, y valen igual para todos los autores.

## Los cinco niveles

| Nivel | Pregunta que responde | Dónde está |
| --- | --- | --- |
| 1 · Técnicas | ¿Qué da cada cálculo? | `backend/nivel1/` |
| 2 · Proyección | ¿Hasta dónde puede bajar o subir el precio? | `backend/nivel2/` |
| 3 · Autor | ¿Compraría o vendería según su libro? | `backend/nivel3/` |
| 4 · Dinero | ¿Tus límites lo permiten? | `backend/nivel4/` |
| 5 · Barrido | ¿A qué empresa le toca y cuándo? | `backend/cycle.py` |

Cada nivel le pide al de abajo: el 5 llama al 4, el 4 al 3, el 3 al 2 y el 2 al 1.

Hay un sexto acordado y **todavía sin programar**: el [nivel 6 · Compensación](../fichas/nivel6_compensacion.md), que mirará todas las empresas juntas cerca del cierre y le propondrá ventas al 4 (decisión 276).

## Qué hay en cada archivo

| Archivo | Tema |
| --- | --- |
| `nivel4/limites.py` | Ganancia mínima, pérdida máxima y suba máxima para comprar. Una sola función (`freno`) dice si una venta se retiene. |
| `nivel4/juntas.py` | Compara vender una compra sola, algunas o todas (decisión 284). |
| `nivel4/horario.py` | Desde cuándo se puede operar tras la apertura, sea quien sea el autor. |
| `nivel4/controles.py` | Todos los controles de una operación, incluidos los límites. |
| `nivel4/ordenes.py` | Envía, reemplaza o cancela la orden aprobada. |
| `nivel4/autorizador.py` | El recorrido completo: pide al nivel 3, controla, registra y manda la orden. |
| `backend/costos.py` | Las cuentas (comisiones, resultado de una venta, cuántas acciones alcanzan). Las usan todos y no decide nada. |

## Controles

1. Mercado abierto y comisiones definidas en «Parámetros». Sin ellas no se opera.
2. **Compra:** una sola orden pendiente por empresa; cantidad máxima por compra; máximo de plata por empresa (decisión 207); saldo para la compra y su comisión. Con Aziz y Elder, además, un stop debajo del precio. Y tiene que cubrir las comisiones (decisión 309, abajo).
3. **Venta:** el lote tiene que existir y pasar los límites de la tabla. El resultado siempre se calcula con las dos comisiones ya descontadas.

| Límite de pérdida | Salidas que ordena el autor (stop, cambio de tendencia, fin de la rueda) | Las demás ventas |
| --- | --- | --- |
| 0 % | Nunca pierden y esperan la ganancia mínima | Nunca pierden y esperan la ganancia mínima |
| Mayor que 0 % | Cada lote puede perder hasta ese porcentaje de lo que costó (decisión 301; inicial 1,5 %) | Esperan la ganancia mínima |
| Vacío | Venden siempre | Esperan la ganancia mínima |

El porcentaje incluye las dos comisiones. Ejemplo con 1,5 %: un lote que costó $ 100.000 puede venderse perdiendo hasta $ 1.500. Cada lote cuenta solo: no hay tope por día y lo ganado no agrega margen. Vender en pérdida porque otra ganancia la compensa es tema del [nivel 6](../fichas/nivel6_compensacion.md), todavía sin programar.

Hay dos ganancias mínimas (decisión 284): **$ 500** si se vende el mismo día de la compra y **$ 5.000** si se compró en otra rueda. Si la segunda queda vacía, rige la primera. A Roberto IA no se le exige la segunda: trae su propio mínimo por acción y sigue como antes.

La ganancia mínima es el total neto de cada venta, sea de 1 acción o de varias (decisión 254). Ejemplo con un mínimo de $ 300 y YPFD comprada a $ 6.565, en otra rueda: con 10 acciones alcanza vender a $ 6.683,17; con 1 hace falta llegar a $ 6.954,98. Si la estrategia pide un mínimo por acción (hoy, solo Roberto IA, $ 50) y da más, rige ese.

- Varias compras de una empresa pueden venderse juntas para llegar, si ninguna pierde (decisión 284). Se prueba, en este orden: todas; las de hoy entre sí y las de otros días entre sí; una sola. Si se mezclan días, el total tiene que llegar al mínimo de lo que pasó de día. Ejemplo: lo de hoy gana $ 3.500 y lo de ayer $ 2.000; suman $ 5.500 y sale todo. Con $ 600 y $ 2.000, sale solo lo de hoy.
- Cada una sale con su orden, en el mismo corte. Una venta programada sigue sola, como las de Roberto IA. Si se vende la mitad de una compra, esa mitad cuenta como una venta.
- Si una venta se ejecuta por partes, el precio mínimo es el mismo para todas las partes: juntas llegan. Lo que quede sin vender al cierre es otra venta.
- En Real, si compraste en IOL más de lo que propuso Broker, se cuenta todo lo de esa compra.

4. Si el autor manda vender varios lotes y el límite retiene uno, se vende el siguiente permitido (decisión 227).
   En las demás ventas el autor pide el lote más barato. Si las compras no llegan juntas, se prueba de a una y sale la primera que llegue sola (decisión 279).
5. Al ejecutar se vuelve a comprobar la pérdida con el precio y la comisión reales, y nunca por debajo del menor precio aprobado.
   Una compra se cancela si habría que pagar más que la suba máxima sobre el precio con que se decidió (decisión 298, 5 %). Ejemplo: programada a $ 7.640,01, con 5 % se compra hasta $ 8.022,01 y con 1 % hasta $ 7.716,41. Lo que ya se compró queda y se cancela el resto. En el análisis siguiente el autor puede proponer otra, con su precio nuevo.
6. Al cambiar una orden pendiente, el cambio se controla antes de cancelar la orden. Si no pasa, la orden sigue como estaba (decisión 106).

## La compra tiene que cubrir las comisiones

Antes de comprar, Broker calcula qué quedaría si el precio llega al máximo previsto para hoy, descontando la comisión de comprar y la de vender en el día. Si no queda ganancia, no compra y lo dice: «La compra a $ 17.510,01 perdería $ 398,75 con las comisiones, aunque el precio llegue al máximo previsto para hoy, $ 17.597,31».

- No exige tu ganancia mínima: esa se pide al vender. Una compra que promete $ 1 sale.
- Una compra que espera se vuelve a medir en cada análisis y se cancela si bajó lo previsto. Una compra inmediata ya está en camino y no se revisa.
- Al ejecutarse, si el precio saltó hasta un valor que ya no cubre las comisiones, se cancela lo que falte. Lo ya comprado queda.
- No se aplica si el autor no da un máximo previsto (Connors y Murphy en su plazo: no hay con qué calcular) ni a Roberto IA, que trae su propia ganancia mínima y no vende perdiendo.
- El máximo previsto es una estimación: la regla evita compras que ni acertando ganan, no garantiza que las demás ganen.

## En «Parámetros»

Los límites están juntos en **Nivel 4 · Cuidado del dinero** (decisión 240): cantidad máxima por compra, suba máxima para comprar, ganancia mínima en el día, ganancia mínima si pasó de día, pérdida máxima por lote, comisiones de IOL y espera tras la apertura. Los cinco primeros son de cada cuenta. Las comisiones y la espera son del sistema: las ve y las cambia solo el dueño y valen para todas las cuentas. Si se agrega un límite nuevo, va en ese grupo.

## Espera tras la apertura

| | Espera general | Espera del autor |
| --- | --- | --- |
| Nivel | 4, marco común | 3, regla de cada estrategia |
| Dónde se define | Parámetros › Nivel 4 · Cuidado del dinero › «Espera tras la apertura antes de decidir», 10 minutos | `espera_compra_min` en la ficha de la estrategia, en minutos desde la apertura |
| Qué frena | Compras y ventas de todos los autores: el corte solo observa | Solo las compras nuevas de ese autor |
| Hoy | Activa | Ninguna estrategia la usa |

Para comprar rige la más larga. Ejemplo: con 10 minutos generales, un autor que declare 60 compra desde las 11:30 y uno que no declare nada, desde las 10:40.

En Simulación, la espera general se cuenta desde el primer precio del día (decisión 280). Con precios de Yahoo, que empiezan a las 11:00, y 10 minutos, se decide desde las 11:10. En Real, desde las 10:30.

La vigilancia de stops entre un corte y otro no usa la espera general: ya era así y no cambió.

## Qué queda del lado del autor

Las reglas de riesgo de cada libro siguen en el nivel 3: el 2 % por operación, el 6 % de pérdida en el mes de Elder, el 3 a 1 de Murphy. También el tamaño que pide el autor, que mira el saldo para no pedir lo que no se puede pagar.

## Cómo verlo

- En la evidencia del corte y en la auditoría, `propuesta_original` es lo que pidió el autor, y `validacion`, `vetos` y `calculos` lo que resolvió el dinero. Una venta obligada que se retuvo queda en `salida_retenida` con las dos cosas: «La estrategia vendería porque el precio tocó su stop, pero…».
- En la consola del servidor, la decisión y la orden salen como `N4` y el resumen del corte como `N5`. Lo guardado antes de la decisión 230 conserva `N3` y `N4`, y se sigue leyendo.
- Las claves guardadas de «Parámetros» no cambiaron de nombre (`nivel3.ganancia_minima_operacion`, `nivel4.frecuencia_cortes_min`): cambiarlas borraría lo que ya configuraste.

## Cómo probar

`python -m pytest -q tests/test_capas.py tests/test_espera.py tests/test_delta_perdida_diaria.py tests/test_tope_empresa.py tests/test_revision.py tests/test_ganancia_por_plazo.py tests/test_compra_encarecida.py tests/test_compra_sin_ganancia.py`

`test_capas.py` falla si el nivel 3 vuelve a usar algo del nivel 4.
