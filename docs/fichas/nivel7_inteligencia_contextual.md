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
