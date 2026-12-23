# Murphy — auditoría bibliográfica y bases para evolución de la estrategia

**Versión documental:** 0.1.0 · **Fecha:** 22/12/2026 (ART) · **Estado:** auditoría abierta; especificación candidata, no implementada.  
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

## Plan incremental y registro de pendientes

| Etapa | Resultado | Estado |
| --- | --- | --- |
| 1 | Inventario bibliográfico preliminar | Registrado; profundizar al auditar |
| 2 | Clasificación funcional, comenzar ADX/DMI y multitemporal | En curso |
| 3 | Cotejo de técnicas y datos faltantes contra catálogo, parámetros y proveedores | Pendiente |
| 4 | Auditoría individual de fórmula, datos, parámetros, pruebas y casos límite | Pendiente |
| 5 | Especificar grafo y reglas de N2/N3 con referencias y criterios de aceptación | Pendiente |
| 6 | Planilla de evaluación y medición de fidelidad con metodología acordada | Pendiente |

La documentación se irá actualizando en este archivo antes de programar. No hay modificaciones de código, JSON ejecutable, configuración, contratos vigentes ni operación real por este registro. Las nuevas propuestas requieren revisión del titular.

## Historial documental

- 0.1.0 · 22/12/2026: inventario inicial, objetivos de auditoría, bases conceptuales de selección por grafo técnico, distinción respecto de noticias, referencias y plan incremental. Sin certificación de fidelidad.
