# I-041 · Log central de Broker

[Mapa de ideas](../ideas.md) · [Decisiones](../decisiones.md) · [Política de fallas I-040](informacion_incompleta.md)

## Propósito y alcance

El 19/12/2026 Roberto definió un único log para la primera versión. Debe permitir investigar tanto una interrupción como una compra o venta que se completó sin errores. Todos los niveles y componentes transversales registran sus eventos con criterios comunes. Las consultas separan las vistas de fallos, decisiones y operaciones mediante filtros sobre el mismo historial. Una eventual separación física se evaluará más adelante.

El log explica lo ocurrido. IOL sigue confirmando las ejecuciones y la conciliación mantiene el estado de la cuenta. Los análisis extensos pueden conservarse como evidencia vinculada al evento. Debe poder abrirse la versión usada en ese momento sin repetir el análisis con información posterior.

## Responsabilidades y dependencias

| Origen | Qué debe poder reconstruirse |
| --- | --- |
| Nivel 1 · Python | Técnica, parámetros, cobertura de datos, cálculo válido u omitido y motivo del fallo. |
| Nivel 2 · Proyección | Insumos usados y ausentes, horizonte, escenario, objetivo, incertidumbre, fundamentos y validez de la respuesta de Ollama. |
| Nivel 3 · Decisión | Intención, lote si corresponde, regla aplicada, alternativas consideradas y motivo de comprar, vender o esperar según el autor. |
| Nivel 4 · Cuidado del dinero | Decisión final y orden: qué pidió el autor, qué se aprobó, se achicó o se retuvo, con la cuenta y el motivo (decisión 230). |
| Nivel 5 · Orquestación | Inicio y fin del corte, fase de ventas o compras, alcance procesado, pendientes, confirmaciones y causa de una interrupción. |
| Componentes transversales | Consultas a IOL, actualización del grafo, históricos, conciliación, persistencia y recuperación. Identificar la fuente y la antigüedad efectiva de los datos. |

Registrar también los problemas que permiten continuar. Un dato ausente, una API inaccesible, un cálculo inválido o una etapa que no pudo terminar deben quedar localizables aunque nunca se haya generado una orden. Si un error impide varias etapas, enlazar las omisiones con el fallo original para distinguir una causa de sus consecuencias.

## Cómo organizar el registro

La clasificación siguiente es una propuesta de implementación. El requisito funcional es poder combinar los filtros y recorrer la secuencia completa.

| Agrupación | Datos consultables |
| --- | --- |
| Cuándo | Fecha y hora con zona, jornada operativa argentina, ciclo y corte. Distinguir hora del evento y hora de recepción si difieren. |
| Dónde | Nivel o componente transversal, servicio, técnica, fase, instrumento y lote cuando aplique. |
| Qué ocurrió | Tipo de evento, operación afectada, resultado, gravedad, motivo legible y detalle técnico sin secretos. |
| Qué se decidió | Estrategia global y versión vigentes al decidir, referencias a evidencia, regla, controles, acción y justificación. |
| Cómo se relaciona | Identificador de evento y vínculos con incidente de origen, análisis, decisión, solicitud, orden y ejecuciones parciales, según existan. |
| Qué queda por resolver | Estado de la incidencia, último cambio, acción tomada, fecha y evidencia de resolución. Separar simulación y operatoria real. |

Distinguir el **resultado** de la operación (completada, parcial, omitida o interrumpida), la **gravedad** del problema y el **estado de seguimiento** (por ejemplo, abierta, en revisión o resuelta). Una incidencia crítica resuelta debe seguir apareciendo al consultar los fallos críticos de ese día. Leer una alerta no la resuelve. Registrar los cambios sin borrar la causa original.

La clasificación no cambia las reglas de [continuidad y detención](informacion_incompleta.md). Si el almacenamiento central está caído, preservar el diagnóstico de contingencia previsto en el [motor](motor_decisiones_detalle.md) e incorporarlo al historial al recuperar el servicio, sin duplicarlo. No registrar credenciales ni tokens. Mantener los datos reales en el entorno privado.

## Consultas y ejemplos de aceptación

Usar ejemplos ficticios y probar las consultas con eventos de varias jornadas.

1. **¿Qué falló hoy?** Filtrar por jornada y tipo de incidencia, agrupar por nivel y componente y consultar tanto abiertas como resueltas. Al elegir solo pendientes, excluir las resueltas sin perderlas del historial.
2. **¿Por qué se detuvo el último barrido?** Abrir el último corte incluso si quedó incompleto. Si falló IOL durante ventas, mostrar la consulta fallida, las operaciones previas confirmadas y las compras que no llegaron a evaluarse. No confundir una fase omitida con cero oportunidades.
3. **¿Por qué se compró EDN?** Partir de la orden, recuperar la decisión y la versión de estrategia de ese instante, proyección, datos disponibles, controles y cantidad autorizada. Si la orden se ejecutó después de cambiar de estrategia, conservar la atribución original según [I-039](estrategia_global.md).
4. **¿Por qué se vendió un lote y se conservó otro?** Filtrar por instrumento y corte, distinguir cada lote y comparar sus fundamentos y objetivos. Separar decisión, envío, aceptación y ejecución efectiva. Dos ejecuciones parciales no constituyen dos decisiones.
5. **¿Qué problemas no detuvieron la jornada?** Localizar la técnica opcional fallida o la actualización de Gemini omitida, comprobar qué evidencia se usó y qué análisis continuaron. Una espera deliberada sin errores no debe aparecer como incidencia.
6. **¿Qué pasó después de un error?** Desde el incidente, recorrer el diagnóstico, la intervención o recuperación, la conciliación y el nuevo corte. Un reintento o una notificación repetida deben poder distinguirse de un fallo nuevo.

