# I-089 · Batalla de estrategias en el nivel 3

[Mapa de ideas](../ideas.md) · [Motor de decisiones](motor_decisiones.md) · [Issue #93](https://github.com/robertosl77/broker/issues/93)

**Estado (30/12/2026): idea del titular, solo anotada. Sin programar.** Nada de esta ficha cambia todavía cómo opera Broker. Es un cambio del nivel 3, no una regla de Roberto IA; la etiqueta de cada compra de Roberto IA es otra idea, la I-088 ([R-15](../estrategias/roberto_ia.md)).

## Qué busca el titular

«Lo que yo estoy queriendo lograr con esto es una batalla de estrategias.» «Que nivel 3 pueda interpretar cuál es el mejor resultado con estrategias que apunten al intradiario y estrategias que apunten al mediano y largo plazo.» «El nivel 3 debería de alguna manera tratar de entender cuál es la mejor proyección que ofrece cada uno para tomar la decisión si mantenerla larga o en la intradiaria.» También con el motor mecánico.

- **Dos grupos de autores,** no uno solo: los del día y los de corto, mediano o largo plazo. Imagina dos de cada uno, en lugar de los cinco de hoy, y que se pueda sumar otro «con otra característica diferenciada».
- **Ganancia por día para comparar.** «Tenemos que hacer una ponderación diaria para equiparar los márgenes.» Lo que promete cada autor se divide por el tiempo que tarda y ahí se comparan.
- **Por lote, no solo por empresa.** «Los lotes se manejan de manera independiente, así que tal vez habría que hacer no solo un análisis por empresa, sino que por lote.»
- **Para qué:** decidir qué acciones «puedan perdurar en el tiempo» y cuáles se manejan operativamente.
- **Cuidado con la demora.** La comparación entre autores ya tarda; por eso piensa en menos autores.

Ejemplo con los importes que usó el titular; los plazos de Murphy son inventados y se supone la misma plata invertida:

| Autor | Gana | En cuánto | Por día |
| --- | --- | --- | --- |
| Elder | $ 500 | 1 rueda | $ 500 |
| Murphy | $ 5.000 | 20 ruedas | $ 250 |
| Murphy | $ 5.000 | 5 ruedas | $ 1.000 |

## Qué dice Kaufman

*Trading Systems and Methods*, [en la biblioteca](../../books/Kaufman_Trading_Systems_and_Methods.djvu). Páginas impresas, leídas en el texto reconocido del archivo:

- **Pág. 20:** para comparar dos métodos hay que llevarlos a la misma medida. Un 50 % en un año es mejor que un 250 % en diez. También cuenta la ganancia en relación con el riesgo.
- **Págs. 522 y 554:** pasar todas las ganancias a un valor anual, para no comparar períodos distintos, y ajustarlas por riesgo.
- **Pág. 595:** la cuenta es la ganancia anual dividida por el riesgo, por ejemplo la mayor caída; conviene el valor más alto.
- **Pág. 523:** con ganancia y riesgo parecidos, es preferible el sistema que pasa menos tiempo comprado.
- **Págs. 598 y 599:** usar varios sistemas baja el riesgo si no se parecen entre sí. Varios que siguen tendencia con la misma sensibilidad dan resultados parecidos aunque la técnica sea otra.

**Hasta dónde llega el respaldo.** Kaufman compara resultados de pruebas ya hechas, no la promesa de una sola proyección. Respalda llevar todo al mismo plazo y combinar autores distintos. En las páginas leídas no dice cómo decidir, para una acción o un lote, si se mantiene o se vende en el día: esa parte es idea del titular. Por día o por año es la misma cuenta cambiada de escala, salvo que se reinvierta lo ganado.

## Propuestas del asistente, sin aprobar

1. Medir la ganancia por cada peso invertido, además de por día.
2. Usar lo que cada autor ganó de verdad en días medidos, contando los días sin comprar y los de pérdida, y no solo lo que promete.
3. Descontar comisiones y ajustar por riesgo.
4. Comparar una vez por día, al cierre, y usar el resultado en la rueda siguiente.
5. Grupos para discutir: Elder y Aziz para el día; Murphy para más plazo. Falta el segundo de ese grupo: Connors dura días y sigue en borrador, hecho con un resumen del libro.

## Lo que ya existe y sirve de base

- La #93 describe un análisis combinado opcional: cada estrategia proyecta por separado y un comparador las contrasta.
- El contrato del nivel 2 (I-037) prevé proyecciones por horizonte. La I-024 prevé un único motor para varios horizontes, sujeto a demostrar que es viable.
- La I-014 ya pedía estudiar el horizonte por lote, sin imponer uno solo a toda la empresa.
- Cada estrategia declara sus plazos (decisión 127): Aziz y Roberto IA, intradiaria; Connors, corto; Elder, corto recomendado e intradiaria adaptada; Murphy, los cuatro, con mediano recomendado.
- Cada lote ya lo cuida hasta venderse el autor que lo compró (decisión 269).

## Choques con las bases: preguntas abiertas

Sin resolver. Las define el titular.

1. **Una sola estrategia activa por cuenta** (I-039, decisión 168). El 22/12/2026 el titular pidió «una única regla» al operar, porque ver dos estrategias lo mareaba (138). ¿La batalla reemplaza esa regla o es un modo que se prende, como propone la #93?
2. **Las estrategias se comparan solo en la calibración** (138). ¿Pasa a compararse también para operar, o primero solo en la calibración?
3. **Mediano y largo plazo están previstos para la versión 2** (127, I-016). Hoy Broker opera intradiaria, más el corto de Connors. ¿Se adelanta? Ver también la decisión 275.
4. **Dónde se compara.** La #93 pone el comparador antes del nivel 3; el titular lo quiere en el nivel 3.
5. **Qué es «la mejor».** La #93 dice que no alcanza con proyectar más ganancia y que los plazos incompatibles se normalizan o se declaran no comparables. La ganancia por día es una forma de normalizar: ¿se usa lo prometido o lo medido?
6. **Cuántos autores quedan** y cuáles.
7. **Cada cuánto se compara.**
8. **Por lote.** ¿El plazo de un lote queda fijo desde la compra o la batalla puede cambiarlo? Si puede, uno «del día» que quedó perdiendo podría pasar a «mantener» solo por eso. Además, hoy al lote lo cuida su autor (269): ¿la batalla podría pasarlo a otro?
9. **Los límites de dinero rigen por encima de todos** (229, 230 y 254). Con límite de pérdida en $ 0 y ganancia mínima, un lote «del día» que cae se queda igual, aunque la batalla diga otra cosa.

## Lo medido hasta ahora no responde esta idea

El 26/12/2026 (#93), en 59 ruedas reales, las cinco estrategias dieron pérdida y por peso invertido ninguna le ganó a comprar y esperar. En una medición de 19 ruedas, exigir que dos coincidan hizo operar menos, no elegir mejor. No se midió elegir entre plazos: harían falta más meses.
