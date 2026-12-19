# Calibración diaria

[Mapa](../ideas.md) · [Proyección](proyeccion.md) · [Controles](controles.md)

## Propósito y responsabilidades

Evaluar las decisiones de cada jornada para mejorar el método. El asistente puede investigar bibliografía y técnicas, agrupar evidencia y proponer ajustes. El titular aporta criterios y valida los cambios. La automatización orientada a obtener rentabilidad neta es un objetivo general en estudio, sin garantía de ganancias ni autorización para operar.

## Reconstrucción de la jornada

Abrir la [curva intradiaria con las decisiones originales](ADI.md#decisiones-sobre-la-curva-intradiaria). Para cada marca, recuperar la conclusión de cada técnica en el intervalo exacto que sustentó la decisión. Evaluar el recorrido posterior por separado. Si se prueba otra versión o configuración, guardar el resultado como simulación sin sustituir el registro original.

## Qué comparar al cierre

1. Recuperar el ADI original de cada corte, incluida la selección o descarte de candidatas, la alternativa elegida y sus motivos. Conservar por separado lo que se supo después.
2. Contrastar dirección, picos, valles, secuencia y tiempos previstos con el recorrido observado durante el horizonte previsto. Si todavía no venció, dejar la evaluación pendiente.
3. Distinguir el acierto del pronóstico, la elección de modalidad y la ejecución confirmada. Que el precio toque un límite no acredita una operación. Separar resultados reales netos de gastos y escenarios hipotéticos.
4. Revisar también fallos, oportunidades omitidas y decisiones de esperar. Identificar qué señales aportaron información y en qué contexto. Contrastar en otras jornadas antes de atribuir capacidad predictiva a una herramienta.
5. Conservar los detalles privados en LOG y los ajustes acordados con fecha de vigencia en Calibracion de la planilla. No reescribir el pronóstico original.

## Comparación de estrategias por empresa

Elegir una empresa y un corte histórico. Conservar la propuesta original y reproducir por separado qué habría proyectado cada [estrategia](estrategias.md), incluida la propia y la basada en Murphy. Usar la misma intención, curva, última cotización y respuestas JSON disponibles al corte. Mantener iguales el modelo y los parámetros de ejecución para aislar el cambio de estrategia.

Registrar por estrategia su versión, precio objetivo, plazo, fundamentos y posibles abstenciones. Solo después revelar el recorrido posterior y comparar si alcanzó el objetivo dentro del plazo, cuándo y a qué distancia quedó del extremo observado. Separar las simulaciones de las ejecuciones reales. Alcanzar un precio no demuestra que una orden se hubiera ejecutado.

## Pendientes e historial

2026-12-19 · Primera síntesis de la conversación y del protocolo ADI. [I-004](../ideas.md#registro-de-ideas) queda abierta para definir métricas y criterios de validación.


## I-016 · Arranque intradiario y doble calibración

Ver [motor de decisiones](motor_decisiones.md). Horizonte intradiario inicialmente único habilitado; otros previstos y deshabilitados. Memoria persistente de proyecciones y objetivos independiente de órdenes IOL. Propuesta de Ollama en nivel 3 con validaciones Python, comparación de estrategias y calibraciones separadas de proyección y decisión. Simulación inicial propuesta; ejecución real y criterios pendientes.
