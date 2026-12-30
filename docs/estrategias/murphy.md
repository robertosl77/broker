# Murphy — auditoría bibliográfica y bases para evolución de la estrategia

**Versión documental:** 0.10.0 · **Fecha:** 30/12/2026 (ART) · **Estado:** auditoría abierta; especificación candidata, no implementada.  
**Estrategia de referencia:** [murphy.json](murphy.json), identificación 0.3.0, schema 0.1.0, borrador deshabilitado. La versión de este documento no cambia la versión del JSON.  
**Tareas relacionadas:** [#96 · Grafo técnico](https://github.com/robertosl77/broker/issues/96), [#94 · Contexto de mercado/sector/instrumento](https://github.com/robertosl77/broker/issues/94), [#95 · Consumo del grafo de noticias por motor mecánico](https://github.com/robertosl77/broker/issues/95). I-022, I-037, I-039 e I-040.

## Objetivo y criterios de auditoría

Por pedido del titular, auditar por etapas pequeñas:

1. **Nivel 1:** comprobar fórmula, datos de entrada, parámetros, marcos, calentamiento, unidades, cálculo, manejo de ausencias, salida y pruebas de cada técnica contra la fuente. Separar existencia de corrección de implementación.
2. **Fidelidad de estrategia:** verificar selección, condiciones, combinaciones, confirmaciones, excepciones, horizonte, reglas de proyección, invalidación y gestión de riesgo del autor; objetivo de al menos 90 % de alineación. Definir universo evaluable de reglas verificadas y acordar criterio de cómputo antes de medir. Una brecha crítica no se compensa con cobertura de indicadores accesorios. No confundir fidelidad con rentabilidad ni con precisión de precios.
3. Elaborar planilla acumulativa por autor/técnica/regla: referencia (edición, capítulo, página), rol, entradas, parámetros, evidencia N1/N2/N3, estado, brecha, severidad, propuesta, ticket y prueba. Presentar resultado consolidado al final, sin certificar etapas todavía no verificadas.

**Clasificación de evidencias:** AUTOR (regla comprobada en fuente), ADAPTACIÓN (diseño Broker, aprobada o propuesta), PENDIENTE (hipótesis, interpretación, fuente o comprobación técnica faltante). Una mención en el libro no implica obligatoriedad para una única estrategia. Una técnica puede desempeñar varios roles. No atribuir pesos, períodos, umbrales, prioridades ni objetivos no establecidos por la fuente. Mantener versiones y no habilitar ni cambiar la configuración activa por esta auditoría.

## Fuentes y estado inicial

John J. Murphy, *Technical Analysis of the Financial Markets*, 1999. Fuente primaria [PDF inglés de books](../../books/Murphy_Technical_Analysis_EN.pdf); SHA Git verificado `f8354208e6317d0ba25ed906efe884c44202e154`. Las páginas son las impresas, no el índice del visor PDF escaneado. [Biblioteca](biblioteca.md). Distinguir técnicas de otros autores expuestas por Murphy de reglas que Murphy recomienda; capítulo 12 y anexos tienen contribuciones identificadas en el libro. Inventario preliminar derivado del índice detallado y secciones específicas; no constituye lectura exhaustiva ni certificación de cada fórmula.

En la fotografía inicial del JSON se declaran siete identificadores N1: tendencia, soporte_resistencia, patrones_precio, confirmacion_volumen, medias_moviles, rsi y macd; N2 declara una secuencia fija. No se declara ADX/DMI. El catálogo de N1 puede incluir técnicas de otros autores; no inferir ausencia de una implementación por ausencia en el JSON. Contrastar por separado con [manual N1](../manuales/nivel1.md) y código real. No inferir porcentajes de cobertura comparando siete identificadores con las familias siguientes.

## Etapa 1 — inventario preliminar (19 familias)

| Familia | Técnicas / herramientas candidatas para clasificación | Capítulo / páginas impresas |
| --- | --- | --- |
| Teoría de Dow | Tendencias primaria, secundaria y menor | 2 / 23–33 |
| Tendencias | Directrices, canales, soportes, resistencias, retrocesos | 4 / 49–98 |
| Reversión | Hombro-cabeza-hombro, dobles/triples techos y pisos, redondeos | 5 / 99–128 |
| Continuación | Triángulos, banderas, banderines, cuñas, rectángulos, movimiento medido | 6 / 129–156 |
| Volumen | Confirmaciones, divergencias, OBV, interés abierto | 7 / 157–179 |
| Multitemporal | Gráficos de períodos mayores, contexto y confirmación | 8 / 181–194 |
| Medias | SMA, WMA, EMA, cruces, envolventes, bandas de Bollinger | 9 / 195–224 |
| Osciladores | Momentum, ROC, CCI, RSI, estocástico, Williams %R, MACD e histograma | 10 / 225–263 |
| Sentimiento | Opinión contraria, indicadores de sentimiento | 10 / 257–263 |
| Punto y figura | Reversiones, directrices, conteo para objetivos | 11 / 265–296 |
| Velas japonesas | Patrones de reversión, continuación, confirmación | 12 / 297–318 |
| Elliott | Ondas impulsivas/correctivas, proyecciones Fibonacci | 13 / 319–342 |
| Ciclos temporales | Ciclos dominantes, combinados y estacionales | 14 / 343–375 |
| Sistemas direccionales | DMI, ADX, sistema parabólico de Wilder | 15 / 381–387 |
| Pivotes | Referencias intradiarias | 16 / 407 |
| Intermercado | Relaciones entre clases de activos, fortaleza relativa (no RSI), sectores e índices | 17 / 413–430 |
| Amplitud | Avance/descenso, McClellan, nuevos máximos/mínimos, TRIN, TICK | 18 / 433–452 |
| Indicadores complementarios | Demand Index, Herrick Payoff Index, ATR, STARC, Keltner | Anexo A |
| Perfil de mercado | Market Profile, valor, distribución y rango | Anexo B |

Capítulos 1 y 19: principios y checklist de integración, no indicadores autónomos. Capítulo 16: incluye riesgo/tácticas (N3 y controles globales, no todo es N1). Anexos C/D: diseño de sistemas y continuidad de futuros, no equivalen a indicadores. Registrar dependencias de datos específicas de futuros, opciones, amplitud, sector e intermercado antes de exigir cálculo en acciones/CEDEAR.

## Bases acordadas y propuestas para diseño

### Nivel 1: catálogo reutilizable

Una única implementación por técnica/operador y versión, independiente del autor. Calcula sobre datos al corte, devuelve evidencia y estados de validez. Las estrategias declaran qué técnicas necesitan, marcos y parámetros; no duplicar cálculos idénticos. No convertir gestión operativa en cálculo técnico.

### Nivel 2: grafo declarativo por estrategia (diseño pendiente, #96)

El titular selecciona Murphy como una sola estrategia global (I-039). No crear un Murphy separado por cada indicador ni ejecutar todos como votos iguales. El JSON futuro deberá expresar condiciones, dependencias, selección y combinación; el esquema técnico y su migración aún no están aprobados. Los roles no son excluyentes: contexto/régimen, dirección, confirmación, señal, proyección, invalidación. El intérprete mecánico y los de IA deben compartir las mismas reglas y evidencia.

```mermaid
flowchart TD
    A[Datos de mercado disponibles al corte] --> B[Catálogo de técnicas N1]
    B --> C[ADX: evidencia de fuerza de tendencia]
    B --> D[Tendencia en distintos marcos: dirección y estructura]
    C --> E[Grafo declarativo de Murphy N2]
    D --> E
    B --> E
    F[Contexto de noticias al corte] --> E
    E --> G[Selección y combinación justificadas]
    G --> H[Proyección o resultado indeterminado]
    H --> I[N3: decisión y controles operativos]
```

Diagrama conceptual, no especificación de condiciones aún. ADX es evidencia de fuerza, no dirección ni precio; un ADX descendente no demuestra automáticamente lateralidad. La tendencia multitemporal aporta contexto/dirección, no un voto arbitrario. Revisar capítulo 10 (osciladores y tendencia), capítulo 15 (DMI/ADX), capítulos 4/8/19 (estructura y escalas); especificar la lógica en la etapa 2. No fijar umbrales ni períodos de Broker hasta distinguir regla de fuente y adaptación.

N2 debe conservar por corte instrumento, horizonte, marcos, versiones, datos disponibles, técnicas calculadas/aplicadas/no aplicables/faltantes, condiciones, evidencias, divergencias y razones. Si falta evidencia no simular resultado ni fabricar objetivo; respetar [I-040](../fichas/informacion_incompleta.md) y [contrato de N2](../fichas/contrato_nivel_2.md). N3 conserva decisión inmediata/programada, gestión de posiciones, gastos y límites; no autorizar operaciones desde el grafo.

### Grafo de noticias: entrada diferente del grafo de técnicas

Mercado general, sector e instrumento son ámbitos de contexto (capítulos 17–19); las relaciones de precios/índices/sectores se calculan con información técnica, no mediante titulares. El grafo de noticias puede aportar hechos y riesgos contextualizados, nunca sustituir OHLC, ADX ni evidencia de confirmación de tendencias. #94/#95 contemplan evaluación de cobertura y consumo por motor mecánico, sin imponer relevancias inventadas. Separar impacto hipotético de hecho comprobado y conservar fechas al corte. No implementar las issues en esta auditoría.

## Etapa 2 — primera clasificación funcional: filtros de selección y contexto

**Fuentes comprobadas directamente en PDF:** cap. 8, pp. 181–182; cap. 10, pp. 251–252 y 255–256; cap. 15, pp. 384–387 y 390; cap. 19, p. 454. Las reglas siguientes son paráfrasis de pasajes concretos y no constituyen un sistema de negociación íntegro.

| ID de auditoría | Herramienta / regla | Función comprobada | Referencia |
| --- | --- | --- | --- |
| M-F01 | ADX (parte de DMI de Wilder) | Régimen/fuerza: valorar sistemas de tendencia frente a osciladores según evolución de la fuerza direccional | 15, 384–387, 390 |
| M-F02 | DMI (+DI, -DI) | Dirección; cruces y filtro direccional de señales de Parabolic u otros sistemas tendenciales | 15, 385–386 |
| M-F03 | Tendencia mayor / intermedia / menor y marcos semanal y diario | Contexto/dirección; en la combinación semanal-diaria, el semanal filtra la señal diaria (ejemplos MACD y estocástico) | 8, 181–182; 10, 256; 19, 454 |
| M-F04 | Estructura y fase del movimiento (ruptura y maduración) | Cambiar relevancia de osciladores según fase del movimiento, no solo según ADX | 10, 251–252 |
| M-F05 | Histograma MACD y divergencias | Evidencia de debilitamiento/confirmación; la vuelta hacia cero precede al cruce, no justifica por sí sola abrir una posición contraria a la tendencia | 10, 251, 254–256 |
| M-F06 | Dirección de mercado general y sectores | Contexto técnico top-down, junto a instrumento y marcos; no reemplazar con noticias | 17 (pendiente revisión detallada); 19, 454 |

### M-F01/M-F02 · DMI/ADX

**AUTOR, validado:** ADX se expresa en escala 0–100; evalúa fuerza y no dirección. Murphy favorece métodos de seguimiento cuando ADX sube y métodos no tendenciales/oscilladores cuando la fuerza direccional es baja (pp. 384–385, 390). P. 386 describe la caída desde encima de **40** como advertencia temprana de debilitamiento, y la recuperación por encima de **20** como indicio frecuente de nueva tendencia. Las figuras 15.5, 15.7 y 15.8 ilustran estas transiciones. Fig. 15.7 utiliza **14 semanas** de ADX; no se ha establecido un período universal para todos los marcos a partir de ese gráfico. Los niveles 20 y 40 son referencias textuales de Murphy, no una garantía ni fronteras rígidas de tres regímenes. No imponer el umbral 25 de otras prácticas como regla de Murphy. No extrapolar el porcentaje de tiempo en tendencia que cita de Wilder al universo Broker.

DMI indica dirección mediante +DI y -DI; su relación puede filtrar señales contrarias del sistema parabólico (pp. 385–386). El uso operativo del cruce queda sujeto a N3 y controles de la aplicación. ADX por sí solo no indica precio objetivo, tendencia alcista/bajista, entrada ni salida.

**ADAPTACIÓN propuesta para Broker (no código ni schema aprobado):** un nodo N1 compuesto DMI/ADX, compartiendo cálculo de movimiento direccional y rango verdadero; salida candidata: +DI, -DI, ADX, historia suficiente para evolución/cruces, período, marco, corte, cobertura y validez. La interpretación/trayectoria de estados corresponde a N2. Insumos imprescindibles para el cálculo estándar de Wilder: máximo, mínimo, cierre y cierre anterior por barra comparable (apertura útil para contrato OHLC general, no término necesario de ADX). Verificar fórmula específica de suavizado, inicialización, longitud mínima/convergencia, casos de TR o suma DI cero y referencias de Wilder en etapa 4, no atribuir fórmulas no especificadas al texto de Murphy. No rellenar highs/lows con cierres.

| Evidencia de fuerza | Relevancia cualitativa en N2 (propuesta, sin pesos fijos) |
| --- | --- |
| ADX al alza, estructura tendencial confirmada | Favorecer métodos tendenciales; osciladores como apoyo/confirmación y contexto según fase |
| ADX bajo y estructura de rango confirmada | Favorecer osciladores y referencias de rango (soporte/resistencia); las medias no son señal autónoma de dirección |
| Descenso desde encima de 40 | Advertir pérdida de fuerza; comprobar si se mantiene estructura, hay transición o rango |
| Ascenso que cruza 20 desde abajo | Indicio de inicio/reanudación; confirmar con estructura y dirección (+DI/-DI) |
| ADX y estructura contradictorios, o faltan barras | Estado de selección indeterminado/transición según evidencia; no inventar clasificación ni forzar objetivo |

Ningún estado de la tabla es una orden. Condiciones conjuntas y estado explícito de transición/indeterminación son adaptaciones de seguridad y trazabilidad; el libro no especifica este autómata.

### M-F03 · Tendencia multitemporal

**AUTOR, validado:** p. 181–182 exige situar comportamiento diario en estructura de largo plazo; p. 454 pide examinar marcos semanal y mensual y distinguir tendencias por escala. P. 256 indica que en combinación semanal-diaria la señal semanal determina el sentido y la diaria afina el momento; ejemplifica MACD y estocástico. No equivale a una regla universal de que todos los marcos y todos los indicadores deban concordar simultáneamente. La jerarquía semanal/diaria tiene sustento; extenderla a 1M/1W/1D/5min para intradía es una adaptación pendiente de especificar y contrastar. No confundir marco del indicador con horizonte objetivo.

**ADAPTACIÓN propuesta:** N1 calcula estructura por marco y deja máximos/mínimos, rupturas, cobertura, barra final y parámetros; N2 distingue tendencia primaria/intermedia/menor, dirección del marco de contexto, relojes y estructura del marco operativo. Conservar conflicto y datos faltantes como estados distintos de lateral. Sin confirmación no simular el marco superior. Revisar fuentes de mercado/sector separadas de la serie del instrumento (M-F06), y no resolver conflicto mediante mayoría de votos.

### M-F04/M-F05 · La etapa del movimiento también condiciona selección

**AUTOR, validado:** cap. 10, pp. 251–252: osciladores son especialmente útiles en rango y para temporizar en el sentido de la tendencia; tras una ruptura importante pueden permanecer en extremos, por lo cual se subordina su lectura a la nueva tendencia. En una tendencia madura aumenta su relevancia (sin porcentaje dado); las divergencias advierten pérdida de impulso. P. 255: el histograma MACD puede alertar debilitamiento antes del cruce. No tomar un RSI sobrecomprado, aislado, como motivo automático de invalidación de una ruptura alcista ni una divergencia como inversión ya confirmada.

**ADAPTACIÓN propuesta:** nodo de fase (ruptura/inicio, desarrollo, madurez/debilitamiento o indeterminado); requerirá evidencia de rupturas, estructura, volumen, osciladores e invalidación según respectivas fichas de auditoría. No definir aún algoritmo de madurez ni umbrales de volumen: pendientes de la revisión de cada técnica. Una ruptura no se presume por ADX al alza.

### Grafo funcional candidato de esta etapa

```mermaid
flowchart TD
  A[DMI/ADX por marco] --> D[Evaluar fuerza y régimen]
  B[Estructura por marco] --> D
  B --> E[Contexto y dirección de marco mayor]
  C[Patrones, ruptura y evidencia de impulso] --> F[Fase del movimiento]
  A --> E
  D --> G[Selección de familia técnica según evidencia]
  E --> G
  F --> G
  G --> H[Seguimiento / rango / confirmación / indeterminado]
  H --> I[Proyección N2 sustentada y trazable]
```

Grafo ilustrativo no ejecutable. No obliga a calcular toda técnica en todo marco. Mantener reglas por autor, ejecutar cálculos compartidos una vez, y registrar los caminos usados. M-F06 se incorpora como contexto cuando se especifiquen índices y comparables; noticias no sustituyen ningún nodo de cálculo.

### Primer contraste con Broker: brechas comprobadas por inspección estática

Base de código: `version-1` al crear `auditoria-murphy`. No se ejecutaron pruebas ni se consultaron endpoints de mercado; la inspección no acredita disponibilidad de datos del proveedor.

| Hallazgo | Evidencia | Consecuencia / requisito futuro |
| --- | --- | --- |
| M-B01 · ADX/DMI no registrado | [registro.py](../../backend/nivel1/registro.py) no importa ADX/DMI; [JSON Murphy](murphy.json) no lo declara | Incorporar cálculo compartido tras validar fórmula y contrato; declarar regla de selección en grafo N2. #96. |
| M-B02 · N1 no recibe H/L en series actuales | [contrato.py](../../backend/nivel1/contrato.py) documenta intradiaria t,c,v,va y anual t,c. [simulation_inputs.py](../../backend/simulation_inputs.py) construye 5min con t,c,v,va (si disponible), anual con t,c,v. [mercado.py](../../backend/iol/mercado.py), cierres()/guardar_historia(), conserva histórico diario de cierre y volumen; recorrido() produce extremos intradiarios observados/reconstruidos, pero no se trasladan a ese contrato. | Riesgo crítico para implementar ADX/DMI auténtico y otros indicadores OHLC. Verificar qué provee IOL, persistir OHLC genuino o cobertura declarada, propagarlos al N1 real/simulado, agregar por período sin perder extremos y normalizar consistentemente. Extremos observados no equivalen necesariamente a máximos/mínimos completos de una vela debido a muestreo/huecos. No inventar OHLC usando cierre. |
| M-B03 · Estructura mixta equivale a LATERAL en módulo actual | [tendencia.py](../../backend/nivel1/tecnicas/tendencia.py): pivotes sobre cierres; si máximos y mínimos no suben ambos ni bajan ambos, retorna LATERAL | Contrastar con cap. 4 en auditoría individual; distinguir rango real de estructura mixta, ruptura, ausencia/conflicto. Revisar pivotes H/L versus cierre como adaptación explícita. |
| M-B04 · Marco temporal y cobertura | tendencia.py agrupar() conserva última barra diaria por semana/mes, no OHLC agregado; serie() excluye día en curso, pero agrupar() puede incluir semana/mes aún abiertos hasta el último día disponible. Histórico anual puede aportar solo ~12 barras mensuales. | Revisar reglas de barras completas/parciales, cobertura de pivotes y calentamiento de ADX/DMI por marco; no asumir que un año basta. Separar marco analítico del horizonte. Declarar uso de barra parcial si se admite y evitar datos futuros. |
| M-B05 · Falta representación de condiciones | JSON Murphy enumera secuencia y reglas, no explicita condiciones de régimen, fase o filtro semanal/diario. MACD declarado solo 1D; estocástico no registrado en catálogo inspeccionado. | Diseñar grafo #96 y catálogo faltante en próximas etapas; no extender parámetros ni cambiar JSON vigente sin revisión. |

### Criterios de aceptación que deberán convertirse en pruebas

- ADX y DMI sobre serie OHLC de referencia independiente, con semilla y calentamiento documentados. Serie ascendente/descendente con igual fuerza, rango, descenso desde >40 y cruce ascendente de 20; comprobar que fuerza no se usa como dirección. TR y DI nulos/degenerados, huecos y ausencia de datos.
- Contexto semanal/diario concordante y discordante, marcos incompletos, agregación OHLC, cierre de semana/mes, cobertura mensual insuficiente para pivotes/cálculo y ausencia de look-ahead.
- Ruptura acompañada por oscilador extremo frente a madurez con divergencia; demostrar diferencia de relevancia sin pesos inventados. Rango confirmado vs estructura mixta; ADX decreciente con tendencia aún intacta.
- Validar mismos datos/versión/parámetros en modo real y simulado; auditar qué se omitió y por qué. Mismos criterios de selección para motores; pruebas de salida N2 no se confunden con órdenes N3.
- Auditar cada brecha con código, fuente, caso reproducible y estado antes de certificar corrección o calcular 90 %.

**Próximo paso:** completar clasificación funcional e inventario de datos faltantes por familia; ficha específica de tendencia y DMI/ADX con fórmula verificable, parámetros, datos y pruebas; recién después cerrar condiciones del grafo. Mantener #96 y relacionar brechas de contrato de datos con tareas existentes o nuevas cuando se verifique y priorice su alcance. No se desarrolla nada en esta etapa.

## Etapa 3/4 — fichas de auditoría individual: tendencia y DMI/ADX

**Entrega parcial, 22/12/2026 ART.** Contraste sobre la rama `auditoria-murphy` (código original de `version-1` al crearla). Fuente primaria: PDF Murphy 1999 (hash indicado arriba). Verificados pp. 49–52, 55–57, 65–72, 181–182, 251–252, 256, 384–387, 390, 454. Pruebas locales de solo lectura en copia temporal de código: sin operación, sin cambios de aplicación, sin actualizar JSON. Alineación cualitativa por regla: conforme/parcial/no conforme/faltante/pendiente; no asignar porcentaje aún. Las decisiones previas del titular se preservan hasta que apruebe expresamente su sustitución.

### M-T01 · Tendencia estructural y directriz

**Fuente AUTOR.** Cap. 4, pp. 49–52: dirección por sucesión de picos y valles, ambos ascendentes (alcista), ambos descendentes (bajista), aproximadamente horizontales (lateral); distintas escalas coexisten. No toda divergencia de sentidos es lateral. Pp. 55–57: niveles y fallos al superar el extremo antecedente alertan de posible cambio; no garantizan inversión. Pp. 65–68: directriz ascendente por mínimos de reacción, descendente por máximos de reacción; dos contactos permiten construirla, un tercer contacto con reacción valida. Pp. 70–72: distinguir penetración intrabar de cierre; se describen como alternativas filtros de precio, tiempo, punto entero o cierre semanal. Ejemplo 3 % para directrices largas y posible 1 % para horizontes más cortos; la regla de dos cierres consecutivos es filtro alternativo en días, no condición obligatoria para todos los marcos ni una regla automáticamente trasladable a 5min. Pp. 181–182, 256: combinar contexto de escalas con el marco operativo. La técnica no es una regresión lineal ni una predicción garantizada de precio.

| Criterio | Implementación de Broker / resultado | Evaluación y corrección candidata |
| --- | --- | --- |
| Picos/valles en ascenso o descenso | `sentido` compara estrictamente los últimos `cantidad`; en el mismo sentido etiqueta ALCISTA/BAJISTA. | Conforme en principio sobre los pivotes elegidos; revisar la fuente de pivotes. |
| Fuente de máximos/mínimos | `pivotes(cierres, ventana)` usa solo c. Las figuras del capítulo 4 describen extremos de oscilación del precio. Los máximos/minimos de barra pueden diferir radicalmente del cierre. | Parcial alto impacto. Definir modo OHLC (H para picos, L para valles) como referencia candidata; cierre como modo explícito/contestable, no como OHLC equivalente. Cierre sigue siendo relevante para validar ruptura (p. 71). Revisar empates, picos simultáneos en barra exterior y pivotes alternados, sin inventar orden intrabar. |
| Lateralidad | `tendencia = LATERAL` para TODO par de sentidos distinto de SUBEN/SUBEN o BAJAN/BAJAN. | No conforme: compresión (máximos bajan, mínimos suben), expansión, transición, mezcla, igualdad parcial son distintas a un rango horizontal. Proponer horizontalidad/rango verificable y estado MIXTA/INDETERMINADA o transición; los estados y tolerancia concretos se acuerdan, no se atribuyen a Murphy. |
| Confirmación de pivote y mirada futura | `ventana` cierres pasados y posteriores comparados, todos disponibles al corte. Empate selecciona primero localmente (estricto por izquierda, no estricto por derecha). | Conforme respecto de uso al corte en serie ordenada y barras finalizadas. Adaptación de latencia: fecha extremo distinta de fecha confirmación. Entregar ambos momentos; no inferir que un pivote era conocido antes. Validar desorden, duplicados, huecos, barras parciales y empates. |
| Directriz | `linea` une primero y último de los puntos seleccionados y extrapola por índice de barra (redondeo centavos); calcula toques dentro de `rota`. | Parcial: criterio de 2 puntos y chequeo de 3 toques contemplado; el resultado no distingue directriz tentativa de confirmada ni devuelve contactos/reacciones, anclajes definitivos ni margen de validación. Contar rebote posterior, validar que no haya penetraciones indebidas entre anclas, registrar directriz original y nueva candidata sin reajuste retroactivo; no usar banda oblicua de puntos mixtos como rango confirmado. Auditar valor redondeado vs cálculo sin redondeo en límite de ruptura. |
| Ruptura | `rota` usa último cierre frente a último pivote y, con 3 toques, frente a directriz, aplica tolerancia compartida de soporte/resistencia (o 0 si ausente); solo si estructura no lateral. | Parcial: identifica advertencia antes de confirmar otro pivote, pero colapsa alerta/ruptura confirmada, no expone detalle ni contempla filtros temporales elegibles. Separar penetración, cierre fuera y confirmación; validar tolerancia numérica/finita/no negativa/rango; separar tolerancia de agrupación de niveles y filtro de ruptura. No imponer 3 %/1 % universales; configurar por estrategia/marco con fuente. |
| Agregación | `agrupar` selecciona última barra diaria de semana ISO/mes; `serie` descarta día del corte, sin comprobar fin de semana/mes. | No conforme para OHLC y marcos cerrados. Agregar O primero, H max, L min, C último, V suma solo si válida/comparable; usar calendario bursátil, huecos y marca de vela cerrada o parcial explícita. |
| Cobertura de pivotes | Reporta mínimo teórico `2*ventana+1+2*(cantidad-1)`, después verifica cantidad real de picos/valles. Sin suficientes omite. | Buen manejo de ausencia, pero cota de barras no asegura pivotes y ventana larga en marcos mayores produce alta latencia. Reportar cobertura efectiva y causa; una serie monotónica sin pivotes suficientes no es lateral. |

**Parámetros reales de Broker, procedencia:** [decisiones](../decisiones.md), decisión 114 y 113, y [settings.py](../../backend/settings.py) declaran `tecnica.tendencia.ventana=5` (1–50) y `cantidad=2` (2–5), aprobados por titular; no hay período universal de pivotes dictado por Murphy. [El JSON](murphy.json) declara cuatro marcos 1M, 1W, 1D y 5min con parámetros vacíos. [ejecutor.py](../../backend/nivel1/ejecutor.py) combina parámetros generales, propios, compartidos y ajustes del titular (estos prevalecen). Sin config, tendencia retorna PARAMETRO_AUSENTE, lo prueba la suite; no afirmar que falten en ejecución normal, donde hay parámetros de configuración persistidos/defaults. Tolerancia compartida se lee de settings de soportes/resistencias (default 1 %, decisión 115/113); no es una regla universal de Murphy. Migración futura debe respetar preferencias existentes, versionar procedencia y no atribuirlas al autor.

Con ventana simétrica 5, confirmar un extremo requiere 5 barras posteriores (25 minutos en 5min, 5 sesiones en 1D, 5 semanas o 5 meses en marcos superiores); esto no es un error de mirada futura, pero sí una latencia explícita que debe contrastarse según horizonte. El mínimo reportado para 5/2 es 13 barras y puede necesitar más pivotes. Actualmente `RUEDAS=249` en mercado.py y un año simulado aportan ~52 semanas y ~12–13 meses; marco mensual frecuentemente no alcanza. No extrapolar mensual si no hay datos. Propuesta: parametrización por marco y propósito, no fijar números nuevos sin validar fuente y pruebas.

**Contrato candidato N1:** entrada instrumento/moneda, marco, corte, fuente/versión, calendario, OHLC comparable, barras ordenadas y completas o parciales marcadas, faltantes, ventana y cantidad por marco, política empates, escala de precio, filtros elegidos y sus parámetros. Salida: estructura y sentidos de picos/valles, rango o mezcla con evidencia, pivotes con hora de extremo y de confirmación, anclajes/toques y estado de directriz, valor al corte, penetración y confirmación de ruptura diferenciadas, cobertura/calidad. Mantener el contrato VALIDO/OMITIDO/FALLIDO; un estado estructural indeterminado no equivale a error de cálculo. Contexto y elección de filtro de estrategia en N2; decisión en N3.

### M-T02 · DMI/ADX (Wilder) — cálculo faltante, uso verificado

**AUTOR:** Murphy capítulo 15 pp. 384–387, 390: filtro de fuerza y régimen (ADX), sentido y filtro direccional (+DI/-DI); referencia a ascenso atravesando 20 y caída desde >40 como indicios de cambio de fase. Ejemplo 14 semanas en p. 386. El período de 14 es un candidato convencional de Wilder, no período universal impuesto por Murphy. No reemplazar esta referencia con umbral 25 de otros sistemas. No hay precio objetivo propio del ADX.

**Cálculo técnico de Wilder contrastado por fuente complementaria:** [ChartSchool, Average Directional Index](https://chartschool.stockcharts.com/table-of-contents/technical-indicators-and-overlays/technical-indicators/average-directional-index-adx) y [código de referencia TA-Lib ADX](https://github.com/TA-Lib/ta-lib/blob/main/ta_codegen/input/adx/adx.c). No confundir las fórmulas de Wilder con recomendación operativa de Murphy. Para barras cronológicas H (máximo), L (mínimo), C (cierre), y período n entero ≥2 (candidato):

```text
u = H[t] - H[t-1]
d = L[t-1] - L[t]
DM+ = u si u > 0 y u > d; en otro caso 0
DM- = d si d > 0 y d > u; en otro caso 0
TR = max(H[t]-L[t], |H[t]-C[t-1]|, |L[t]-C[t-1]|)

S_n(X) = suma primeras n transiciones válidas
S_t(X) = S_(t-1)(X) - S_(t-1)(X)/n + X[t]
DI+ = 100*S(DM+)/S(TR)
DI- = 100*S(DM-)/S(TR)
DX = 100*|DI+ - DI-|/(DI+ + DI-)
ADX inicial = media de primeros n DX válidos consecutivos
ADX posterior = ((n-1)*ADX anterior + DX actual)/n
```

TR y movimientos requieren H/L actuales/previos y cierre previo; apertura y volumen no son términos de esta fórmula, pero deben preservarse para las demás técnicas. El empate de movimientos da cero ambos. Las líneas DI y ADX son adimensionales entre 0–100. Ejemplo de semilla explícita por suma de n transiciones desde la segunda barra, sin redondeos intermedios: DI inicial después de n+1 barras, ADX inicial después de 2n barras (n=14: 15 y 28 respectivamente; primer ADX índice 27 comenzando en 0). Hay convenciones de inicialización diferentes entre bibliotecas; seleccionar y versionar una, y contrastar contra referencia independiente sin exigir coincidencia exacta a una semilla distinta. ChartSchool advierte que el suavizado puede necesitar del orden de 150 períodos para estabilizar con n=14; **objetivo orientativo de calentamiento, no mínimo matemático ni regla de Murphy**. Medir sensibilidad al historial/semilla, no presentar primer resultado como plenamente estabilizado.

| Marco (período 14, solo ejemplo a evaluar) | 28 barras para primer ADX con semilla anterior | ~150 barras, referencia orientativa de estabilidad |
| --- | --- | --- |
| 5min | 140 min desde inicio de primeras barras completas si no se aporta histórico anterior | 750 min de negociación; más de una sesión BCBA |
| 1D | 28 sesiones | 150 sesiones |
| 1W | 28 semanas | 150 semanas (casi 3 años) |
| 1M | 28 meses | 150 meses (12,5 años) |

Un año de histórico no permite calcular este ADX mensual; no exigir todos los marcos por defecto. Para intradía, decidir continuidad entre sesiones y tratamiento del salto overnight; historial intradía previo comprobado permite calentar antes, sin mezclar 1D con 5min. Mantener sesión, zona, ajuste y cobertura. Definir también ventana histórica de ADX para detectar sentido/cruces y estado de movimiento; el valor tiene retardo y no mide dirección de precio.

**Casos límite (adaptaciones propuestas, pendientes de autorización/prueba):** empate DM cero; barras internas; outside bars con movimiento dominante; TR incluye saltos por cierre previo; TR suavizado cero o suma DI cero deben reportarse explícitamente como falta de movimiento o denominador cero, no dividir ni ocultar incidencia; distinguir precios planos válidos de ausencia. Acordar si se devuelve cero definido con bandera SIN_MOVIMIENTO o se omite (contrastar con referencias); jamás fabricar valores para huecos. Pedir historial válido, no unir silenciosamente períodos faltantes; normalizar coherentemente precios H/L/C y O en splits, sin usar datos posteriores al corte. Aceptar salidas tras calentamiento solo con calidad/criterio de estabilidad declarado. No definir pesos de ADX ni convertir un descenso automáticamente en lateral.

**Situación Broker:** no está en registro ni JSON. Solicitud `adx` de prueba devuelve TECNICA_NO_REGISTRADA; por ello **FALTANTE**, no es una fórmula incorrecta implementada. Un módulo N1 reutilizable candidato `dmi_adx` calcula TR, DM, DI y ADX juntos por instrumento/marco/período; puede aprovechar cálculo de TR/ATR compartido si se valida contrato. Devuelve último valor y antecedentes a corte (valores DI/ADX, cobertura, calentamiento, parámetros y calidad, cruces/evidencia objetiva). N2 aplica interpretación y selección, nunca N1 genera una orden.

### M-D01 · Confirmación de disponibilidad de datos y pérdida en la cadena Broker

Consulta de **solo lectura** a herramientas de mercado IOL, 22/12/2026 ART, ejemplo público GGAL BCBA (no cuenta/tenencias/órdenes):
- Histórico diario 15–18/12/2026: cuatro barras devolvieron date/time/open/high/low/close/volume. Confirma capacidad de obtener H/L diarios por dicha conexión; no garantiza todas las especies, períodos, ajustes ni el endpoint de la aplicación.
- Intradiario 22/12/2026: 1.396 registros con time/price/volume, que ocupan 90 intervalos de 5 minutos; son registros de precios, no respuesta OHLC ni garantía de todas las transacciones, cobertura o volumen comparable. Se pueden agregar OHLC de los precios observados, no afirmar que sean extremos reales de todo el mercado sin verificar método/cobertura. Verificar disponibilidad, retención, paginación, límites y semántica por proveedor. No usar ticks de hoy para rellenar históricos inexistentes.

**Pérdida constatada:** [cliente.py](../../backend/iol/cliente.py) historia() llama `/broker/market-data/{simbolo}/bars`; [mercado.py](../../backend/iol/mercado.py) cierres()/guardar_historia() extrae y persiste cierre/volumen; [store.py](../../backend/store.py) tabla broker_market_daily solo contiene close/volume (más identificación/fecha/consulta). `recorrido()` usa cotizaciones muestreadas y cambios de extremos diarios para reconstruir extremos observados; [simulation_inputs.py](../../backend/simulation_inputs.py) no los propaga a N1. Validar disponibilidad efectiva del endpoint propio de Broker y, para intradía, si tiene acceso a la misma serie de registros que el conector (no se accedió a credenciales ni se llamó al servicio de la app). No confundir extremo acumulado de la rueda con H/L de la barra. No atribuir completos a datos reconstruidos a partir de muestras/partes; simulado debe producir barras internamente consistentes y conservar procedencia simulada por separado.

**Contrato de datos candidato previo a los indicadores:** recuperar/persistir OHLCV diario, reconstruir OHLC intradiario desde datos de cobertura verificada o barras del proveedor, normalizar O/H/L/C con mismo factor y preservar originales/versiones; identificar operaciones corporativas, moneda, instrumento, sesión, timestamp/cierre de barra, tipo de cobertura, huecos y retrasos; mantener compatibilidad con técnicas previas. Agregar semanal/mensual verdadero. Asegurar real/simulado/replay y disponibilidad por marco; elegir históricos más largos para marcos mayores mediante evaluación de proveedor/costo, no inventar barras ni históricos. Validar calendario y hora del corte (no usar operaciones del futuro). Conservar procedencia y actualizaciones. Los detalles de esquema/migración y volumen se acuerdan antes de programar.

### M-P01 · Evidencias ejecutadas sin modificar la aplicación

Copia temporal de los archivos exactos de la rama en entorno aislado. Se ejecutaron directamente siete funciones existentes de [tests/test_nivel1.py](../../tests/test_nivel1.py) (pytest no instalado; mismas aserciones, sin fixtures para estas funciones). **7/7 pasaron**: estrategia declara técnicas y ausencia de parámetros sin config; tendencia alcista/bajista/lateral; confirmación sin barras futuras; agregación semanal/omisión; parámetros compartidos de soporte; pérdida del último mínimo; ruptura por directriz con tres toques. No equivale a suite completa ni prueba de producción.

| Prueba adicional ficticia | Resultado observado | Interpretación |
| --- | --- | --- |
| OHLC: c=[100,110,102,115,105,120,109,121,110], h=[105,150,110,146,112,143,115,140,115], l=[95,103,91,108,97,113,99,116,101]; ventana=1, cantidad=2 | VALIDO, ALCISTA por máximos cierre 120→121 y mínimos cierre 105→109; extremos H 143→140, L 97→99 | Cierre y estructura por extremos pueden discrepar; evidentemente no hay máximos y mínimos OHLC ambos ascendentes. No clasificar esa estructura como alcista confirmada por H/L. |
| c=[100,120,105,115,108,112,109], ventana=1, cantidad=2 | VALIDO, LATERAL con máximos BAJAN y mínimos SUBEN | Compresión/estructura mixta confundida con lateralidad. |
| Agregar fechas 07,11,14,15,16/12/2026 al marco 1W, 1M | Semana 14–16 y mes al 16 incluidos aun sin cierre de período; se conserva solo último c | Confirmada falta de distinción cerrado/parcial; no OHLC. |
| Solicitud sin config ni parámetros | PARAMETRO_AUSENTE | No atribuir ausencia a entorno productivo si carga ajustes; evidencia de contrato. |
| Solicitud técnica ADX, período 14 | TECNICA_NO_REGISTRADA | Faltante reproducido. |

**Criterios de aceptación para futura construcción (no ejecutados):**
- Datos fixtures OHLC base verificables, H≥max(O,C), L≤min(O,C), precios positivos cuando aplica, orden y unicidad, timezone/calendario, barra parcial/hueco y sin look-ahead; validación comparativa de cotizaciones e histórico. No salvar ausencia inventando extremos. Retrocompatibilidad y migración no destructiva; modos real/sim/replay.
- Tendencia: alcista/bajista/lateral horizontal vs compresión/expansión/mixta, empate, barra exterior con dos candidatos, sin pivotes, latencia/cobertura, pivote conocido al corte, agregación OHLC de semana/mes completa/parcial, 2 puntos tentativos vs 3 contactos con rebote, falsos quiebres intrabar/cierre y filtros de precio/tiempo separados, revalidación versionada y zona de invalidación. Validar regresión de soportes/resistencias y patrones que usan pivotes/ventana.
- DMI/ADX: referencia Wilder con n pequeño y 14, serie ascendente y reflejada descendente (misma fuerza, DI invertidos), rango, inside/outside y empate, gap, TR=0 y suma DI=0, falta de H/L, mínimo exacto y calentamiento prolongado, consistencia frente a escalado y split comparable; contraste numérico con cálculo independiente y semilla acordada. Ejemplo analítico ficticio: si TR constante=2, movimientos +1/-0 durante todas las transiciones, DI+=50, DI-=0 y DX/ADX=100 desde sus primeras salidas válidas; reflejo invierte DI, ADX igual. No se implementó ni se comparó código de ADX aún.
- N2: independencia de régimen, dirección y fase; descenso desde 40 no obliga a rango; cruce ascendente 20 es evidencia, no certeza; confirmación de contexto semanal/diario y datos incompletos. En presencia de estructura mixta no tomar ADX como dirección. Paridad mecánico/IA con mismo grafo, entradas y versiones. N3 conserva reglas comunes.

## Etapa 3/4 (continuación) — fichas M-T03 a M-T05: soportes y resistencias, patrones y volumen

**Entrega del 23/12/2026 ART, preparada por Claude a continuación del trabajo de ChatGPT.** Mismo método: solo lectura del código de `version-1` (ea2ee4a), sin cambiar la aplicación ni el JSON. Páginas leídas: 55–57, 59–72, 80–87, 90–96, 101–124, 157–168. La lectura se hizo sobre el EPUB inglés de [books](../../books/Murphy_Technical_Analysis_EN.epub), que conserva la numeración impresa. Las reglas son paráfrasis. Clasificación: conforme, parcial, no conforme, faltante.

### M-T03 · Soportes, resistencias, rupturas y canales

**AUTOR.** Un soporte es, en general, un mínimo de reacción previo, y una resistencia un máximo previo (p. 55): alcanza con uno. La zona pesa más cuanto más tiempo se operó en ella, con más volumen y más cerca en el tiempo (p. 60). Un nivel cambia de rol solo cuando se lo atraviesa de forma significativa; Murphy menciona 3 % para niveles mayores y algo como 1 % para plazos cortos, y aclara que cada analista debe decidirlo (pp. 61–64). Para dar por válida una ruptura se usan filtros de precio (1–3 %) o de tiempo (dos cierres seguidos), también en soportes y resistencias importantes (pp. 71–72). Un canal es una paralela a la directriz: no llegar a ella avisa debilidad, superarla indica aceleración y el ancho del canal da una medida (pp. 80–85). Las correcciones suelen devolver entre un tercio y dos tercios del movimiento previo, con 50 % como referencia más conocida; pasar los dos tercios favorece un cambio de tendencia (pp. 85–87).

| ID | Regla | Broker hoy | Evaluación y corrección candidata |
| --- | --- | --- | --- |
| M-T03a | Un mínimo o máximo previo ya es un nivel | Exige `toques` ≥ 2 (decisión 115); un extremo único no se informa | **Parcial, impacto alto.** Se pierde el soporte más inmediato. Candidata: informar también el último extremo, marcado con un solo toque, y dejar que el nivel 2 le dé menos peso. Cambia una decisión aprobada: requiere al titular. |
| M-T03b | Cambio de rol solo tras una ruptura significativa | El rol sale de comparar el nivel con el último precio: cruzarlo por un centavo ya lo convierte | **No conforme.** Separar «en prueba», «atravesado» y «rol cambiado» con el filtro elegido. |
| M-T03c | Peso por tiempo, volumen y cercanía | Informa `toques` y `ultimo_toque`; el nivel 2 elige el más cercano sin usarlos | **Parcial.** Entregar los tres datos sin puntaje: Murphy no da pesos. |
| M-T03d | Extremos de la barra | Usa solo cierres | **Parcial.** Depende de M-B02 (faltan máximos y mínimos). |
| M-T03e | Zona, no precio exacto | Agrupa por cercanía al promedio del grupo y devuelve un único valor | **Parcial.** El grupo puede ser más ancho que la tolerancia. Informar los bordes de la zona. |
| M-T03f | Filtro según el plazo | Una sola `tolerancia_pct` sirve para agrupar niveles, decidir rupturas de tendencia, comparar los picos de un patrón, anularlo y ubicar el stop, en 1D y en 5min | **No conforme en diseño.** Son cinco usos distintos: separar parámetros por uso y por marco. El 1 % de Murphy es para plazos cortos en general, no específicamente para barras de 5 minutos. |
| M-T03g | Niveles de días anteriores en el gráfico del día | En 5min solo existen las barras de la rueda; los niveles viejos llegan por 1D | **Parcial.** Requiere conservar barras de 5 minutos de días anteriores. |
| M-T03h | Canales | No hay técnica | **Faltante.** Complementaria: Murphy pone la directriz por encima de la línea de canal (p. 85). |
| M-T03i | Retrocesos de 33, 50 y 66 % | PR2 de `murphy.json` los nombra, pero ningún módulo los calcula | **Faltante, impacto alto:** es una regla declarada y no ejecutada. Tampoco se controla el límite de dos tercios. |
| M-T03j | Huecos y días de reversión (pp. 90–96), números redondos (p. 64) | No existen | **Faltante.** Los dos primeros necesitan O/H/L. |

### M-T04 · Patrones de precio (doble techo y piso, hombro-cabeza-hombro)

**AUTOR.** Todo patrón de reversión necesita una tendencia previa que revertir; sin ella es sospechoso (p. 101). Se completa con un cierre decisivo más allá del cuello; como confirmación adicional se pueden usar 1–3 % o dos cierres seguidos (pp. 107, 119–120). El volumen acompaña la ruptura: en techos ayuda, en pisos es indispensable, y si no aumenta hay que cuestionar el patrón entero (pp. 103, 111–112). El objetivo es la altura proyectada desde la ruptura y es un **mínimo**; el máximo es devolver todo el movimiento previo, y conviene ajustarlo a un soporte o resistencia cercano (pp. 108–110). Completado el patrón, el precio no debería volver a cruzar el cuello: un cierre decisivo del otro lado advierte de un patrón fallido (p. 113). El regreso hasta el cuello, en cambio, es normal (pp. 106–107). El término «doble techo» se usa de más: la mayoría de los candidatos termina siendo otra cosa (p. 122).

| ID | Regla | Broker hoy | Evaluación y corrección candidata |
| --- | --- | --- | --- |
| M-T04a | Altura y objetivo desde el punto de ruptura | Igual, fijo desde la decisión 134 | **Conforme** en doble techo, doble piso y hombro-cabeza-hombro. |
| M-T04b | Tendencia previa | No se comprueba | **No conforme, impacto alto.** Exigirla, o informar el patrón como «sin tendencia previa». |
| M-T04c | Cierre decisivo | Un centavo más allá del cuello ya da CONFIRMADO | **No conforme, impacto alto.** Distinguir ruptura inicial de confirmada con uno de los filtros del autor. |
| M-T04d | Patrón fallido | No existe: sigue CONFIRMADO aunque el precio recupere el cuello; solo se anula al superar el extremo | **No conforme, impacto alto.** Ya informado en #96. Propuesta en curso: SUSPENDIDO al primer cierre y FALLIDO al segundo. |
| M-T04e | Volumen en la ruptura | No se consulta | **No conforme, impacto alto en los patrones alcistas**, que son los que apoyan una compra. |
| M-T04f | Patrón de tamaño relevante | Se acepta cualquier altura, aun menor que la tolerancia con la que se comparan los picos | **No conforme en 5min.** Murphy no da un mínimo; exigir una altura mayor que la tolerancia sería ADAPTACIÓN. |
| M-T04g | Varios patrones a la vez | `activo` es el último por fecha, aunque esté FORMANDO; el nivel 2 solo mira ese | **Defecto de Broker, no del autor.** Uno en formación puede tapar a uno confirmado y vigente. Entregar los dos por separado. |
| M-T04h | Objetivo máximo y ajuste por niveles | Informa solo el objetivo medido | **Parcial.** Agregar el origen del movimiento previo como tope y aclarar que el medido es un mínimo. |
| M-T04i | Triple techo y piso; continuación | Fuera de V1 (I-071) | **Faltante conocido.** El triple se completa al romper los dos valles intermedios (p. 115). |

**Precisión sobre la regla de «dos cierres».** La nota anterior de #96 la llama adaptación. Para la ruptura del cuello tiene respaldo expreso (pp. 71–72 y 107, en días). Aplicarla en sentido inverso, para declarar fallido el patrón, sí es ADAPTACIÓN, coherente con el mismo criterio. En barras de 5 minutos no tiene respaldo: son 10 minutos.

### M-T04-R · Corrección de los patrones (decisión 164) — para validar

**Estado: programada el 23/12/2026 en la rama `claude/project-thread-0q08l6` e integrada el mismo día a `version-1` a pedido del titular; la validación de ChatGPT sigue pendiente.** La tabla anterior describe el código previo (`patrones_precio` versión 1).

| Ficha | Qué se hizo | Origen | Dónde validarlo |
| --- | --- | --- | --- |
| M-T04b | `tendencia_previa` SI, NO o NO_MEDIBLE; con NO no hay objetivo | Regla: AUTOR, p. 101. Medirla con los dos últimos máximos y mínimos: ADAPTACIÓN | `_tendencia_previa` |
| M-T04c | RUPTURA y CONFIRMADO separados; 1 % o, en días, dos cierres | AUTOR, pp. 71–72 y 107. En 5 minutos, solo 1 %: ADAPTACIÓN | `_seguir` |
| M-T04d | SUSPENDIDO y FALLIDO | El patrón fallido: AUTOR, p. 113. Suspender y usar el mismo filtro al revés: ADAPTACIÓN | `_seguir` |
| M-T04e | Un alcista cuya ruptura no superó el volumen promedio queda sin objetivo | AUTOR, pp. 103 y 111–112. Período y barras que cuentan: ADAPTACIÓN | `_volumen` |
| M-T04f | Altura mínima: la tolerancia | ADAPTACIÓN | `buscar` |
| M-T04g | Manda el apto vigente más reciente | Diseño de Broker | `elegir` |

M-T04h (objetivo máximo) e M-T04i (otros patrones) siguen pendientes. M-T05d queda resuelto solo para patrones.

**Antes y después**, mismas 24 curvas simuladas, cinco empresas y tres cortes (360 casos por marco):

| Medición | Antes | Ahora |
| --- | --- | --- |
| Casos con un patrón diario que daba objetivo vigente | 24 | 0 |
| Casos con un patrón de 5 minutos que daba objetivo vigente | 35 | 4 |
| Proyecciones de compra que usan el objetivo de un patrón | 14 | 2 |
| Proyecciones de venta que usan el objetivo de un patrón | 6 | 1 |
| Proyecciones del motor mecánico con otro precio | – | 7 de compra y 5 de venta, de 360 cada una |

En la jornada auditada con EDN (curva 623), el hombro-cabeza-hombro que arrastró a Ollama express ahora figura FALLIDO. En la curva 9965, el doble piso en formación ya no entrega objetivo.

**Límites.** La historia diaria simulada sube y baja al azar hasta 4 % por día, así que casi todos los cuellos se recuperan: el cero en días no anticipa lo que pasará con precios reales. En 5 minutos, exigir 1 % deja poco recorrido cuando el patrón es apenas más alto que eso. Esto mide que se cumple la regla, no que mejore la ganancia. Falta repetir las auditorías con la versión nueva.

**Para validar (ChatGPT o quien siga):** 1) contrastar cada fila con la página citada; 2) correr `pytest tests/test_patrones.py`, que tiene un caso por estado; 3) opinar sobre las filas ADAPTACIÓN, sobre todo el 1 % en 5 minutos y descartar en lugar de avisar cuando falta volumen; 4) anotar el resultado acá y en #96.

