# Auditoría Murphy — FCX, 24/12/2026, corte 13:50

Estado: hallazgo confirmado en informe de Broker aportado por Roberto; corrección y pruebas pendientes. Motores N2 y N3 mecánicos. No se cursó orden.

## Evidencia

- Precio actual ARS 30.120; rango observado 30.020–30.160.
- Soporte 5min 30.073,33 (3 toques); sin resistencia intradiaria identificada; sin confirmación de volumen; RSI 5min 55,41. Solo 11 unidades negociadas según barras informadas.
- N2 mostrado: mínimo 30.073,33; máximo 30.353,72, sin orden temporal garantizado. Error provisional mínimo 0,38%, máximo 1,46% mostrado en panel.
- N3: compra programada de 2 a 30.073,33; salida 31.260 (resistencia diaria), stop 29.772,60; ratio informado 3,9:1; ganancia neta informada 1.556,99 para dos unidades.
- Con máximo intradiario mostrado: beneficio bruto 280,39 por unidad, riesgo bruto 300,73; ratio 0,93:1, inferior a 3:1. Con compra 0,6655% y venta intradiaria 0,0605%, neto aproximado 61,89 por unidad; con venta posterior 0,6655%, neto aproximado -121,75. Delta mínimo 50 por unidad. Decisión esperada ESPERAR.

## Diagnóstico y alcance

Reincidencia del problema observado en AVGO: el extremo calibrado mostrado no coincide con el objetivo que sostiene la decisión. Investigar si la calibración es solo de presentación o si el contrato N2/N3 conserva el recorrido anterior. No atribuir causa definitiva sin verificar el código vigente. Separar resistencia estructural de objetivo alcanzable intradiario; no inferir secuencia de extremos si el modelo no la establece. Volatilidad y tiempo restante son adaptaciones de Broker, no reglas textuales del autor. Considerar barras sin negociación, liquidez, spread y calendario real de rueda.

## Criterios de aceptación y regresión

1. Reproducir FCX 13:50 con los valores anteriores: N3 no debe aprobar compra usando 31.260 como salida intradiaria cuando N2 limita a 30.353,72; debe esperar por R1.
2. Usar un objetivo de salida compatible con horizonte y evidencia; si no hay salida posterior defendible, esperar. No inventar secuencia a partir de extremos independientes.
3. Registrar objetivo técnico, extremo calibrado, objetivo efectivo N3, stop, ratio, costos y motivo de veto. El panel debe reflejar los valores efectivamente utilizados.
4. Verificar delta neto por unidad y comisiones según fecha de liquidación operativa/venta intradiaria o posterior, sin confundir plazo de liquidación con fecha de negociación.
5. Repetir con AVGO y otras jornadas, comparar sesgo y error contra referencia simple, sin datos futuros ni ajuste exclusivo a FCX. No alterar otras estrategias sin autorización.

Limitaciones: evidencia parcial hasta 13:50, sin cierre, profundidad de mercado ni noticias verificadas. No se ejecutaron pruebas ni se modificó código en este registro.
