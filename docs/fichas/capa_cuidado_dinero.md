# I-086 · Separar la decisión del autor y el cuidado del dinero

[Mapa de ideas](../ideas.md) · [Motor de decisiones](motor_decisiones.md) · [Decisión 229](../decisiones.md)

**Estado:** hecho el 28/12/2026 ([decisión 230](../decisiones.md), [manual del nivel 4](../manuales/nivel4.md)). El titular lo planteó primero para analizar y esa misma noche pidió hacerlo: «tratar de hacer esta separación a nivel 4 […] bien estructurado, bien separado. Ya no quiero tener mezclas de temas».

## Lo que planteó el titular

Cada capa es independiente:

1. **Técnicas (nivel 1).** Cada técnica recibe parámetros y devuelve su resultado. No le importa nada más.
2. **Interpretación (nivel 2).** Pide las técnicas que usa la estrategia, las analiza y dice el valor mínimo o máximo de la empresa en ese momento, según la intención. Las noticias quedan pendientes.
3. **Decisión (nivel 3).** Con lo que devolvió el nivel 2 y las reglas del autor: comprar o no comprar, vender o no vender.
4. **Cuidado del dinero (capa nueva).** Aplica las reglas generales de mínimos y máximos admitidos. Vivía dentro del nivel 3; si eso lo complicaba, se separaba.

## Por qué surgió

En los casos de la decisión 229 (CSCO, QCOM y GEV) el autor decidió según su libro, pero los márgenes de dinero no se aplicaron a todas las ventas por igual. Las reglas de dinero estaban repartidas (así era antes):

| Dónde | Qué controla |
| --- | --- |
| `backend/nivel3/salidas.py` | Decide la salida del autor (stop, tendencia, fin de rueda) y también si el límite la retiene |
| `backend/nivel3/controles.py` | Ganancia mínima, pérdida máxima, saldo, cantidad y tope por empresa |
| `backend/intermediario/simulado.py` | Vuelve a comprobar la pérdida al ejecutar |
| `backend/nivel3/proponente_*.py` | Cada autor achica la cantidad por saldo y por su riesgo |

La excepción que dejó pasar a GEV nació de esa mezcla: el control común sabía si la venta era un stop y por eso la eximía.

## Cómo quedó

- El nivel 3 entrega solo lo que pide el autor: acción, precio, cantidad, lote y motivo.
- El nivel 4 recibe ese pedido y responde aprobado, achicado o retenido, con el motivo y la cuenta (comisiones primero). Es el único que conoce los límites.
- El barrido de empresas en cada corte pasa a ser el nivel 5.
- El motivo de una venta retenida dice las dos cosas: qué quería el autor y qué límite lo frenó.
- `tests/test_capas.py` impide que los temas se vuelvan a mezclar.

## Las tres preguntas

1. **Número.** Resuelto por el titular: el cuidado del dinero es el nivel 4. En consecuencia, el barrido (I-015) pasa a ser el 5.
2. **Reglas de riesgo del libro.** El 2 % por operación y el 6 % por mes de Elder siguen con el autor: están en su libro. Criterio del asistente, a confirmar.
3. **Margen mayor que $ 0.** El stop puede dejar menos que la ganancia mínima, como en la decisión 229 (c). Criterio del asistente, a confirmar.
