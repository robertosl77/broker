# Elder — auditoría e implementación intradiaria (N1/N2)

26/12/2026 · Rama `elder-n1-n2`, base `version-1` fb9ad5a. Solicitud del titular:
completar primero las técnicas faltantes de Nivel 1 y su interpretación en Nivel 2.
[Issue #51](https://github.com/robertosl77/broker/issues/51). Solo intradiaria, sin alterar el código de N3.
Fuente normativa única: [Trading for a Living](../../books/Elder_Trading_for_a_Living.pdf),
edición presente en el repositorio (blob cfb8dbb6466ce4ff586bed9bc3685072ed23bb8f),
secciones 26, 29, 30, 41, 42 y 43; números de página impresos.
No se presenta una certificación de fidelidad ni de rentabilidad.

## Catálogo y reglas incorporadas

| Pantalla | Técnica | Parámetro inicial y aplicación | Fuente |
|---|---|---|---|
| 1 · Marea | EMA / histograma MACD | EMA13 existente o MACD 12/26/9 de cierres de 60 min; dirección por pendiente del indicador elegido | E:26, 43 |
| 2 · Onda | Estocástico lento | 5/3/3; %K lento = 100 × suma de (cierre − mínimo de 5) / suma de (máximo de 5 − mínimo de 5) en 3 barras; %D lento = SMA3 de K; ambas líneas bajo 30 para compra, ambas desde 70 para salida discrecional | E:30, 43 |
| 2 · Onda | Elder-Ray | EMA13 en 10 min; Bull Power = máximo − EMA, Bear Power = mínimo − EMA. Compra con Bear negativo y ascendente; últimos picos crecientes de Bull y divergencia de Bear son evidencia complementaria, no requisitos adicionales | E:41, 43 |
| 2 · Onda | Williams %R | 5 barras; escala impresa 0 arriba, 100 abajo: >90 sobreventa, ≤10 sobrecompra; divergencias orientadas correctamente | E:29, 43 |
| 2 · Onda | Índice de Fuerza | (cierre actual − anterior) × volumen de la barra; EMA2 y EMA13 de contexto. Compra si EMA2 negativa y no marca nuevo mínimo en 10 lecturas previas | E:42, 43 |
| 2 · Onda | Divergencias | Precio hace extremo nuevo y oscilador no lo confirma, con giro y extremos confirmados. En Estocástico/Williams deriva señal alternativa; Elder-Ray y Fuerza mantienen sus requisitos obligatorios | E:29, 30, 41, 42 |
| 3 · Entrada | Máximo anterior + tick | Sin cambios de N3; N1 devuelve gatillo/stop, N2 los informa | E:43 |
| Salida/proyección | Canal | Conserva canal y cálculo de trayectoria de Broker; no es una predicción garantizada | E:43 / adaptación |

Los marcos 60 min / 10 min, ventana de extremos de 2 barras a cada lado
(confirmación retrasada; extremos estrictos y alineados con los del oscilador),
ventana de 10 lecturas del Force Index y umbrales de Williams son
adaptaciones/elecciones parametrizables, no equivalencias demostradas con
los marcos semanales/diarios del libro. El indicador no usa la barra abierta.
La divergencia se considera nueva exclusivamente en el corte que confirma
el segundo pivote; se informa su antigüedad. No se infiere una señal si
no hay cobertura. No se añade RSI a la Triple Pantalla: Elder advierte
que reacciona demasiado lentamente para ese papel (E:43, pág. 241).

## Nivel 2 mecánico

1. `tecnica.marea.indicador`: EMA (valor inicial, preserva la elección anterior)
   o MACD. Solo el seleccionado dirige la marea.
2. Selección original (sustituida por la decisión 295): `elder.oscilador` permitía Estocástico (inicial), Elder-Ray, Williams %R o Fuerza.
   Se calculan todos los disponibles para auditoría, pero solo uno decide la
   onda. No hay votación ni reemplazo automático. Una divergencia bajista
   recién confirmada o conflicto de señales impide abrir una compra.
3. El escenario entrega `marea`, `activa`, `gatillo`, `stop`,
   `tomar_ganancia` y el detalle `pantallas` (incluye alternativas).
   N3 mantiene su requisito de marea ascendente y gatillo en compra.
   Para venta discrecional solo se considera el oscilador elegido o el canal;
   los stops, cierre, riesgo, comisiones y decisión 199 conservan su código.
4. La elección inicial sigue siendo EMA + Estocástico, ahora lento completo.
   La decisión 191 incluye la salida discrecional, distinta de las señales
   de venta corta de la pantalla 2 del libro. No se habilitan cortos.

## Volumen, cobertura y límites

Fuerza necesita volumen de cada barra, no el acumulado de IOL. El simulador
declara `SIMULADO`; `VERIFICADO` queda reservado a datos reales cuya
procedencia y cálculo por barra hayan sido comprobados. Sin esa marca,
se omite con `VOLUMEN_NO_CONFIABLE`. Un hueco reinicia el tramo consecutivo.
No se reconstruye volumen de ruedas anteriores ni se inventan valores.
Hasta contar con un proveedor validado (#101), no seleccionar Fuerza
para operar en real. Si es el oscilador elegido y no está disponible,
N2 queda PARCIAL y no activa compra. EMA13 de Fuerza solo se publica con
cobertura suficiente.

## Verificación y siguientes etapas

- `PYTHONPATH=. python tests/test_elder_n1_n2.py`: diez pruebas sin servicios
  externos: fórmulas, divergencias alcistas/bajistas, ausencia de anticipación,
  marea MACD, volumen, selección exclusiva, compra/venta y dato faltante.
- Se actualiza la regresión histórica del Estocástico y la omisión de Fuerza.
  Verificación local de seis casos históricos puros; suite integral y build
  de frontend pendientes por dependencias no instaladas en este entorno.
- Los motores IA reciben la elección en sus instrucciones; no se ha
  validado que reproduzcan los campos específicos del contrato Elder.
  La implementación comprobada es el intérprete mecánico.
- Pendientes: auditoría separada N3 (stops/riesgo y continuidad), volumen real,
  y calibración comparativa fuera de muestra con comisiones y deslizamiento.
  No se modifica la estrategia activa, no se efectúa pase ni operación.

## Auditoría posterior de N2 (26/12/2026)

[Auditoría de fidelidad, contrato y proyección](elder_auditoria_n2.md)
sobre Elder 1.1 integrado en `version-1` (`e6490d1`). Doce casos conformes
y once hallazgos/criterios de mejora reproducibles; incluye barrido de
2.112 interpretaciones sintéticas. Se documentan por separado adaptaciones,
fidelidad y problemas de interfaz. No se modificaron reglas operativas.

## Fase 1 de corrección de N2 — 1.2.0

El [contrato específico y la paridad de pantallas](elder_correccion_n2_fase1.md)
corrigen B01–B04, B08–B09 y B11. El pronóstico de IA no reemplaza señales
determinísticas. 19/23 criterios diagnósticos conformes; siguen pendientes
B05–B07 (rango y trayectoria) y B10 (integridad de barras). No se altera N3.

## Alcance direccional experimental (1.3.0)

[Base y prueba del rango direccional](elder_alcance_direccional.md): ajusta
el alcance informativo según la marea confirmada por el precio reciente,
conservando el canal, la simetría como comparador y todas las pantallas.
La calibración independiente y la revisión del canal siguen pendientes.

## Revisión de las cuatro alternativas (01/01/2027)

Consulta del titular y ratificación del principio ya vigente: el libro es la fuente normativa; adaptar la aplicación a las reglas y datos de cada autor, no al revés. Base examinada: `version-1` 8c33ffc, ficha Elder 1.5.0. Fuente: Elder, *Trading for a Living* (1993), secciones 29, 30, 41, 42 y 43, especialmente pp. 237–243 impresas. La sección 43 admite las cuatro alternativas expresamente y permite EMA13 u otros indicadores seguidores de tendencia en la primera pantalla; su versión original usa la pendiente del histograma MACD. Para intradía propone 60/10/2 minutos.

- **Estocástico lento:** 5/3/3 y 30/70 en 10 minutos, como la elección inicial de Broker; entrada por ambas líneas en sobreventa o divergencia nueva, siempre con marea y tercera pantalla. Calcula K y D. La confirmación algorítmica de divergencias con dos barras a cada lado no es un número impuesto por Elder.
- **Elder-Ray:** EMA13, Bull Power y Bear Power. La marea ascendente y Bear Power negativo y en ascenso son requisitos de compra; picos crecientes de Bull y divergencia de Bear complementan la señal. La divergencia bajista de Bull puede señalar salida de un largo. Implementado con precio OHLC.
- **Williams %R:** 5 barras (Elder acepta 4–5), escala 0–100 invertida respecto de la presentación usual negativa y bandas 10/90 configuradas, no confundirlas con 30/70 del Estocástico. Implementa extremos de sobrecompra/sobreventa y divergencia con primer extremo fuera de la banda y segundo dentro. **Pendiente revisar** los *failure swings* independientes de la divergencia, descritos por Elder en pp. 154–155 y no implementados como señal específica en el módulo actual.
- **Índice de Fuerza:** cambio de cierre por volumen, EMA2 y EMA13. El código exige volumen por barra etiquetado SIMULADO o VERIFICADO; no hay productor real de VERIFICADO en la rama revisada. En simulación sintética se calcula tras alcanzar la cobertura (13 barras consecutivas con valores iniciales), no en todas las simulaciones de jornadas reales. El nuevo mínimo se compara con 10 lecturas previas, adaptación de Broker que NO equivale al mínimo de varias semanas del texto. También falta historial de volumen por barra de ruedas anteriores. Revisar fuente, cobertura y equivalencia temporal antes de presentar esta alternativa como disponible en real (#101).
- El selector del dueño `elder.oscilador` efectivamente llega a la interpretación de N2 y a la decisión mecánica de N3; N1 prepara las lecturas disponibles. Solo la alternativa elegida determina la onda; no se reemplaza automáticamente si faltan datos. Las demás se calculan como evidencia informativa cuando es posible. Las señales de segundo nivel son deterministas incluso con proyección IA. La falta de datos afecta al oscilador elegido y no autoriza inferir una compra.

Verificación: `PYTHONPATH=. python tests/test_elder_n1_n2.py` (10 aprobadas) y `PYTHONPATH=. python tests/test_elder_contrato_n2.py` (15 aprobadas), con datos sintéticos y pruebas de contrato. No constituyen una certificación de cobertura IOL real, fidelidad integral al libro ni rendimiento. Sin cambios operativos. Pendientes funcionales para evaluar con el titular: disponibilidad y explicación del selector de Fuerza en Real, los failure swings de Williams y traducción temporal del extremo de Fuerza. El desarrollo no queda autorizado por esta consulta.

## Etapa 1 — Separación de la selección de segunda pantalla (01/01/2027)

Decisión 295, [#147](https://github.com/robertosl77/broker/issues/147). Roberto
aprobó preparar N1/N2 para cuatro solicitudes ordinarias y dejar temporalmente
seleccionado **Estocástico lento en N3**, no por configuración del dueño.

- N1: conserva las técnicas y sus parámetros, reutiliza la caché existente
  por empresa/corte/datos/marco/parámetros. Las cuatro solicitudes del mismo
  caso necesitan siete cálculos únicos, no veintiocho. Se elimina el cálculo
  duplicado para registrar el log; se utiliza la evidencia original.
- N2: el JSON existente `oscilador_principal` determina cada solicitud. La
  caché de proyección distingue la variante; la validación comprueba que se
  devuelva la elegida. En caso de cobertura faltante no se sustituye.
- N3: selección temporal en la copia de la estrategia, sin mutar la ficha,
  aplicada a consulta efectiva y precálculo. La configuración del usuario
  deja de seleccionar el oscilador; los gráficos nuevos y sus cortes de
  calibración reflejan la elección, los históricos conservan la guardada.
- **Límite de la etapa:** modificar la onda cambia la evaluación de las
  pantallas, no obliga a que varíen los extremos de precio. En el caso
  sintético reproducible de `tests/test_elder_n1_n2.py`, las cuatro
  alternativas conservaron mínimo 1.216,40 y máximo 1.250,24; Elder-Ray
  fue la única con onda activa. No se atribuye al libro una fórmula
  inexistente. Diseñar y calibrar la estimación específica por onda y
  definir el comparador mecánico N3 sigue pendiente, sin activar
  compras/ventas nuevas por esos criterios.
- Medición local orientativa, 20 repeticiones del mismo caso ficticio,
  cuatro intérpretes mecánicos: mediana 6,62 ms sin caché N1 y 3,61 ms
  compartiendo caché (sin red ni persistencia). No es una medición del
  barrido real de 20 empresas ni de la máquina del titular.

## Etapa 2 — Comparador mecánico N3 (01/01/2027)

[Decisión 296](../decisiones.md), [#148](https://github.com/robertosl77/broker/issues/148).
Las cuatro alternativas se evalúan con sus propias señales y la misma marea,
canal y barra previa; N3 compara sus propuestas, no cambia las señales de
Elder. La metodología empírica de Broker usa resultados prospectivos de
ventas/compras virtuales sobre cierres observados, separados por corrida,
intención, símbolo, fuente y configuración. No inventa una precisión del
rango N2 por onda. El criterio económico y su umbral inicial (10 muestras,
en la ficha JSON) no proceden del libro. Cuando faltan muestras, el
Estocástico técnicamente válido queda como respaldo, aun cuando el riesgo de ese escenario no sea cuantificable; N4 conserva sus controles. Si no hay propuesta válida, espera. La elección
solo afecta propuestas nuevas y N4 sigue protegiendo el capital. En revisión
de órdenes pendientes y salidas obligadas se conservan las reglas vigentes.
El log y la auditoría distinguen decisión de propuesta, alternativa y
resultado futuro. Validar rendimiento y cobertura de datos con pruebas
reales antes de considerar suficiente este método.

Medición de ingeniería (20 empresas ficticias con el mismo caso, cinco
repeticiones, N3+N4 con persistencia SQLite en memoria y rollback después
del barrido): mediana 94,7 ms con una onda y 147,5 ms con cuatro. No incluye
red, disco del titular, recorrido de ventas ni envío de órdenes; no es
garantía del tiempo de la rueda real.

## Etapa 2 — Corrección de alcance (01/01/2027)

[Decisión 297](../decisiones.md), [#148](https://github.com/robertosl77/broker/issues/148).
La comparación es de Elder, no del motor. N3 consulta las cuatro ondas al
motor N2 elegido. Con N3 mecánico se mantiene la fórmula de la etapa 2; con
Gemini, Ollama u Ollama Express se encarga al intérprete elegido una sola
comparación conjunta por intención o revisión, con las reglas del libro como
restricciones y las proyecciones y cuentas disponibles como evidencia. Las
IA no quedan limitadas al respaldo estocástico ni se les permite inventar
una cantidad, precio, probabilidad o señal. Sin acción admisible no se
consume una consulta. Se registra el motor y los motivos de las cuatro
opciones; los errores del intérprete no se sustituyen por otra decisión.
N2 y N3 mantienen sus contratos externos, y los demás autores no ingresan
al comparador. El costo de cuatro pronósticos de IA y la interpretación
conjunta debe medirse con el modelo real.
