# Calibración diaria

> **I-040 · Minuta 05 cerrada.** Aplicar la [política de información incompleta](informacion_incompleta.md) para fallas críticas, confirmación inicial, continuidad parcial y registro de incidencias. Prevalece sobre pautas anteriores incompatibles.

> **Vigencia I-039:** [contrato de estrategia global](estrategia_global.md). Una estrategia operativa para toda la aplicación; ninguna asignación por empresa o lote. Las referencias históricas incompatibles quedan superadas.

> **Vigencia I-037:** consultar el [contrato funcional del nivel 2](contrato_nivel_2.md) para la salida temporal y escenarios. Las formulaciones históricas incompatibles quedan superadas.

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

## Plan por etapas (decisión 136)

Hay tres motores, cuatro estrategias, noticias sí o no y muchos parámetros: probar todo junto no dice qué mejoró. En cada etapa se cambia **una sola cosa** y el resto queda fijo. Se trabaja con los precios reales de IOL y sin enviar órdenes (decisión 135).

| Etapa | Qué se prueba | Qué queda fijo | Qué se mira | Cuándo se pasa a la siguiente |
|---|---|---|---|---|
| 0. Datos | Conexión con IOL, precios, historia y sincronización | Todo | Cortes completos, barras faltantes, acciones iguales a las de IOL | Una rueda entera sin huecos |
| 1. Proyección (nivel 2) | El motor: la IA elegida contra el mecánico | La estrategia: cada autor tiene su proyección (decisión 153) | Error de precio contra «no cambia» y dirección; con Murphy, error del mínimo y del máximo (decisión 183) | El titular elige el motor con esos números |
| 2. Estrategia | Murphy, Aziz, Connors, Roberto IA | Motor | Compras, ventas y resultado neto; se miran durante la rueda en el gráfico y se miden en el repaso de cierre (decisión 144) | El titular elige la estrategia |
| 3. Decisión (nivel 3) | Si compró y vendió a tiempo | Motor y estrategia | Momento de compra y venta; qué frenó cada operación | Las esperas y los vetos tienen explicación |
| 4. Noticias (I-069) | Con y sin grafo | Todo lo anterior | Diferencia en error y dirección, mismos cortes | Se sabe si aportan |
| 5. Órdenes reales | — | — | — | Solo con autorización expresa del titular |

Cuántas ruedas necesita cada etapa está sin definir: un día bueno o malo no alcanza para decidir. Se resuelve mirando las primeras.

**Rutina del día.** Antes de las 10:30, Broker abierto y en modo Real. En horario, cada corte se puede mirar en el gráfico. Si no se puede, al cierre: tabla de calibración y «Descargar jornada» para revisarla con Claude. Cada revisión deja anotado acá qué se observó y qué única cosa se cambia para la rueda siguiente.

### Bitácora de revisiones

No anotar saldos, tenencias ni operaciones propias.

- **22/12/2026, en curso (etapa 0).** El volumen habitual de AAPL salía mal y Aziz pudo descartar compras por eso en los cortes en vivo (decisión 152). No comparar estrategias con esos cortes: usar solo el repaso de cierre hecho con la corrección instalada. Falta la revisión con «Descargar jornada».

## Pendientes e historial