### M-T05 · Volumen

**AUTOR.** El volumen es secundario y confirma (p. 158). Debe crecer en el sentido de la **tendencia**: en una suba, mayor cuando el precio sube y menor en los retrocesos (p. 162). Un máximo nuevo con volumen decreciente es divergencia, y más aún si el volumen crece en las bajas (p. 163). La salida de un patrón debe venir con más volumen (p. 164). OBV, o una variante, permite seguirlo: importa su dirección, no su valor (pp. 165–167). El interés abierto es de futuros y no aplica acá.

| ID | Regla | Broker hoy | Evaluación y corrección candidata |
| --- | --- | --- | --- |
| M-T05a | Comparar volumen de subas y de bajas a lo largo del movimiento | Compara una sola barra con el promedio de las anteriores | **Parcial, impacto alto.** Mide un día, no el comportamiento de la tendencia. |
| M-T05b | Relación con la tendencia | No conoce la tendencia; CONFIRMA_SUBA sale de la última barra | **No conforme.** Cruzarlo en el nivel 2, no en la técnica. |
| M-T05c | Divergencia | SIN_CONFIRMACION reúne un máximo nuevo sin volumen (aviso) y un retroceso con poco volumen (sano) | **No conforme.** Son lecturas opuestas con la misma salida. |
| M-T05d | Volumen en rupturas | No está vinculado a patrones ni niveles | **Faltante.** Se resuelve junto con M-T04e. |
| M-T05e | OBV | No existe | **Faltante.** Solo necesita cierre y volumen, que Broker ya guarda: no espera a M-B02. |
| M-T05f | Marco diario como base | Se calcula en 1D y 5min, pero el motor mecánico solo lee 5min (`backend/nivel2/python.py`, `direccion`) | **Defecto de Broker.** El dato diario se calcula y no se usa. |
| M-T05g | Período de comparación | 20 días (titular) y 20 barras (estimado) | ADAPTACIÓN: Murphy no fija número. |

