# I-033 · Revisión de la V1 desde el backend

> **I-040 · Minuta 05 cerrada.** Aplicar la [política de información incompleta](informacion_incompleta.md) para fallas críticas, confirmación inicial, continuidad parcial y registro de incidencias. Prevalece sobre pautas anteriores incompatibles.

> **Vigencia I-039:** [contrato de estrategia global](estrategia_global.md). Una estrategia operativa para toda la aplicación; ninguna asignación por empresa o lote. Las referencias históricas incompatibles quedan superadas.

> **Vigencia I-038:** la coexistencia de objetivos de compra y venta está aprobada; la emisión simultánea depende de IOL y controles comunes. Ver decisión I-038 al final.

> **Vigencia I-037:** consultar el [contrato funcional del nivel 2](contrato_nivel_2.md) para la salida temporal y escenarios. Las formulaciones históricas incompatibles quedan superadas.

19 de diciembre de 2026 · Revisión de diseño sobre el commit ec4b5e2. Hallazgos y propuestas para discutir. No cambia las reglas aprobadas.

## Alcance y resultado

Se recorrieron las fichas, decisiones, mapa, diagramas y ejemplos de configuración y mensajes. Se leyeron como vigentes I-028 a I-032 donde actualizan decisiones anteriores. Se contrastó el delta con la configuración de la planilla. Se parsearon los JSON y se hicieron comprobaciones sintéticas en memoria. No se implementó ni ejecutó el backend, no se contactó al broker y no se ensayaron modelos, tiempos reales ni rentabilidad. Ejemplos ficticios.

Se puede construir la coordinación y probarla con proveedores simulados. La documentación todavía permite que dos implementaciones válidas generen decisiones distintas con las mismas entradas. Los puntos más sensibles son el recorrido posterior a la entrada, las reglas de riesgo y la identidad de una operación tras reiniciar.

## Recorrido con consola

| Acción | Qué debería ocurrir | Resultado de la revisión |
| --- | --- | --- |
| Iniciar en simulación | Validar configuración, catálogo, calendario, estrategias y disponibilidad de datos. Recuperar intentos y reservas. | El único perfil de ejemplo es borrador. Se necesita un perfil de prueba explícito para recorrer el circuito completo. |
| Agregar un nombre y conciliar una compra externa de la misma especie | Una entrada de seguimiento y un lote por compra confirmada. | I-032 lo cubre. Probar identidad de especie, mercado, moneda y plazo de liquidación. No mezclar empresa, acción local, CEDEAR y subyacente. |
| Pedir ADI actualizado | Invocar 3 → 2 → 1 y devolver 1 → 2 → 3. Sin órdenes ni reservas. | Definir la respuesta parcial para una empresa incorporada sin historia de noticias suficiente. Abrir el ADI guardado conserva el corte original. |
| Ejecutar REA | Nivel 4 coordina llamadas a nivel 3. Ventas antes de compras, luego resumen. Cada 10 minutos, sin exploración automática. | Falta distinguir en consola ejecutar un corte, consultar un REA previo y pedir un REA actualizado de solo lectura. Una lectura nunca debe activar envíos. |
| Simular una orden pendiente y reiniciar | Conciliar intentos inciertos y recuperar lo ya procesado. | I-030 protege la misma solicitud. Falta fijar la identidad lógica del trabajo ante solicitudes nuevas para el mismo corte. |
| Cerrar y calibrar | Conciliar, registrar gráfico por empresa, calibrar horizontes vencidos y conservar lotes. | Especificar cómo modelar ejecuciones simuladas y cuándo dejar de esperar datos faltantes. |

## A. Definiciones que afectan decisiones de V1

### 1. Recorrido, técnicas y contrato de proyección

[Proyección](proyeccion.md) ya pide secuencia y tiempos. El [orquestador](orquestador.md) pide extremos restantes. El [template](../estrategias/template_estrategia.json) y [Murphy](../estrategias/murphy.json) coinciden en siete campos de salida del nivel 2, pero enumeran un solo objetivo y no exigen la secuencia ni el momento de los extremos.