2026-12-19 · Primera síntesis de la conversación y del protocolo ADI. [I-004](../ideas.md#registro-de-ideas) queda abierta para definir métricas y criterios de validación.


## I-016 · Arranque intradiario y doble calibración

Ver [motor de decisiones](motor_decisiones.md). Horizonte intradiario inicialmente único habilitado; otros previstos y deshabilitados. Memoria persistente de proyecciones y objetivos independiente de órdenes IOL. Propuesta de Ollama en nivel 3 con validaciones Python, comparación de estrategias y calibraciones separadas de proyección y decisión. Simulación inicial propuesta; ejecución real y criterios pendientes.


## I-018 · 2026-12-19 · Estrategias configurables, operación real y evidencia

Decisión explícita del usuario: operación real desde el inicio, sin etapa de simulación operativa. Sustituye la propuesta de simulación inicial de I-016. No constituye autorización para enviar órdenes ahora; límites, controles y habilitación de ejecución pendientes. Comparación retrospectiva de estrategias durante calibración sí requerida, sin órdenes adicionales.

Registrar toda decisión, incluso esperar/no operar, con motivos, entradas al corte, versiones, configuración, proyecciones, órdenes, estados, ejecuciones y resultados reales. Visualizar al cierre para calibrar nivel 2 y nivel 3 por separado. Reejecutar estrategia alternativa con información disponible al corte original, sin datos futuros; comparar precio proyectado y decisión, distinguiendo resultados contrafactuales de ejecuciones reales.

Idea propuesta por usuario: componente Python generador de estrategias a partir de libros/documentación/metodologías mediante IA. Extraer principios, técnicas, reglas de proyección y decisión, invalidación e instrucciones Ollama; conservar referencias a fuente y distinguir inferencias/adaptaciones propias. Propuesta de nombre generador_estrategias.py. Resultado estructurado (JSON candidato, formato pendiente), revisión y validación antes de habilitar para operación real. No ejecutar código o instrucciones arbitrarias extraídas de documentos.

Propuesta complementaria: administrador_estrategias.py transversal a niveles 2 y 3 para registrar, configurar, versionar, habilitar y seleccionar estrategias, incluyendo Murphy y alternativas. Separar reglas comunes obligatorias de reglas particulares. Definir contrato, incorporación de nuevas estrategias, compatibilidad de técnicas, validación y selección por nivel; no asumir que un libro proporciona reglas completas o inequívocas. Diseño pendiente, sin implementación.

## I-024 · 2026-12-19 · Diseño detallado de decisiones y lotes

Ver [especificación detallada](motor_decisiones_detalle.md). Acuerdos: lotes independientes sin fusión ni promedio entre compras, ventas parciales, cierre confirmado, historial sin borrado físico y conciliación IOL. Ollama decide; Python ajusta cantidades al límite configurable, revalida, veta incumplimientos y ejecuta; registrar todo. Delta neto obligatorio, valor pendiente de contraste con Sheets. Proyecciones simultáneas y motor único multihorizonte aprobados condicionalmente a demostrar viabilidad; inicialmente solo operación intradiaria habilitada, sin liquidación diaria obligatoria bajo diseño multihorizonte. Calibración por horizonte y decisión, patrones I-023 pendientes. Permanencia de lote aún abierta. Esta decisión actualiza propuestas anteriores incompatibles; I-018 mantiene operación real inicial sin simulación operativa. No se implementa ni se modifica la planilla.

## I-025 · 2026-12-19 · Rentabilidad global y liberación de capital

El usuario requiere evaluar ventas individuales en pérdida considerando ganancias netas realizadas de la jornada, resultado global positivo, proyección y capital liberado. No fusionar lotes ni obligar a vender. Propuesta: cálculo transversal consumido por nivel 3 y segunda revisión solicitada por nivel 5 tras barrido. Excepción al delta, controles y pendientes en [diseño detallado](motor_decisiones_detalle.md). Permanencia máxima aún abierta; no se implementa ni se autorizan órdenes.

## I-026 · 2026-12-19 · Prioridad V1 y alcance V2

Ver [detalle de acuerdos](motor_decisiones_detalle.md). V1 prioriza proyección intradiaria; nivel 2 separa proyección principal y atributo multihorizonte opcional, validado independientemente. Persistir estados consultables de calibración por proyección y decisión/operación, vencimientos y evidencia; no confundir ejecución con calibración. V2 aprobada para patrones de curvas I-023 (técnica nivel 1 consumida por nivel 2, extensibilidad y atribución propia explícita) y rentabilidad global I-025 (componente transversal, nivel 3 y segunda revisión nivel 5, antigüedad y tiempo en pérdida). No habilitar estas funciones V2 en V1. Permanencia y fallback aún pendientes; no se inicia implementación.

## I-027 · 2026-12-19 · Calibración, capital y lotes

Ver [detalle](motor_decisiones_detalle.md). Cuatro estados de calibración, métricas numéricas automáticas y carga manual solo opcional. V1 ventas primero, compras limitadas por saldo utilizable y máximo configurable por operación; detener solo barrido de compras al agotar fondos. V2 optimización global de capital y eventos corporativos. Conciliación de operaciones externas y posiciones iniciales, ventas conjuntas con identidad por lote, imputación manual por peor perspectiva sin pérdida cuando posible. Fills parciales y permanencia aún en discusión; recuperación por vencimiento propuesta V2. No se implementa.

## I-029 · 2026-12-19 · Ciclo de órdenes

Ver [detalle](motor_decisiones_detalle.md). Objetivo interno con vigencia máxima inicial de una semana configurable; distinguir orden externa y horizonte de proyección. Reemplazo aprobado mediante cancelación confirmada, conciliación de ejecuciones, revalidación y nueva orden por remanente; mismo objetivo y vencimiento original, historial completo para calibración. No reemplazar ante estado incierto. API y contratos pendientes de validación técnica. Ratificada I-028. No se implementa.

## I-036 · Minuta 01 cerrada — límite temporal de cantidad para calibración

Aprobado por Roberto el 19/12/2026. El máximo de unidades por operación de compra es un control operativo global del motor común, temporal, configurable y deshabilitable; no es una regla de inversión ni un parámetro particular de una estrategia. Inicialmente una unidad por operación e instrumento, para distribuir capital entre oportunidades, obtener diversidad de experiencias reales de compra y venta y enriquecer el log de calibración diaria. El primer mes es referencia, no vencimiento automático. Roberto puede modificar el máximo a 5, 10 u otro entero positivo o deshabilitarlo para permitir cantidades hasta el saldo efectivamente disponible, descontando costos y reservas y respetando concentración y demás controles comunes. Los valores 5 y 10 son ejemplos, no cambios autorizados ahora. No hay tope diario de operaciones ni obligación de operar para generar muestras. No forzar ventas ni alterar horizontes por calibración. Registrar configuración efectiva, cantidad propuesta y autorizada, restricciones y motivos, ejecuciones y resultados; conservar versiones y distinguir efectos de restricciones operativas de errores de estrategia. Revalidar antes de enviar órdenes; no alterar retroactivamente lotes ni registros. Mantener reglas de cada autor: Murphy amplía posiciones ganadoras con cantidades decrecientes según borrador pendiente de validación bibliográfica; si el último lote es una unidad entera no puede ampliarlo bajo esa regla. Roberto–ChatGPT puede evaluar compras adicionales ante caídas justificadas. No adaptar Murphy ni trasladar el límite al JSON particular por esta incompatibilidad temporal. Al elevar o deshabilitar el límite, las estrategias podrán aplicar sus cantidades propias cuando sus reglas y controles comunes lo permitan. No dividir órdenes para eludir el máximo. Calibrar diariamente proyecciones y decisiones con evidencia disponible, dejando resultados aún no observables pendientes. Retirada la propuesta A de I-035 de parametrizar el máximo por estrategia; minuta 01 cerrada respecto de esta incompatibilidad. Validación bibliográfica general sigue pendiente. No se implementa ni se cambia configuración real.

## I-037 · Minuta 02 — normalización de proyección temporal

La definición funcional ya existente queda consolidada en [contrato vigente del nivel 2](contrato_nivel_2.md). Por intención y horizonte devolver escenario principal y alternativas sustentadas con recorrido cronológico, precios/rangos y tiempos estimados, objetivo destacado (mínimo COMPRA, máximo VENTA), incertidumbre, fundamentos, invalidación y estado. No reducir salida a un extremo aislado ni suprimir puntos relevantes del recorrido. No inventar alternativas ni tiempos; no confundir escenarios con estrategias ni combinar extremos incompatibles. Nivel 3 decide, nivel 1 aporta técnicas, nivel 5 coordina. V1 intradiaria; multihorizonte opcional condicionado. Persistir y calibrar por escenario y corte. Minuta 02 resuelta funcionalmente; contrato técnico definitivo y pruebas pendientes. Prevalece sobre formulaciones históricas incompatibles. No cambia operación actual ni minutas 03–05.


## I-039 · Minuta 04 cerrada — estrategia global

Aprobada por Roberto el 19/12/2026. Fuente normativa: [contrato funcional de estrategia global](estrategia_global.md). Una única estrategia activa y versionada para toda la aplicación, historial de vigencias, cambios entre ciclos completos. Todos los lotes se evalúan bajo la nueva estrategia sin migración ni modificación retroactiva. Atribuir órdenes inmediatas o programadas al instante de decisión de Broker, no a ejecución externa IOL; vincular decisiones, órdenes y ejecuciones. Reevaluar pendientes sin cancelación automática. Calibración individual y acumulada independiente, incluso con nuevos autores, sin efectos operativos ni información futura. Preservar evidencia y versiones. Supera referencias a estrategia por empresa o lote, incluida I-038 en ese aspecto exclusivamente. Minuta 04 cerrada funcionalmente; detalles técnicos y pruebas pendientes. Minuta 05 resuelta posteriormente en I-040.

## I-069 · Prueba del aporte de noticias

[Issue #70](https://github.com/robertosl77/broker/issues/70)

Aprobada por el titular el 21/12/2026; ver [Noticias](noticias.md#i-069--calibración-del-aporte-de-noticias). Comparar por instrumento y corte, sobre precios, técnicas, estrategia, modelo y parámetros idénticos: A sin noticias; B con el subgrafo disponible al corte; C con evaluación precalculada disponible al corte cuando exista. Conservar el análisis original sin cambios y guardar ensayos independientes. La hora efectiva de adquisición y conclusión del análisis debe ser anterior o igual al corte; no usar información futura ni resultados observados para elaborar predicciones. Registrar versión/huella, coberturas, faltantes, coste/tokens, latencia y fundamentos. Medir acierto de dirección, error de precio/extremos/horizonte, abstenciones y estabilidad por muestra. Diferenciar proyección, resultado de decisión y operación real; no emitir órdenes adicionales. Criterios de éxito y tamaño de muestra pendientes de acuerdo tras la auditoría I-067.

## I-070 · Técnicas visibles en el gráfico (V2)

Pedido del titular el 21/12/2026: en la calibración hay que entender por qué se llegó a cada decisión, y la forma preferida es verlo en el gráfico de la empresa. Para V2: dibujar las técnicas del nivel 1 que usó el corte (las de precio sobre la curva; los osciladores como RSI o MACD en una franja angosta debajo, con sus niveles de referencia) y poder ver, al elegir una decisión, qué valores tenían en ese corte. Cada técnica con su botón, apagada de entrada, sin que la pantalla salte (decisión 84). En V1 solo se muestran las medias móviles; el resto llega a la IA y queda en el log central.

## I-073 · Curva proyectada de corte en corte

Pedido del titular el 21/12/2026, para la calibración: ver juntas la curva real del día y la curva que se fue proyectando. No se dibujan todas las proyecciones enteras (cada una arranca en su corte y sería «un disparador»): de cada una se toma solo el tramo hasta el corte siguiente, y la unión de esos tramos forma la curva proyectada. Base de datos: la proyección de la hora siguiente que se guarda en cada corte desde la decisión 121, con sus motivos y el motor. Junto con la curva, agrupar el error por origen del objetivo (soporte, media, patrón, volatilidad) y por motor, para decidir qué ajustar primero. La vista hacia atrás de cada corte también queda para esta pantalla.

### Caso de referencia para N7 — decisión 306 (02/01/2027)
Se agrega Huawei mayo de 2019 y su contraste con las restricciones de diciembre de 2026 a la [prueba de referencia](nivel7_inteligencia_contextual.md#caso-de-calibración-huawei-2019-y-restricciones-2026) de #70. Reconstruir evidencia al corte, congelar candidatos antes de observar resultados y comprobar rutas directas/indirectas, descubrimiento fuera de seguimiento, acceso a instrumentos, comparación contra mercado y costes. La validación histórica de un modelo capaz de recordar hechos posteriores no demuestra capacidad predictiva; agregar caso anonimizado y validación prospectiva. No modifica el protocolo A/B/C ya aprobado ni habilita órdenes.