### M-P02 · Evidencia de M-T03 a M-T05

Casos armados a mano, con las funciones reales del nivel 1 (`ventana` 2, tolerancia 1 %, 2 toques):

| Caso | Resultado observado | Ficha |
| --- | --- | --- |
| Suba con un solo mínimo previo en 1.040 y precio en 1.190 | `soporte` vacío | M-T03a |
| Nivel en 1.100, último precio 1.099 y luego 1.101 | Pasa de resistencia a soporte con un movimiento de 0,2 % | M-T03b |
| Tres puntos en 1.000, 1.009 y 1.014 | Un solo nivel, de 1,4 % de ancho con tolerancia de 1 % | M-T03e |
| Doble techo con cuello 1.040 y cierre en 1.039 | CONFIRMADO | M-T04c |
| El mismo, con tres cierres posteriores en 1.045, 1.050 y 1.055 | Sigue CONFIRMADO en la lista; `activo` pasa a un doble piso FORMANDO | M-T04d, g |
| Doble techo precedido por una baja | CONFIRMADO | M-T04b |
| Oscilación de 1.000 a 1.008 | Doble techo CONFIRMADO, altura 8, menor que la tolerancia | M-T04f |
| Máximo nuevo con 0,43 veces el volumen promedio; retroceso con 0,38 | Ambos SIN_CONFIRMACION | M-T05c |
| Volumen alto en todas las bajas y última suba mínima con volumen | CONFIRMA_SUBA | M-T05a, b |

