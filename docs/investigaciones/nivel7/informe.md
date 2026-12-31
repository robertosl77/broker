# Broker — Nivel 7: grafo empresarial e inteligencia contextual
**Investigación y laboratorio aislado | 31/12/2026 | Rama de referencia: version-1**

## 1. Conclusión

Es viable comenzar sin proveedores pagos ni una IA consultada permanentemente. La propuesta es construir un catálogo/grafo **persistente de conocimiento económico**, vinculado mediante identificadores canónicos al grafo temporal de noticias que ya existe en Broker. El primero describe cómo funciona el negocio; el segundo documenta acontecimientos; una tercera vista materializada ofrece hipótesis de impacto contextual con evidencia, condiciones y vigencia.

No alcanza con obtener un sector por ticker. Un mismo sector abarca modelos de negocio muy distintos, y una misma empresa puede tener varios roles económicos simultáneos. El orden correcto es resolver la identidad, reconstruir actividades y exposiciones, incorporar noticias como acontecimientos, y solo entonces calcular mecanismos posibles de impacto. Identificar una asociación no significa demostrar causalidad ni predecir una cotización.

No se cambió version-1, no se ejecutaron operaciones ni se consultó la cuenta de IOL. No se instaló un motor externo de grafos. El diseño se apoya en la revisión previa de la rama y en las bases del Plan Maestro INVERSIONES, particularmente la investigación de efectos indirectos y el uso de noticias conocidas al momento del análisis.

## 2. Estado de partida en Broker

Según la revisión previa del código:
- backend/iol/empresas.py y backend/iol/cliente.py: el alta obtiene símbolo, nombre, tipo, moneda, precio e histórico. No construye una descripción económica completa.
- backend/store.py: la watchlist no incluye un perfil de rubros y dependencias.
- backend/news_free.py: obtiene noticias con fuentes gratuitas y puede inferir rubros a partir de aristas preexistentes; menciones y clasificación temática no equivalen a causalidad.
- backend/news.py: contiene la estructura histórica del grafo (nodes, edges, sources, evidence, impacts, corporateEvents), fechas y versiones; conviene conservarla.
- backend/news_subgraph.py: el recorrido no dirigido sirve para recuperar contexto, pero no se debe reutilizar sin restricciones como propagador de impacto.
- backend/nivel3/tendencia_noticias.py: consulta impactos y vínculos del grafo versionado. La información adicional de la vista de fuentes gratuitas debe verificarse en el circuito operativo y persistirse/versionarse antes de ser consumida como contexto. Una vista visible no garantiza que el motor la utilice.

No se reimplementará el grafo de noticias ni se añadirán nuevas consultas IOL a la frecuencia operativa. Se recomienda una capa de compatibilidad con el formato existente.

## 3. Investigación de fuentes y pruebas reales

Se ensayaron EDN, YPF, ALUA, NVDA, MSFT, TSM y GGAL. Se consultaron endpoints públicos por HTTPS con Python, sin claves para Wikidata, SEC y GLEIF. La muestra es pequeña e intencional (Argentina, CEDEARs y distintos modelos de negocio); no es una estimación universal de cobertura.

### 3.1 Resultados de las consultas

| Símbolo | SEC: SIC | Wikidata: rubro | Posición del resultado correcto por nombre | CIK coincidente |
|---|---|---|---:|---|
| EDN | 4911 Electric Services | servicios públicos | 2 | Sí |
| YPF | 2911 Petroleum Refining | industria petrolera | 1 | Sí |
| ALUA | no figura en el índice consultado por ese símbolo | sin valor | 3 | no disponible |
| NVDA | 3674 Semiconductors & Related Devices | semiconductores | 1 | Sí |
| MSFT | 7372 Services-Prepackaged Software | tecnología/software y otros | 1 | Sí |
| TSM | 3674 Semiconductors & Related Devices | semiconductores | 1 | Sí |
| GGAL | 6029 Commercial Banks, NEC | servicios financieros | 1 | Sí |

