# REA — Reporte Ejecutivo de Alerta

**I-041.** El [log central y el futuro tablero diario](log_central.md) permiten investigar las incidencias y decisiones de cada corte.

> **I-040 · Minuta 05 cerrada.** Aplicar la [política de información incompleta](informacion_incompleta.md) para fallas críticas, confirmación inicial, continuidad parcial y registro de incidencias. Prevalece sobre pautas anteriores incompatibles.

[Mapa de ideas](../ideas.md)

## Aplicación V1 · I-032

El [orquestador](orquestador.md) coordina los ADI y el REA consolida sus resultados, la conciliación y el gráfico diario. Desde el REA se puede abrir el ADI guardado de ese corte sin recalcularlo. Pedir un ADI actualizado inicia una nueva consulta individual a través del nivel 3 y conserva el registro anterior.

## Propósito y alcance

Mostrar en una lectura qué ocurrió durante el control, qué quedó pendiente y qué merece atención.

## Responsabilidades y dependencias

Se prepara después del [control](controles.md). Combina conclusiones del [ADI](ADI.md), saldo, operaciones verificadas y noticias. El detalle técnico permanece en el ADI y el registro histórico.

## Definiciones vigentes en la planilla

Incluir fecha, hora, estado de mercado y saldo. Comparar última hora y acumulado diario para capital invertido, ventas, gastos y resultado neto realizado. Separar resultados abiertos.

El minilog conserva seis columnas: acción, operación, cantidad, precio unitario, estado y ganancia neta. Identificar lotes cuando corresponda. Mostrar pendientes, oportunidades, noticias e incidencias. Informar si no hubo operaciones. Excluir propuestas y pendientes de los totales ejecutados.

## Ideas, dudas y prioridades

[I-002](../ideas.md#registro-de-ideas) · Sin priorizar. Pregunta para revisión: ¿Quién revisa las incidencias antes de entregar la alerta?

## Objetivos e issues

Pendientes de definición con el titular. Esta ficha describe el procedimiento actual.

## Historial

2026-12-19 · Síntesis inicial del Google Sheets de INVERSIONES, pestañas Configuracion y REA. La planilla sigue vigente.