Frecuencia con los parámetros vigentes (ventana 5, tolerancia 1 %, 2 toques): curvas simuladas 1 a 24 del 22/12/2026, cinco empresas. En 1D, un corte por curva y empresa (120 casos); en 5min, los de 12:00, 14:00 y 16:00 (360 casos). Un mismo patrón puede contarse en varios cortes. **Son precios inventados: muestran que el problema ocurre, no cuánto ocurre en el mercado.**

| Medición | 1D | 5min |
| --- | --- | --- |
| Casos sin `soporte` en la técnica | 0 de 120 | 265 de 360 |
| … aunque había un mínimo previo por debajo del precio | 0 | 130 de 265 |
| Patrones confirmados cuya primera ruptura fue menor que 1 % | 104 de 201 | 129 de 131 |
| Patrones confirmados que nunca cumplieron 1 % ni dos cierres seguidos | 6 de 201 | 10 de 131 |
| Confirmados sin objetivo alcanzado cuyo cuello ya se había recuperado | 7 de 10 | 28 de 62 |
| Patrones alcistas rotos sin volumen sobre el promedio de 20 barras | 46 de 91 | 20 de 58 |
| Confirmados con altura menor que 1 % | 0 de 201 | 67 de 131 |
| Confirmados sin tendencia previa | 15 de 158 medibles | 11 de 13 medibles |
| Casos en que uno FORMANDO tapa a uno confirmado y vigente | 2 de 120 | 8 de 360 |

