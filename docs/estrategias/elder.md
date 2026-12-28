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
2. `elder.oscilador`: Estocástico (inicial), Elder-Ray, Williams %R o Fuerza.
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
