# Auditoría funcional del grafo de noticias — versión 1

> Nota 20/12/2026: esta auditoría documenta el estado anterior. Las decisiones 96–97 actualizan la agenda del grafo, el orden histórico/incremental y el indicador; ver [Noticias](noticias.md) y [manual](../manuales/noticias.md).

Fecha: 19/12/2026 (ART). Rama revisada: `version-1`, commit `1f2fcf7601b33d521ef299574e1a635e0c504619`. Se revisaron los 35 archivos de `docs/` (fichas, decisiones, ideas, estrategias, manuales, procedimientos, diagramas y maqueta), y se contrastaron con el backend y las pruebas disponibles. Esta auditoría no modifica el comportamiento ni reabre decisiones aprobadas; organiza las brechas y propone una secuencia de implementación. El grafo visible actual es una prueba de integración con el proveedor y de visualización, no el componente de conocimiento financiero completo.

## Fuentes y precedencia

- [Noticias (I-008, I-011)](noticias.md): especificación principal de investigación histórica, mantenimiento incremental, entidades, hechos, vigencia, cobertura y consumidores.
- [Decisiones](../decisiones.md): I-008, I-011, I-012, I-013; I-037 a I-041; I-062 (una IA administrada centralmente, grafos individuales, sin prioridades ni proveedores de respaldo).
- [Orquestador](orquestador.md): preparación autónoma antes de la rueda, recuperación de intervalos pendientes, frecuencia configurable y coordinación.
- [Información incompleta (I-040)](informacion_incompleta.md) y [log central (I-041)](log_central.md): reglas vigentes de continuidad, confirmación excepcional, registro y recuperación.
- [ADI](ADI.md), [contrato de nivel 2](contrato_nivel_2.md), [proyección](proyeccion.md), [motor de decisiones](motor_decisiones_detalle.md), [estrategias](estrategias.md), [estrategia global](estrategia_global.md), [REA](REA.md) y [calibración](calibracion.md): consumidores, evidencia al corte, independencia entre decisiones y ejecución y eventos corporativos verificados.
- [Infraestructura](infraestructura.md), [revisión backend](revision_backend_v1.md) y [manual actual de noticias](../manuales/noticias.md): plataforma, implementación parcial y pendientes. El manual describe el estado real de la V1, no sustituye I-011. I-062 prevalece sobre referencias anteriores a claves privadas por usuario o un grafo compartido. Las menciones antiguas exclusivamente a Gemini identifican el proveedor inicialmente previsto, no una obligación de usarlo para siempre.

## Brechas comprobadas

