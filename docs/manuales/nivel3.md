# Nivel 3 · Motor de decisiones

Estado: proponente mecánico, Ollama, Ollama express o Gemini, a elección del dueño en «Parámetros» (decisiones 66, 67 y 85; issues #53 y #55). En simulación envía órdenes al intermediario simulado.

## Qué hace
Para un instrumento y una intención (VENTA o COMPRA) en un corte: pide la proyección al nivel 2, recibe una propuesta, aplica los controles de Python y registra la decisión. Quien propone no puede saltar los controles: Python ajusta, veta o aprueba.

## Proponentes
| Proponente | Qué hace |
|---|---|
| mecánico | Python, sin IA (decisión 120). Aplica las reglas de Murphy de la estrategia: no compra contra la tendencia, compra en el retroceso, exige stop protector y beneficio/riesgo de 3 a 1 (en precios, sin comisiones; decisión 124), solo agrega a posiciones ganadoras y con tamaño decreciente. Ver [Intérprete Python](interprete_python.md). |
| ollama / gemini | El modelo local (Ollama) o la conexión de IA del dueño (Gemini, decisión 90), con las mismas instrucciones. El modelo configurado en «Inteligencia local (Ollama)» propone acción, modalidad, precio, cantidad y lote con un motivo breve. Se precalcula antes de bloquear la base, como el nivel 2. Una respuesta inadmisible interrumpe el corte (I-040). |
| ollama express | El mismo modelo local, con la consulta y la respuesta en pocas líneas de texto (decisión 155). Mismas reglas, validaciones y controles que `ollama`. Con una estrategia de Aziz conviene elegirlo en los dos niveles: el proponente mecánico espera siempre si la proyección viene de una IA. |

El objetivo del nivel 2 es el mínimo defendible para COMPRA y el máximo para VENTA. La salida prevista es el mayor precio del recorrido del nivel 2 después del corte (decisión 85); desde la decisión 101 es solo informativa para la compra.

## Estados
| Estado | Significa |
|---|---|
| DECIDIDA | Hubo evaluación. Acción final COMPRAR, VENDER o ESPERAR (la espera fundada también es una decisión). Al revisar una orden pendiente: MANTENER, MODIFICAR o CANCELAR (decisión 106). |
| NO_EVALUABLE | No se pudo evaluar: evidencia insuficiente, el nivel 2 no entregó objetivo o el horizonte no está habilitado. |
| INTERRUMPIDA | Falló el nivel 2 o el proponente. Incidencia crítica; el corte se detiene. |

Validación de una propuesta: APROBADA, AJUSTADA (se redujo la cantidad al máximo y se revalidó) o VETADA (la acción final pasa a ESPERAR y se conserva la propuesta original).

## Controles de Python
1. Parámetros definidos en la pantalla «Parámetros» (ganancia neta mínima y costos). Sin ellos no se opera.
2. Cantidad máxima por compra.
3. Saldo disponible para la compra y sus costos.
4. Ganancia de la operación (decisión 101). La compra no se frena por ganancia: busca el precio más bajo que prevé el nivel 2; el neto esperado contra la salida prevista queda solo como dato. Al vender: precio menos el costo del lote, menos los costos de venta, tiene que llegar a «Ganancia mínima por operación» (preferencia del usuario, en pesos por acción) por cada acción, o al delta de la estrategia si es mayor; si no, se espera.
5. Lote existente para vender.
6. Revisión de una orden pendiente (decisión 106): un cambio se prevalida con estos mismos controles antes de cancelar la orden; si no pasa, la orden sigue como estaba. La orden nueva es solo por lo que quedaba sin ejecutar. Al revisar una compra, la plata que esa misma orden tiene reservada cuenta como disponible (decisión 175).
7. Con una estrategia que corta pérdidas (Aziz y Elder, decisiones 127 y 191): la compra lleva stop obligatorio, y las ventas por stop, cambio de tendencia o fin de la rueda no pasan por la ganancia mínima del control 4, salvo con el límite de pérdida en $ 0 (decisión 229).
8. Límite de pérdida diaria por empresa (decisiones 216, 227 y 229; reemplaza «Permitir vender en pérdida»). Con $ 0 ninguna venta pierde ni deja menos que la ganancia mínima. Con un valor mayor, solo pueden perder las salidas que ordena el autor (stop, cambio de tendencia, fin de la rueda); las demás esperan la ganancia mínima. Si el autor manda vender varios lotes y el límite retiene uno, se vende el siguiente permitido. Ver «Delta de pérdida diaria por empresa».
9. Máximo de plata por empresa (decisión 207): la cuenta dividida por la cantidad de empresas que se siguen, todo medido al costo. La compra se achica a lo que entra; si no entra ninguna acción, espera. Si todavía no hay nada puesto en esa empresa, se permite una acción aunque cueste más. Prueba: `python -m pytest -q tests/test_tope_empresa.py`.

## Cómo probar
1. Ejecutar `python3 -m pytest -q tests/test_nivel3.py tests/test_nivel3_ollama.py tests/test_ollama_express.py tests/test_revision.py tests/test_settings.py`.
2. Iniciar sesión como dueño y abrir «Parámetros › Inteligencia local (Ollama)».
3. Elegir `ollama`, `ollama express` o `gemini` en «Intérprete del nivel 2» y en «Quién propone en el nivel 3». Ollama necesita el modelo definido; Gemini, la conexión de IA activa en Parámetros › Motor de interpretación.
4. Iniciar una simulación y mirar la consola donde corre Broker: «IA: corte HH:MM preparado, N consultas» cuenta las del nivel 2 y las del nivel 3.
5. Tocar un corte en el gráfico de una empresa: el recuadro muestra la decisión, el valor estimado por el nivel 2 y el motivo que escribió el modelo.

### Aziz 0.5: venta existente sin un nuevo máximo

Ante falta de evidencia N2 (no un fallo de motor), la decisión de venta
de Aziz tiene un camino determinista común a los cuatro proponentes.
Una orden pendiente se conserva, una meta persistida puede evaluarse
sin proyección nueva, y no se repite la primera mitad si no hay evidencia
del segundo nivel. Un lote sin meta aplicable espera; los stops y el cierre
siguen teniendo prioridad, sujetos a la configuración de pérdidas.
Comisiones, delta y controles de una orden nueva siguen activos.
El rango informativo N2 nunca se usa como meta. Ver
[auditoría Aziz](../estrategias/aziz_auditoria_n2_n3.md).

## Delta de pérdida diaria por empresa (I-080, #117)

En Parámetros › Mis operaciones (junto a Ganancia mínima por operación), reemplaza «Permitir vender en pérdida». El importe se carga en pesos. Se consideran ventas confirmadas del mismo instrumento y rueda, netas de comisiones de compra y venta, asignando el costo residual proporcional a parciales. **Con delta $0 nunca se vende perdiendo ni por debajo de la ganancia mínima, aunque lo ganado hoy lo cubra** (decisión 229): el lote espera, también si tocó el stop o termina la rueda. Con delta $100 el piso del día es −$100 y lo ganado hoy suma margen: tras ganar $2.000, un stop puede perder hasta $2.100. Una venta por ganancia (Estocástico, canal, objetivo) siempre espera la ganancia mínima, sea cual sea el delta. El presupuesto se revalida al precio y cantidad de ejecución; no incluye ganancias previstas ni otros instrumentos. No veta compras por sí solo. Un stop que excede ese presupuesto queda retenido; el lote sigue expuesto a caída. No es garantía de pérdida máxima de la posición. Preferencias explícitas anteriores: Sí = vacío (sin límite); No = cero. Sin preferencia previa se propone cero. La opinión sobre lotes manuales sin saldo confirmado no autoriza pérdidas presupuestadas.

Si el límite retiene un lote, los demás de la empresa se siguen vendiendo (decisión 227). El corte dice por qué vendería el autor, cuánto perdería, cuánto lleva la empresa hoy y cuál es el límite. Prueba: `python -m pytest -q tests/test_delta_perdida_diaria.py tests/test_aziz.py tests/test_elder.py`.
