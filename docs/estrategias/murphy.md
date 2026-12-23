# Murphy — auditoría bibliográfica y bases para evolución de la estrategia

**Versión documental:** 0.3.0 · **Fecha:** 22/12/2026 (ART) · **Estado:** auditoría abierta; especificación candidata, no implementada.  
**Estrategia de referencia:** [murphy.json](murphy.json), identificación 0.2.0, schema 0.1.0, borrador deshabilitado. La versión de este documento no cambia la versión del JSON.  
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

**Siguiente auditoría en partes pequeñas:** soportes/resistencias y rupturas/canales, reutilizando las brechas de pivotes y OHLC; después revisar patrones y volumen. El orden es propuesta de trabajo, no autorización de desarrollo.

## Plan incremental y registro de pendientes

| Etapa | Resultado | Estado |
| --- | --- | --- |
| 1 | Inventario bibliográfico preliminar | Registrado; profundizar al auditar |
| 2 | Clasificación funcional: DMI/ADX, multitemporal y fase del movimiento comprobados | En curso; primera entrega documentada |
| 3 | Cotejo de técnicas y datos faltantes contra catálogo, parámetros y proveedores | Parcial: consulta IOL y cadena OHLC comprobadas para tendencia/DMI/ADX |
| 4 | Auditoría individual de fórmula, datos, parámetros, pruebas y casos límite | En curso: M-T01/M-T02, pruebas locales y casos límite |
| 5 | Especificar grafo y reglas de N2/N3 con referencias y criterios de aceptación | Pendiente |
| 6 | Planilla de evaluación y medición de fidelidad con metodología acordada | Pendiente |

La documentación se irá actualizando en este archivo antes de programar. No hay modificaciones de código, JSON ejecutable, configuración, contratos vigentes ni operación real por este registro. Las nuevas propuestas requieren revisión del titular.

## Historial documental

- 0.3.0 · 22/12/2026: fichas de tendencia y DMI/ADX, fórmula de Wilder con fuente complementaria, parámetros y calentamiento, verificación IOL de solo lectura, siete pruebas existentes de tendencia ejercitadas y cinco casos de contraste; etapas futuras #96. No se modifica código ni se certifica fidelidad global.

- 0.2.0 · 22/12/2026: revisión de pasajes primarios ADX/DMI, filtros multitemporales, fase y osciladores; contraste inicial con catálogo y contrato de datos, cinco brechas estáticas y pruebas candidatas. Sin ejecución ni porcentaje de fidelidad.

- 0.1.0 · 22/12/2026: inventario inicial, objetivos de auditoría, bases conceptuales de selección por grafo técnico, distinción respecto de noticias, referencias y plan incremental. Sin certificación de fidelidad.
