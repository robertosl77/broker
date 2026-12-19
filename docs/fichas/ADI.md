# ADI — Análisis de Decisiones Intradiarias

> **I-040 · Minuta 05 cerrada.** Aplicar la [política de información incompleta](informacion_incompleta.md) para fallas críticas, confirmación inicial, continuidad parcial y registro de incidencias. Prevalece sobre pautas anteriores incompatibles.

> **Vigencia I-037:** consultar el [contrato funcional del nivel 2](contrato_nivel_2.md) para la salida temporal y escenarios. Las formulaciones históricas incompatibles quedan superadas.

[Mapa de ideas](../ideas.md)

## Aplicación V1 · I-032

Un ADI corresponde a un instrumento y un corte. Puede solicitarlo el [nivel 4](orquestador.md) o el usuario para una sola empresa. El nivel 3 reúne el contexto y pide al 2 la proyección. El 2 usa técnicas del 1 y devuelve escenarios temporales y objetivos probables al 3. El 3 registra decisiones y fundamentos por intención y lote. Para compra interesa el mínimo restante y para venta el máximo restante. Ambos son estimaciones. Con tenencia se pueden evaluar ambas intenciones. Un pedido informativo individual no envía órdenes.

## Propósito y alcance

Fundamentar una decisión por empresa y por lote con la información disponible al corte.

## Responsabilidades y dependencias

Recibe datos de mercado, lotes, noticias y el horario de [control](controles.md). Entrega conclusiones al [REA](REA.md) y fundamentos al registro histórico. Se consulta individualmente a pedido.

