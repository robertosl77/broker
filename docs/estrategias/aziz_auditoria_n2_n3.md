# Aziz · auditoría de alcance N2 y evaluación de ventas N3

26/12/2026 · revisión de `version-1` e855821 · solo diagnóstico y propuesta.
Instrucción del titular: «todo lo que esta bajo la regla del autor lo tomamos como valido». Preservar todas las reglas de autor (incluidas acción en juego, zona de niveles, stop, cierre, meta fija, parcial y media móvil) y distinguir las adaptaciones de Broker. No autoriza cambio de esas reglas, desarrollo, fusión o ejecución de operaciones. Fuente: estrategia registrada en [aziz.json](aziz.json), decisiones 127, 129, 133, 197–199 y reporte de calibración simulado de seis empresas, 30/12/2026. No es una nueva auditoría bibliográfica de toda la obra.

## A1 · Nivel 2: niveles técnicos frente a alcance estimado

**Evidencia sintética:** APPL a las 14:20: cotización $19.459,07, soporte elegido y mínimo previsto $16.827,87; mínimo posterior $19.409,55. Error 13,30 %; el nivel estaba a 13,52 % del precio del corte. El nivel puede ser correcto como referencia técnica, pero no implica que el mercado llegue allí en lo que queda de rueda.

**Causa:** `backend/nivel2/aziz.py`, `interpretar` (líneas 147–198): usa el nivel inferior más cercano como mínimo si no hay jugada y el superior como meta; `python._barras_para` limita el tiempo calculado a las barras disponibles, aunque el nivel sea lejano. `python.al_alcance` excluye Aziz (líneas 180–187). El pronóstico temporal y N1 (meta siguiente) son adaptaciones según el JSON; no son una exigencia de Aziz de pronosticar ese precio. No confundir una meta operativa con la estadística del movimiento.

**Propuesta (pendiente de aprobación):** reutilizar el alcance simétrico de las decisiones 197/198 para construir un rango exclusivamente informativo del corte al cierre efectivo: historia previa a la misma hora cuando esté disponible (sin datos futuros), volatilidad de respaldo si falta historia, y acercar los límites a niveles técnicos cuando queden al alcance. Conservar soporte/resistencia, meta, stop, jugada, ratio, órdenes y reglas originales como campos separados. Si no hay datos para el rango, declarar no disponible; no fabricar un objetivo operativo ni ordenar artificialmente los extremos. No convertir el alcance estadístico en meta, ni permitir entradas nuevas sin las evidencias originales. Comparar ambos pronósticos y precio constante en múltiples ruedas y medir errores, cobertura y estabilidad por hora. La calibración disponible es sintética, no prueba rentabilidad.

## A2 · Nivel 3: una meta nueva ausente no invalida una venta previa

**Evidencia sintética, EDN:** venta programada a $1.275,57 a las 11:00, pendiente al cierre. Reporte:
- 11:40 cotización $1.269,01, VWAP $1.271,04 (0,16 % por encima); NO_EVALUABLE.
- 12:00 cotización $1.266,06, VWAP $1.269,90 (0,30 % por encima); NO_EVALUABLE.
- 12:40 MANTENER, meta fijada al comprar.

**Causa comprobada por lectura de código:** `aziz.interpretar` línea 148 descarta candidatos en la zona de 0,4 % sobre el precio (en ambos cortes el VWAP queda dentro). Para VENTA, sin siguiente nivel entrega INDETERMINADO, líneas 189–192. `nivel3/decisor.py` líneas 127–129 retorna NO_EVALUABLE antes de llamar al proponente. Aun si se llegara, `proponente_aziz.proponer` líneas 134–141 exige escenario y objetivo antes de `revisar`, que sí contiene la regla de mantener la meta fija (líneas 120–124). Es una dependencia de Broker, no una regla del autor. No se demuestra cancelación de la orden: sigue pendiente. `decisor.py` líneas 91–103 evalúa salidas obligadas ANTES de N2; por lo tanto no afirmar que el defecto impida todos los stops/cierres. Si la política global no permite pérdida, el veto vigente (decisión 199) sigue rigiendo; la explicación de retención también debe quedar accesible sin pronóstico.

**Propuesta (pendiente de aprobación):** para Aziz, distinguir revisión de orden pendiente, lote con meta persistida y caso que realmente requiere un nuevo nivel. Si la meta de venta está fijada y la orden válida sigue pendiente, MANTENER aunque N2 no tenga máximo; si alcanzó su meta y no hay orden, evaluar la salida con precio actual y controles. Si únicamente existe un límite pendiente y falta evidencia para modificarlo, conservarlo con motivo explícito; no inventar precio ni duplicar orden. Sin límite ni meta guardada, esperar por falta de evidencia, manteniendo stop y reglas del autor. Respetar salida E5 por pérdida de su media, salida E8 total, parcial y segundo nivel D4, política de pérdidas, comisiones, ganancia neta, saldos y cantidades. Las compras nuevas conservan requisitos N2. Errores reales de transporte o contrato deben distinguirse de falta de evidencia; auditar incidencia y no improvisar sustituciones. Verificar consumo de cada proponente habilitado con contrato y controles comunes; no generalizar el cambio a otros autores sin revisión.