| Requisito previo | Evidencia de implementación | Estado |
| --- | --- | --- |
| Inicialización histórica progresiva por cuenta, empresa, sector, tema y período; 12 meses como referencia inicial de noticias relevantes y eventos corporativos, más relaciones estructurales vigentes | `backend/news.py:fetch_graph` consulta noticias recientes de cinco símbolos fijos. No delimita ventanas históricas ni planifica investigación | Pendiente |
| Cola persistente de investigación y reanudación tras reinicio/cuota; reservar capacidad para actualidad | Existe bloqueo de proveedor, registro de intentos y espera ante fallos, pero no una cola de tareas históricas con alcances y períodos | Parcial |
| Actualizaciones incrementales desde última cobertura exitosa; deduplicar eventos y agregar fuentes, conservar relaciones y versiones | `refresh` guarda `data=result` en `broker_news_account_state`. Cada éxito reemplaza la instantánea de esa cuenta; no fusiona ni versiona conocimiento | Pendiente |
| Fechas del hecho, publicación, incorporación y vigencia | `fetch_graph` solo persiste `generatedAt` global; el texto podría mencionar una fecha, pero nodos, relaciones y fuentes carecen de campos temporales estructurados | Pendiente |
| Tipo de hecho, confirmación, empresas afectadas, dirección, intensidad, duración probable, distinguir estimaciones | Nodos tienen id/label/kind/detail/sources; aristas, from/to/label/sources. No existe contrato de impacto ni confirmación | Pendiente |
| Trazabilidad de fuentes | Grounding y referencias HTTPS, segmentos de evidencia y validación de índices. No garantiza fecha de publicación ni veracidad de la afirmación individual; no valida independientemente eventos corporativos | Parcial |
| Grafo persistente sin límite arbitrario global; gestión de relevancia | Cada respuesta admite 2–12 nodos, 1–20 aristas; hasta 40 fuentes y 80 segmentos de grounding. No existe almacenamiento acumulativo | Pendiente |
| Cobertura por cuenta, empresa y categoría; avance de tareas planificadas; distinguir sin novedades de fallido | `NEWS_STAGES` informa tres etapas de una consulta; `news_attempts` registra intentos por turno; no prueba cobertura. Una respuesta sin noticias/incidencias no tiene contrato separado; la validación exige nodos y aristas | Parcial |
| Calendario, recuperación de intervalos pendientes incluso sin rueda, frecuencia configurable | `run_due` hace consultas según turnos fijos y día semanal, incluida agenda de simulación; `news_step` puede marcar OK por existencia de un grafo reciente, sin comprobar cobertura del intervalo | Parcial |
| Universo por cuenta, altas y bajas sin pérdida histórica; no compartir grafos | Aislamiento por cuenta y proveedor central implementados. Prompt fijo EDN, GGAL, YPFD, PAMP y AAPL; falta vinculación con cartera y seguimiento reales | Parcial |
| Continuidad con último grafo válido en fallo intradiario; confirmación inicial si falta cobertura previa | Se preserva la instantánea cuando falla la consulta, se aplican esperas y registro; no se determina cobertura ni se aplica confirmación I-040 | Parcial |
| Subgrafo relevante por instrumento y corte para nivel 2 vía nivel 3 | El estado público ofrece el grafo completo actual para el visor; falta recuperación semántica/temporal y contrato de consumo | Pendiente |
| Eventos corporativos verificados para normalizador anual, REA y calibración histórica | No existe registro versionado de eventos ni integración con normalizador o contratos de análisis. El motor Ollama/IOL no está integrado en esta etapa | Pendiente |
| Una conexión administrativa cifrada; catálogo real de modelos; cuenta individual | Implementado en configuración y adaptadores de proveedor. No acredita cobertura ni compatibilidad con todas las generaciones | Implementado en alcance actual |

**Riesgo funcional prioritario:** una nueva consulta satisfactoria puede borrar del grafo visible conocimiento que sigue siendo relevante y marcar como cubierto un intervalo que nunca se investigó. El reloj de actualización no indica la antigüedad de los hechos. El dibujo y los colores no resuelven esto.

## Secuencia de implementación propuesta (no añade decisiones de negocio)

### 1. Contrato semántico y persistencia

Mantener separadas entidades duraderas (empresa/instrumento, sector, país, proveedor, cliente, competidor), relaciones estructurales, acontecimientos temporales, afirmaciones/impactos y fuentes. Usar identificadores estables por cuenta, normalización de entidades y URLs, referencias explícitas, control de duplicados por acontecimiento y versión, no por artículo únicamente. Dos medios que reportan el mismo hecho deben aportar dos fuentes al mismo acontecimiento. Conservar discrepancias y correcciones con su procedencia, sin fusionar hechos distintos por mera similitud.

Campos funcionales mínimos (nombres técnicos propuestos): identificador, tipo, descripción, entidades afectadas, relaciones, referencias de fuentes, estado de confirmación, fecha del hecho o intervalo, fecha de publicación por fuente, fecha de incorporación efectiva, vigencia desde/hasta, proveedor/modelo, versión. La evidencia del impacto debe identificar dirección positiva/negativa/incierta, intensidad y duración probables cuando estén sustentadas, separadas del hecho. No inventar fechas ni intensidad: valores desconocidos explícitos, precisión temporal y motivo; una fecha faltante no constituye cobertura verificada por sí misma. Mantener enlaces a artículos concretos o citas resolubles y diferenciar la fecha declarada por una fuente de una fecha comprobada.