Prueba con precios consecutivos. En 100 → 90 → 120 → 100 y 100 → 120 → 90 → 100, mínimo 90 y máximo 120. Solo en la primera trayectoria existe una salida posterior a la entrada en 90 al precio 120. En la segunda, el máximo posterior observado es 100. Usar el rango completo sobreestima el resultado.

Propuesta. Exigir por intención y horizonte una secuencia temporal de escenarios con emisión, vencimiento, precio o rango, orden relativo, incertidumbre, fuente y estado. Si falta fundamento para el orden temporal, no suponer una salida favorable. Mantener capacidad de informar un único extremo defendible. En calibración usar el tramo posterior a cada evento. Una barra con máximo y mínimo sin detalle temporal no demuestra cuál ocurrió primero.

Definir contratos comunes para datos de mercado, resultado de cada técnica, grafo y salida del modelo. Especificar unidades, zona, antigüedad, barras incompletas, historia mínima, campos opcionales y estados sin evidencia. Validar contra ellos el generador, template y ejemplos. Versionar el cambio conjuntamente.

### 2. Murphy como perfil inicial

El JSON de Murphy está en BORRADOR, deshabilitado, y las siete referencias de técnicas figuran sin verificar. Es coherente con el [generador](../estrategias/generador_estrategias.md). La aplicación aún no dispone de un perfil operativo validado. Verificar también operadores y condiciones. Si no existe estrategia válida, poder conciliar e informar el motivo sin emitir decisiones operativas. Usar datos y respuestas de prueba identificados como simulación para ensayar el flujo.

- G1 contempla ampliar solo posiciones ganadoras con tamaño decreciente. Con una primera unidad entera, una segunda unidad no puede ser menor. I-032 permite evaluar compras adicionales, incluso con una posición en pérdida. Decidir si G1 se mantiene como filtro de Murphy o si se crea una adaptación versionada. Evaluar una posibilidad no obliga a aprobarla.
- D2 y R2 contemplan protección y salida en pérdida. I-024 exige autorización expresa para excepciones al delta. Falta determinar disparador, alcance por lote, prioridad ante órdenes pendientes y actuación sin precio fiable. La compensación global continúa en V2. No habilitar una regla defensiva implícita.
- El perfil exige datos normalizados en varios marcos, incluido mensual. Desactivar la curva anual no garantiza que Murphy siga siendo aplicable. Distinguir entre técnica opcional y requisito indispensable. Las barras de 5 minutos son compatibles con barridos de 10. Verificar la suficiencia del histórico en cada marco.

### 3. Delta y riesgo agregado

La planilla identifica un importe experimental neto por ciclo ordinario en ARS, con excepción defensiva. La configuración privada debe ser versionada y tener precedencia explícita por entorno. Definir si el ciclo aplica por lote, por cantidad vendida, por orden o por conjunto. Ejemplo ficticio con umbral 50 y dos ventas que aportan 30 netos cada una. Juntas superan 50 y por separado ninguna lo alcanza. La mera agrupación de una orden cambiaría el resultado. Definir imputación de gastos, redondeo, costos aún desconocidos y tratamiento de remanentes. Probar el mismo caso como dos órdenes y como una conjunta.

El límite de una unidad por compra no limita cuántas unidades se acumulan en distintos cortes. Con seis cortes válidos y saldo suficiente pueden ser seis en una hora. Decidir si se acepta ese comportamiento o se desea un límite configurable por instrumento. No introducir un tope diario por defecto ni anticipar la optimización de cartera V2.

### 4. Dos intenciones para la misma empresa

Ejemplo. Se propone vender el lote A y la orden queda pendiente. En compras aparece una señal para el mismo instrumento. Reservar acciones y dinero por separado no resuelve si ambas intenciones pueden convivir. I-032 deja como propuesta la espera hasta otro corte tras vender todo. Faltan reglas para venta parcial, orden opuesta pendiente y compra adicional con otros lotes vivos. Propuesta inicial conservadora para discutir: registrar ambos análisis y diferir la nueva orden opuesta mientras exista una anterior sin resolver. No impedir el seguimiento.

Otra situación. Una compra pendiente reserva todo el efectivo. El barrido de compras se omite por saldo libre cero. La fase de seguimiento debe poder revisar, mantener o cancelar esa compra aunque no habilite compras nuevas. Separar fondos comprometidos por la propia orden del efectivo disponible para una nueva.

