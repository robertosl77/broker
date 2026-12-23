# Murphy — auditoría bibliográfica y bases para evolución de la estrategia

**Versión documental:** 0.2.0 · **Fecha:** 22/12/2026 (ART) · **Estado:** auditoría abierta; especificación candidata, no implementada.  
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

## Plan incremental y registro de pendientes

| Etapa | Resultado | Estado |
| --- | --- | --- |
| 1 | Inventario bibliográfico preliminar | Registrado; profundizar al auditar |
| 2 | Clasificación funcional: DMI/ADX, multitemporal y fase del movimiento comprobados | En curso; primera entrega documentada |
| 3 | Cotejo de técnicas y datos faltantes contra catálogo, parámetros y proveedores | Pendiente |
| 4 | Auditoría individual de fórmula, datos, parámetros, pruebas y casos límite | Pendiente |
| 5 | Especificar grafo y reglas de N2/N3 con referencias y criterios de aceptación | Pendiente |
| 6 | Planilla de evaluación y medición de fidelidad con metodología acordada | Pendiente |

La documentación se irá actualizando en este archivo antes de programar. No hay modificaciones de código, JSON ejecutable, configuración, contratos vigentes ni operación real por este registro. Las nuevas propuestas requieren revisión del titular.

## Historial documental

- 0.2.0 · 22/12/2026: revisión de pasajes primarios ADX/DMI, filtros multitemporales, fase y osciladores; contraste inicial con catálogo y contrato de datos, cinco brechas estáticas y pruebas candidatas. Sin ejecución ni porcentaje de fidelidad.

- 0.1.0 · 22/12/2026: inventario inicial, objetivos de auditoría, bases conceptuales de selección por grafo técnico, distinción respecto de noticias, referencias y plan incremental. Sin certificación de fidelidad.
