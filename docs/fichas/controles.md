# Controles horarios

[Mapa de ideas](../ideas.md)

## Propósito y alcance

Ordenar las revisiones de la rueda y fijar qué información corresponde a cada corte.

## Responsabilidades y dependencias

Verificar mercado, conciliar cuenta, lotes y órdenes, y revisar novedades desde el corte anterior. Coordinar el [ADI](ADI.md) por empresa y el [REA](REA.md) del conjunto.

## Aplicación V1 · I-032

Cada 10 minutos, primero ventas y después compras sobre seguimiento, incluso con tenencias. Las altas se originan por nombre o conciliación con IOL. La búsqueda de empresas queda en el chat. Ver [agenda y ADI](orquestador.md).

## Antecedente de la planilla y el chat

1. **Ventas.** Revisar las posiciones en cartera para evaluar posibles salidas.
2. **Compras.** Evaluar las empresas ya identificadas como candidatas de compra.
3. **Nuevas oportunidades.** Buscar otras empresas para incorporar al seguimiento.

El orden se mantiene aunque cambie la frecuencia de los controles. En un corte parcial se respetan las etapas habilitadas. 

## Definiciones vigentes en la planilla

Horario argentino, sujeto al calendario y al horario efectivo del mercado.

| Momento | Alcance |
| --- | --- |
| 11 h | Evaluar exclusivamente ventas. |
| 12 a 17 h, cada hora | Evaluar ventas, compras y seguimiento, en ese orden. |
| Control manual adicional | Reevaluar con la información disponible en ese momento. |
| Cierre | Verificar cancelación de remanentes, registrar resultados y revisar decisiones y aprendizajes. |

En cada corte distinguir propuestas, pendientes, ejecuciones y cancelaciones. Conservar los fundamentos en el registro histórico.

## Agenda centralizada por mercado (I-013)

Pauta arquitectónica crucial, aún no definitiva. La aplicación debe estar disponible las 24 horas, con actividad intensiva durante las ruedas de trading y consultas, auditoría, calibración y revisión de ganancias y pérdidas fuera de ellas, utilizando los datos y ejecuciones persistidos del día.

Proponer una agenda independiente de los niveles de análisis, configurable por mercado e instrumento (acciones argentinas, CEDEAR y futuras acciones estadounidenses), con calendario, feriados, apertura, cierre y zona horaria propios. No asumir horarios iguales.

- Por agenda: actualizar el grafo de noticias antes de la apertura (una hora antes como referencia), y luego según su frecuencia independiente. Coordinar mercados sin repetir innecesariamente consultas a Gemini.
- Por demanda: en la primera consulta de cada instrumento de la rueda, obtener de IOL la curva anual, normalizarla con los eventos corporativos verificados del grafo disponible y persistirla. Reutilizarla durante la rueda. Una empresa nueva activa exclusivamente su propio histórico. Mantener las excepciones por corrección de eventos corporativos de I-012.
- Por intervalo: ejecutar el análisis intradiario durante la rueda según configuración.
- Fuera de rueda: permitir calibración y revisión de decisiones, ejecuciones y resultados con los datos persistidos, por ejemplo a las 20 h.

La preparación anticipada de todas las curvas de cartera y seguimiento es una alternativa si IOL lo permite; la primera consulta de la rueda es la pauta preferida a evaluar. Verificar si IOL entrega históricos fuera de horario; no asumir que desaparecen ni que están disponibles. Mantener orden noticias, históricos normalizados, nivel cuatro, niveles tres y dos (según coordinación pendiente). Quedan pendientes el disparador inicial del grafo, responsable y diseño de la agenda, horarios definitivos, manejo de fallos y disponibilidad real de IOL. No cambia la planilla vigente.

## Ideas, dudas y prioridades

[I-005](../ideas.md#registro-de-ideas) · La alerta horaria condicionó la regla de las 11 h. Estudiar si corresponde mantenerla con análisis más frecuentes, por ejemplo cada cinco minutos. Distinguir frecuencia de análisis, alertas y autorización de operaciones. La regla actual sigue vigente.

[I-002](../ideas.md#registro-de-ideas) · Sin priorizar. Pregunta para revisión: ¿Quién valida cada etapa y qué ocurre si falla una fuente?

## Objetivos e issues

Pendientes de definición con el titular. Esta ficha describe el procedimiento actual.

## Historial

2026-12-19 · Síntesis inicial del Google Sheets de INVERSIONES, pestañas Configuracion y REA y ADI - Protocolo. La planilla sigue vigente.

Jerarquía aprobada (I-015): nivel 2, proyector de precios; nivel 3, motor de decisiones (puede contener varios módulos Python especializados); nivel 4, barrido de empresas y coordinación de los niveles inferiores. Grafo de noticias y normalizador histórico permanecen transversales e independientes. El diseño interno del motor, contratos y ejecución de órdenes siguen pendientes.

## I-027 · 2026-12-19 · Calibración, capital y lotes

Ver [detalle](motor_decisiones_detalle.md). Cuatro estados de calibración, métricas numéricas automáticas y carga manual solo opcional. V1 ventas primero, compras limitadas por saldo utilizable y máximo configurable por operación; detener solo barrido de compras al agotar fondos. V2 optimización global de capital y eventos corporativos. Conciliación de operaciones externas y posiciones iniciales, ventas conjuntas con identidad por lote, imputación manual por peor perspectiva sin pérdida cuando posible. Fills parciales y permanencia aún en discusión; recuperación por vencimiento propuesta V2. No se implementa.

## I-029 · 2026-12-19 · Ciclo de órdenes

Ver [detalle](motor_decisiones_detalle.md). Objetivo interno con vigencia máxima inicial de una semana configurable; distinguir orden externa y horizonte de proyección. Reemplazo aprobado mediante cancelación confirmada, conciliación de ejecuciones, revalidación y nueva orden por remanente; mismo objetivo y vencimiento original, historial completo para calibración. No reemplazar ante estado incierto. API y contratos pendientes de validación técnica. Ratificada I-028. No se implementa.

## I-031 · Agenda de la aplicación

El [orquestador del nivel 4](orquestador.md) concreta I-013 para V1. La secuencia inicial de tres etapas queda reemplazada para la aplicación por I-032. Las ventanas del mercado y la frecuencia configurable de la aplicación se distinguen de los horarios vigentes de la planilla.