- SEC: índice de 10.315 registros al consultar; 6 de 7 símbolos encontrados, los seis con SIC y CIK y con informe anual identificable. En los seis, la descripción empresarial JSON estaba vacía. Descarga y lectura HTML de los seis informes anuales completadas: EDN, YPF, NVDA, MSFT, TSM, GGAL. Se comprobaron cadenas relevantes, no se automatizó una extracción semántica íntegra de documentos.
- Wikidata: los siete candidatos empresariales se identificaron dentro de los cinco resultados; 6/7 tenían sector (P452) y 7/7 producto/servicio (P1056). Solo 2/7 tenían al menos una referencia en su campo de sector y 5/7 en producto/servicio. Los seis CIK disponibles coincidieron con SEC. Encontrar una referencia no demuestra por sí solo que sea correcta o vigente. La búsqueda libre devolvió un compuesto químico primero para Edenor y un artículo enciclopédico para Aluar. Tomar el primer resultado habría sido un error en dos de siete casos. P1056 incluye servicios, no solo fabricación: no convertirlo de modo automático a una arista FABRICA. La relación de Pampa como matriz de Edenor tenía un fin en 2021; no se trató como vigente.
- GLEIF: consulta directa del LEI de Edenor devolvió denominación legal, alias, jurisdicción AR, estado ISSUED y enlaces a relaciones de matriz. Sirve para identidad y estructura jurídica, no para actividad ni cadena de suministro completa.
- ALUA: página corporativa y reporte de sostenibilidad 2024-2025 confirman producción/comercialización de aluminio, transformación, energía, uso de alúmina y electricidad. Realiza más de una actividad, aunque Wikidata no tenga rubro.
- Alpha Vantage: tres pruebas de company overview para EDN/YPF/GGAL, a través de la integración disponible, devolvieron restricción de endpoint premium. No se considera opción gratuita validada para esta tarea.
- GDELT: documentación de datos abiertos verificada. La consulta DOC API a noticias Edenor/Edesur de siete días devolvió HTTP 503. No se comprobó operatividad en esa prueba; no usar como única fuente.
- BYMA: planes Instruments y News publicados sin costo, 1.000 solicitudes/mes cada uno, con suscripción. No se probó acceso con credenciales ni se verificó que Instruments entregue actividades económicas completas.
- CNV: buscador público de emisoras y documentos comprobado; falta probar un mecanismo de obtención automatizada estable. Las memorias y hechos relevantes son una fuente primaria alternativa para firmas exclusivamente locales.
- ENRE: páginas oficiales de distribución y tarifas verificadas. Diferencian costo mayorista de energía y costo propio de distribución; prueban por qué una noticia sobre tarifa genérica exige distinguir componentes y ámbito de concesión.

### 3.2 Fuentes recomendadas y prioridades

| Fuente | Uso | Estado |
|---|---|---|
| Wikidata (CC0) | identidad inicial, aliases, rubros, países, productos, enlaces oficiales | probada, incompleta |
| SEC EDGAR (pública, sin clave) | CIK/SIC, informes 10-K/20-F; negocio, riesgos, segmentos, clientes/proveedores cuando se divulgan | probada, 6 muestras |
| CNV y relaciones con inversores | memorias, prospectos, hechos relevantes, negocios locales | fuentes verificadas, acceso masivo pendiente |
| GLEIF | LEI, denominación y relaciones legales de matriz | prueba real Edenor |
| CLAE/ISIC | vocabulario económico inicial, clasificación jerárquica | documentación oficial; requiere desagregación propia |
| BYMA Instruments/News | instrumentos y eventos corporativos oficiales | plan gratuito publicado; acceso pendiente |
| GDELT | potencial complemento de prensa global | abierto; prueba 503 |
| Reguladores y empresas | alcance normativo, vigencia, negocios, materia prima, dependencias | muestras verificadas |

No recomiendo incorporar muchas APIs de perfiles similares. EDGAR + Wikidata + fuentes primarias locales constituyen el punto de partida más sencillo. GLEIF es auxiliar de identidad; no hace falta para cada noticia. Revisar condiciones de uso antes de producción, respetar políticas de acceso, límites, attribution y retención; no almacenar artículos completos sin permiso. SEC indica máximo de 10 solicitudes/segundo, pero Broker puede operar mucho más lento y con cache persistente. GDELT exige atribución.

