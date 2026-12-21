# I-070 · Integración y comunicación entre niveles (V1)

Titular Roberto, 21/12/2026: consolidar la comunicación de los cuatro niveles, registrar los hallazgos en las bases e issues y comenzar una tarea. Trabajo aislado en rama propia desde version-1, por indicación expresa del titular; no fusionar sin autorización.

[Decisiones](../decisiones.md) · [Mapa](../ideas.md) · [Orquestador](orquestador.md) · [Contrato de nivel 2](contrato_nivel_2.md) · [I-040](informacion_incompleta.md) · [Seguimiento general #54](https://github.com/robertosl77/broker/issues/54)

## Qué está conectado hoy

1. El nivel 4 identifica cuenta, rueda, corte, estrategia y parámetros; procesa ejecuciones confirmadas del intermediario simulado. Orden de evaluación: ventas antes que compras; para cada lado, revisar órdenes pendientes antes de nuevas propuestas.
2. El nivel 3 reúne cotización, curva, histórico y noticias para pedir al nivel 2 una proyección por instrumento/intención/horizonte. Nivel 2 ejecuta técnicas del nivel 1, que devuelve resultados VALIDO/OMITIDO/FALLIDO con cobertura, parámetros y motivos. Medias móviles (1D) y RSI (1D/5min, decisión 110) están implementados; el intérprete de prueba solo usa medias móviles.
3. Nivel 2 interpreta evidencia válida con Ollama/Gemini y el contexto del subgrafo al corte (100), sin buscar noticias en cada corte. Entrega escenarios, extremo por intención, recorrido, incertidumbre, motivos y referencias; no propone órdenes.
4. Nivel 3 recibe la proyección y la situación de los lotes y órdenes pendientes; propone operar, esperar o mantener/modificar/cancelar. Python valida y ajusta/veta mediante controles vigentes. La IA no controla saldo ni límites monetarios.
5. Se entrega una orden admisible al intermediario simulado. La orden no equivale a ejecución: cada ejecución confirmada actualiza cantidades, lote, gastos, saldo y reservas. Retornan al nivel 4, log, panel y siguiente corte. IOL real continúa pendiente.

El precálculo actual permite consultas de IA antes de abrir la transacción; quedan pendientes su identidad exacta y revalidación. No alcanzar una meta no implica un fallo técnico, ni tocar un precio garantiza una ejecución.

## Plan de consolidación autorizado; tareas y criterios

Prioridad inicial: #76 (contrato). El orden de las demás tareas es una propuesta de trabajo, no una nueva regla de negocio ni autorización de implementarlas todas en paralelo.

| Tarea | Hallazgo y verificación | Estado |
| --- | --- | --- |
| [#76 — Contrato N2→N3](https://github.com/robertosl77/broker/issues/76) | La versión inicial del validador aceptaba un objetivo de -200 centavos, un punto de -1 y una hora inválida. Validar importes, tiempo, estado, estructura, extremo por intención y coherencia del recorrido; rechazo crítico I-040 sin orden dependiente, admitir parcial/indeterminado válidos. | Primera entrega implementada y probada en rama; faltan proveedores reales y puntos pendientes del contrato. |
| [#77 — Contexto/evidencia](https://github.com/robertosl77/broker/issues/77) | Precálculo identifica símbolo, intención y corte pero no toda la versión de entrada. Ejemplo 10:40 con S1/G1 y cambio a S2/G2 antes de guardar: no atribuir una proyección a versiones no usadas. Fijar estrategia por corte, comprobar firma de contexto/rueda/cartera, preservar trazabilidad y no incorporar evidencia futura. | Pendiente; coordinar #51, #28, #29 y #69. |
| [#78 — Faltantes](https://github.com/robertosl77/broker/issues/78) | N2 filtra válidas; no se ve una validación explícita de obligatoriedad de técnicas. Complementaria ausente: análisis parcial si suficiente; indispensable ausente: no evaluable dependiente; IA inválida: interrupción crítica. Definir contrato de obligatoriedad por estrategia, sin inventar técnicas obligatorias. | Pendiente. |
| [#79 — Interrupciones y trazabilidad](https://github.com/robertosl77/broker/issues/79) | Si la VENTA A se envía y falla análisis de VENTA B, detener resto de ventas/compras, conservar A; el aviso de no haber tomado decisiones puede ser inexacto. Diferenciar evaluadas, órdenes enviadas, ejecuciones y omitidas; trazar N1→N2→N3→orden→ejecución→lote. | Pendiente. |
| [#80 — Latencia de la cadena](https://github.com/robertosl77/broker/issues/80) | Medir por nivel, instrumento e intención, revisiones, bloqueos, precálculos descartados, cortes omitidos y redundancia de técnicas entre cálculo y registro. | Pendiente; coordinar #55, #69 y #70, no sustituir decisiones de otros trabajos. |

## Hallazgos relacionados registrados previamente

Estos cinco pendientes no se implementan con #76 ni se reasignan a V2 automáticamente.

| Issue | Descripción y ejemplo reproducible |
| --- | --- |
| [#71 — Actualización manual incremental](https://github.com/robertosl77/broker/issues/71) | Histórico 65/65, incremental 0/35, fuera de horario: el botón debe poder solicitar el flujo incremental extraordinario pendiente sin reiniciar el histórico o saltar exclusión, permisos y límites de cuota. No atribuir cobertura a un refresco general independiente. |
| [#72 — Próxima actualización](https://github.com/robertosl77/broker/issues/72) | Hora virtual 10:38, real 19:40, única clave en espera hasta 20:40 real. A ritmo 1:1, si la rueda permite el horario, explicar primera posibilidad virtual ~11:38; distinguir tarea que espera de proveedor bloqueado, alternativa disponible y agenda cerrada. |
| [#73 — Estado compartido IA](https://github.com/robertosl77/broker/issues/73) | Worker recibe 429 de Clave 1 a las 10:00, alterna a Clave 2; el panel/API y noticias deben conocer el mismo enfriamiento de Clave 1 hasta el momento real autorizado para reintento, sin exponer claves. |
| [#74 — Continuidad de lotes](https://github.com/robertosl77/broker/issues/74) | Cuenta ficticia: lunes compra 10 acciones, martes debe seguir con las 10, sus costos y efectivo si continúa la misma simulación. No volver a regalar capital inicial; no arrastrar órdenes vencidas. Diferenciar nueva jornada de reinicio explícito desde cero. Decisión 108: no forzar venta al cierre. |
| [#75 — Documentación vigente](https://github.com/robertosl77/broker/issues/75) | Revisar manual de noticias (una clave vs varias, consumo nivel 2), I-064 (control pasó de compra a venta), I-065 (saldo y controles Python), manuales de niveles y simulación; conservar historial y distinguir vigente, pendiente y V2. |

## Pruebas y alcance de #76

- Validador común para intérprete de prueba, Ollama y Gemini: precio concreto interno en centavos enteros positivos (no booleanos), objetivo positivo o nulo en PARCIAL, momento nulo si no estimable, estado INDETERMINADO sin escenarios. Identificadores únicos, principal booleano, campos y listas requeridos.
- Las horas conocidas son ISO con zona ART (-03:00), dentro del mismo corte/rueda hasta 16:30, cronológicas. El primer punto es CORTE y coincide con cotización y hora de entrada; el resto corresponde al recorrido posterior. El objetivo COMPRA no puede superar los precios del recorrido ni el objetivo VENTA quedar por debajo. Se valida la coherencia sin derivar alternativas ni exigir una malla de precios o que cada extremo esté dibujado.
- Una respuesta inválida no se arregla inventando un precio/hora. El flujo registra ERROR/SALIDA_INVALIDA (o fallo de interpretación) e interrumpe I-040. Una respuesta parcial válida se conserva, no se sacrifica la distinción con INDETERMINADO.
- El formato del rango de precios/intervalo temporal aún no está concretado en la implementación de los proveedores; primera entrega valida puntos con precio concreto. Un punto sin precio y con rango no se usa como entrada operativa (se rechaza hasta definir el contrato). Queda pendiente acordar el formato/consumo de rangos, consistencia exacta de referencias de evidencia y evaluar errores de escala en puntos futuros con pruebas reales. No se añade una regla económica de tolerancia.
- Pruebas reproducibles: `python -m pytest -q tests/test_nivel2_contrato.py tests/test_nivel2.py tests/test_ollama.py tests/test_gemini.py tests/test_nivel3_ollama.py tests/test_revision.py`. Los falsos intérpretes de pruebas anteriores que ya contradecían la especificación se corrigieron manteniendo los casos de negocio. Ensayos simulados de ambos proveedores demuestran que una salida inválida corta una venta antes de iniciar compras y no envía nuevas órdenes.
- Suite backend (excluyendo dos tests del panel Playwright): 208 aprobados; incluye 24 nuevos casos. Pendiente: ejecutar con proveedores reales y panel de titular, y tareas #77–#80. No se altera la estrategia ni se habilita ejecución real.
