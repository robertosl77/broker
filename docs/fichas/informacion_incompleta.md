# Minuta 05 · Información incompleta entre componentes

**I-041.** Las incidencias, confirmaciones y resoluciones se consultan en el [log central de todos los niveles](log_central.md).

[Mapa de ideas](../ideas.md) · [Decisiones](../decisiones.md) · [Revisión del backend](revision_backend_v1.md)

**I-040 · Cierre funcional del 19/12/2026.** Fuente principal: definiciones de Roberto sobre fallas de IOL, Ollama, Gemini, técnicas Python e histórico anual. Aplica a la preparación de la jornada y a los barridos de ventas y compras. Esta especificación no habilita operaciones reales. Los nombres de estados y campos son ilustrativos.

## Propósito y alcance

Broker debe aprovechar evidencia parcial cuando sigue siendo suficiente, explicar cada omisión y detener la ejecución en curso cuando falla una dependencia crítica. Una interrupción del ciclo deja disponibles el diagnóstico, las alertas y el seguimiento que pueda realizarse con seguridad. Las órdenes ya recibidas por IOL pueden seguir activas o ejecutarse durante la interrupción.

## Orden de evaluación

1. El [orquestador](orquestador.md) identifica jornada, ciclo y corte. Fija la [estrategia global y su versión](estrategia_global.md) para el ciclo completo. Recupera el estado y concilia con IOL antes de operar.
2. En cada etapa prevalece cualquier fallo crítico. Interrumpir el ciclo, impedir nuevas emisiones, modificaciones y cancelaciones automáticas y avisar a los demás procesos del mismo ciclo. Si falla durante ventas, no iniciar compras. Conservar los efectos confirmados y marcar los envíos en tránsito para conciliación.
3. Al preparar la jornada verificar la cobertura de noticias del día anterior. Si falta, aplicar la confirmación de inicio. La autorización solo cubre ese faltante.
4. Para cada instrumento, intención y horizonte, comprobar las dependencias declaradas por la estrategia. Una carencia obligatoria bloquea las decisiones que dependan de ella. Continuar las evaluaciones independientes si no hay falla crítica.
5. Con evidencia suficiente, entregar los insumos válidos junto con sus limitaciones. Antes de generar y enviar una orden, volver a validar vigencia, ventana, estado del ciclo, saldo, reservas, tenencias, exposición y [controles comunes](controles.md). Continuar el análisis nunca implica emitir automáticamente una orden.

## Matriz de incidentes

| Evento observado | Alcance y acción | Evidencia que se conserva |
| --- | --- | --- |
| IOL falla al autenticar, consultar cotización, curva, histórico, saldo, cartera, órdenes o ejecuciones | Crítico. Interrumpir el ciclo aun si existe una copia local. No reemplazar la lectura operativa por otra fuente. | Consulta afectada, instrumento si corresponde, hora y último resultado confirmado. |
| IOL rechaza una operación o falla al recibir, modificar o cancelar una orden | Crítico. Detener el ciclo. Distinguir rechazo explícito de resultado desconocido. | Solicitud, referencia externa si existe, respuesta y reservas comprometidas. |
| Ollama no responde o entrega una salida inválida en nivel 2 o 3 | Crítico. Detener el ciclo. No reutilizar una proyección anterior ni improvisar la decisión con indicadores aislados. | Nivel, solicitud, versión, corte y causa de invalidación. |
| Gemini falla durante la jornada o agota su cuota | Continuar con el último grafo válido, señalar la brecha y dejar la actualización pendiente. | Última cobertura efectiva, intervalo sin verificar, fuentes y versión del grafo. |
| Al inicio faltan las noticias del día anterior | Pausar la habilitación operativa y pedir confirmación. | Cobertura faltante, respuesta, momento y jornada afectada. |
| Falla una técnica Python | Registrar la incidencia, aislar ese resultado y evaluar las demás técnicas. Si era indispensable, bloquear solo las decisiones dependientes. | Técnica, parámetros, datos de entrada referenciados, error y resultados aprovechables. |
| Serie anual disponible con huecos o ajuste por split pendiente | Continuar donde alcance la cobertura válida. Excluir cálculos que dependan de tramos no comparables. | Serie original, huecos, factor verificado si existe y versión normalizada. |