Para la proyección individual, el nivel dos requiere el [grafo de noticias](noticias.md#grafo-de-noticias) (I-008), que permite interpretar impactos positivos, negativos o inciertos, directos e indirectos, sobre la empresa junto con la evidencia técnica. Su diseño queda pendiente del bloque Noticias.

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

## Contexto histórico y normalización

[I-009 e I-010](../ideas.md#registro-de-ideas) · Requisitos aprobados el 19/12/2026 para la futura aplicación.

El nivel dos podrá utilizar la curva de los últimos doce meses para contextualizar la tendencia intradiaria, sin ampliar necesariamente el horizonte de proyección. El análisis anual se habilita o deshabilita por configuración, al igual que las técnicas Python. Registrar su estado en cada corte para la calibración. Una subida intradiaria no implica una tendencia anual alcista; un máximo histórico tampoco garantiza una recuperación futura.

Antes de entregar la curva al nivel dos, normalizar los datos por splits, splits inversos y otros eventos corporativos que afecten la comparabilidad. Por ejemplo, ante un split 10:1, dividir los precios anteriores por diez para expresarlos en unidades posteriores al split, sin eliminar el histórico. Considerar dividendos según el tipo de análisis; su tratamiento concreto queda pendiente. Conservar series originales y ajustadas, fechas y factores aplicados, y verificar si el proveedor ya realizó el ajuste para no duplicarlo. Utilizar solo eventos y datos conocidos al corte para reproducir análisis históricos. La normalización de los datos utilizados no es opcional; el análisis anual sí.

### Componente Python de históricos anuales (I-012)

Independiente del nivel cuatro. Obtiene de IOL la curva anual por instrumento, consulta los eventos corporativos verificados del grafo persistente de noticias, normaliza y conserva las curvas originales y ajustadas con fecha de corte, factores y versión del grafo. La actualización ordinaria es una vez por rueda, con datos de la rueda cerrada; se propone después del cierre. Ante una empresa nueva o un evento corporativo nuevo o corregido, se propone una actualización excepcional. Verificar si IOL ya ajusta los datos. Si faltan eventos necesarios para verificar la normalización, marcar la curva como no verificada y no utilizarla como normalizada.

Orden de dependencias: grafo de noticias disponible y actualizado según su ciclo, con cobertura histórica conocida; obtención y normalización anual; consumo por nivel cuatro. No se requiere cobertura global del 100 %, pero sí verificar los ajustes del instrumento. El nivel cuatro no dispara actualizaciones del grafo ni descarga o normaliza la curva anual en cada corte. Recorre las empresas recibidas, obtiene de IOL intradiaria y último precio, recupera curva anual normalizada persistida y subgrafo relevante, y prepara la entrada del nivel dos junto con la intención de compra o venta.

La pauta posterior I-013 propone obtener y normalizar por demanda en la primera consulta del instrumento de cada rueda, reutilizando el resultado durante el día, en lugar de fijar todavía una ejecución después del cierre. Ver [agenda centralizada](controles.md#agenda-centralizada-por-mercado-i-013). La preparación anticipada queda como alternativa a evaluar según disponibilidad de IOL.

Quedan pendientes quién inicia por primera vez el grafo, quién programa ambos componentes, horario definitivo, persistencia, contratos, comportamiento de IOL y técnicas por horizonte. No se modifica la metodología vigente de la planilla.

## Análisis por intervalo

Cada técnica Python recibe el inicio y el fin del intervalo con fecha, hora y zona horaria. Devuelve su conclusión para ese rango con el mismo formato en dos modalidades:

- En tiempo real, el fin es el corte actual. Se usan únicamente datos disponibles a ese momento.
- En revisión histórica, se elige un intervalo ya cerrado. Para reproducir una decisión se recuperan la entrada original, los parámetros y la versión que se usaron en ese corte.

El JSON identifica el rango evaluado y la hora efectiva del último dato. Por ejemplo, si a las 11:00 se analizó de 10:30 a 11:00, repetir ese corte a las 20:00 excluye los datos posteriores a las 11:00. Los horarios son ilustrativos.

## Decisiones sobre la curva intradiaria

Para la [calibración](calibracion.md), superponer a la curva completa cada decisión registrada, con la hora y el precio de referencia para compras y ventas inmediatas o el precio límite para las programadas. Usar los símbolos del ADI. Si el límite difiere de la cotización, mostrar ambos valores sin alterar la curva. Identificar por separado la hora, el precio y la cantidad de cada ejecución confirmada, incluidas las parciales. Conservar también las decisiones sin ejecución.

## Ideas, dudas y prioridades

[I-002](../ideas.md#registro-de-ideas) · Sin priorizar. Pregunta para revisión: ¿Quién valida un análisis cuando faltan datos del corte?

## Objetivos e issues

Pendientes de definición con el titular. Esta ficha describe el procedimiento actual.

## Historial

2026-12-19 · Síntesis inicial del Google Sheets de INVERSIONES, pestañas Configuracion y ADI - Protocolo. La planilla sigue vigente.

## Jerarquía aprobada I-015

Jerarquía aprobada (I-015): nivel 2, proyector de precios; nivel 3, motor de decisiones (puede contener varios módulos Python especializados); nivel 4, barrido de empresas y coordinación de los niveles inferiores. Grafo de noticias y normalizador histórico permanecen transversales e independientes. El diseño interno del motor, contratos y ejecución de órdenes siguen pendientes.


## I-016 · Arranque intradiario y doble calibración

Ver [motor de decisiones](motor_decisiones.md). Horizonte intradiario inicialmente único habilitado; otros previstos y deshabilitados. Memoria persistente de proyecciones y objetivos independiente de órdenes IOL. Propuesta de Ollama en nivel 3 con validaciones Python, comparación de estrategias y calibraciones separadas de proyección y decisión. Simulación inicial propuesta; ejecución real y criterios pendientes.


## I-019 · 2026-12-19 · Organización física por niveles

Requisito aprobado: la estructura de directorios y módulos Python debe reflejar explícitamente la jerarquía funcional. Nivel 1: módulos individuales de técnicas de análisis. Nivel 2: proyección de precios. Nivel 3: motor de decisiones y sus módulos especializados. Nivel 4: barrido de empresas y coordinación. Los componentes transversales (grafo de noticias, históricos/normalización, agenda y gestión de estrategias) se organizan separadamente, sin asignarles un nivel artificial. Propuesta ilustrativa de carpetas: nivel_1/, nivel_2/, nivel_3/, nivel_4/ y transversales/. Los nombres exactos, raíz y estructura interna se definirán al diseñar la aplicación. Mantener responsabilidades y dependencias explícitas; no duplicar componentes compartidos. Aplicar este requisito al generar las futuras Issues y durante la implementación. No se crean directorios de código todavía.

## I-024 · 2026-12-19 · Diseño detallado de decisiones y lotes

Ver [especificación detallada](motor_decisiones_detalle.md). Acuerdos: lotes independientes sin fusión ni promedio entre compras, ventas parciales, cierre confirmado, historial sin borrado físico y conciliación IOL. Ollama decide; Python ajusta cantidades al límite configurable, revalida, veta incumplimientos y ejecuta; registrar todo. Delta neto obligatorio, valor pendiente de contraste con Sheets. Proyecciones simultáneas y motor único multihorizonte aprobados condicionalmente a demostrar viabilidad; inicialmente solo operación intradiaria habilitada, sin liquidación diaria obligatoria bajo diseño multihorizonte. Calibración por horizonte y decisión, patrones I-023 pendientes. Permanencia de lote aún abierta. Esta decisión actualiza propuestas anteriores incompatibles; I-018 mantiene operación real inicial sin simulación operativa. No se implementa ni se modifica la planilla.

## I-026 · 2026-12-19 · Prioridad V1 y alcance V2

Ver [detalle de acuerdos](motor_decisiones_detalle.md). V1 prioriza proyección intradiaria; nivel 2 separa proyección principal y atributo multihorizonte opcional, validado independientemente. Persistir estados consultables de calibración por proyección y decisión/operación, vencimientos y evidencia; no confundir ejecución con calibración. V2 aprobada para patrones de curvas I-023 (técnica nivel 1 consumida por nivel 2, extensibilidad y atribución propia explícita) y rentabilidad global I-025 (componente transversal, nivel 3 y segunda revisión nivel 4, antigüedad y tiempo en pérdida). No habilitar estas funciones V2 en V1. Permanencia y fallback aún pendientes; no se inicia implementación.

## I-037 · Minuta 02 — normalización de proyección temporal

La definición funcional ya existente queda consolidada en [contrato vigente del nivel 2](contrato_nivel_2.md). Por intención y horizonte devolver escenario principal y alternativas sustentadas con recorrido cronológico, precios/rangos y tiempos estimados, objetivo destacado (mínimo COMPRA, máximo VENTA), incertidumbre, fundamentos, invalidación y estado. No reducir salida a un extremo aislado ni suprimir puntos relevantes del recorrido. No inventar alternativas ni tiempos; no confundir escenarios con estrategias ni combinar extremos incompatibles. Nivel 3 decide, nivel 1 aporta técnicas, nivel 4 coordina. V1 intradiaria; multihorizonte opcional condicionado. Persistir y calibrar por escenario y corte. Minuta 02 resuelta funcionalmente; contrato técnico definitivo y pruebas pendientes. Prevalece sobre formulaciones históricas incompatibles. No cambia operación actual ni minutas 03–05.