### 3.3 Referencias verificables
- Wikidata acceso y licencia: https://www.wikidata.org/wiki/Wikidata:Data_access/en
- Wikidata EDN: https://www.wikidata.org/wiki/Q2843192 ; P1056: https://www.wikidata.org/wiki/Property:P1056
- SEC APIs: https://www.sec.gov/search-filings/edgar-application-programming-interfaces ; https://www.sec.gov/about/developer-resources
- Índice de tickers: https://www.sec.gov/files/company_tickers.json ; EDN metadata: https://data.sec.gov/submissions/CIK0001395213.json
- EDN 20-F: https://www.sec.gov/Archives/edgar/data/1395213/000129281426002270/ednform20f_2025.htm
- YPF 20-F: https://www.sec.gov/Archives/edgar/data/904851/000119312526126363/d95578d20f.htm
- NVDA 10-K: https://www.sec.gov/Archives/edgar/data/1045810/000104581026000021/nvda-20260125.htm ; 10-Q: https://www.sec.gov/Archives/edgar/data/1045810/000104581026000101/nvda-20261025.htm
- MSFT 10-K: https://www.sec.gov/Archives/edgar/data/789019/000119312526323660/msft-20260630.htm ; relación tecnológica NVIDIA/Azure: https://azure.microsoft.com/en-us/blog/microsoft-and-nvidia-accelerate-ai-development-and-performance/
- TSM 20-F: https://www.sec.gov/Archives/edgar/data/1046179/000162828026025362/tsm-20251231.htm
- GGAL 20-F: https://www.sec.gov/Archives/edgar/data/1114700/000111470026000038/ggal-20251231.htm
- Aluar: https://www.aluar.com.ar/nosotros/quienes-somos ; https://www.aluar.com.ar/assets/admin/archivos/menu_principal/pdf/132/Reporte-sostenibilidad-2024-2025.pdf
- GLEIF: https://www.gleif.org/en/lei-data/gleif-api/ ; https://api.gleif.org/api/v1/lei-records/254900JU7TV6VS9GRW29
- CNV: https://www.cnv.gov.ar/sitioweb/empresas?seccion=buscador
- BYMA: https://www.byma.com.ar/productos/productos-de-datos/market-data/apis
- CLAE: https://www.argentina.gob.ar/normativa/nacional/resoluci%C3%B3n-3537-2013-221649/actualizacion ; ISIC: https://unstats.un.org/unsd/econstats/classifications/econ/detail/EN/27/3510
- ENRE: https://www.argentina.gob.ar/enre/competencias-del-enre/distribucion ; https://www.argentina.gob.ar/enre/tarifas
- GDELT: https://gdeltproject.org/about.html ; https://www.gdeltproject.org/

## 4. Arquitectura de conocimiento

### Grafo persistente (estructura)
Tipos de vértices: entidad jurídica/empresa, instrumento, sector, rubro/actividad, segmento de negocio, producto, servicio, insumo/materia prima, país/mercado, jurisdicción, organismo regulador, instalación/activo relevante, fuente/documento. Los acontecimientos y artículos del grafo existente se conectan por los mismos identificadores.

Separar empresa de instrumento. Una acción local, ADR o CEDEAR pueden tener exposición a la misma entidad pero identificadores, monedas y mercados distintos. Los tickers no son identificadores globales. Crear ID interno estable y aliases con alcance (mercado, fecha, idioma). No unir matriz y subsidiaria sin arista específica.

Aristas dirigidas y tipadas: OPERA_ACTIVIDAD, PERTENECE_A_SECTOR (clasificación, no propagación), PRODUCE, DISTRIBUYE, VENDE, CONSUME, IMPORTA, EXPORTA, OPERA_EN, SUMINISTRA_A, DEPENDE_DE_TECNOLOGIA, COMPITE_CON, CONTROLA, REGULADA_POR. Una arista debe registrar origen/destino, rol, producto o actividad, ámbito geográfico, vigencia, fuente, evidencia, fecha conocida, estado y calidad. El país de incorporación no determina dónde produce o vende.