## B. Resolución técnica propuesta antes de integrar

| Punto | Riesgo y prueba de aceptación |
| --- | --- |
| Recuperación de un corte | En un modelo mínimo, S1 repetida se omite. Si S1 ya se cumplió y el reinicio produce S2 en el mismo corte, controlar solo solicitud y objetivo activo deja pasar una segunda compra. Persistir identidad estable de cuenta, modo, rueda, corte programado, instrumento, fase y operación lógica. Distinguir reintento, reemplazo y decisión realmente nueva. Reiniciar después del cumplimiento debe producir una sola compra. |
| Ejecuciones parciales | Simulación de venta conjunta priorizando 5 y luego 10. Acumulados 6, 6 y 8 dejan saldos 0/9, 0/9 y 0/7. Funciona la regla de I-028. Tras confirmar cancelación, reemplazar como máximo 7. Con acumulados por orden, reiniciar el contador externo en el reemplazo y conservar el total del objetivo. |
| Broker simulado | El ejemplo I-030 mantiene correlación entre solicitud y respuesta. Definir cómo simular rechazo, demoras, parciales, vencimiento, costos y liquidación. Un precio tocado no confirma ejecución. Separar libro real, consulta y simulación incluso tras reinicios. |
| Contrato de IOL | Validar con muestras autorizadas los identificadores, estados, horarios, saldo comprometido, plazos, precisión, vigencia y costos. Resolver siete días corridos o hábiles. Una diferencia de títulos sin origen explicado no crea un lote con costo inventado. Si puede haber un evento corporativo, bloquear esa especie hasta conciliar aunque su automatización sea V2. |
| Tiempo efectivo | Un barrido secuencial puede pedir datos después de la hora nominal. Separar instante programado, información disponible, recepción, decisión y envío. Probar dato tardío y barrido mayor a 10 minutos. Medir cobertura y demora antes de decidir paralelizar. |
| Noticias y curva anual | El grafo es obligatorio y admite cobertura parcial. Definir cuándo una empresa nueva puede analizarse con advertencia y cuándo debe quedar pendiente. Distinguir ausencia de noticias de búsqueda fallida. Invalidar el ajuste solo ante evidencia relevante. |
| Calibración | Cuando el horizonte terminó pero falta la fuente, registrar motivo recuperable, fecha de reintento y criterio para NO_EVALUABLE. Determinar referencia de evaluación para ESPERAR, rechazos y objetivos sin plazo. Conservar evento real, escenario hipotético y versión usada por separado. |

## C. Coherencia documental

- [Motor](motor_decisiones.md) conserva una propuesta donde el nivel 4 pide datos y proyección. En [I-030 e I-032](motor_decisiones_detalle.md) el nivel 4 llama al 3 y la consulta individual también parte del 3. Centralizar la obtención en servicios compartidos sin duplicar consultas.
- [Proyección](proyeccion.md) aún incluye las restricciones horarias de la planilla. Para la aplicación prevalecen los dos barridos de I-032. Señalar esta diferencia donde se lee la regla antigua.
- [REA](REA.md) debe distinguir la ejecución coordinada por nivel 4 y el informe persistido que puede leerse después. El [ADI](ADI.md) tiene la misma distinción por empresa.
- Las pautas históricas, propuestas y reglas vigentes se intercalan en varias fichas. Conviene un índice normativo de V1 con la versión vigente por asunto, conservando los antecedentes.

## Orden sugerido

Primero resolver las decisiones A y definir un perfil de prueba. Después especificar contratos de datos y simulador. Ensayar una rueda con reloj controlado, reinicio y cierre. La infraestructura se puede diseñar en paralelo. No se requiere adelantar el dashboard, el paralelismo, los patrones históricos ni la compensación de pérdidas. La búsqueda de empresas continúa en el chat.

## I-034 · 2026-12-19 · Punto F — Delta y salidas defensivas por estrategia

