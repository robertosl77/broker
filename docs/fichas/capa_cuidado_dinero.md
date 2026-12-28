# I-086 · Separar la decisión del autor y el cuidado del dinero

[Mapa de ideas](../ideas.md) · [Motor de decisiones](motor_decisiones.md) · [Decisión 229](../decisiones.md)

**Estado:** idea para analizar (titular, 28/12/2026). «No es que quiero que lo hagas ahora, quiero que lo pensemos y lo dejemos escrito para analizarlo después». No autoriza cambios.

## Lo que planteó el titular

Cada capa es independiente:

1. **Técnicas (nivel 1).** Cada técnica recibe parámetros y devuelve su resultado. No le importa nada más.
2. **Interpretación (nivel 2).** Pide las técnicas que usa la estrategia, las analiza y dice el valor mínimo o máximo de la empresa en ese momento, según la intención. Las noticias quedan pendientes.
3. **Decisión (nivel 3).** Con lo que devolvió el nivel 2 y las reglas del autor: comprar o no comprar, vender o no vender.
4. **Cuidado del dinero (capa nueva).** Aplica las reglas generales de mínimos y máximos admitidos. Hoy vive dentro del nivel 3; si eso lo complica, se separa.

## Por qué surge

En los casos de la decisión 229 (CSCO, QCOM y GEV) el autor decidió según su libro, pero los márgenes de dinero no se aplicaron a todas las ventas por igual. Las reglas de dinero estaban repartidas:

| Dónde | Qué controla |
| --- | --- |
| `backend/nivel3/salidas.py` | Decide la salida del autor (stop, tendencia, fin de rueda) y también si el límite la retiene |
| `backend/nivel3/controles.py` | Ganancia mínima, pérdida máxima, saldo, cantidad y tope por empresa |
| `backend/intermediario/simulado.py` | Vuelve a comprobar la pérdida al ejecutar |
| `backend/nivel3/proponente_*.py` | Cada autor achica la cantidad por saldo y por su riesgo |

La excepción que dejó pasar a GEV nació de esa mezcla: el control común sabía si la venta era un stop y por eso la eximía.

## Propuesta para discutir (criterio del asistente)

- El nivel 3 entrega solo lo que pide el autor: acción, precio, cantidad, lote y motivo. No mira ganancia mínima ni pérdida máxima.
- La capa de dinero recibe ese pedido y responde: aprobado, achicado o retenido, con el motivo y la cuenta (comisiones primero). Es la única que conoce esos límites y la misma función se usa al decidir y al ejecutar.
- La pantalla muestra por separado «Elder quiso vender» y «tu límite lo retuvo».
- Ventaja: una regla de dinero se escribe y se prueba una sola vez, para todos los autores. Costo: mover código que hoy funciona, sin que cambie ninguna decisión.

## Preguntas para el titular

1. **Número.** «Nivel 4» ya es el barrido de empresas en cada corte (I-015). ¿La capa nueva pasa a ser el 4 y el barrido el 5, o se la llama por su nombre sin número?
2. **Reglas de riesgo del libro.** El 2 % por operación y el 6 % por mes son de Elder. ¿Siguen con el autor o pasan a la capa de dinero?
3. **Margen mayor que $ 0.** ¿El stop puede dejar menos que la ganancia mínima, como quedó en la decisión 229 (c)?

## Cómo se comprobaría

Repetir las mismas jornadas antes y después de separar: las decisiones tienen que ser idénticas.
