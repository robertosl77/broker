# I-025 · Nivel 6 · Compensación

[Mapa de ideas](../ideas.md) · [Decisión 276](../decisiones.md) · [Diseño original de I-025](motor_decisiones_detalle.md) · [Nivel 4, cuidado del dinero](../manuales/nivel4.md) · [Issue #66](https://github.com/robertosl77/broker/issues/66)

**Estado (01/01/2027): solo documentado. Sin programar.** Se hace cuando el proceso esté calibrado. Hasta entonces Broker opera igual que hoy.

## Para qué sirve

Cerca del final de la rueda, mirar cómo le fue en el día a todas las empresas juntas. Si hubo buenas ventas, usar parte de esa ganancia para vender acciones trabadas por una mala compra y recuperar esa plata. El caso que dio el titular: 50 acciones de Edenor que no se pueden vender, con el precio «bastante cerca del precio de equilibrio de la compra de cada lote».

Ejemplo inventado: el día viene ganando $ 3.000 entre todas las empresas. Un lote de Edenor, vendido ahora, pierde $ 400 con las comisiones. Si se vende, el día queda en $ 2.600 y la plata de ese lote vuelve a estar disponible.

## Acordado con el titular (30/12/2026)

1. **Es un nivel propio, el 6.** No va en Roberto IA ni en el nivel 4: es «una regla fuera de las estrategias» y «fuera de aprobar las compras o las ventas». El 4 protege la plata; el 6 trata de compensar lo que ya salió mal.
2. **El barrido sigue siendo el 5.** Trae todas las empresas, pero las trabaja de a una. No se renumera nada.
3. **El 6 mira todas las empresas juntas,** al final de la jornada.
4. **El 6 solo estudia y propone.** Le pasa la propuesta de venta al nivel 4, el único que manda órdenes.
5. **Permiso especial.** El 4 puede vender en pérdida lo que propone el 6, hasta el monto que el 6 autorice. Para todo lo demás sigue la decisión 229: con límite en 0 %, nada se vende perdiendo.
6. **Toda compensación es de este nivel** (01/01/2027, decisión 299). El límite de pérdida del nivel 4 solo dice si se puede perder y hasta cuánto; ya no usa lo ganado en la empresa. Hasta que el 6 exista, nadie compensa.

| Nivel | Mira | Cuándo |
| --- | --- | --- |
| 1 a 4 | Una empresa | En cada análisis |
| 5 · Barrido | Las recorre una por una | En cada análisis |
| 6 · Compensación | Todas juntas | Cerca del cierre |

## Quién decide cuántas acciones (confirmado el 30/12/2026)

**El 6 dice cuáles y cuántas; el 4 dice si se puede.**

- **El 6** elige los lotes y la cantidad de cada uno, porque es el único que ve la ganancia de todas las empresas.
- **El 4** controla antes de mandar la orden: que las acciones existan, que no haya otra venta en curso y que, con el precio de ese momento, la pérdida no pase del permiso. Puede vender menos o rechazarla, nunca vender más.

Ejemplo inventado: hoy se pueden gastar $ 500 de lo ganado. Edenor tiene 48 acciones trabadas y cada una pierde $ 25 con comisiones. El 6 le pide al 4 vender 20, con permiso para perder hasta $ 500.

## Preguntas abiertas

1. **Cuánto se puede gastar** de la ganancia del día.
2. **Qué es «cerca»** del precio de equilibrio.
3. **Qué lote va primero** si hay varios. La decisión 108 (b) decía compensar primero con ganancias de la misma empresa y después con las de otras: falta definir si ese orden sigue, ahora que se mira todo junto.
4. **A qué hora corre.** Elder vende lo que puede desde el corte de las 17:40. Si el 6 corre antes, todavía no conoce esas ganancias; si corre después, queda poco tiempo para que la venta se cumpla antes de las 18:00.
5. **Cuánto tiene que llevar trabado el lote.** La #66 hablaba de una semana en pérdida; el ejemplo de Edenor no pone plazo.
6. **Si hay perspectiva de recuperación.** I-025 pide esperar en ese caso. Falta definir si sigue rigiendo y quién lo evalúa.

## Qué sigue de I-025 y qué cambia

**Sigue:** solo cuentan ganancias ya realizadas, con comisiones descontadas; la misma ganancia no se usa dos veces; la pérdida de cada lote queda registrada y los lotes no se promedian; tener ganancia disponible no obliga a vender; se vuelve a controlar al ejecutar, porque el precio real puede ser otro.

**Cambia:** I-025 repartía este trabajo entre el nivel 3, que consultaba el resultado global, y el 5, que pedía una segunda revisión sin esperar el cierre. Ahora lo hace el nivel 6, cerca del cierre.

**Resuelto (decisión 299):** el nivel 4 ya no usa lo ganado como margen, así que la misma ganancia no puede contarse dos veces.

**Falta definir:** si lo que se venda por compensación respeta la pérdida máxima por lote (decisión 301) o va aparte, con el permiso del 6.

## Antes de definir los valores

Con la calibración, mostrar por día cuántos lotes se habrían liberado, cuánto costaba y cuánta plata volvía, para que el titular elija con números.
