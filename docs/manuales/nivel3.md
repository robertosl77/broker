# Nivel 3 · Motor de decisiones

Estado: primera versión con proponente de prueba (decisiones 66 y 67, issue #53). No envía órdenes.

## Qué hace
Para un instrumento y una intención (VENTA o COMPRA) en un corte: pide la proyección al nivel 2, recibe una propuesta, aplica los controles de Python y registra la decisión. Quien propone no puede saltar los controles: Python ajusta, veta o aprueba.

## Estados
| Estado | Significa |
|---|---|
| DECIDIDA | Hubo evaluación. Acción final COMPRAR, VENDER o ESPERAR (la espera fundada también es una decisión). |
| NO_EVALUABLE | No se pudo evaluar: evidencia insuficiente, el nivel 2 no entregó objetivo o el horizonte no está habilitado. |
| INTERRUMPIDA | Falló el nivel 2 o el proponente. Incidencia crítica; el corte se detiene. |

Validación de una propuesta: APROBADA, AJUSTADA (se redujo la cantidad al máximo y se revalidó) o VETADA (la acción final pasa a ESPERAR y se conserva la propuesta original).

## Controles de Python
1. Parámetros definidos en la pantalla «Parámetros» (ganancia neta mínima y costos). Sin ellos no se opera.
2. Cantidad máxima por compra.
3. Saldo disponible para la compra y sus costos.
4. Ganancia neta mínima esperada (compra: objetivo menos precio, menos costos de entrada y de salida; venta: precio menos costo del lote y costos).
5. Lote existente para vender.

## Cómo probar
1. Ejecutar `python3 -m pytest -q tests/test_nivel3.py tests/test_settings.py`.
2. Iniciar sesión como administrador y abrir «Parámetros» en la barra superior.
3. Verificar que «Ganancia neta mínima esperada», «Costo de compra» y «Costo de venta» figuran «sin definir».
4. Cargar un valor en «Ganancia neta mínima esperada», tocar «Guardar» y verificar que queda guardado.
5. Iniciar una simulación y mirar la consola donde corre Broker: cada decisión sale como una línea de nivel 3 (hoy NO_EVALUABLE porque el nivel 2 de prueba no estima objetivos).
