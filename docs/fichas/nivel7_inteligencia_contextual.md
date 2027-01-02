# I-095 · Nivel 7: grafo empresarial e inteligencia contextual

[Issue #139](https://github.com/robertosl77/broker/issues/139)

**Autoría de investigación: ChatGPT.** Aprobación del titular 31/12/2026. [Investigación original y laboratorio](../investigaciones/nivel7/README.md). Relacionado con #68, #69, #70, #95 y #138. No altera el nivel 6 (#66).

## Entregas independientes

1. **Perfil y grafo persistente de empresa (etapas 1 + 2 originales).** Identidad independiente del instrumento, relaciones dirigidas, evidencia, fecha de incorporación, vigencia e incertidumbre; visor por ícono al lado de agenda/archivo. Alta en seguimiento encola el enriquecimiento sin bloquear. Empresas existentes: reparación por lote y botón manual del visor, ambos usan el mismo servicio y permiten refrescar sin borrar lo previamente obtenido.
2. Calidad y conciliación del grafo de noticias: resolver duplicados, fuentes, fechas, entidades y acontecimientos. No reescribir las versiones anteriores.
3. Nivel 7 contextual: después de noticias → armado del grafo de noticias → verificación de grafos empresariales → inteligencia contextual → apertura. Ollama local puede interpretar la red y producir informe diario con evidencia, sin órdenes; en segunda etapa una actualización por hora solo ante novedades. Trabajo independiente/no bloqueante, conserva último resultado válido. Validar extracción semántica y recorridos.
4. Calibrar aporte de contexto (modo sombra) y recién luego integrar información ya procesada al motor mecánico. No decidir operaciones con un impacto hipotético.

## Fuentes y credenciales
Wikidata y SEC EDGAR, sin clave, fuentes base; fuentes primarias locales (CNV, informes, reguladores) complementan. GLEIF para identidad cuando haga falta; BYMA pendiente de validar acceso. Los proveedores que requieran clave tendrán el modelo de GNews en Parámetros: propietario, nombre editable, secreto cifrado, solo últimos caracteres, sustitución explícita y eliminación; no almacenar ni pedir claves para fuentes públicas. No activar servicios sin comprobar sus condiciones de acceso.

## Verificación en línea de tiempo
La verificación inicial es informativa, no barrera de apertura ni nuevo disparador. Informa perfiles ausentes, pendientes, parciales, con error o desactualizados. No afirma inteligencia contextual ejecutada hasta que exista ese proceso. El orden de la agenda y los informes serán parte de las entregas 1 y 3 respectivamente.

## Criterios de aceptación primera entrega
- Perfil público por entidad, instrumento separado, procedencia y antigüedad visibles, datos desconocidos explícitos. No inferir PRODUCE solamente de P1056.
- Alta no hace consultas de perfiles en el hilo de operaciones; cola durable, idempotente, con errores visibles y reintento manual. Conservación de perfil al archivar.
- Visor gráfico navegable con tipos y relaciones, posibilidad de crear/actualizar, falta de datos transparente. Una simulación con ticker inventado no se fusiona por semejanza.
- Batch de reparación en scripts y paso informativo de agenda. Pruebas aisladas y compilación. Sin interpretar noticias, predicción ni envío de órdenes.

## Primera implementación (31/12/2026, #139)
[Manual de uso](../manuales/grafo_empresarial.md). Cola durable y versionado por instrumento, identidad canónica CIK/QID cuando contrastada, dos adaptadores sin clave (SEC/Wikidata), hechos documentados de referencia, candidatos identificados, visor, batch, verificación de agenda y registro de fuentes/credenciales. No se aplica información empresarial a órdenes ni a simulaciones históricas. Decisiones de implementación: 30 días de vigencia inicial y revisión informativa desde 08:50; se conservan versiones previas. No se incorporaron proveedores con clave aún. La capacidad de extracción económica universal se mantiene pendiente.

## Revisión de Roberto en su instalación (31/12/2026)
**Observaciones y propuestas, sin autorización de desarrollo adicional.** El titular comprobó creación manual de EDN, sus relaciones, selección y filtro de nodos. Valoró positivamente el visor y la agenda. Observó que seleccionar ENRE no extiende el grafo y que la diferencia entre líneas sólidas y discontinuas necesita una referencia más evidente. También esperaba renovación automática tras 30 días: actualmente solo hay verificación de antigüedad, no encolado automático. En futuras entregas elegir la mejor vía de uso entre alternativas, no implementar todas por defecto.
- Visor: distinguir selección/detalle del recorrido real. Propuesta: expandir vecindad de cualquier nodo desde relaciones persistidas con identidad canónica, dirección, vigencia, fuentes y estado; limitar profundidad/nodos e impedir ciclos/repetidos; diferenciar entidades desconocidas de relaciones inexistentes. No hacer llamadas externas por cada clic. Pendiente alcance y prioridad.
- Leyenda: hoy está debajo del diagrama y explica continua = documentada; punteada = candidata. Propuesta: hacerla visible antes/junto al diagrama y distinguir también relaciones históricas (una fuente documentada no equivale a vigencia actual). Filtro actual por etiqueta y clase de nodo; no cambia la información guardada.
- Renovación: proponer que una revisión de vigencia encole los perfiles vencidos mediante la misma cola persistente, sin bloquear rueda, duplicar jobs ni reemplazar una versión válida por una consulta fallida; comprobar política y frecuencia de reintentos. Hoy el usuario puede actualizar manualmente o ejecutar el batch y los 30 días son un umbral, no borrado ni renovación.
- SEC: el aviso observado en EDN es genérico; puede corresponder a errores de red, respuesta o acceso, y no identifica la causa concreta. No necesita API key. Propuesta de mejora: diagnóstico útil sin secretos, conservando el resto del perfil y la evidencia.

## Devoluciones aprobadas y segunda entrega de interfaz/agenda (31/12/2026)
Roberto autorizó el recorrido de bajo costo, las mejoras de leyenda y la renovación automática; pidió dejar SEC para cuando se observe si vuelve a suceder. Decisión 288.
- [#141](https://github.com/robertosl77/broker/issues/141): exploración de vecindad local con un salto por clic, regreso por el recorrido, filtro y leyenda encima. Se consultan solo perfiles del seguimiento de la cuenta en el modo abierto. Por ID canónico, con equivalencia CIK/QID contrastada cuando no es ambigua; se conservan versiones de origen y evidencia. Relación histórica distinguible; no inventa expansión donde no haya datos ni consulta redes. Medición local sintética: 50 perfiles, 3.000 relaciones, 50 vecinos, mediana 6,90 ms y máximo 26,00 ms en 30 lecturas SQLite; sin incluir HTTP o renderización de UI.
- [#143](https://github.com/robertosl77/broker/issues/143): reemplaza el control exclusivamente informativo de la primera entrega. Desde las 08:50, la agenda Real encola los perfiles con versión vencida de empresas seguidas (incluye simuladas conocidas), una comprobación durable por día. Se respeta lo pedido hoy y el estado de cola. No se encolan los ausentes ni se altera la rueda. La consulta de estado no dispara la tarea.
- [#142](https://github.com/robertosl77/broker/issues/142): **diferida**. Investigar si el fallo SEC es episódico o recurrente; no atribuirlo al 31/12 sin verificar ni cambiar el proveedor ahora.
- Pendiente posterior: enriquecimiento de entidades que no tengan vínculos almacenados; fusión con noticias, extracción causal, Nivel 7 e informe de impactos. Ver [manual actualizado](../manuales/grafo_empresarial.md).

## Ampliación a empresas archivadas (31/12/2026, [#144](https://github.com/robertosl77/broker/issues/144))
Roberto pidió implementarlo en version-1 para evitar perder novedades interesantes. Decisión 289: el archivo retira de la operatoria, no del conocimiento. Se incluye en el universo local y en la revisión/renovación de las 08:50, el lote y el visor desde Archivadas de la misma cuenta y modo; se distingue la procedencia. No cambia estado de seguimiento ni consultas IOL. Los perfiles ausentes continúan con creación manual o por lote, y el reloj ficticio no activa renovación. Pendiente definir alcance de noticias/contexto para archivadas: que una noticia relevante pueda generar propuesta informativa de revisión, nunca reactivación u operación automática.
**Idea futura del visor (no implementada):** para entidades no empresariales (regulador, mercado, materia prima, sector) explorar relaciones de su tipo en el futuro grafo común; no crear falsos perfiles empresariales. Para una empresa relacionada sin perfil, considerar ofrecer su creación sin activarla para operar. Se evaluará tras comprobar la cobertura local.

## Obtención desde el visor y reparación masiva (31/12/2026, [#145](https://github.com/robertosl77/broker/issues/145))
Roberto solicitó ambas formas: obtener el perfil de una empresa conocida al seleccionarla en el recorrido (p. ej. desde otra empresa), y actualizar todos los grafos pendientes de su universo desde el paso de agenda, sin ejecutar un batch externo. Decisión 290. El botón individual aparece en el detalle de un nodo empresarial propio, si se puede identificar por el perfil existente o por coincidencia nominal exacta y única con el catálogo; la coincidencia nominal no fusiona perfiles. El visor relee la vecindad durante el proceso y conserva el camino; si no hay identidad común contrastada, permite explorar el perfil por separado. No se ofrece creación indiscriminada para mercados, organismos, rubros ni empresas desconocidas. El lote manual y el automático de 08:50 comparten el servicio de reparación: faltantes, vencidos y errores; se preservan perfiles vigentes sanos, solicitudes en curso y versiones guardadas. El lote manual es de la cuenta y modo visibles; el automático es global para conocimiento autorizado, deduplicado y con un intento por día. El reloj simulado no dispara tareas. Sin efectos en precios, seguimiento ni órdenes. **Esto reemplaza la exclusión de ausentes de la agenda de las decisiones 288/289.**

## Diagnóstico de identidad y recuperación de incompletos (31/12/2026, [#146](https://github.com/robertosl77/broker/issues/146), decisión 291)
Casos de prueba: un CEDEAR cuyo nombre incluye el tipo de instrumento; un emisor conocido con identidad de referencia y sin relaciones económicas. Roberto aprobó corregir búsqueda y diagnóstico antes de otro cambio grande y separar calidad de antigüedad. Buscar el nombre limpio y variantes acotadas; contrastar identidad mediante identificadores, nunca fusionar por nombre. Consultar directamente el CIK contrastado si existe. El diagnóstico por proveedor y fase se conserva por separado en el último intento, incluye HTTP/transportes/no coincidencia y se puede copiar del visor aun sin perfil. No se guardan secretos ni respuestas crudas. La causa exacta en la instalación todavía requiere un reintento del titular (#142).
La calidad mínima para considerar vigente un perfil inicial exige identidad contrastada, al menos una relación económica y ausencia de incidencias detectadas. Un perfil solo instrumento→emisor, con identidad candidata o fallos de fuente, aparece como incompleto; la tarea de las 08:50 lo reintenta en el siguiente día elegible, sin esperar 30 días. La misma acción manual/batch reutiliza la cola. Se preserva la última versión sana, y una incompleta puede crecer sin perder hechos/evidencia. Migración de estados de las versiones anteriores, sin actualizar sus fechas. La cobertura universal y el tipado adicional de propiedad Wikidata P1830 permanecen pendientes; no se introducen nuevas fuentes ni interpretaciones.

## Alcance ampliado aprobado (02/01/2027)

Decisión 300. Roberto amplió el objetivo inicial de la investigación de ChatGPT: además de entender el impacto de las noticias, Broker deberá hacer un estudio económico y operativo que permita revisar **qué empresas conviene investigar y seguir, por qué y para qué horizonte**. Esta es una base de diseño, no una funcionalidad implementada ni permiso para comenzar el desarrollo. Se mantiene la [investigación y laboratorio originales](../investigaciones/nivel7/README.md) intactos.

### Responsabilidades del Nivel 7

| Responsabilidad | Resultado esperado |
| --- | --- |
| Inteligencia contextual | Entender acontecimientos y consecuencias económicas directas e indirectas, favorables, adversas, mixtas o indeterminadas. |
| Descubrimiento | Encontrar candidatas fuera del seguimiento a través de noticias, cadenas económicas, productos, sectores y otros vínculos contrastados. Verificar identidad y distinguir empresa de instrumento negociable. |
| Evaluación del seguimiento | Estudiar si el universo actual sigue ofreciendo oportunidades; usar el tiempo sin compras/ventas y el historial operativo como indicios, no como regla automática de exclusión. |
| Horizonte | Fundamentar si una oportunidad merece estudiarse en intradiaria, mediano o largo plazo; un acontecimiento futuro puede justificar investigación anticipada, no una compra ni una subida cierta. |
| Renovación | Proponer mantener, incorporar, recuperar del archivo, reducir prioridad o archivar una empresa. No activar o retirar seguimiento automáticamente ni ignorar posiciones abiertas. |

La diferencia con los niveles operativos es **qué empresas estudiar y para qué horizonte**, frente a **cómo operar una empresa**. El informe no reemplaza a los autores, a sus proyecciones, a N3 ni al control/ejecución de N4. El Nivel 6 conserva su cometido de compensación. El Nivel 7 puede aportar evidencia para futuras decisiones por horizonte/lote, pero no las ejecuta ni modifica su regulación.

### Datos e interpretación

- Grafo de noticias: hechos, anuncios, previsiones y fuentes identificados; deduplicar artículos sin confundir noticias sobre un hecho con hechos distintos; conservar las fechas efectivas de disponibilidad.
- Grafo de empresas: identidad canónica y relaciones económicas tipadas, evidencias, vigencia y dirección; unir mediante identidad estable y no por nombre o rubro solamente. Rastrear empresas en seguimiento, archivadas y nuevas candidatas sin confundir descubrimiento con alta. Incluir efectos sectoriales e indirectos, limitados por las relaciones que realmente los sustentan.
- Históricos bursátiles: tendencias, rangos, comportamiento y datos efectivamente conocidos al momento del análisis, incluidos horizontes más largos.
- Historial de operaciones: frecuencia y resultados, último movimiento, oportunidades detectadas y factores que expliquen la inactividad cuando exista evidencia. No haber operado no equivale a no tener potencial: separar restricciones, falta de precios, falta de señal y distintos horizontes.
- Motor de interpretación IA independiente (Ollama local es candidato, no una decisión de proveedor/modelo). No se pretende enumerar reglas para cada acontecimiento posible: el software prepara entradas y comprueba salidas, la IA interpreta escenarios y explica el camino causal. El motor mecánico recibe conocimiento elaborado, no el trabajo semántico de leer noticias crudas.

Ejemplo hipotético: el anuncio de una futura misión tecnológica puede implicar oportunidades para fabricantes de componentes, proveedores indirectos o competidores. Hay que investigar el vínculo real, condiciones y fecha, riesgos de retraso o cancelación y relevancia económica de la actividad para el emisor. Coincidir en propietario, marca o sector no prueba una consecuencia favorable. No se trata de una predicción ni de una recomendación para un activo real.

### Informe y ejecución

El resultado previsto es un informe estratégico de oportunidades y amenazas: empresa/identidad, hipótesis y fundamentos, ruta de relaciones, fuente y momento de disponibilidad, horizonte y condiciones, incertidumbre y factores que invalidarían la conclusión; propuesta de revisión del seguimiento y motivos. Mantener una separación entre hechos confirmados, efectos estimados y escenarios futuros. La IA debe poder abstenerse cuando no haya evidencia suficiente.

Se conserva el orden de la línea de tiempo ya acordado: noticias → grafo de noticias → verificación/renovación de grafos empresariales → informe del Nivel 7 → inicio de rueda. El proceso es asíncrono e independiente de los cortes operativos; el informe inicial se prepara antes de la apertura sin bloquearla. En una segunda etapa, explorar novedades cada hora y reinterpretar solo ante cambios relevantes, conservar último resultado válido y dejar explícita su antigüedad. Revisar disponibilidad y vigencia al consumir. Definir si cambios materiales de históricos u operaciones dispararán una nueva interpretación. No introducir llamadas a IA en cada corte ni órdenes automáticas.

### Estado y punto de reanudación

Relectura del 02/01/2027: la entrega empresarial está operativa como infraestructura inicial, con cobertura parcial y verificaciones pendientes (#139, #142). El laboratorio original pasó las 13 pruebas aisladas al retomarlo; prueba recorridos y relaciones estructuradas con ejemplos hipotéticos, no comprensión semántica de texto libre ni capacidad predictiva real.

1. **Retomar por el grafo de noticias.** Auditar duplicados, entidades sueltas, fechas, cobertura y fuentes (#68, #138). En la revisión previa, `backend/news_free.py::en_el_grafo` combinaba las noticias gratuitas para visualización; falta comprobar y cerrar su integración con las entradas persistidas que consumen los motores. La renovación empresarial incluye archivadas, pero la selección de empresas para las consultas de noticias favorece el seguimiento activo: ampliar cobertura contextual de modo que el archivo no sea pérdida de conocimiento.
2. **Conciliar ambos grafos:** identidad, acontecimientos, fechas, roles, direcciones y relación económica; no perder versiones ni evidencia anterior. Ensayar detección de impacto directo/indirecto, casos ambiguos y ausencia de evidencia, incluyendo empresas archivadas y candidatas desconocidas.
3. **Diseñar y probar N7 IA:** fuentes de datos e historial, contrato estructurado, informe estratégico, trazabilidad y latencia de fondo (#69). Definir universo de descubrimiento, frecuencia y límites de consultas, criterios y método de comparación entre empresas y horizontes, evidencia operativa mínima, modelo/proveedor, persistencia y forma de presentación. No imponer umbrales de inactividad o rendimiento sin acordarlos.
4. **Medir en modo sombra y calibrar** (#70) antes de integrar el contexto estructurado a motores (#95). Separar conocimiento disponible al decidir de resultados posteriores; medir calidad de identidad, rutas, cobertura y razonamiento, así como utilidad, errores y costo/latencia. No prometer capacidad predictiva ni rendimiento.

Este orden expresa dependencias técnicas para recuperar el hilo, no una autorización de implementación ni una nueva prioridad frente a incidencias urgentes. Leer esta sección al retomar, contrastar la rama vigente y las issues, y aprobar cada entrega independiente antes de programarla.