El perfil de empresa puede incluir líneas de negocio, porcentaje de ingresos/costos por segmento o mercado cuando existe evidencia, actores equivalentes, alternativas de suministro, regulación y fechas de vigencia. No inventar magnitudes o relaciones privadas. Permitir aristas candidatas que esperan verificación, sin darles el mismo peso que a las comprobadas.

### Grafo temporal (acontecimientos)
Conservar noticias/articles, evidencia, acontecimientos y fuentes separados. Una noticia narra uno o más hechos; varias noticias pueden informar el mismo acontecimiento. Normalizar URL y hashes para duplicados exactos; agrupar candidatos por entidad, acción, objeto, fecha, ámbito y similitud textual; resolver contradicciones y correcciones, no sumar cien noticias replicadas como cien eventos. Diferenciar publicación, conocimiento por Broker, vigencia de medida y fecha del acontecimiento.

### Vista de impacto (resultado N7)
Un registro por evento x empresa x mecanismo, con IDs y camino, signo potencial (positivo/negativo/mixto/indeterminado), naturaleza (directa/indirecta), condiciones, evidencia de cada arista, calidad no calibrada, plazo estimado con justificación, estado y vencimiento. No producir porcentajes de movimiento bursátil ni probabilidad numérica hasta calibrarlos. Distinguir efecto económico de efecto sobre precio. Un acontecimiento sin evidencia suficiente queda INDETERMINADO, no neutro ni positivo.

Ejemplo: TSMC —suministro de obleas→ NVIDIA —dependencia de tecnología GPU→ Microsoft. Una interrupción hipotética alcanza a Microsoft solo si la línea de producción/tecnología afectada coincide, faltan inventarios y sustitutos, y el servicio o expansión de Azure queda comprometido. La relación indirecta no requiere que la noticia mencione Microsoft. No implica contrato de suministro directo entre NVIDIA y Microsoft; se documenta uso tecnológico.

## 5. Alta de empresa y actualización

1. Se agrega un instrumento por primera vez con el mecanismo existente de IOL.
2. Se registra perfil PENDIENTE y se encola enriquecimiento asíncrono, sin impedir iniciar seguimiento de cotizaciones.
3. Se intenta vincular un ID empresarial por identificador oficial (ISIN/CIK/LEI, cuando esté disponible), mercado, denominación normalizada y corroboración de fuente/país. Buscar todos los candidatos relevantes. Si existe ambigüedad, no fusionar; resolver con documento primario o revisión.
4. Consultar caché de Wikidata/SEC/GLEIF según corresponda. Complementar con memorias, secciones Business/Information on the Company, riesgos y segmentos. Para firmas locales, priorizar CNV e informes corporativos.
5. Extraer candidatos a actividad y dependencia en esquema estructurado. Comenzar por reglas, unidades y vocabulario multilingüe controlado, con revisión de muestra. Una herramienta semántica local puede extraer/reconciliar de los fragmentos relevantes, no leer los documentos completos cada minuto. Cada candidato debe ligar un fragmento verificable y su fuente. No ejecutar instrucciones encontradas dentro de noticias/documentos.
6. Validar y publicar versión coherente de perfil. Separar estados PENDIENTE, PARCIAL, VALIDADO, CONFLICTO, DESACTUALIZADO. No bloquear el motor mecánico; este opera con contexto conocido y deja constancia de ausencia/antigüedad.
7. Revisar perfiles solo al nuevo informe, hecho relevante que cambie la estructura, o caducidad configurada; no al ritmo bursátil. No borrar conocimiento de empresas que salen de seguimiento; mantenerlas como relevantes si son dependencias verificadas.

Para noticias: buscar sobre empresas, rubros, productos, insumos, mercados y reguladores relevantes, no solamente símbolos. Priorizar hechos nuevos por universo de seguimiento/posiciones y exposición material; evitar explotar automáticamente todas las relaciones enciclopédicas. Mantener firmas de eventos y cambios de versión para no reanalizar material idéntico.