Aprobado por el titular. El delta mínimo neto deja de ser una restricción universal del motor común y pasa a ser una regla exclusiva del perfil Roberto–ChatGPT. Su habilitación, valor, unidad, fórmula y excepciones defensivas se configuran en el JSON de esa estrategia, utilizando los parámetros extensibles del template universal, sin imponerlos a Murphy ni a otros autores. Python calcula costos y rentabilidad neta y valida las reglas del perfil activo, además de los controles operativos y de riesgo comunes. Murphy puede recomendar una venta en pérdida conforme a su metodología sin veto por el delta de Roberto–ChatGPT. La salida defensiva individual es independiente de la compensación global de pérdidas, que permanece en V2. Esta decisión prevalece sobre las exigencias universales de delta de I-024 a I-033. Punto F cerrado funcionalmente; valores, fórmula y disparadores concretos del perfil propio pendientes de configuración y validación durante su definición. No se autoriza implementación ni operación.

## I-035 · 2026-12-19 · Acuerdos D y E y revisión funcional posterior

**D aprobado:** cada compra mantiene lote independiente, costo, cantidad, historial y objetivo de venta propios. Al vencer la vigencia semanal configurable del objetivo, reevaluar cada lote abierto con nueva proyección del nivel 2 y nuevo objetivo del nivel 3 si corresponde mantenerlo; no vender automáticamente ni reiniciar el costo o historial. Las modificaciones dentro de la semana no extienden el vencimiento original. Ejecuciones parciales, imputación de ventas manuales, posiciones preexistentes y ventas conjuntas parciales se resolverán durante desarrollo según API IOL; conciliar compras y ventas externas con lotes internos buscando el mejor escenario sin inventar ejecuciones o costos.

**E aprobado:** máximo configurable inicial de una acción por compra; sin tope diario de operaciones. Control común obligatorio de concentración máxima configurable de capital por empresa, incluyendo posiciones abiertas y compras pendientes, sin liberar exposición por ventas pendientes hasta confirmación. Nivel 3 y Python revalidan concentración resultante antes de autorizar compras. El 20% fue ilustrativo, no aprobado. Fórmula exacta, valoración y umbral pendientes de diseño/calibración.

**Revisión posterior (propuestas, no aprobadas):** mantener fidelidad de autores y separar adaptaciones versionadas; formalizar salida temporal del nivel 2 por intención sin confundir extremos anteriores y posteriores a entrada; definir convivencia de órdenes opuestas y cambio de estrategia con lotes abiertos; separar consultas ADI/REA de ejecución; fijar política de datos obligatorios faltantes y contrato de versiones del corte. El delta se rige por I-034. El titular asume resolución de detalles técnicos durante diseño, incluyendo evitar duplicados y copias. No implica eliminar controles ni habilitar operación. Mantener pendientes técnicos de I-033. No se ejecutó backend ni se consultó IOL.

## Continuidad de revisión I-035 — índice de pendientes

Acuerdos cerrados: D (lotes y renovación semanal), E (concentración configurable), F (delta exclusivo de Roberto–ChatGPT, I-034). Consultar [decisiones](../decisiones.md) y [motor detallado](motor_decisiones_detalle.md). Detalles técnicos delegados al diseño, sin eliminar requisitos.

| Orden | Pendiente funcional | Material de consulta | Propuesta aún no aprobada |
| --- | --- | --- | --- |
| A | Fidelidad de autores | [Estrategias](estrategias.md), [Murphy](../estrategias/murphy.json), [generador](../estrategias/generador_estrategias.md) | Respetar reglas originales verificadas; adaptación versionada separada. Con una unidad entera no cabe ampliación decreciente. |
| B | Secuencia temporal de proyecciones | [Proyección](proyeccion.md), [template](../estrategias/template_estrategia.json), [ADI](ADI.md) | Distinguir 100→90→120→100 de 100→120→90→100: tras entrada a 90 el recorrido posterior es 30 o 10 respectivamente. Formalizar intención, orden temporal, horizonte e incertidumbre; no inventar extremos. |
| C | Convivencia de compras y ventas | [Motor detallado](motor_decisiones_detalle.md), [orquestador](orquestador.md) | Lotes A a 5000 y B a 4000; venta B pendiente a 4500 y nueva compra C a 3800. Evaluar permitir objetivos independientes con justificación y controles comunes; sustituye como propuesta el bloqueo conservador anterior, pendiente de decisión. |
| D | Cambio de estrategia con lotes abiertos (nuevo hallazgo, distinto del punto D anterior) | [Estrategias](estrategias.md), [motor detallado](motor_decisiones_detalle.md) | CERRADA I-039: estrategia global única, todos los lotes bajo criterio vigente, sin migración. |
| E | Insumos incompletos (distinto del punto E anterior) | [Noticias](noticias.md), [ADI](ADI.md), [orquestador](orquestador.md) | Cerrado en [I-040](informacion_incompleta.md). Aplicar la matriz de incidencias y la confirmación inicial. |

