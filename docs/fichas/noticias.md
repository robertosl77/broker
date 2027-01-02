# Noticias nacionales e internacionales

> **Auditoría V1 (19/12/2026):** consultar [revisión del grafo de noticias](revision_grafo_noticias_v1.md) para las brechas comprobadas entre I-011 y el código actual, el orden de implementación y las pruebas de aceptación.

> **I-040 · Minuta 05 cerrada.** Aplicar la [política de información incompleta](informacion_incompleta.md) para fallas críticas, confirmación inicial, continuidad parcial y registro de incidencias. Prevalece sobre pautas anteriores incompatibles.

[Mapa de ideas](../ideas.md#registro-de-ideas) · [ADI](ADI.md) · [REA](REA.md)

> **Decisión 187 (24/12/2026):** las noticias se usan según el libro de cada autor: Murphy no, Aziz las exige, Connors no por ahora y Roberto IA con reglas propias. Se analizan solo cuando cambian y queda una «tendencia de noticias» por empresa. Ya está la tendencia y la exigencia de Aziz (decisión 189); falta Roberto IA. Ver [decisiones](../decisiones.md).

## Propuesta I-007 · 2026-12-19

Buscar en medios argentinos e internacionales novedades relacionadas con las empresas en cartera y las que están en seguimiento como posibles compras. El propósito es aportar contexto al ADI y al resumen de noticias del REA.

Se propone usar Gemini mediante una clave de API para el barrido. La frecuencia de búsqueda se configura en minutos, independientemente del intervalo de análisis de precios. El valor inicial propuesto es 60 minutos. Si se cambia a 30, el barrido pasaría a realizarse cada media hora.

## Entrada del nivel dos

El nivel superior selecciona para cada empresa las noticias directas y las de su rubro, incluidas las sectoriales que afectan a la empresa aunque no la mencionen. Las entrega al nivel dos mediante un grafo de noticias como contexto para proyectar el precio junto con las señales técnicas.

La búsqueda de noticias y el análisis de precios tienen frecuencias independientes. Por ejemplo, si se analiza cada cinco minutos y se buscan noticias cada hora, los análisis intermedios reutilizan las últimas noticias disponibles. Para reproducir un corte histórico, usar únicamente las que estaban disponibles entonces.

## Grafo de noticias

[I-008](../ideas.md#registro-de-ideas) · Requisito aprobado el 19/12/2026. El nivel dos debe recibir un grafo que permita identificar acontecimientos que beneficien o perjudiquen a la empresa, directamente o mediante relaciones con empresas, sectores, proveedores, clientes, competidores o países, incluso si la noticia no menciona a la empresa. El impacto puede ser positivo, negativo o incierto. Las relaciones pueden ser comerciales, sectoriales, económicas, políticas o geográficas.

## Componente transversal de conocimiento financiero (Python)

I-011 · El nivel de noticias es independiente y paralelo a la jerarquía de análisis de precios. Mantiene un grafo persistente de conocimiento financiero, no un árbol estricto ni una lista de artículos. Python coordina la investigación mediante Gemini, la validación, deduplicación, persistencia y consulta. El ejecutor y la tecnología de almacenamiento quedan pendientes. El nivel tres consulta el grafo disponible y su cobertura sin disparar actualizaciones. El componente de históricos anuales consume los eventos corporativos verificados antes de normalizar las curvas; ver [ADI](ADI.md#componente-python-de-históricos-anuales-i-012). Quedan explícitamente pendientes el disparador de la primera generación y quién programa las actualizaciones posteriores.

### Entradas y contenido

- Último grafo persistido, incluso de días anteriores; si no existe, iniciar la carga histórica.
- Empresas en cartera y seguimiento, altas y bajas de interés, contexto sectorial, económico y político; configuración de frecuencia y cuotas.
- Información estructural: empresas e instrumentos, sectores, países, proveedores, clientes, competidores y relaciones vigentes, incluidas las indirectas.
- Información temporal: noticias, cambios directivos, restricciones comerciales, acontecimientos económicos, políticos y sociales, expectativas del mercado, balances y calendario de eventos futuros.
- Eventos corporativos: instrumento, tipo, fecha efectiva, factor de ajuste y fuentes verificadas; distinguir anuncios de eventos efectivos. No inferir splits a partir de caídas de precios.
- Cada acontecimiento conserva fuentes, estado de confirmación (hecho, rumor, estimación o declaración), fecha del hecho, publicación, incorporación al sistema y vigencia; empresas afectadas, dirección, intensidad y duración probable del impacto, distinguiendo estimaciones de hechos.

### Inicialización histórica progresiva

Al primer arranque y al incorporar empresas nuevas, planificar investigaciones históricas por empresa, sector, tema y período. Como referencia inicial propuesta, cubrir doce meses de eventos corporativos y noticias relevantes, y relaciones estructurales vigentes sin límite de antigüedad. Priorizar eventos necesarios para normalizar precios, cartera, seguimiento y contexto general. No recuperar indiscriminadamente todos los artículos.

Python administra una cola interna persistente con tareas pendientes, en curso, completadas y fallidas, reanudable tras reinicios o agotamiento de cuota. Respetar límites de solicitudes y tokens de Gemini y retomar al restablecerse el cupo. **Decisión 96:** completar el histórico de todos los ámbitos activos antes de habilitar el incremental; el histórico puede avanzar a cualquier hora. La propuesta anterior de distribuir carga histórica y novedades simultáneamente queda reemplazada. Registrar cobertura general, por empresa y categoría, calculada sobre tareas planificadas y completadas, no sobre todas las noticias existentes. Exponer avance y faltantes para futura interfaz y consumidores; permitir funcionamiento parcial con advertencias explícitas y sin dar por verificados ajustes desconocidos.

### Actualización y conservación

Tras completar el histórico, actualizar incrementalmente todos los días, incluidos sábados, domingos y feriados, dentro del rango configurable Desde/Hasta en hora ART (inicial 09:30–18:00, frecuencia inicial 60 minutos). Investigar empresas en seguimiento o con tenencias, rubros y relaciones relevantes. Continuar la ronda pendiente antes de comenzar otra; al vencer el intervalo recuperar desde el último corte registrado, sin huecos, sin acumular rondas fuera de horario ni mientras haya pendientes. El servicio es independiente de la bolsa y la pausa operativa. Según la decisión 98, el horario se evalúa con el reloj virtual en Simulación con una rueda iniciada y con el reloj real ART en Real (o sin rueda). Los cortes de cobertura, las fechas de los hechos y las fuentes siempre son reales. La frecuencia transcurrida se proyecta al reloj elegido, sin reiniciar las rondas al cambiar de hora. Si Broker estuvo apagado, reanuda dentro del horario. El indicador distingue consulta histórica, incremental, pendiente y fallida (decisiones 96–97). Propuesta adicional: revisión semanal de vigencia y relaciones. No reconstruir el grafo cada cinco minutos. Incorporar hechos nuevos, actualizar los existentes, vincular múltiples fuentes al mismo evento y conservar versiones y fechas para reconstruir cualquier corte sin información futura.

Distinguir seguimiento activo de conservación histórica. Cuando una empresa deja cartera y seguimiento, desactivar su investigación específica sin borrar nodos, eventos ni relaciones; mantener su relevancia indirecta para otras empresas activas y permitir reactivación. Archivar información temporal vencida sin perder trazabilidad; conservar relaciones estructurales mientras sean válidas. No fijar un límite arbitrario de noticias: seleccionar por relevancia y vigencia.

### Salidas y consumidores

- Subgrafo relevante por empresa y corte para el nivel dos, con noticias directas e indirectas, contexto histórico, expectativas, eventos futuros, cobertura y faltantes. El nivel superior puede solicitarlo sin regenerar el grafo completo.
- Eventos corporativos verificados para el normalizador Python: fecha, instrumento y factor. Contrastar con el proveedor de cotizaciones y evitar ajustes duplicados; validar si IOL entrega series ajustadas correctamente. Gemini no es fuente suficiente para aplicar un ajuste financiero.
- Estado de carga histórica, última actualización exitosa y cobertura para seguimiento operativo y futura interfaz.
- Contexto para REA y versiones históricas para calibración.

Quedan pendientes los contratos de entrada y salida, esquema de grafo, persistencia, fuentes verificadas, política concreta de vigencia, cuotas reales, validación de frecuencias y tratamiento de nuevas oportunidades. La programación diaria del grafo queda definida por la decisión 96. No se implementa código en esta etapa.

## Pendientes y alcance

- Validar la disponibilidad de búsqueda web y las cuotas gratuitas del modelo antes de implementar. Mantener credenciales y datos privados fuera del repositorio.
- I-006 asigna a la [IA local mediante Ollama](estrategias.md) la interpretación de resultados técnicos. La búsqueda de noticias con Gemini sigue siendo una propuesta aparte.

Las propuestas siguen sin priorizar. No se activaron consultas ni alertas.

## I-067, I-068 e I-069 · Calidad, análisis desacoplado y calibración (21/12/2026)

Acordado con el titular: las noticias son contexto también para proyecciones intradiarias, no un motor de órdenes ni una garantía de acierto. Se inicia por la calidad del grafo y después se prueba el análisis precalculado y se mide su contribución. Los cortes de precios siguen cada 10 minutos y la actualización de noticias cada 60 minutos como valores iniciales configurables. Se mantienen las decisiones 96–98, 100, 107 y 109, la política I-040 y el aislamiento de cuentas. No se cambian reglas de inversión ni se activan órdenes.

### I-067 · Auditoría y mejora de calidad

[Resultados de auditoría comparativa del 21/12/2026](revision_grafo_noticias_v1.md#21122026--auditoría-comparativa-de-calidad-i-067-68).

[Issue #68](https://github.com/robertosl77/broker/issues/68)

1. Auditar una exportación original y otra actual si está disponible; registrar fecha, versión, métrica, denominador por tipo y cobertura por ámbito/ventana. Un `0% incremental` no implica defecto por sí solo: distinguir histórico pendiente, agenda, cuota, fallo, atraso y búsqueda realizada sin hallazgos. La cobertura de tareas no certifica exhaustividad de noticias.
2. Separar entidades duraderas (empresa, instrumento, persona, institución, sector, país y demás tipos que se definan) de hechos temporales. No exigir fecha de acontecimiento a las entidades. Medir completitud por tipo, fechas de hecho/publicación/incorporación/vigencia y precisión, no inventarlas. Una vigencia abierta no equivale a vencida; explicitar antigüedad, incertidumbre y limitación; mantener archivado definitivo en V2 (#35).
3. Revisar clasificación inconsistente, alias y duplicados sin confundir homónimos ni hechos diferentes; conservar referencias, fuentes, contradicciones y versiones históricas (#22, #36). Separar hecho confirmado, declaración, rumor y estimación; la confirmación del hecho no confirma el impacto. Una URL o grounding no prueba por sí sola la afirmación.
4. Representar cadenas de consecuencias: acontecimiento → entidad/relación intermediaria → empresa/instrumento afectado. Ejemplo ficticio: restricción comercial → fabricantes expuestos → posible reducción de ingresos; restricción → sustitutos → posible mayor demanda. No inferir automáticamente causalidad ni dirección por cercanía en el grafo. Cada impacto debe identificar hecho y afectado, ruta/relaciones, signo positivo/negativo/mixto/incierto, magnitud o intensidad y duración probable, horizonte (incluido intradía), confianza, fecha prevista/efectiva, vigencia, fuentes y justificación, supuestos/condiciones de invalidación; aceptar desconocidos explícitos, no inventar números ni ponderaciones. Distinguir signos contrapuestos y deduplicar la evidencia antes de agregar.
5. Investigar cobertura sesgada mediante una muestra contrastada de acontecimientos favorables, desfavorables y ambiguos; no imponer cuota de positivos/negativos. Evaluar fuentes verificables, independencia y afirmaciones sustentadas, duplicados, ramas indirectas relevantes, omisiones, límites de entrada y latencia de publicación → adquisición. No subir exportaciones privadas a GitHub.
6. Evidencia preliminar en `version-1` (764d436): `backend/news.py:graph_quality` computa fechas y duplicados sobre todos los nodos (incluye entidades); `is_entity` contempla cuatro tipos y contexto sin ancla temporal; `merge_graph` normaliza nombres pero no resuelve alias semánticos ni errores de tipo; `fetch_graph` exige citas pero el impacto persistido no contiene confianza ni camino causal explícito; `backend/nivel3/noticias.py:para_modelo` entrega impactos estimados, relaciones y hasta 25 elementos (configurable), sin justificación causal estructurada ni rutas completas garantizadas. Constituyen brechas de código a probar, no una auditoría del JSON original ni validación de resultados reales.

### I-068 · Análisis precalculado de noticias

[Issue #69](https://github.com/robertosl77/broker/issues/69)

Probar una evaluación del subgrafo por instrumento y, cuando sirva, por rubro al finalizar una actualización válida del conocimiento; también al cambiar evidencia relevante o vencer su vigencia. Independiente del corte de precios, reutilizable en los cortes de 10 minutos hasta un nuevo análisis aplicable. Gemini podría interpretar al procesar la actualización o Ollama hacerlo mediante tarea separada; modelo/proveedor, escala, contrato exacto, coste, frecuencia de regeneración y coordinación de recursos quedan pendientes de prueba (no adelantar la selección por función de V2 #64). Mantener grafo original, fuentes y subgrafo íntegros para inspección y calibración. No asumir que el proceso separado siempre reduce latencia: medir de extremo a extremo y consumo de cuota/tokens, incluyendo competencia por recursos.

Salida compacta por instrumento (rubro como contexto): dirección esperada positiva/negativa/mixta/neutra o incierta, intensidad, confianza, duración/horizontes, explicación breve de acontecimientos directos e indirectos y referencias estables a sus hechos/rutas/fuentes; marcar conflictos, cobertura incompleta, desconocido y caducidad. No reducir a un solo voto de sentimiento ni tratar falta de información como neutral. Persistir resultado inmutable con versión/huella del grafo y subgrafo, instrumento/rubro/cuenta, corte de conocimiento, hora de adquisición, fecha efectiva de disponibilidad del análisis, vigencia, modelo/prompt/configuración y limitaciones. Diferenciar la edad de noticias y del análisis. Reusar solo el último análisis disponible y válido al corte; no usar resultados futuros ni posteriores a una simulación histórica, ni confundir fecha de publicación con incorporación. Ante fallo o atraso conservar evidencia previa con advertencia y aplicar I-040; no publicar un análisis nuevo ficticio. No forzar búsqueda/análisis Gemini/Ollama dentro de cada corte.

Nivel 2 consume el resultado compacto como contexto junto con técnicas (no instrucción de compra/venta); nivel 3 sigue recibiendo la proyección, no el análisis bruto del grafo, conforme a decisión 100. Comparar contra el consumo directo de subgrafo existente como alternativa controlada. La función no sustituye el contrato vigente hasta probar utilidad, latencia y trazabilidad y contar con aprobación.

### I-069 · Calibración del aporte de noticias

[Issue #70](https://github.com/robertosl77/broker/issues/70)

Experimentar con proyecciones emparejadas para el mismo instrumento, corte, precios, técnicas, estrategia, modelo y configuración: A sin noticias, B con noticias (subgrafo original), C con análisis precalculado cuando esté disponible, sin cambiar decisiones originales ni emitir órdenes. Usar exclusivamente evidencia disponible a la hora del corte y sus versiones originales, sin resultados posteriores en el prompt; registrar casos no evaluables, fichas de cobertura/latencia y costes, salida y fundamento. Comparar dirección, error del precio proyectado, horizonte y extremos previstos según contrato del nivel 2, abstenciones, muestra por instrumento/volatilidad/tipo de acontecimiento, latencia y tokens; posteriormente contrastar decisiones hipotéticas y costos de ejecución de manera separada si corresponde. No concluir capacidad predictiva por una jornada o por volumen de logs; establecer tamaño de muestra/criterios de aceptación tras la auditoría. Ver [calibración](calibracion.md).

Orden: I-067 primero, I-068 después, I-069 para medir el aporte tras disponer de insumos reproducibles; se puede preparar el protocolo en paralelo. Las cuestiones abiertas conservan ese estado. No se cambia el código de ejecución con esta definición.

### Conciliación de la vista y navegación empresarial (decisión 302)
La vista y su JSON exportado reúnen las versiones de IA y las últimas notas gratuitas disponibles, sin modificar las instantáneas históricas ni confundir publicación, fecha del hecho y disponibilidad. La identidad por nombre completo y por tipo evita la fusión por subcadenas; si existe un perfil guardado del catálogo propio, puede abrirse la vista empresarial desde la empresa seleccionada. Las notas gratuitas incluyen archivo, conservan los límites de la decisión 255 y no acreditan la cobertura de I-040 ni ingresan al motor de decisiones. En la calidad se separan fechas desconocidas, enlaces de paso sin verificar, nodos aislados y referencias rotas. El botón de actualización de IA solicita una ronda de la cola normal, no una búsqueda general paralela. Ver [revisión](revision_grafo_noticias_v1.md#entrega-02012027) y [#150](https://github.com/robertosl77/broker/issues/150).

### Separación de adquisición e interpretación (decisión 303)
El grafo de noticias dejará de depender de Gemini para recolectar y actualizar información. La adquisición automática usará únicamente proveedores gratuitos de noticias mediante sus interfaces, incluida la adquisición existente de GNews, Ámbito y Yahoo. Gemini y los otros motores se conservan para interpretación en Parámetros → Motor de interpretación. Sustituir la antigua cola de búsqueda IA por el mecanismo de adquisición adecuado a las fuentes: cobertura real por período/proveedor/empresa, límites y reintentos, histórico alcanzable, incremental independiente de faltantes históricos imposibles, fuentes y fechas conservadas. Mantener datos históricos y manuales de IA como evidencia previa, no volver a pedirlos a la IA ni declarar cobertura ficticia. Revisar I-040 y las simulaciones antes de cambiar su comportamiento. Las notas se normalizan y enlazan como menciones; una consecuencia económica solo será interpretación posterior con evidencia. Ver [#151](https://github.com/robertosl77/broker/issues/151). La migración de adquisición se entrega a continuación; se conserva la navegación de 302.

**Implementación 02/01/2027 — #151.** El único trabajador automático de adquisición es `news_free.mirar`; ya no programa `news.run_due` ni solicita generaciones de IA. El botón Actualizar grafo encola el mismo flujo por fuente, también en reposo, con persistencia y control de duplicados. GNews admite una ronda diaria y espera ante fallos transitorios; no insiste ante rechazo definitivo de la clave/cuota. Yahoo y Ámbito mantienen consultas iniciales y novedades según Parámetros › Noticias (frecuencia y rango, dentro de la agenda de las fuentes). Ventana de búsqueda configurable, 4 días por defecto (1–30); no garantiza cobertura: se utiliza como pedido de GNews y filtro de RSS/Yahoo. Retención de notas gratuitas de 365 días; la vista limita las recientes y Descargar JSON incluye las asociaciones retenidas. Se usa el catálogo de seguimiento, archivo y posiciones conocidas. Cada intento guarda su ventana solicitada, alcance, resultado por consulta y hora; el panel informa fechas realmente disponibles y fallos, no tareas históricas de IA. Conserva los snapshots, fuentes, tareas y evidencia de IA anteriores; una solicitud legada aún en espera se convierte en solicitud de las fuentes. La carga manual explícita de evidencia sigue disponible, sin indicar avance de una cola retirada. I-040 conserva las decisiones/políticas y las pruebas de cobertura anteriores: una respuesta de las APIs no acredita cobertura del día anterior. No se autoriza operar automáticamente por un OK de fuente ni se cambian las estrategias. Las noticias gratuitas siguen fuera de las decisiones en el replay; la interpretación semántica se desarrollará en N7. Pendiente validar con proveedores reales y revisar la política de cobertura cuando se acuerde el contrato de N7.

### Copia del grafo (decisión 305)
[#153](https://github.com/robertosl77/broker/issues/153): copiar al portapapeles el mismo JSON de la exportación completa, no solo la vecindad visible. Respeta el acceso de la cuenta, informa resultado y no dispara adquisición.

**02/01/2027 — etapa 1 de conciliación semántica ([#138](https://github.com/robertosl77/broker/issues/138), decisión 307).** La identidad empresarial del visor/exportación se deriva del diccionario de los perfiles empresariales persistidos, no de similitud textual entre noticias. Se reúnen solo menciones que coinciden inequívocamente con un perfil contrastado; se preservan los instrumentos explícitos y las referencias, fuentes y descripciones. Los alias de origen noticioso no autorizan fusiones: coincidencias ambiguas o sin contraste se mantienen y se informan como pendientes. Las búsquedas del visor incluyen los alias del perfil; no se cambia todavía la búsqueda externa por API, la adquisición programada, el contexto operativo ni la historia. Artículos de un mismo acontecimiento y relaciones causales quedan para las siguientes etapas. [Base N7](nivel7_inteligencia_contextual.md#etapa-1--diccionario-empresarial-común).

**02/01/2027 — etapa 2 ([#22](https://github.com/robertosl77/broker/issues/22), decisión 308).** La vista y el JSON distinguen artículos con URL, afirmaciones previas y acontecimientos candidatos. La agrupación local exige compatibilidad temporal y semántica básica; los artículos siguen separados y se enlazan al acontecimiento sin perder fuentes. No se equipara fecha de publicación con fecha del hecho, URL distinta con fuente independiente ni similitud con confirmación. Las discrepancias relevantes y cadenas ambiguas impiden la unión y se pueden revisar. El indicador de afirmaciones sin fecha ya no incluye artículos que solo tienen fecha de publicación ni cuenta dos veces los candidatos; conserva el indicador de nodos originalmente aislados sin considerar vínculos candidatos. La adquisición, cobertura, snapshots y contexto operativo quedan intactos. [Criterio y validación](nivel7_inteligencia_contextual.md#etapa-2--artículos-y-acontecimientos).