Persistencia transaccional en la base prevista por infraestructura (SQLite local / PostgreSQL en despliegue, sujeto a contrato técnico); guardar resultados y cambios inmutables o snapshots versionados recuperables. Una actualización no elimina el histórico. Mantener la instantánea actual como antecedente legado con procedencia/fechas incompletas, sin convertirla en cobertura histórica certificada ni borrar bases o credenciales.

### 2. Dos flujos automáticos de investigación

**Histórico:** cuando no hay cobertura inicial, planificar tareas por universo de la cuenta, empresa/sector/tema y ventanas temporales acotadas (p. ej., meses, granularidad técnica pendiente). Referencia I-011: 12 meses de hechos relevantes y eventos corporativos; relaciones estructurales vigentes sin limitar antigüedad. Priorizar posiciones actuales, seguimiento, eventos necesarios para históricos y contexto. Al incorporar una empresa, cubrir su alcance faltante sin reconstruir el resto. Al dejar de seguirla, detener búsquedas específicas pero preservar conocimiento de interés directo pasado o indirecto vigente.

**Incremental:** antes de la rueda y luego a frecuencia configurable (60 minutos de referencia), investigar el intervalo pendiente desde la última cobertura efectiva, incluso fines de semana/feriados cuando corresponda. Incorporar hechos, revisar relaciones/expectativas y adjuntar fuentes; conservar versiones anteriores. Una búsqueda completada correctamente que no encuentre novedades sí puede cubrir una ventana; una fallida no. No confundir reutilización de un grafo con investigación completada. La revisión semanal de vigencia es una propuesta original por validar, no un nuevo requisito cerrado.

Ambos flujos usan la conexión central administrada y resultados/colas por cuenta. Tareas identificables por alcance y período; pendientes, en curso, completadas, fallidas/reintentables; registrar intentos, ventanas, errores y resultado. Guardar avances para recuperación idempotente tras reinicio/cuota; respetar límites, impedir duplicación concurrente y reservar capacidad para novedades actuales. La proporción 70/30 documentada es ilustrativa, no compromiso. El backend trabaja aun sin navegador; respetar calendario y la política de pausa/confirmación vigente, no inventar un nuevo horario.

### 3. Cobertura, incidencias y trazabilidad

Persistir por ámbito qué ventanas se consultaron exitosamente, cuáles siguen pendientes y qué versión se produjo. El porcentaje histórico es tareas planificadas completadas / tareas planificadas (mostrar numerador, denominador y pendientes), no porcentaje de noticias del mundo ni tiempo estimado del proveedor. Separar progreso de la consulta en curso, cobertura histórica y frescura incremental. Mostrar fecha real de última cobertura exitosa, última novedad y brechas; una actualización nueva no cierra automáticamente errores previos. Aplicar I-040: si falla durante rueda, reutilizar conocimiento válido y declarar brecha; si al comenzar falta la cobertura previa exigida, pedir confirmación para esa jornada y faltante, revalidar si se recupera y preservar pausa manual. Registrar en log I-041 etapa, cuenta, alcance, ventana, corte, proveedor, estado, causa y acción sin secretos. Una consulta no debe crear noticias ficticias para llenar faltantes.

### 4. Consumo por el motor, no por el dibujo

Nivel 3 obtiene el subgrafo relevante para el instrumento y corte; nivel 2 recibe el JSON junto con resultados de técnicas Python, históricos y contexto de estrategia e interpreta con Ollama. Seleccionar hechos directos, relaciones indirectas (por ejemplo empresa → sector → regulación), expectativas, eventos futuros conocidos al corte, y hechos históricos relevantes por vigencia. Limitar el tamaño del contexto de cada análisis con criterios de relevancia explícitos, no limitar el conocimiento persistente. El contrato debe identificar versión y cobertura, referencias disponibles, omisiones e incertidumbre y distinguir relaciones documentadas de impactos inferidos. La consulta no dispara una actualización al proveedor por empresa o lote. Nivel 2 proyecta; nivel 3 decide; los controles Python validan antes del envío. El grafo no emite órdenes por sí solo.