Recorrido conceptual de consola: inicio, agenda de noticias, conciliación IOL, históricos, ventas, compras, lotes adicionales, modificación de objetivos, salida defensiva, órdenes opuestas, alta manual, cambio de estrategia, fallo de Gemini, ADI informativo, cierre, calibración y renovación semanal. No se ejecutó código ni se validó API. Los horarios y precios de los ejemplos son ficticios. La enumeración literal de seis recomendaciones anteriores no se recuperó; este índice reconstruye pendientes desde I-033 y acuerdos posteriores. Revisar A a E antes de cerrar diseño funcional; no ampliar V1 con compensación global, automatización de eventos corporativos o paralelismo.

## I-036 · Minuta 01 cerrada — límite temporal de cantidad para calibración

Aprobado por Roberto el 19/12/2026. El máximo de unidades por operación de compra es un control operativo global del motor común, temporal, configurable y deshabilitable; no es una regla de inversión ni un parámetro particular de una estrategia. Inicialmente una unidad por operación e instrumento, para distribuir capital entre oportunidades, obtener diversidad de experiencias reales de compra y venta y enriquecer el log de calibración diaria. El primer mes es referencia, no vencimiento automático. Roberto puede modificar el máximo a 5, 10 u otro entero positivo o deshabilitarlo para permitir cantidades hasta el saldo efectivamente disponible, descontando costos y reservas y respetando concentración y demás controles comunes. Los valores 5 y 10 son ejemplos, no cambios autorizados ahora. No hay tope diario de operaciones ni obligación de operar para generar muestras. No forzar ventas ni alterar horizontes por calibración. Registrar configuración efectiva, cantidad propuesta y autorizada, restricciones y motivos, ejecuciones y resultados; conservar versiones y distinguir efectos de restricciones operativas de errores de estrategia. Revalidar antes de enviar órdenes; no alterar retroactivamente lotes ni registros. Mantener reglas de cada autor: Murphy amplía posiciones ganadoras con cantidades decrecientes según borrador pendiente de validación bibliográfica; si el último lote es una unidad entera no puede ampliarlo bajo esa regla. Roberto–ChatGPT puede evaluar compras adicionales ante caídas justificadas. No adaptar Murphy ni trasladar el límite al JSON particular por esta incompatibilidad temporal. Al elevar o deshabilitar el límite, las estrategias podrán aplicar sus cantidades propias cuando sus reglas y controles comunes lo permitan. No dividir órdenes para eludir el máximo. Calibrar diariamente proyecciones y decisiones con evidencia disponible, dejando resultados aún no observables pendientes. Retirada la propuesta A de I-035 de parametrizar el máximo por estrategia; minuta 01 cerrada respecto de esta incompatibilidad. Validación bibliográfica general sigue pendiente. No se implementa ni se cambia configuración real.

## I-037 · Minuta 02 — normalización de proyección temporal

La definición funcional ya existente queda consolidada en [contrato vigente del nivel 2](contrato_nivel_2.md). Por intención y horizonte devolver escenario principal y alternativas sustentadas con recorrido cronológico, precios/rangos y tiempos estimados, objetivo destacado (mínimo COMPRA, máximo VENTA), incertidumbre, fundamentos, invalidación y estado. No reducir salida a un extremo aislado ni suprimir puntos relevantes del recorrido. No inventar alternativas ni tiempos; no confundir escenarios con estrategias ni combinar extremos incompatibles. Nivel 3 decide, nivel 1 aporta técnicas, nivel 4 coordina. V1 intradiaria; multihorizonte opcional condicionado. Persistir y calibrar por escenario y corte. Minuta 02 resuelta funcionalmente; contrato técnico definitivo y pruebas pendientes. Prevalece sobre formulaciones históricas incompatibles. No cambia operación actual ni minutas 03–05.

