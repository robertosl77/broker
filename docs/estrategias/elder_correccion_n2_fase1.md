# Elder 1.2 — corrección del contrato N2 (fase 1)

26/12/2026 · rama `auditoria-elder-n2` desde `version-1` e6490d1, continuación
de [auditoría N2](elder_auditoria_n2.md) (commit 1ed0eae).
Titular: «avanza!» sobre el primer bloque, B01–B04, B08–B09, B11.
Alcance: N2 específico de Elder y su interfaz con N1/N3. No modifica el código N3,
otras técnicas, la estrategia elegida ni la proyección mecánica legada
de B05–B07; tampoco corrige barras incompletas (B10) o volumen real (#101).
Base de autor: cap. 29 pp. 154–156 y cap. 43 pp. 237–243 del
[libro del repositorio](../../books/Elder_Trading_for_a_Living.pdf).
[Issue #51](https://github.com/robertosl77/broker/issues/51).

## Correcciones implementadas

| Hallazgo | Comportamiento |
|---|---|
| B01 Williams | Divergencias nuevas solo son señal si N1 confirma reentrada de banda (`fuerte=true`); sobreventa/sobrecompra siguen independientes. Estocástico conserva divergencia genérica. |
| B02 puerta | `onda_activa`: señal local del oscilador; `activa`: habilitación de **nueva compra** por onda, marea ascendente y gatillo/stop comprobables. No cambia el mantenimiento trailing de órdenes previas de N3. |
| B03/B04 cobertura | Canal/volatilidad ausentes ya no borran pantallas válidas. Mecánico sin pronóstico: estado general PARCIAL, objetivo/momento nulos, solo punto de corte. Sigue disponible señal de salida discrecional por oscilador o canal cuando el dato respectivo existe. Sin barra previa válida no se genera escenario de compra evaluable (compatibilidad con N3.revisar). |
| B08 contrato IA | Las pantallas operativas se calculan exclusivamente en Python; Ollama JSON, Gemini y Express añaden solo pronóstico mediante el mismo integrador N2. Una IA indeterminada no borra las pantallas, ni provoca fallback a una trayectoria mecánica. Error de transporte, formato o escala sigue siendo incidencia, no se disimula. |
| B09 unidades | Payload Elder por técnica: precios y diferencias de precio en pesos (incluidos floats, gatillo/stop, canal, Bull/Bear y precios de pivotes); K/D y %R no se dividen, Fuerza conserva su escala de centavos × volumen y se etiqueta. El conversor genérico de otros autores no cambia. |
| B11 evidencia | Separación de evidencia decisiva, de proyección (insumos recibidos por la IA, no prueba de que la IA los utilizó todos) e informativa (alternativas). Las alternativas no se envían como indicadores competidores al pronosticador Elder. |

## Contrato compatible

Campos tradicionales `marea`, `activa`, `gatillo`, `stop`,
`tomar_ganancia`, `precio_invalidacion` preservan nombres y unidades
(centavos, salvo texto/estado). `tomar_ganancia` ahora siempre existe,
con nulo si no se activa. Se añade:

- `onda_activa`, `estado_pantallas`, `faltantes_pantallas`, `origen_pantallas=mecanico`
  y `pantallas` con lecturas de marea, onda, alternativas y barra previa.
- `estado_salida_discrecional` y `faltantes_salida` para distinguir
  una evaluación de salida incompleta del estado de las tres pantallas.
- `canal_referencia`, `estado_proyeccion`, `origen_proyeccion`, `motivo_proyeccion`.
  Cuando no hay proyección, el rango es nulo y no se dibuja un recorrido
  inventado. Una entrada evaluable puede coexistir con estado general PARCIAL
  si las tres pantallas están completas y solo falta pronóstico.
- `direccion` conserva la marea operativa. `direccion_proyectada`,
  `fundamentos_proyeccion` e `invalidacion_proyeccion` registran la opinión
  de IA por separado. El objetivo IA se deriva del recorrido principal
  admitido, no controla el gatillo de Elder. No se eleva una alternativa
  a principal si el principal no es utilizable.
- `referencias_evidencia`, `referencias_proyeccion`, `referencias_informativas`
  e insumos N2 en bitácora diferenciados.

El contrato genérico se mantiene para los otros autores; si la solicitud
es Elder, se valida además coherencia entre onda, marea, barra previa,
puerta, stop, salida discrecional y estados. En la IA, el formato remoto
sigue siendo un pronóstico genérico por diseño: solo el producto N2
ensamblado por Python es válido como escenario Elder.

No se ajustan límites de riesgo, modalidad, órdenes pendientes, stops
móviles, comisiones, política de pérdidas ni capacidad de los proponentes
IA en N3. Se verificó solo el consumo del contrato por el proponente
mecánico N3 en pruebas sin ejecución de órdenes.

## Verificación de esta fase

Desde raíz (Python, sin IOL, proveedores IA o BD):

```sh
PYTHONPATH=. python tests/test_elder_n1_n2.py
PYTHONPATH=. python tests/test_elder_contrato_n2.py
PYTHONPATH=. python scripts/auditar_elder_n2.py
```

- Regresión anterior: **10/10**. Nuevas pruebas: **15/15** (incluyen tres
  motores IA simulados, falsificación de señales, validación, unidades,
  falta de pronóstico, salida y compatibilidad N3 mecánico).
- Diagnóstico de 23 criterios: **19 conformes, 4 pendientes** (antes 12/11).
  Los siete hallazgos previstos de esta fase pasaron; B05, B06, B07 y B10
  siguen reproducibles y no se presentan como solucionados.
- Barrido de 264 cortes/activo, 2.112 interpretaciones sintéticas:
  1.968 COMPLETO, 144 PARCIAL por cobertura de Fuerza, **cero rechazos**
  del contrato (incluido específico Elder). 106 puertas de nueva compra,
  antes 107; hay 121 ondas activas con marea no alcista, **cero puertas**
  activas con marea no alcista, cero puertas con pantallas parciales.
  No son compras ejecutadas, precisión ni rentabilidad.
- Sin suite integral API/BD/real por dependencias no disponibles; sin
  consultas a IA remota o IOL. No se certifica fidelidad ≥90 % ni se
  recomienda operación por estas pruebas.

Siguiente bloque: B05–B07, [issue #104](https://github.com/robertosl77/broker/issues/104):
separar paredes del canal del rango alcanzable y eliminar la trayectoria
forzada de la proyección mecánica, respetando decisiones 197/198 y sin
alterar las señales. Luego B10 y #101. Una vez resuelto, auditoría N3.