Ejemplo ficticio, ilustrativo de información que se debe poder recuperar, no una noticia ni un esquema definitivo:

```json
{
  "instrumento": "EMPRESA_X",
  "corte": "2026-12-19T10:30:00-03:00",
  "version_grafo": "v-ejemplo-12",
  "cobertura": {"estado": "parcial", "faltantes": ["sector Y: 18/12"]},
  "entidades": [{"id": "x", "tipo": "empresa"}, {"id": "y", "tipo": "sector"}],
  "relaciones": [{"origen": "x", "destino": "y", "tipo": "pertenece_a", "fuentes": ["f2"]}],
  "eventos": [{
    "id": "e1",
    "tipo": "cambio_regulatorio",
    "fecha_hecho": "2026-12-18",
    "incorporado": "2026-12-19T09:40:00-03:00",
    "vigencia": {"desde": "2026-12-20", "hasta": null},
    "confirmacion": "declaracion",
    "afectados": ["y"],
    "impactos_estimados": [{"entidad": "x", "via": ["y"], "direccion": "incierta", "intensidad": null, "duracion": null}],
    "fuentes": ["f1"]
  }],
  "fuentes": [{"id": "f1", "publicacion": "2026-12-18"}, {"id": "f2", "publicacion": null}]
}
```

En la implementación cada referencia resuelve a su evidencia real y URL comprobable. No confundir publicación, incorporación y fecha efectiva. Un artículo antiguo investigado hoy sirve para comprender el contexto actual, pero no demuestra que Broker lo conocía en un corte anterior. El visor actual y el simulador pueden aprovechar el mismo grafo vigente por cuenta. Para calibración histórica (reproducción de decisiones reales de un corte anterior), recuperar únicamente la versión y evidencia disponibles entonces, o declarar falta de evidencia; no introducir conocimiento futuro. Conservar la versión referenciada en la decisión, no solo en el gráfico.

Eventos corporativos: diferenciar anuncio y fecha efectiva, instrumento, factor y fuentes verificadas; confirmar con proveedor de cotizaciones u otra fuente autorizada antes de modificar la serie anual; no deducir splits de una caída de precio ni del texto de la IA. Integrar con normalizador, ADI, REA y calibración conforme a fichas correspondientes.

### 5. Interfaz mínima útil

No priorizar rediseño del grafo. Mostrar estado separado de carga histórica y actualización incremental; progreso verificable; fechas del hecho y publicación en el detalle, origen/enlace, vigencia, confirmación, alcance y faltantes. Mantener interacción por nodo y relaciones; el visor es una selección de conocimiento, no el contrato del motor. El mismo componente se usa en Real y Simulación; distinguir reloj y fecha de adquisición sin textos que confundan configuración con modo.

## Pruebas de aceptación que deben acompañar la implementación