«Tendencia previa» se midió, solo para esta prueba, con los dos últimos máximos y mínimos anteriores al patrón. Que falte `soporte` en la técnica no significa que no haya proyección: el nivel 2 también usa líneas de tendencia y medias.

### Orden sugerido para corregir, cuando el titular lo autorice

1. **Sin datos nuevos y casi todo en `patrones_precio`:** ciclo de vida del patrón (M-T04c, d, f, g); el nivel 2 solo cambia qué patrón lee.
2. **Sin datos nuevos, entre módulos:** volumen en la ruptura y divergencia (M-T04e, M-T05b a d, f), OBV (M-T05e), tendencia previa (M-T04b) y retrocesos (M-T03i).
3. **Requieren decisión del titular:** un solo toque como nivel (M-T03a) y separar la tolerancia por uso y marco (M-T03b, f); tocan las decisiones 115 y 117.
4. **Esperan máximos y mínimos reales (M-B02):** M-T03d, g y j. Los canales (M-T03h) quedan al final por ser complementarios.

**Criterios de aceptación para esa etapa:** cada caso de la primera tabla de M-P02 se convierte en prueba con el resultado corregido; el regreso al cuello sin cruzarlo no anula el patrón; mismo resultado para real y simulado; ninguna mirada al futuro; regresión de Aziz y Roberto IA, que comparten módulos; y repetir la calibración con los escenarios ya auditados.