## 6. Motor de recorrido experimental

Propuesta inicial: almacenamiento relacional existente, tablas de nodos, relaciones, fuentes y versiones; consulta por adyacencia indexada y recorrido dirigido acotado en Python. No hay razón probada para introducir Neo4j ni una base vectorial en esta etapa. Un índice semántico local podrá ayudar a recuperar candidatos cuando se valide su cobertura. No sustituye las reglas de causalidad. Usar una ontología acotada y expandible; ISIC/CLAE como piso, no como descripción total (ISIC 3510 combina generación, transporte y distribución, que Broker debe separar).

Reglas de recorrido:
- Las aristas de clasificación/mención no transmiten impacto.
- Una interrupción de proveedor puede alcanzar clientes por dependencias verificadas; exigir coincidencia de producto/planta y considerar inventario o sustitución. La demo no comprueba esos factores, los explicita como condiciones.
- El precio de un insumo puede presionar costos; el mismo bien vendido puede elevar ingresos. No compensar automáticamente sin exposición cuantificada.
- Una regulación alcanza solo el ámbito geográfico, producto, actividad, concesión y destinatarios jurídicos definidos. Una restricción a chips chinos no prueba que cada empresa china caerá ni que cada competidor occidental se beneficiará; verificar dirección del comercio, disponibilidad de sustitutos, licencias y capacidades. Los competidores candidatos son oportunidades de investigación, no recomendaciones.
- Separar impactos primarios y secundarios; comenzar con un máximo de dos saltos (decisión de laboratorio, configurable tras medición), evitar ciclos, mantener caminos diferenciados, y consolidar eventos duplicados, sin confundir fuentes independientes.
- Si los canales ofrecen signos opuestos y faltan exposiciones, devolver MIXTO. Si solo hay proximidad de sector, devolver sin impacto demostrable. No fabricar certeza.
- Conservar as-of (información efectivamente conocida antes del corte), vigencia e historial. No contaminaciones temporales en simulación.

## 7. Pruebas aisladas

Se escribió una prueba local Python sin dependencias externas para recorrido, con relaciones escogidas manualmente de documentos públicos (no extracción automática). Acontecimientos hipotéticos, no noticias recientes reales. Resultado final: **13 de 13 pruebas aprobadas**. El tiempo de unittest del conjunto fue aproximadamente 0,001 s en esta ejecución: no es una estimación de rendimiento de N7 en producción. Se corrigió un error en la propia aserción temporal inicial (el evento futuro ya se filtraba antes de examinar las aristas).

| Caso | Resultado esperado y obtenido |
|---|---|
| Alúmina sube de precio | ALUA: canal de costos negativo potencial |
| Aumento tarifario de distribución | EDN (y Edesur como entidad externa): potencial positivo si mejora margen de concesión; Aluar no se contagia por generar energía |
| Aumento del crudo | YPF: MIXTO, canal ingreso y canal costo |
| Interrupción TSMC no seguida | NVDA: negativo potencial, TSMC se conserva fuera de watchlist |
| Restricción de procesadores avanzados en China | NVDA: negativo potencial si alcanza sus productos y mercado |
| Sector tecnológico sin arista causal | no se inventa un impacto |
| Noticia republicada | se conservan dos artículos, un acontecimiento/efecto |
| Información futura | no visible al corte; arista todavía no conocida también queda excluida |
| Relación de propiedad vencida | excluida |
| Ciclo y profundidad | no vuelve a origen y no supera límite |
| ID de evento contradictorio | se rechaza |
| Dos saltos con fuentes | TSMC → NVDA → MSFT, conserva ambas fuentes |
| Instrumentos con misma empresa | resolución de aliases de prueba a una entidad |

La prueba 13 usa un mapa manual de identidades, no es un resolvedor automático. La deduplicación presupone que los artículos llegan con ID canónico; el algoritmo que agrupa textos distintos todavía no se hizo. Tampoco se probó la comprensión de metáforas, noticias no estructuradas u Ollama. El laboratorio no mide la precisión de predicciones, la magnitud económica, la duración de impactos ni las cotizaciones posteriores. La prueba de cobertura de APIs sí fue real.