| Caso | Resultado exigido |
| --- | --- |
| Cuenta nueva y universo configurado | Plan histórico persistido con tareas por alcance/ventanas, no una búsqueda general; cobertura inicial explícita |
| Llega noticia actual mientras hay tareas históricas | Se procesa sin esperar todo el histórico; se mantiene la cola anterior |
| Reinicio o cuota agotada a mitad de carga | Se retoman pendientes sin replicar eventos ni marcar éxitos inexistentes |
| Dos consultas repiten un hecho; aparece una fuente adicional | Un acontecimiento, fuentes múltiples, versiones y fechas trazables |
| Hecho antiguo aún relevante al actualizar | Se conserva; la nueva información se agrega o revisa versiones |
| Una fecha de publicación es desconocida | Se declara desconocida; jamás se reemplaza por la fecha de consulta |
| Búsqueda válida sin novedades / consulta fallida | Primera cubre su ventana según alcance, segunda deja brecha; la reutilización tampoco acredita cobertura |
| Fin de semana o interrupción entre jornadas | Se recuperan intervalos pendientes; I-040 rige la confirmación de arranque |
| Alta/baja de empresa; dos cuentas distintas | Se amplía/desactiva su alcance sin pérdida histórica ni filtración entre cuentas |
| Corrección posterior de un hecho | Permite recuperar versión anterior; invalida decisiones afectadas aún no enviadas cuando corresponda |
| Consulta de un instrumento con relación sectorial indirecta | Recupera contexto relevante, fuentes, incertidumbre, versión y cobertura sin contactar nuevamente a la IA de noticias |
| Calibración de corte anterior a una publicación/incorporación | No utiliza evidencia posterior; marca ausencia si no hay versión |
| Split anunciado sin confirmación | No modifica series; registra verificación pendiente |
| Fallo de noticias durante rueda / inicio sin cobertura | Se aplica I-040 y log común; nunca genera un OK ficticio |
| Contrato de nivel 2 | Consume JSON y técnicas válidas, distingue hecho de hipótesis, sin decisión de orden por el grafo |

Ejecutar con proveedores simulados para pruebas reproducibles y sin consumir cuota; una prueba real controlada posterior verifica grounding y comportamiento del modelo elegido. No activar órdenes reales para validar este componente.

## Condición de cierre

No considerar I-011 completo porque el proveedor devuelve un dibujo. Completar y probar primero persistencia, dos flujos, fechas, cobertura y consulta por instrumento/corte. Integrar después Ollama y los restantes consumidores según contratos vigentes. Revisar los requisitos de estas fichas al comienzo de cada tarea y vincular pruebas con la decisión correspondiente. Los detalles técnicos pendientes (esquemas definitivos, ventanas, relevancia, cuotas y vigencia) se resuelven en desarrollo sin cambiar las decisiones funcionales. Esta auditoría solo documenta; no se ejecutaron nuevas pruebas ni se modificaron fuentes de aplicación.

## 21/12/2026 · Auditoría comparativa de calidad I-067 (#68)

Se analizaron localmente dos exportaciones del 20/12/2026 (no se incorporan JSON, referencias privadas ni datos de cuenta al repositorio). Se contrastó el código de `version-1` en `9424b22` y se reprodujo su selección por nombre, vigencia, adyacencia de relaciones e impactos, dos saltos y límite de 25 nodos (orden distancia/id). Es una revisión de consistencia y entrega de evidencia, no una verificación externa de la verdad de todas las noticias ni una prueba de capacidad predictiva.

| Indicador | Primera exportación | Segunda exportación |
| --- | ---: | ---: |
| Nodos | 112 | 300 |
| Relaciones | 79 | 289 |
| Referencias a fuentes | 195 | 669 |
| Ventanas históricas completadas | 12/65 | 65/65 |
| Ventanas incrementales completadas | 0/0 (sin plan) | 0/20 |
| Noticias (tipo noticia) | 31 | 164 |
| Noticias con fecha de acontecimiento | 24/31 (77,4%) | 153/164 (93,3%) |
| Fuentes con fecha de publicación declarada | 18/195 (9,2%) | 35/669 (5,2%) |
| Noticias con ≥1 fuente fechada | 11/31 (35,5%) | 25/164 (15,2%) |
| Impactos | 18 | 49 |
| Impactos positivos / negativos / inciertos | 10 / 8 / 0 | 34 / 14 / 1 |
| Impactos con duración no nula | 15/18 | 38/49 |
| Registro estructurado de eventos corporativos candidatos | 0 | 0 |

### Hallazgos comprobados y acciones