**Decisiones pendientes del titular:** (1) filtro para confirmar y para dar por fallido un patrón, en 1D y en 5min; (2) si un solo toque cuenta como nivel; (3) si un patrón alcista sin volumen se descarta o solo se avisa.

## Etapa 3/4 (cierre de las técnicas declaradas) — fichas M-T06 a M-T08: medias móviles, RSI y MACD

**Entrega del 23/12/2026 ART, preparada por Claude.** Solo lectura; páginas 195–223 y 225–257 del EPUB inglés, con numeración impresa. Con esto quedan revisadas las siete técnicas que declara `murphy.json`. «Motor mecánico» es `backend/nivel2/python.py`; los motores de IA reciben el resultado completo de cada técnica, así que lo que sigue sobre datos no leídos vale solo para el mecánico.

### M-T06 · Medias móviles

**AUTOR.** La media sigue a la tendencia, no la anticipa (p. 197). La simple sobre cierres es la más usada (pp. 197–201). La señal es el cierre que la cruza, con más peso si la propia media gira en ese sentido (p. 201). Con dos medias, la señal es el cruce de la corta sobre la larga (p. 203). En acciones se usa mucho la de 50 días, y 30 y 40 semanas (200 días) para el plazo largo (pp. 205, 213, 221). Funcionan mal cuando el mercado va de costado (pp. 214, 223).

| ID | Regla | Broker hoy | Evaluación y corrección candidata |
| --- | --- | --- | --- |
| M-T06a | Media simple sobre cierres | Igual | **Conforme.** |
| M-T06b | Períodos | 20 y 50 días | Los dos números aparecen en el libro, pero no como par: menciona 5 y 20, 10 y 50, entre otros. ADAPTACIÓN; no es un error. |
| M-T06c | Cruce de la corta con la larga | Informa `orden`, no cuándo se cruzaron; el motor mecánico no lee `orden` | **Parcial.** |
| M-T06d | Giro de la media | No se informa | **Faltante.** Se calcula con los datos actuales. |
| M-T06e | La señal es un cierre | Compara el último precio del día con medias de días cerrados | **Parcial.** Distinguir precio en curso de cierre. |
| M-T06f | No usarlas en mercado lateral | Se usan siempre, también como soporte o resistencia | **No conforme en la selección.** Corresponde al grafo de #96. |
| M-T06g | Medias semanales | No existen | **Faltante.** Con un año de historia alcanza para 40 semanas, muy justo. |

Bandas de Bollinger, envolventes y regla de cuatro semanas: complementarias, no declaradas. No se propone sumarlas por ahora.

### M-T07 · RSI