**Distinciones para desarrollo.** Un error de la API al pedir el histórico es crítico. Una serie entregada correctamente con menos ruedas de las esperadas se evalúa por cobertura. Un mercado cerrado o un instrumento sin operaciones según una respuesta válida no implica una caída de IOL. Sin precio utilizable se difiere ese instrumento. Si falla la obtención de la cotización requerida, se interrumpe el ciclo. Un control interno que impide comprar por falta de saldo tampoco equivale a un rechazo de IOL.

Una respuesta válida del modelo que explica que la evidencia es insuficiente impide la orden dependiente. Distinguirla de una respuesta ilegible o inválida. Registrar por separado una decisión fundada de ESPERAR, una evaluación imposible y una operación interrumpida.

## Noticias y confirmación de inicio

La confirmación es excepcional y solo se aplica a la brecha indicada. El [arranque ordinario es autónomo](orquestador.md). Si se recupera la cobertura, revalidar el inicio sin esperar una respuesta. Conservar siempre la pausa manual.

El [componente de noticias](noticias.md) conserva el grafo entre jornadas. Verificar la cobertura del período pendiente desde la última actualización exitosa, incluidos los intervalos sin rueda. Una búsqueda completada sin novedades constituye cobertura. Una consulta fallida deja un intervalo desconocido. La hora del último intento no acredita cobertura.

Mostrar, por ejemplo, «Faltan las noticias de ayer. La última actualización completa fue el jueves a las 18 h. ¿Querés continuar esta jornada con la información disponible?».

- **Continuar** permite evaluar con la cobertura declarada. Registrar la decisión para la jornada y la brecha informada. Mantener el aviso mientras siga pendiente. No extender el permiso a futuras jornadas ni a fallos críticos.
- **No continuar** o falta de respuesta mantiene suspendidas las nuevas operaciones mientras persista el faltante. Si se completa la cobertura, volver a validar el inicio. Registrar cómo se resolvió.
- Si la actualización intradiaria falla, reutilizar el grafo persistido sin afirmar que no hubo noticias. Si tampoco existe un grafo utilizable, declararlo ausente y evaluar las dependencias. Nunca fabricar un grafo vacío como prueba de normalidad.

Recuperar las tareas pendientes respetando la cuota, eliminar duplicados y conservar la versión usada en cada corte. Si llega una corrección material antes del envío, recalcular la decisión afectada. Para calibrar, conservar qué se sabía al decidir.

## Responsabilidades y contrato de información

El nivel 1 calcula las técnicas Python individualmente. El [nivel 2](contrato_nivel_2.md) interpreta los resultados válidos y proyecta por intención y horizonte. El [nivel 3](motor_decisiones_detalle.md) evalúa objetivos, cartera y condiciones de la operación. El nivel 4 coordina el ciclo, propaga las interrupciones y publica el resultado.

Cada componente debe permitir identificar el origen, instante efectivo, corte, versión, cobertura, validez, motivo de ausencia y referencia a la evidencia. Distinguir valor cero, dato ausente, dato vencido y cálculo fallido. Propagar esas diferencias hasta la decisión final.

El JSON de la [estrategia](estrategias.md) declara insumos obligatorios y complementarios, ámbito de uso y mínimos de cobertura o vigencia cuando correspondan. Los criterios se versionan con la estrategia. Ningún JSON puede rebajar la criticidad de IOL u Ollama, omitir la confirmación inicial o anular controles comunes. La actualización intradiaria de Gemini no constituye por sí misma un requisito universal.

Ejemplo ficticio de semántica para el futuro esquema, sin modificar el formato actual ni atribuir requisitos a un autor.

```json
{
  "intencion": "COMPRA",
  "horizonte": "intradiario",
  "obligatorios": [{"tecnica": "media_movil", "barras_validas": 20}],
  "complementarios": ["volumen_relativo", "subgrafo_noticias"]
}
```

Si falla volumen relativo y hay 20 barras comparables, seguir y advertir. Con 19 barras válidas, omitir esa evaluación de compra y explicar qué falta. Evaluar una venta independiente con sus propios requisitos. No rellenar barras, inventar factores de split ni cambiar de estrategia para salvar el análisis.

## Recuperación después de una interrupción

El ciclo interrumpido queda cerrado con su causa. Para instrumentar la recuperación automática se propone el siguiente procedimiento operativo.