## 8. Integramos N7 en la línea de tiempo

- Una vez finalizada la construcción/actualización del grafo de noticias previo a la apertura, disparar N7 como trabajo independiente: completar perfiles pendientes, vincular acontecimientos, calcular y publicar vista contextual. No ejecutar el análisis si el insumo aún no se publicó correctamente. Si se alcanza el inicio de la sesión y sigue corriendo, el motor inicia con la última versión válida o sin contexto, señalando estado.
- Durante la sesión, evaluación incremental horaria configurable y solo cuando cambian noticias, evidencia significativa o perfiles; conservar deduplicación, backoff, política de límites y una sola ejecución por versión. Si una noticia se corrige o invalida, recalcular hallazgos relacionados.
- Trabajo asíncrono en cola, con tiempos límites, trazas, estados y publicación atómica por revisión. Revalidar versiones antes de publicar si cambió el grafo mientras el trabajo corría. Si falla, no pisar la versión anterior ni impedir análisis de precios/órdenes. Marcar retraso y caducidad. Una noticia urgente podrá ser una futura política explícita de prioridad; no implementada.
- En cada ciclo rápido, N2/N3 pueden leer el contexto materializado por ID de empresa sin acceso externo ni IA. No modificar las frecuencias ASIS/Elder/Murphy, la obtención de IOL, el guardado minuto ni el corte visual. N7 no decide órdenes. N6 permanece separado y puede emplear Python para compensación con N4 como puerta financiera. Tanto N6 como N7 deben distinguir hipótesis, decisiones y órdenes efectivamente ejecutadas.
- El resultado debe ser explicable para el operador: qué conocía Broker, de qué fuentes, por qué llegó a la empresa, por qué no llegó a otra, condiciones y plazo, y versión utilizada.

## 9. Orden propuesto para implementar, sujeto a aprobación

1. Contrato de identidad + perfil empresarial y esquema temporal de relaciones; adaptador al grafo actual. Medir cobertura de TODAS las empresas seguidas y con posiciones/órdenes del día, incluyendo emisoras locales sin SEC.
2. Enriquecedor gratuito con caché, validación y fuentes. Muestra manual revisada por negocio, no solo sector.
3. Deduplicación/resolución de noticias y acontecimientos; corpus de noticias reales en español/inglés, variantes, metáforas, menciones ambiguas, fechas y negaciones. Comparar reglas frente a extracción semántica con Ollama local en lotes pequeños (medir tiempos y precisión; no es una decisión tecnológica definitiva).
4. Relaciones económicas y reglas de recorrido justificadas, con pruebas de alcance, conflictos, temporalidad, ausencia de relaciones y costo de cálculo.
5. Publicación asíncrona en línea temporal antes de apertura y por cambios horarios, persistencia y observabilidad; primero modo sombra (solo informes sin intervenir en órdenes).
6. Calibración histórica sin adelantar noticias: medir precisión de entidades, clasificación de eventos, enlaces, cobertura, duplicados, falsos positivos, resultados económicos observados, efecto incremental frente a motor sin contexto, latencia, costo y caducidad. Acordar umbrales de aceptación antes de habilitar su consumo para decisiones. No confundir correlación de un precio posterior con causalidad.

**Primer entregable recomendado**: catálogo/perfil de empresas con rubros, roles y fuentes comprobadas, ligado al grafo de noticias sin cambiar todavía la operatoria. Si no logramos describir quién es la empresa, a qué se dedica y de qué depende, no tiene sentido automatizar el resto.

## 10. Reproducibilidad

El ZIP del laboratorio contiene scripts de consultas, resultados JSON de la muestra, prueba local y salida del conjunto de pruebas. Las consultas públicas cambian con el tiempo y pueden responder de forma diferente; se guardaron las observaciones del día. Ejecutar la prueba de recorrido con Python 3.10+ sin instalar paquetes; el script de lectura de informes usa lxml. No incorporar estos scripts directamente a Broker: son una prueba de concepto con fixtures curadas, no módulos productivos.
