# ADI — Análisis de Decisiones Intradiarias

[Mapa de ideas](../ideas.md)

## Propósito y alcance

Fundamentar una decisión por empresa y por lote con la información disponible al corte.

## Responsabilidades y dependencias

Recibe datos de mercado, lotes, noticias y el horario de [control](controles.md). Entrega conclusiones al [REA](REA.md) y fundamentos al registro histórico. Se consulta individualmente a pedido.

## Definiciones vigentes en la planilla

Identificar instrumento, hora efectiva y lotes. Revisar historia anual y semestral, recorrido intradiario completo, pendientes de 15, 30 y 60 minutos, volumen, liquidez, indicadores disponibles y noticias fechadas. Explicitar limitaciones.

Al mostrar el ADI, incluir curva real sin suavizar, huecos visibles y líneas azules de costo por lote. Distinguir compra y venta con verde y rojo, acción inmediata con punto y programada con reloj. Usar = para mantener, ○ para esperar y × para cancelación. La tabla detalla hora, precio, hora del dato, decisión, motivo, límite, cantidad, vigencia y estado. Separar resultados realizados y abiertos por lote.

## Evidencia para la [proyección](proyeccion.md)

Aplicar el protocolo 3.A a 3.Q en la última hora y desde la apertura cuando corresponda. Revisar pendientes, rebotes en soportes, rupturas, VWAP, rango de apertura, divergencias RSI, OBV, CMF, compresión de Bollinger, volumen relativo, libro de órdenes, ADX/DMI, VWAP anclado, catalizadores y patrones históricos sin usar el desenlace futuro.

Para cada herramienta indicar el motivo y el estado: aplica, en formación, no aplica con datos suficientes o no evaluable por falta de datos. Mantener el minigráfico de pendientes. Graficar las señales relevantes detectadas o en formación sobre la curva real con niveles, horas, volumen o indicador y leyenda. Contrastar las señales antes de proyectar. Guardar el corte para la [calibración](calibracion.md).

## Técnicas en Python

[Decisión del 19/12/2026](../decisiones.md) · [Calibración](calibracion.md)

Cada técnica recibe la curva y sus parámetros mediante una interfaz común, independiente de la empresa y del instrumento. Devuelve un JSON con el estado, los resultados, la justificación, los datos para graficar y la información de auditoría. La técnica aporta evidencia para la proyección. No emite órdenes.

La configuración permite registrar un módulo nuevo una vez implementado y activar o desactivar cada técnica por separado. En cada ejecución se invocan únicamente las habilitadas. Por ejemplo, si en la revisión se decide desactivar ruptura de resistencia, pendientes puede seguir ejecutándose sin cambios.

Para poder reconstruir el análisis, conservar la configuración vigente en cada corte, las versiones, los parámetros y la referencia a los datos originales. Una técnica deshabilitada figura como omitida por configuración. No se le asigna el estado «No aplica», que requiere haber evaluado la curva.

## Ideas, dudas y prioridades

[I-002](../ideas.md#registro-de-ideas) · Sin priorizar. Pregunta para revisión: ¿Quién valida un análisis cuando faltan datos del corte?

## Objetivos e issues

Pendientes de definición con el titular. Esta ficha describe el procedimiento actual.

## Historial

2026-12-19 · Síntesis inicial del Google Sheets de INVERSIONES, pestañas Configuracion y ADI - Protocolo. La planilla sigue vigente.