1. Mantener visible la incidencia y comprobar que el servicio volvió a responder con datos válidos. Una prueba de disponibilidad no vuelve a enviar órdenes.
2. Recuperar solicitudes por identificador y conciliar con IOL órdenes activas, rechazos, ejecuciones parciales o totales, vencimientos, cancelaciones, reservas, tenencias y saldo utilizable. Aplicar cada ejecución una sola vez.
3. Si se perdió la respuesta a un envío o cancelación, conservar la incertidumbre y los recursos comprometidos. No reenviar ni suponer que el vencimiento, la cancelación o el rechazo ocurrieron. Si no se puede resolver la discrepancia, dejar el bloqueo y solicitar revisión.
4. Una vez restablecidos los controles, iniciar un ciclo nuevo dentro de la ventana válida con datos frescos, estrategia vigente y ventas antes de compras. No reproducir cortes omitidos ni completar una decisión vieja. Conservar la atribución original de órdenes previas según I-039.

Ejemplo ficticio. Se envía una compra de 10 unidades y se pierde la respuesta. Al reconectar, IOL informa 4 ejecutadas y 6 pendientes. Registrar 4 en la posición y conservar la reserva por 6 según la conciliación. No enviar otra compra de 10 ni otra de 6. Si la orden sigue sin poder identificarse, informar resultado incierto.

## Registro, alertas y calibración

Por incidente registrar fecha y hora con zona, jornada, ciclo, modo, etapa, componente, instrumento y operación si existen, estrategia y versión, causa, alcance, evidencia disponible, acción tomada y resultado. Vincular confirmaciones, intentos de recuperación y resolución. Evitar credenciales y datos sensibles en mensajes de diagnóstico.

La sección de alertas debe permitir entender qué falló, cuándo, qué operación afectó, si se continuó o se bloqueó y si se necesita una respuesta. Vincular la alerta al detalle técnico. Mostrar la última actualización válida y la recuperación. Una alerta leída no implica que se resolvió el problema.

El [ADI](ADI.md) identifica las limitaciones de cada análisis. El [REA](REA.md) resume el corte, las omisiones y el alcance de la interrupción. En [calibración](calibracion.md) conservar también las evaluaciones omitidas y las decisiones con información parcial. No incorporar retroactivamente noticias o correcciones posteriores como si hubieran estado disponibles. La sección general de reportes queda registrada por separado en el mapa.

## Objetivos y pruebas de aceptación

Validar con servicios simulados y datos ficticios. Para cada caso comprobar el estado del ciclo, los envíos registrados, el detalle de la incidencia y la alerta visible.

| Prueba | Resultado esperado |
| --- | --- |
| Gemini sin cuota a mitad del día con grafo persistido | Continúa la evaluación, identifica la versión anterior y deja la actualización pendiente. |
| Inicio sin cobertura previa, con aceptación, negativa y silencio en pruebas separadas | Solo la aceptación permite operar con esa brecha. La confirmación no se hereda al día siguiente. |
| Gemini falla y luego falla IOL, incluso con autorización inicial | Prevalece IOL. Se interrumpe el ciclo y se conservan ambas incidencias. |
| Técnica opcional fallida y técnica obligatoria fallida en ensayos separados | La primera admite análisis parcial. La segunda bloquea las decisiones dependientes. |
| Histórico corto, split sin confirmar y error de API en ensayos separados | Solo usar tramos suficientes y comparables en los dos primeros. Interrumpir en el tercero. |
| Ollama inválido en nivel 2 durante ventas o caído en nivel 3 durante compras | Se corta el ciclo en el punto del fallo. No hay nuevas órdenes ni sustitución por resultados previos. |
| IOL rechaza una orden o no confirma una cancelación | Ambos interrumpen. Solo el resultado incierto queda pendiente de confirmación externa. |
| Reinicio tras envío incierto con ejecución parcial | Conciliar sin duplicados y conservar reservas. Repetir la conciliación no altera el resultado. |
| Recuperación fuera de horario o con discrepancia sin resolver | Ningún envío atrasado. Registrar la causa que impide reanudar. |

## Historial y alcance pendiente

El 19/12/2026 se cierra el punto E de la revisión posterior de I-035. I-040 reemplaza las pautas anteriores que permitían continuar el mismo ciclo tras fallas de IOL u Ollama. Se mantienen I-036 a I-039 en sus respectivos ámbitos. Quedan para desarrollo el esquema JSON definitivo, los plazos y comprobaciones de recuperación, la persistencia y las pruebas con simuladores. Sin prioridad de implementación asignada.