## I-038 · Minuta 03 cerrada — coexistencia de compras y ventas

Aprobado explícitamente por Roberto el 19/12/2026. Los objetivos de compra y venta de un mismo instrumento son independientes. Cada lote conserva cantidad, costo efectivo, fecha, historial, objetivo y seguimiento propios; la estrategia es global según I-039. El barrido de ventas precede al de compras, pero no exige que las ventas se ejecuten antes de emitir compras. La estrategia determina la conveniencia de cada operación; la existencia de una orden opuesta no constituye por sí sola motivo de bloqueo ni cancelación. Se permite coexistencia de órdenes activas si IOL lo admite y se cumplen los controles comunes de saldo efectivo, reservas, costos, concentración, cantidad máxima configurable y riesgo. Las ventas pendientes no liberan saldo ni exposición hasta confirmación y disponibilidad efectiva; las compras pendientes cuentan para exposición. No vender unidades ya comprometidas ni contabilizar compras pendientes como tenencias. Mantener un objetivo activo de compra por instrumento/cuenta y ventas sobre cantidades disjuntas según reglas vigentes.

Ejemplo ficticio: lote A existente con venta límite a 5200; compra de lote B a 4800. Si B se ejecuta primero, ambos lotes coexisten hasta que A se venda; la venta se atribuye al lote A internamente, no al costo promedio. Si A se ejecuta primero, B conserva su objetivo sujeto a reevaluación y controles. Si alguna orden vence, se rechaza o se ejecuta parcialmente, reconciliar estado real y reevaluar sin alterar el historial ni duplicar órdenes. No cruzar órdenes propias ni eludir restricciones del intermediario o mercado.

Pendiente técnico: verificar contrato de API IOL y comportamiento efectivo para órdenes opuestas simultáneas, reservas, estados, ejecuciones parciales y cancelaciones. Consulta de solo lectura del 19/12/2026 al historial del 10–19/12 confirmó acceso y estados de órdenes terminadas y vencidas, pero no evidenció coexistencia de órdenes opuestas. No se validaron ni emitieron órdenes para probarlo. No guardar datos privados de cuenta en el repositorio. Si IOL permite coexistencia, mantener ambas órdenes cuando sean admisibles; si no, conservar ambos objetivos internos y diferir la emisión incompatible, reevaluando en cada barrido. El mecanismo exacto de arbitraje y recuperación queda para desarrollo; no cancelar automáticamente una orden válida ni forzar operaciones. La prueba real deberá realizarse bajo autorización operativa correspondiente, sin crear operaciones artificiales solo para probar. Criterios de aceptación futuros: compra primero, venta primero, vencimiento, rechazo, ejecución parcial, reservas insuficientes, concentración excedida, restricción de IOL y reconciliación sin duplicados. Esta decisión supera propuestas anteriores de bloqueo general por instrumento; no cambia reglas de estrategias ni minutas 04–05. Cierre funcional, no certificación técnica ni autorización de operar ahora.


## I-039 · Minuta 04 cerrada — estrategia global

Aprobada por Roberto el 19/12/2026. Fuente normativa: [contrato funcional de estrategia global](estrategia_global.md). Una única estrategia activa y versionada para toda la aplicación, historial de vigencias, cambios entre ciclos completos. Todos los lotes se evalúan bajo la nueva estrategia sin migración ni modificación retroactiva. Atribuir órdenes inmediatas o programadas al instante de decisión de Broker, no a ejecución externa IOL; vincular decisiones, órdenes y ejecuciones. Reevaluar pendientes sin cancelación automática. Calibración individual y acumulada independiente, incluso con nuevos autores, sin efectos operativos ni información futura. Preservar evidencia y versiones. Supera referencias a estrategia por empresa o lote, incluida I-038 en ese aspecto exclusivamente. Minuta 04 cerrada funcionalmente; detalles técnicos y pruebas pendientes. Minuta 05 resuelta posteriormente en I-040.