## I-042 · Semáforo y tablero diario

La consulta de alertas de la última revisión debe permitir identificar el corte, el componente afectado, el motivo y el impacto, con acceso al evento del log. Mantener los avisos críticos al detectarlos, sin esperar a actualizar el tablero. Conservar el vínculo entre [REA](REA.md), [ADI](ADI.md) y el detalle del corte.

Como propuesta visual, verde indicaría revisión completa sin incidencias, amarillo una limitación que permitió continuar y rojo una interrupción crítica. Si falta una confirmación, mostrar qué respuesta se espera. Si aún no hubo revisión, indicarlo expresamente. Diferenciar el resultado del último corte del estado actual de sus incidencias.

El tablero debería permitir seguir por día las compras, ventas, saldo inicial, saldo actual y ganancia o pérdida. El diseño, la frecuencia de actualización y las fórmulas se definirán durante el desarrollo. Antes de calcular los indicadores habrá que acordar qué se cuenta (órdenes o ejecuciones), cómo agrupar parciales, qué saldo comparar y cómo tratar aportes, retiros, costos y resultados realizados o pendientes. No deducir ganancias de la simple variación del saldo disponible.

## Estado e historial

I-041 queda definido funcionalmente para V1. I-042 conserva el alcance orientativo pedido por Roberto y queda abierto para diseño durante el desarrollo. No se fija tecnología, esquema físico, catálogo definitivo de estados ni prioridad de implementación. La minuta 05 sigue rigiendo las acciones ante cada falla.

### Seguimiento I-041/I-042 — auditoría de decisiones por corte y corrida (28/12/2026)

Necesidad del titular: poder comprobar que cada decisión, incluso una espera sin error, respetó las reglas de la estrategia seleccionada y distinguirla de una falla en la estimación, validación o ejecución. Propuesta funcional, pendiente de acuerdo: utilizar el detalle del corte en el gráfico y la calibración existentes, sin crear otra interfaz paralela. Mostrar por regla relevante el dato disponible a ese instante, umbral, resultado y motivo determinante; distinguir reglas no evaluadas de las incumplidas, y la señal técnica de la factibilidad económica (precio observado, gatillo, alcance, equilibrio y costos), cantidad, saldo, exposición, veto común y resultado de la orden/lote. Conservar versión, configuración y valores históricos efectivos; las técnicas recalculadas con parámetros actuales son solo una referencia y deben identificarse como tal. Distinguir propuesta, orden programada y ejecución efectiva, incluida cancelación o ejecución parcial. La ficha deberá permitir rastrear los registros originales, sin modificar la decisión de la estrategia.

Proponer un informe exportable por intervalo de jornadas, para todas las empresas y la estrategia de la corrida, con motivos de espera, señales, vetos, órdenes y ejecuciones, costos, beneficio realizado, valoración abierta, exposición, capital disponible y conciliación patrimonial. Marcar faltantes y procedencia de los datos; no presentar como auditoría histórica un recálculo con parámetros actuales. Revisar cobertura real del log antes de desarrollar. No se autoriza implementación en esta nota.

### Implementación aprobada — 28/12/2026 (decisión 226, #50)

La consulta de auditoría en el detalle del corte lee una proyección del mismo log por corrida, no otra fuente de decisión. Guarda en `broker_sim_audit` el id del log central, la evidencia exacta entregada al intérprete (incluido precálculo), escenario principal, datos de cartera relevantes, propuesta y controles; el resumen N4 indica el alcance evaluado. No se almacenan nuevamente las series de mercado completas ni se recalcula el corte. La compactación habitual no elimina esta evidencia. El seguimiento de órdenes consulta IDs exactos y fills hasta el último corte guardado de la fecha solicitada. Los snapshots anteriores pueden ofrecer solo un resumen o un log N3/N2 vinculado por orden; no se infiere N1 original ni se mezcla otra corrida. El estado terminal de una orden antigua puede no estar disponible.

El informe de Calibración se limita a la corrida operativa seleccionada, incluye cambios de autor dentro de ella y excluye las comparaciones. Datos por día y empresa, motivos determinantes, cantidades, órdenes y fills, costos, acumulados y variaciones patrimoniales, capital disponible y valoración de posiciones. Los registros compactos por decisión permiten localizar el corte original. Marcar cobertura parcial y ausencia de datos, en especial al actualizar una simulación en curso. Los importes del archivo JSON son centavos salvo los porcentajes, y la descarga debe mantenerse privada. Ver [manual](../manuales/auditoria_operativa.md). La captura de reglas detalladas se inicia con las compras nuevas de Elder; otros autores, revisiones y ventas conservan propuesta y veredicto, sin aparentar una evaluación regla por regla que no fue instrumentada.