1. **Cobertura no equivale a actualidad.** A la hora de la segunda exportación la cobertura histórica llega a un corte aproximadamente 14 h 15 min anterior, aunque la última tarea histórica finalizó poco antes. Las 20 ventanas incrementales están pendientes (no fallidas), por lo que no puede atribuirse el motivo a cuota o agenda sin log/configuración de la ejecución. El estado no acredita que se buscaran todas las noticias del mercado. Coordinar #25/#31 y la decisión 96–98: verificar cuándo termina el histórico, cuándo arranca/reanuda incremental y qué informa la próxima actualización, sin modificar agenda aprobada.
2. **Identidad, tipificación y métricas (#22/#36/#68).** El conteo global de fecha (47,3%→63,3%) mezcla entidades y acontecimientos. En el segundo JSON 15 nodos de empresa/sector/persona tienen fecha de hecho; nombres de una misma persona aparecen como noticias y contexto, y siglas/nombres extensos pueden quedar separados. La normalización de `merge_graph` no concilia alias ni distingue homónimos semánticos; `absorb_entity` puede completar fecha/confirmación sobre una entidad duradera. También el resolver actual usa subconjuntos de palabras y puede tomar una filial como raíz de la matriz. Revisar identidad canónica por instrumento, clasificar hechos y asociar relaciones con entidades, conservar referencias y versiones, no fusionar por coincidencia textual sola. Medir fechas por tipo y diferenciar contexto estructural/temporal; no exigir fecha de evento a entidades.
3. **Fuentes y tiempo.** Todas las referencias de ambas exportaciones son redirecciones de grounding del proveedor: el título no demuestra artículo único ni independencia entre medios. En la segunda, solo 35/669 tienen fecha declarada; únicamente 25/164 noticias están asociadas con alguna fuente fechada. Se observan cuatro nodos con fecha futura, tres etiquetados hecho; pueden representar un evento anunciado o información mal datada, deben explicitar esa distinción. No se hallaron rangos de vigencia invertidos ni referencias rotas (IDs de aristas/impactos, índices de fuentes). 12 nodos de legado carecen de incorporación individual en ambas instantáneas; las aristas no incluyen fecha propia; debe probarse reproducibilidad por snapshots `graph_version` sin confundir publicación, incorporación y fecha efectiva. No inferir fecha ni validar un hecho por una cita sin resolver. Resolver/canonicalizar referencias y comprobar correspondencia afirmación→cita, fechas de publicación verificadas y duplicados de artículo; proteger acceso y no enviar URL privada a repositorio.
4. **Conectividad y selección (#28).** En segunda exportación, la topología de aristas tiene 42 nodos aislados (17 noticias); usando la selección real (añade impactos y excluye vencidos) quedan 62 aislados entre los 242 nodos no vencidos, incluidas 26 noticias. Que existan en la exportación no garantiza que lleguen al nivel 2. El recorrido prioriza distancia e ID, no relevancia, recencia, evidencia ni impacto. Se reproducen cuatro de cinco instrumentos de prueba que exceden 25 nodos (9, 5, 22 y 13 omitidos). En uno de los instrumentos, de seis impactos directos no vencidos por extremo, cinco no llegan al modelo: dos eventos exceden el límite de 25 y tres tienen origen empresa/sector, tipos que `para_modelo` descarta como hechos. Esto demuestra pérdida de evidencia antes de la inferencia; revisar selección, conectividad, clasificación y priorización medible, sin quitar límites indiscriminadamente ni aumentar llamadas a IA. Pruebas ficticias: hecho directo relevante frente a muchos vecinos, noticia huérfana, empresa/proveedor que participa en un evento, relación de más de dos saltos, filial/homónimo, impactos contradictorios, conservar IDs de evidencia y declarar omisiones de impacto.
5. **Impacto no estandarizado (#68).** En segunda exportación todos los impactos son estimaciones (correcto como estado de impacto, distinto del hecho), pero 5 tienen origen empresa/sector, 11 no tienen duración y no hay campos de confianza, ruta causal, fecha efectiva o fundamento específico del impacto. Intensidad es texto libre que mezcla porcentajes de indicadores, montos, hechos y adjetivos; no equivale a magnitud del cambio de precio. Hay 7 impactos sin arista explícita entre extremos (la implementación los usa como adjacency); no acredita un camino económico causal. Centralizar contrato con horizonte temporal, magnitud cualitativa sustentada o desconocida, consecuencias mixtas, justificación y confianza, rutas y pruebas de integridad. El desbalance 34/14/1 es descriptivo: no prueba sesgo sin muestra externa de acontecimientos y contraste de cobertura. No convertir signo en señal de orden.
6. **Eventos corporativos (#30).** En la segunda exportación existen tres nodos-noticia relativos a una misma división de acciones, pero el arreglo `corporateEvents` está vacío. No se afirma que el hecho ni el factor sean reales: es un defecto de extracción/consistencia potencial que requiere verificación contra fuente autorizada y proveedor antes de normalizar. Consolidar candidato estructurado único, estado pendiente/verificado, anuncio/fecha efectiva/factor y fuentes; jamás aplicar ajuste desde noticia no verificada.
7. **Prioridad de corrección propuesta:** (a) métricas de calidad y trazabilidad por tipo, (b) corregir entidades/hechos y preservar sus conexiones, (c) asegurar la entrega de impactos y relevancia del subgrafo sin exceder presupuesto, (d) cerrar cobertura incremental y fuente/fecha verificable, (e) contrato causal y evaluación de impacto, (f) eventos corporativos verificados; estos frentes se coordinan con issues preexistentes sin duplicarlas. I-068/#69 e I-069/#70 dependen de esta validación. Se deben medir latencia y aportes sobre cortes reproducibles, no atribuir rendimiento a volumen de noticias. No se ha cambiado código funcional ni completado validación externa de fuentes. La auditoría queda abierta.

## Entrega 02/01/2027
Autores: Roberto (requisitos y decisiones), ChatGPT (auditoría e implementación). Rama `version-1`. Base revisada: c87f7541f5bc0510bd139613f6f98614959285ce.

| Issues revisadas | Resultado de esta intervención |
| --- | --- |
| #22, #36, #68, #138 | Normalización conservadora por tipo/nombre completo, fuentes y notas por URL sin rastreo, evidencia y fechas preservadas, diagnóstico temporal/aislados/enlaces de paso. Sin inventar vínculos, sin reescribir versiones viejas; falta validar corpus real y resolver identidad/fechas semánticas. |
| #25, #26 | Universo de IA dinámico para tenencias conocidas/seguimiento; cobertura pública gratuita también para archivo. Falta política de presupuesto de proveedores en universos grandes. |
| #71, #72 | Solicitud manual persistente usando cola normal, histórico primero, fuera de horario si explícita; estimación de próxima ejecución según cuota, ritmo y reintentos. Verificación real pendiente. |
| #31, #34, #150 | Filtros por vecindad y aislados, búsqueda por alias, indicadores y modal empresarial existente. Verificación visual en Windows pendiente. |
| #28 | Subgrafo prioriza hechos de impacto directo, evitando que un orden arbitrario de IDs los desplace a igual profundidad. |
| #35, #29, #69, #70, #94, #95 | Rediseño de conservación, semántica, consumo calibrado e inteligencia contextual: no implementados en esta entrega. |
| #30, #139, #142 y cuestiones empresariales #141–146 | No se modifican acciones corporativas ni enriquecimiento de perfiles; se reutilizan los perfiles y sus estados. |

Las correcciones son para conocimiento y navegación, no recomendaciones de compra/venta. Una nota gratuita es un artículo con menciones, no un acontecimiento confirmado ni un impacto. No se intentan resolver enlaces de paso por red; se identifican en el resumen. La vista de los perfiles es actual, no una reconstrucción del perfil al día simulado. El grafo persistido de IA y el repositorio de notas gratuitas conservan su función original.

Validación local: 153 pruebas seleccionadas de noticias, grafos empresariales y APIs + 4 nuevas pruebas de revisión aprobadas; `npm run build` aprobado. Datos de prueba, sin gastar cuota de proveedores ni acceder a órdenes. No se utilizó la base real ni se verificó el aspecto en la instalación Windows.