**AUTOR.** 14 períodos, 70 y 30 (pp. 240–242); en mercados alcistas el límite superior suele pasar a 80 y en bajistas el inferior a 20 (p. 242). Lo más valioso son la divergencia y el «failure swing» (el RSI no supera su extremo anterior y luego rompe el punto intermedio) por encima de 70 o debajo de 30 (pp. 242–245). Estar en sobrecompra, solo, no alcanza para salir de una suba fuerte (p. 245). Los osciladores se subordinan a la tendencia y pesan menos al comienzo de un movimiento (pp. 251–252).

| ID | Regla | Broker hoy | Evaluación y corrección candidata |
| --- | --- | --- | --- |
| M-T07a | Cálculo | Suavizado de Wilder | **Conforme.** Coincide con un cálculo independiente (52,79). El texto de Murphy describe un promedio simple de 14 días; Broker usa el suavizado original de Wilder. |
| M-T07b | Lectura del marco diario | El motor mecánico lee el RSI de 5 minutos y, si existe, ya no mira la zona del diario | **Defecto de Broker, impacto alto.** Un RSI diario de 82 no se informa si el de 5 minutos está neutral. Informar los dos por separado. |
| M-T07c | Divergencia | Compara los dos últimos extremos; exige el primero en zona extrema | **Conforme en principio.** El autor no precisa si ambos deben estarlo, aunque su ejemplo de failure swing muestra a los dos. Declarar el criterio como ADAPTACIÓN. |
| M-T07d | Failure swing | No existe: falta la ruptura del punto intermedio que confirma | **Faltante, impacto medio.** Hoy D4 frena la compra solo con la divergencia. |
| M-T07e | 80 y 20 según la tendencia | Fijos en 70 y 30 | **Parcial.** Es una selección del nivel 2 según tendencia. |
| M-T07f | Peso según la fase | Sin fase del movimiento | **Faltante**, ya registrado en M-F04. |
| M-T07g | Salida de la zona y nivel 50 | No se informan | **Faltante, complementario.** |

### M-T08 · MACD

**AUTOR.** Diferencia entre medias exponenciales de 12 y 26, con señal de 9, tanto en días como en semanas (pp. 252–253). La señal es el cruce de las dos líneas; las mejores compras se dan muy por debajo de cero (p. 253). La divergencia avisa techos y pisos (p. 254). El histograma que se achica avisa antes que el cruce, y sirve para salir, no para abrir contra la tendencia (p. 255). La señal semanal filtra a la diaria: la diaria se sigue solo si coincide (p. 256).

| ID | Regla | Broker hoy | Evaluación y corrección candidata |
| --- | --- | --- | --- |
| M-T08a | Cálculo | 12, 26 y 9 exponenciales | **Conforme.** Coincide con un cálculo independiente. |
| M-T08b | Cruce, línea de cero e histograma | La técnica los calcula, pero el motor mecánico solo lee si está sobre o bajo la señal | **Defecto de Broker, impacto medio.** El dato existe y no se usa. |
| M-T08c | Divergencia | No existe | **Faltante, impacto alto.** Puede reutilizar la comparación del RSI. |
| M-T08d | Filtro semanal | Solo 1D | **Faltante, impacto alto.** Necesita 34 semanas y un año de historia da unas 50: se puede calcular hoy, con poco margen de estabilización. |

### M-P03 · Evidencia de M-T06 a M-T08

| Prueba | Resultado observado | Ficha |
| --- | --- | --- |
| RSI y MACD contra un cálculo escrito aparte, serie de 201 cierres | Coinciden: RSI 52,79; MACD 121 y señal 132 | M-T07a, M-T08a |
| Tendencia alcista, RSI diario 82 y RSI de 5 minutos neutral | El motor mecánico no menciona la sobrecompra; sin el de 5 minutos, sí | M-T07b |
| MACD con cruce alcista, debajo de cero y con el histograma achicándose | El motor mecánico solo dice «sobre su señal» | M-T08b |
| Serie sin variación | MACD en cero y sin cruces falsos | M-T08a |
| Historia simulada (120 series) | Todas alcanzan 40 semanas | M-T06g, M-T08d |
| Lecturas de MACD sobre la señal con histograma achicándose, 480 lecturas simuladas | 100 de 222: ese aviso no llega al motor mecánico | M-T08b |

Son precios inventados: muestran que ocurre, no con qué frecuencia ocurre en el mercado.

### M-RES · Conclusión de las siete técnicas y prioridad

Los cálculos básicos están bien: RSI, MACD, medias y la proyección de los patrones coinciden con la fuente. Las brechas están en cuándo se da por válida una señal, en qué se combina con qué y en datos calculados que el motor mecánico no lee. No se asigna porcentaje de fidelidad: falta acordar el método.

