# Nivel 3 · Motor de decisiones

Estado: proponente de prueba o Ollama, a elección del dueño en «Parámetros» (decisiones 66, 67 y 85; issues #53 y #55). En simulación envía órdenes al intermediario simulado.

## Qué hace
Para un instrumento y una intención (VENTA o COMPRA) en un corte: pide la proyección al nivel 2, recibe una propuesta, aplica los controles de Python y registra la decisión. Quien propone no puede saltar los controles: Python ajusta, veta o aprueba.

## Proponentes
| Proponente | Qué hace |
|---|---|
| prueba | Fijo, de Python. Compra en el mínimo previsto por el nivel 2 (inmediata si el precio ya está ahí, programada si no) y vende en el máximo. Espera si después del mínimo no se prevé una suba. |
| ollama / gemini | El modelo local (Ollama) o la conexión de IA del dueño (Gemini, decisión 90), con las mismas instrucciones. El modelo configurado en «Inteligencia local (Ollama)» propone acción, modalidad, precio, cantidad y lote con un motivo breve. Se precalcula antes de bloquear la base, como el nivel 2. Una respuesta inadmisible interrumpe el corte (I-040). |

El objetivo del nivel 2 es el mínimo defendible para COMPRA y el máximo para VENTA. La ganancia de una compra se mide contra la salida prevista: el mayor precio del recorrido del nivel 2 después del corte (decisión 85).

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
4. Ganancia neta esperada. Compra: salida prevista menos precio, menos los costos de entrada y de salida. Debe ser positiva y llegar a «Ganancia neta mínima para comprar», que es una preferencia del usuario (decisión 87), o al delta de la estrategia si es mayor. Venta: precio menos el costo del lote y los costos; solo se exige el delta de la estrategia (I-034).
5. Lote existente para vender.

## Cómo probar
1. Ejecutar `python3 -m pytest -q tests/test_nivel3.py tests/test_nivel3_ollama.py tests/test_settings.py`.
2. Iniciar sesión como dueño y abrir «Parámetros › Inteligencia local (Ollama)».
3. Elegir `ollama` o `gemini` en «Intérprete del nivel 2» y en «Quién propone en el nivel 3». Ollama necesita el modelo definido; Gemini, la conexión de IA activa en Parámetros › Sistema › Inteligencia artificial.
4. Iniciar una simulación y mirar la consola donde corre Broker: «IA: corte HH:MM preparado, N consultas» cuenta las del nivel 2 y las del nivel 3.
5. Tocar un corte en el gráfico de una empresa: el recuadro muestra la decisión, el valor estimado por el nivel 2 y el motivo que escribió el modelo.