**Aceptación:** reproducir los dos cortes, no cambiar el límite válido por falta de máximo; comprobar meta alcanzada/no alcanzada, sin meta, segundo nivel ausente, orden duplicada, stop y fin de rueda con permitir pérdida Sí/No, comisiones y delta. Resultado de proyección independiente no modifica decisiones de compra/venta por sí mismo. No se ejecutaron pruebas nuevas de integración; revisión estática y valores del reporte.

Prioridad técnica sugerida: A2 (gestión de posiciones existentes) antes que A1 (calibración de pronóstico). Pendiente de validación del titular.

## Implementación

Titular, 26/12/2026: «ok avanza con lo que puedas corregir» y «reanuda la tarea pero ojo que hubo cambios».
Aziz 0.5.0. Se incorporan los ocho commits de `version-1` hasta b079e35
(decisiones 203–209, incluido tope por empresa y continuación real/azar).
No se sustituye ninguna modificación externa ni se cambia la política de pérdidas.
Refs [#112](https://github.com/robertosl77/broker/issues/112) (A2) y
[#104](https://github.com/robertosl77/broker/issues/104) (A1).

- **A2:** en el decisor y el proponente específico de Aziz, venta con N2 INDETERMINADO
  o sin objetivo principal se resuelve de modo determinista, incluso si el proponente
  configurado es IA. Conserva estado N2 y registra la resolución; no llama otro motor.
  ERROR permanece INTERRUMPIDA; otros autores y entradas nuevas no cambian.
  Se mantiene orden de venta existente, se usa una meta persistida para programar
  o evaluar venta inmediata si alcanzada, o se espera con motivo cuando no hay
  evidencia. Una meta ya utilizada tras la primera mitad no se repite ante falta
  del siguiente nivel; una ejecución parcial de esa primera mitad conserva su
  remanente. E8 se vende entero, E5 sigue por la media. Las ventas obligadas
  se evalúan primero. Las propuestas nuevas pasan los controles comunes
  (mercado, lote, comisiones, delta, política de pérdidas, etc.).

- **A1:** el intérprete mecánico conserva exactamente su respuesta operativa
  y añade `rango_informativo` al objeto N2, incluso si el objetivo falta.
  Base simétrica: alcance histórico de 10 ruedas (mediana de desplazamientos
  normalizados, mínimo 5) si está disponible; volatilidad del corte como respaldo.
  Limita el alcance con referencias válidas del lado correspondiente; sin
  referencia, el extremo estadístico es **informativo**, jamás una meta de
  compra/venta ni una señal. Si faltan datos, NO_DISPONIBLE, sin precios inventados.
  No genera horas ni orden de llegada; la calibración mecánica utiliza el
  rango y conserva los extremos anteriores. Contrato, bitácora y respuesta de
  decisión transportan el rango separado. Otros autores y pronósticos IA
  existentes no se alteran.
  La elección del tope simétrico y de acercarlo a un nivel técnico es una
  adaptación experimental de Broker, no una regla de Aziz.

### Evidencia de pruebas

- 28 casos focalizados: 24 ejecutados directamente con Python/unittest,
  4 del decisor con dobles en el límite de persistencia/proyección
  (el entorno no tiene SQLAlchemy; se cargó el decisor real con módulos de
  frontera sustituidos). Todos pasaron en esos ámbitos; no es una suite integral.
- 8 regresiones existentes de N3 Aziz ejecutadas aisladamente de la suite
  `tests/test_aziz.py` (compra, ratio, cantidades, parciales, metas y media).
  Pasaron; compilación Python correcta.
- EDN 11:40 y 12:00: N2 conserva INDETERMINADO (VWAP dentro de zona);
  N3 ahora MANTENER la orden original, incluida la prueba de los cuatro
  selectores de proponente. No crea otra orden ni ejecuta una venta.
- APPL 14:20: reconstrucción puntual con las 47 barras de 5 minutos hasta el
  corte y niveles del informe sintético. Sigma 0,252695 %/barra,
  44 barras restantes, sin datos históricos intradiarios. Mínimo
  anterior $16.827,87; informativo $19.200,56; mínimo posterior $19.409,55.
  Error 13,30 % → 1,08 %. El máximo se conserva en $19.537,57
  (máximo posterior $20.117,03, error 2,88 %); no se afirma mejora general.
- No se contactó IOL ni IA remota; no se ejecutaron órdenes, suite BD/API
  ni calibración multijornada. Comparar con precio constante después;
  las curvas sintéticas previas presentan además la limitación de la
  decisión 206. Se conserva como pendiente validar la precisión con
  ruedas reales sin mirar datos posteriores y la vista completa en aplicación.

Estado: implementado en rama propia; pendiente aprobación explícita de fusión.