| Prioridad | Qué | Por qué primero | Necesita |
| --- | --- | --- | --- |
| 1 (hecha, ver M-T04-R) | Ciclo de vida del patrón: ruptura decisiva, fallido, altura mínima y no tapar al confirmado (M-T04c, d, f, g) | Produce objetivos y direcciones falsas en todos los motores; ya desvió a Ollama express | Decidir el filtro |
| 2 (hecha, ver M-T04-R) | Tendencia previa y volumen en la ruptura (M-T04b, e) | El autor los pide para confiar en el patrón | Decidir si descarta o avisa |
| 3 | Leer lo que ya se calcula: RSI y volumen diarios, cruce e histograma del MACD (M-T05f, M-T07b, M-T08b) | Cambio chico, sin datos nuevos; por la decisión 124 informa y no vota | Autorización |
| 4 | Tendencia mixta tratada como lateral (M-T01) | Genera resistencias por debajo del precio (#96) | Definir estados |
| 5 | MACD semanal, divergencia del MACD, retrocesos y OBV (M-T08c, d, M-T03i, M-T05e) | Reglas del autor posibles con los datos actuales | Fichas de detalle |
| 6 | Niveles de un toque y tolerancias separadas (M-T03a, b, f) | Mejora los soportes, pero cambia decisiones aprobadas | Decisión del titular |
| 7 | DMI/ADX, extremos de barra, huecos (M-T02, M-B02) | Requieren máximos y mínimos reales | Datos de IOL |

Las prioridades 1 y 2 van juntas en `patrones_precio`. «Roberto IA» sí suma señales: la prioridad 3 puede cambiar sus decisiones y hay que medirla aparte. Esta tabla reemplaza el «Orden sugerido» de la entrega anterior.

## Etapa 5 — plazo, entradas, salidas y dinero contra el libro (M-T09)

**30/12/2026, pedido de Roberto: auditar a Murphy «con su libro como ley» antes de simularlo.** Solo revisión: no cambia el código ni `murphy.json`. Páginas de la edición inglesa de 1999. Conclusión: Broker adaptó a Murphy a la aplicación (contra el principio de la decisión 275).

| ID | Regla del libro | Broker hoy | Evaluación |
| --- | --- | --- | --- |
| M-T09a | En acciones, tendencia intermedia a larga, con poco gráfico del día (p. 409); decide el gráfico diario (p. 405), con el mercado cerrado (p. 409) | Solo `INTRADIA` (`strategies.PLAZOS_OPERATIVOS`, `decisor.pedir`), cada 10 minutos y con niveles de 5 minutos | **No conforme, crítico** |
| M-T09b | Stops protectores (p. 397); cerrar las perdedoras antes que las ganadoras (p. 409) | D2 está declarada, pero `salidas.pedidas` no la ejecuta: `murphy.json` no trae `salida_en_stop`. Rige la decisión 108 | **No conforme, crítico** |
| M-T09c | Dejar correr las ganancias; una parte sigue la tendencia y otra toma ganancia (pp. 398–399); el stop sube con el precio (p. 404) y pasa al costo al agregar (p. 408) | Vende el lote entero en la resistencia más cercana | **No conforme, crítico** |
| M-T09d | Stop debajo de un soporte válido (p. 403), más holgado cuanto más se mueve el papel (p. 397) | 1 % fijo bajo el soporte más cercano | **No conforme, alto** |
| M-T09e | Comprar en la ruptura, antes o en la vuelta (pp. 400–401); regla de 4 semanas (pp. 215–219) | Solo compra programada en el soporte; sin resistencia arriba no compra | **Faltante, alto** |
| M-T09f | Retroceso de 40 a 60 % (p. 402); más de dos tercios avisa cambio (p. 86) | No se mide (M-T03i) | **Faltante, alto** |
| M-T09g | Operar a favor de la tendencia intermedia (pp. 52, 54, 408); lo mensual no sirve para el momento de entrar (p. 188) | Manda 1M si existe, aunque 1W diga otra cosa | **No conforme, alto** |
| M-T09h | ADX para reconocer el mercado sin tendencia (pp. 384–386) | No existe (M-T02) | **Faltante** |
| M-T09i | Mercado, rubro y fuerza relativa antes que la empresa (pp. 427, 454) | Cada empresa sola | **Faltante** |
| M-T09j | 50 % invertido, 10–15 % por mercado, 5 % de riesgo (pp. 395–396; sobre todo para futuros, adaptables) | Partes iguales (decisión 207); no mide el riesgo hasta el stop | **Parcial** |

**Evidencia.** El código real del nivel 1, el 2 y la regla de compra del 3, sobre precios de Yahoo; no simula plata. 14 empresas del titular (sin AVGO ni GEV por falta de historia), una decisión por rueda, 2025–2026: 252 de 388 compras cumplidas llegaron al stop en la misma rueda y 336 dentro de cinco; 140 de esas 336 cerraron la quinta rueda sobre la compra. Recorrido diario habitual: 3,7 %. 1.360 de 2.938 propuestas tenían la tendencia semanal lateral o bajista. No propuso comprar en 296 de 533 rupturas de 4 semanas. Dentro del día (59 ruedas, barras de 5 minutos, primera compra por empresa y día): 64 de 140 tocaron el stop y 2 llegaron a la salida; la salida estaba a 8,6 % (mediana) y la resistencia más cercana al precio, a 0,5 %. Muestra que las piezas no encajan entre sí; no mide rentabilidad.

**Propuesta para simular, sin aprobar:** decisión diaria al cierre, tendencia semanal, compra en retroceso o en ruptura, stop bajo el último mínimo que se cumple y sube, venta por fin de tendencia (entera o en mitades), 3 a 1 con ese stop. El límite de pérdida de $ 0 impide cumplir M-T09b: medir con y sin él. **Orden del titular:** primero se repite la simulación de Elder y después va la de Murphy; recién entonces se elige qué programar. Informe: «Murphy: el libro contra Broker» (https://claude.ai/artifact/2BBrKj8T5vogri7vqqtVjc).

### M-T10 · Simulación de la propuesta (30/12/2026)

Medida aparte, sin cambiar código ni `murphy.json`. Informe: «Murphy en su plazo: la simulación» (https://claude.ai/artifact/S9z6sesJazxJQkU1UqLo6C). **Aprobada por el titular solo para Simulación y programada el mismo día:** ver «Programado» al final de esta ficha.

| Neto sobre $ 1.000.000 | 61 ruedas (28/09–29/12/2026), 16 empresas | 2022–2024, 27 empresas | 2025–2026, 27 empresas |
|---|---|---|---|
| Plazo fijo | +46.630 | 609 % | 78 % |
| Comprar y esperar | −80.924 | 1.641 % | 90 % |
| Murphy de hoy (Broker verdadero) | −136.011 | sin medir | sin medir |
| Murphy del libro | +15.597 | 241 % | −12 % |
| Murphy del libro, límite de pérdida $ 0 | +7.175 | 443 % | 49 % |
| Libro con ADX, mercado, rubro y plata quieta a interés | +45.923 (+6.387 por operar) | 625 % | 50 % |

- **Reglas medidas como «Murphy del libro»:** decide al cierre y opera en la rueda siguiente; tendencia semanal por máximos y mínimos; compra en retroceso de 40 a 60 % o ruptura de 4 semanas; stop 3 % bajo el último mínimo importante, que se cumple y sube; mitad en el objetivo y mitad al terminar la tendencia; 3 a 1; 10 % por empresa.
- **432 combinaciones:** ninguna superó al plazo fijo en las 61 ruedas; en 2025–2026 lo superaron 19, todas con límite $ 0. De 149 que le ganaron en 2022–2024, 17 repitieron.
- **Límite $ 0:** ayuda en los cinco años, con sesgo a favor (empresas elegidas hoy, inflación); sin ventaja clara en las 61 ruedas. En el Murphy de hoy no cambia nada, porque no ejecuta el stop.
- **Vigencia del libro:** 4 semanas, 10/50, 5/20 y 40 semanas no superan a comprar y esperar en el S&P 500 desde 2013; reducen la peor caída.
- **3 a 1:** con stop bajo el último mínimo y objetivo del último tramo rechaza todas las compras; se midió con el recorrido de 20 semanas (criterio propio).

**Programado (decisión 285):** [murphy_plazo.json](murphy_plazo.json) 0.1.0, aparte de `murphy.json`, que no cambia. Son las reglas medidas, salvo dos diferencias: Broker reparte la plata en partes iguales entre las empresas (1/16) además del 10 %, y el 3 a 1 del retroceso se mira al precio del momento. Con el Broker verdadero, 61 ruedas y 16 empresas: +11.268 sin límites de dinero y −6.272 con límite $ 0 y mínimos de $ 500 y $ 5.000; la medición aparte, con el mismo tope, dio +9.525. Cierra en Simulación los puntos críticos de M-T09 (plazo, stop que se ejecuta y sube, venta por mitades) y las rupturas. Quedan sin programar ADX, mercado, rubro y plata quieta.

### M-PLAN · Etapas de una implementación futura en issue #96

Orden sugerido, cada etapa dependiente de revisión, sin habilitación actual:

1. Cerrar inventario/fichas de Murphy relevantes, resolver decisiones de alcance por autor, parámetros y reglas de fidelidad; aprobar brechas/prioridades. Definir métricas y criterio de 90 %, no prometer rendimiento.
2. Datos OHLCV: comprobar proveedores (diarios/intradía, cobertura) y diseñar contrato, persistencia, normalización, agregación temporal y compatibilidad real/simulado/replay; pruebas y plan de migración. Bloquea correcciones dependientes de H/L.
3. Ajustar tendencia estructural y sus pivotes/directrices/rupturas; versionar parámetros por marco y preservar ajustes aprobados; revisar dependientes (soportes, patrones, gráficos). Pruebas por criterios M-T01/M-P01.
4. Incorporar DMI/ADX común N1; parámetros/semilla, calidad, cobertura, cálculo y resultados contrastados; pruebas M-T02/M-P01. No incluir condición de compra/venta en módulo.
5. Completar necesidades N1 de las otras fichas; no adelantarse a autor no auditado. Diseñar extensión validable del JSON y grafo de Murphy con relaciones y referencias; validar grafo/condiciones, versión, migración compatible y manejo de información incompleta.
6. Implementar evaluación compartida N2 (mecánico e IA), selección y combinación por instrumento/corte/marco, evidencia y casos indeterminados trazables; integrar contexto de noticias por #94/#95 como entrada diferente. Confirmar salidas compatibles y no duplicar lógica N3.
7. Construir pruebas unitarias, integración y reproducción histórica/simulaciones sin operación real, comparar motores y baseline con mismo insumo; regresiones demás autores/capas; medir latencia y fidelidad documental con planilla consolidada. Definir criterios de calibración aparte.
8. Presentar evidencia, brechas remanentes y plan de activación/reversión al titular; aprobar explícitamente rama/PR y versión antes de integrar/habilitar. No cambiar pruebas actuales del usuario ni iniciar desarrollo hasta pedido expreso.

**Siguiente auditoría en partes pequeñas:** soportes/resistencias, canales, patrones y volumen quedaron en M-T03 a M-T05; medias móviles, RSI y MACD, en M-T06 a M-T08. Prioridades en M-RES. El orden es propuesta de trabajo, no autorización de desarrollo.

## Plan incremental y registro de pendientes

| Etapa | Resultado | Estado |
| --- | --- | --- |
| 1 | Inventario bibliográfico preliminar | Registrado; profundizar al auditar |
| 2 | Clasificación funcional: DMI/ADX, multitemporal y fase del movimiento comprobados | En curso; primera entrega documentada |
| 3 | Cotejo de técnicas y datos faltantes contra catálogo, parámetros y proveedores | Parcial: consulta IOL y cadena OHLC comprobadas para tendencia/DMI/ADX |
| 4 | Auditoría individual de fórmula, datos, parámetros, pruebas y casos límite | En curso: M-T01 a M-T08, las siete técnicas declaradas más DMI/ADX; faltan las familias no declaradas |
| 5 | Especificar grafo y reglas de N2/N3 con referencias y criterios de aceptación | Pendiente |
| 6 | Planilla de evaluación y medición de fidelidad con metodología acordada | Pendiente |

La documentación se irá actualizando en este archivo antes de programar. La única modificación de código es la de M-T04-R, ya en `version-1`; el JSON ejecutable y la operación real no cambian. Las nuevas propuestas requieren revisión del titular.

## Historial documental

- 0.10.0 · 30/12/2026: M-T10 aprobada solo para Simulación y programada (decisión 285).

- 0.9.0 · 30/12/2026: M-T10, simulación de Murphy en su plazo contra el plazo fijo. No se modifica código.

- 0.8.0 · 30/12/2026: M-T09, plazo, entradas, salidas y dinero contra el libro, con evidencia sobre precios reales. No se modifica código.

- 0.7.0 · 29/12/2026: M-T03b corregida con aprobación del titular (decisión 242): un nivel o una línea cambia de papel recién con un cierre más de 1 % del otro lado. `murphy.json` 0.3.0.

- 0.6.0 · 23/12/2026: corrección de los patrones programada con aprobación del titular e integrada a `version-1` (decisión 164, M-T04-R), con origen de cada regla, medición antes y después y pasos de validación.

- 0.5.0 · 23/12/2026: fichas de medias móviles, RSI y MACD (M-T06 a M-T08), contraste con cálculo independiente y prioridad consolidada (M-RES). No se modifica código.

- 0.4.0 · 23/12/2026: fichas de soportes y resistencias, patrones y volumen (M-T03 a M-T05), nueve casos de contraste, frecuencia sobre curvas simuladas, orden sugerido y decisiones pendientes. No se modifica código ni se certifica fidelidad global.

- 0.3.0 · 22/12/2026: fichas de tendencia y DMI/ADX, fórmula de Wilder con fuente complementaria, parámetros y calentamiento, verificación IOL de solo lectura, siete pruebas existentes de tendencia ejercitadas y cinco casos de contraste; etapas futuras #96. No se modifica código ni se certifica fidelidad global.

- 0.2.0 · 22/12/2026: revisión de pasajes primarios ADX/DMI, filtros multitemporales, fase y osciladores; contraste inicial con catálogo y contrato de datos, cinco brechas estáticas y pruebas candidatas. Sin ejecución ni porcentaje de fidelidad.

- 0.1.0 · 22/12/2026: inventario inicial, objetivos de auditoría, bases conceptuales de selección por grafo técnico, distinción respecto de noticias, referencias y plan incremental. Sin certificación de fidelidad.


## Pendiente de auditoría N2/N3 · 28/12/2026 (#104)

Pedido del titular: registrar para retomar más adelante; prioridad actual Elder. En varios cortes de la comparación simulada, N2 utilizó una resistencia semanal para justificar una compra intradiaria mientras el rango informado para el resto de la rueda era mucho menor. En un caso la compra se ejecutó cerca del máximo observado y la relación beneficio/riesgo con la resistencia técnica superaba 3:1, pero con el máximo intradiario proyectado era inferior a 1:1 antes de comisiones; neto proyectado negativo. También se observaron soportes diarios muy alejados del mínimo intradiario previsto y órdenes canceladas. `nivel2.python` selecciona referencias sin límite cuando `objetivo_por_volatilidad` está desactivado; `nivel3.proponente_python` calcula R1 usando `salida_prevista`, no el alcance mostrado. Evaluar contrato y alcance en la autorización de la propia regla R1 del autor, sin cambiar el criterio de Murphy, imponer un filtro transversal ni afirmar que el rango estadístico sea un límite seguro. No autorizado desarrollo.
