# Nivel 5 · Orquestador de la jornada

> **Decisión 230 (28/12/2026):** el barrido, que era el nivel 4, pasa a ser el 5. El 4 es ahora el [cuidado del dinero](capa_cuidado_dinero.md): recibe lo que pide el nivel 3, lo aprueba o lo retiene y envía la orden. Donde esta ficha dice que el nivel 3 opera con el intermediario, corresponde al 4. El diagrama conserva el nombre anterior.

**I-041.** Vincular cada corte y su resultado con el [log central y las alertas de la última revisión](log_central.md).

> **I-040 · Minuta 05 cerrada.** Aplicar la [política de información incompleta](informacion_incompleta.md) para fallas críticas, confirmación inicial, continuidad parcial y registro de incidencias. Prevalece sobre pautas anteriores incompatibles.

> **Vigencia I-039:** [contrato de estrategia global](estrategia_global.md). Una estrategia operativa para toda la aplicación; ninguna asignación por empresa o lote. Las referencias históricas incompatibles quedan superadas.

> **Vigencia I-038:** la coexistencia de objetivos de compra y venta está aprobada; la emisión simultánea depende de IOL y controles comunes. Ver decisión I-038 al final.

> **Vigencia I-037:** consultar el [contrato funcional del nivel 2](contrato_nivel_2.md) para la salida temporal y escenarios. Las formulaciones históricas incompatibles quedan superadas.

I-031 actualizada por I-032 · 2026-12-19 · Diseño funcional V1. [Mapa](../ideas.md) · [Controles](controles.md) · [Contrato I-030](motor_decisiones_detalle.md) · [Draw.io editable, dos páginas](../diagramas/nivel_4.drawio)

El programa principal inicia la agenda. El nivel 5 recorre empresas, controla los tiempos y coordina el trabajo. El nivel 3 decide por lote y concentra la interacción operativa con IOL. El grafo y el normalizador son servicios compartidos. En V1 un solo proceso atiende las tareas en secuencia. La concurrencia entre empresas se reserva para V2.

## I-050 · Autonomía y pausa global

Definición del titular del 19/12/2026 · [Tarea #11](https://github.com/robertosl77/broker/issues/11) · [Decisiones](../decisiones.md)

Después de la primera habilitación, el motor administra la jornada sin inicio de sesión diario, navegador abierto, consulta de ADI o REA ni confirmación rutinaria por operación. El usuario configura la aplicación y puede pausarla o reanudarla en forma global. La autonomía se limita al modo habilitado, los instrumentos en seguimiento, la estrategia vigente y los controles comunes. No habilita por sí sola el modo real.

### Qué debe ocurrir sin intervención

| Situación | Respuesta del sistema |
| --- | --- |
| Sábado, feriado u otra fecha sin rueda habilitada | Mantener investigación del grafo: histórico a cualquier hora y novedades dentro del horario diario configurado (decisión 96). No lanzar barridos operativos ni órdenes. Mostrar el último corte con su fecha real y la próxima sesión conocida. No generar una jornada ficticia con importes en cero. |
| Próxima jornada hábil | Resolver la primera apertura efectiva. Usar el grafo persistente, actualizado independientemente del calendario de mercado (decisión 96); verificar cobertura I-040. No reconstruirlo desde cero cada lunes. |
| Inicio de rueda | Conciliar cuenta, tenencias, movimientos, órdenes y reservas con IOL. Verificar cobertura, estrategia y restricciones. Iniciar los ciclos automáticamente en las ventanas válidas de cada instrumento. Un lunes feriado no habilita operaciones. |
| Rueda en curso | Revisar pendientes y ventas antes de compras. Comprar únicamente con saldo utilizable confirmado por IOL, descontando costos y reservas aún no reflejadas, sin duplicar descuentos. Comprobar exposición y demás límites antes de enviar. |
| Saldo insuficiente | Omitir las compras sin fondos. Mantener seguimiento, ventas y conciliación. Volver a evaluar en el próximo ciclo con saldo confirmado. Una venta pendiente no financia compras. Una falla de consulta a IOL se rige por I-040. |
| Fin de rueda | Cerrar la ventana operativa, conciliar, conservar los cortes y preparar informes y calibración según disponibilidad. Programar la siguiente sesión sin pedir que el usuario vuelva a iniciar el motor. |

### Estado global y efectos de los controles

Separar la habilitación persistente del motor (activo o pausado por el usuario), la fase del calendario y los bloqueos técnicos. Un mercado cerrado no equivale a una pausa manual. El paso del tiempo libera la espera por calendario, nunca la pausa del usuario. El reposo fuera de la agenda (decisión 270) tampoco es una pausa: empieza y termina solo.

- **Pausar Broker.** Aplicar a todas las empresas, lotes, estrategias e intenciones. Detener el trabajo operativo pendiente de emisión y bloquear nuevas altas, modificaciones, reemplazos y cancelaciones automáticas. El nivel 3 debe comprobar la pausa en el punto de envío, incluso si el análisis comenzó antes. Confirmar el cambio en la interfaz solo cuando el motor lo haya registrado. Mantener consultas, registro de incidencias y conciliación de solo lectura.
- **Órdenes en tránsito o activas.** Como criterio conservador, la pausa no solicita cancelaciones a IOL. Una orden ya enviada puede ejecutarse durante la pausa. Mostrar el aviso y las órdenes afectadas, conservar sus reservas y registrar ejecuciones confirmadas. Un envío de resultado incierto se concilia sin repetirlo. Una instrucción programada que aún permanece en Broker no se envía durante la pausa.
- **Reanudar Broker.** Quitar únicamente la pausa manual. Actualizar datos, verificar calendario, conciliar con IOL y aplicar los controles de vigencia y riesgo antes de iniciar un ciclo nuevo. No despachar órdenes atrasadas. Fuera de rueda, esperar la próxima ventana sin otra intervención.
- **Reinicio.** Recuperar el último estado persistido. Si estaba pausado, seguir pausado aunque cambie la jornada. Si estaba activo, recuperar la agenda sin abrir la interfaz. Evitar instancias duplicadas y omitir cortes vencidos. Si se desconoce el estado, bloquear envíos hasta recuperarlo.

### Excepciones y trazabilidad

Se mantiene [I-040](informacion_incompleta.md). En una jornada normal no se solicita confirmación de arranque. Si falta la cobertura de noticias del día anterior, el sistema sigue intentando recuperarla y avisa. Mientras persista la brecha se requiere la confirmación excepcional acordada para operar con información incompleta. Si se recupera, revalidar automáticamente. Una falla crítica de IOL u Ollama interrumpe el ciclo. Ninguna confirmación ni recuperación técnica levanta una pausa manual.

Registrar en el [log central](log_central.md) cada cambio de estado, origen, fecha y hora, ciclo afectado, motivo, operaciones en tránsito y resultado de la conciliación. La consulta de una jornada anterior abre la evidencia guardada sin activar el motor.

### Pruebas de aceptación para la implementación

1. Cerrar el navegador el viernes. Consultar el viernes desde el sábado sin generar operaciones. Verificar que el motor inicia la preparación del siguiente día hábil aunque nadie abra la web. Repetir con lunes feriado.
2. Simular saldo cero y una venta pendiente. Verificar continuidad del seguimiento y ausencia de compras hasta que IOL confirme disponibilidad.
3. Pausar entre la decisión y el envío. Verificar que ninguna empresa emita una orden nueva. Reiniciar el equipo y cruzar una apertura sin perder la pausa.
4. Simular una ejecución parcial externa durante la pausa. Conciliar una sola vez, conservar el remanente y mostrar el aviso. Reanudar sin repetir la orden.
5. Reanudar fuera de horario y comprobar el inicio en la próxima ventana. Repetir con bloqueo crítico y con cobertura faltante para verificar que reanudar no elude I-040.

## 1. Jornada y reloj

![Flujo temporal de la jornada](../diagramas/jornada.svg)

La agenda de la aplicación reemplaza la pauta tentativa de I-013 para el barrido. La planilla conserva su propio horario. El historial debe estar disponible fuera de rueda. Solo se evalúan nuevas operaciones durante las ventanas habilitadas.

| Parámetro configurable | Criterio inicial de diseño |
| --- | --- |
| Zona, calendario, apertura y cierre por mercado y clase de instrumento | Resolver por fecha, feriados, sesiones reducidas, interrupciones y restricciones del instrumento. Las horas configuradas solo pueden acotar la ventana válida. |
| Inicio y fin globales | Mínimo de aperturas y máximo de cierres efectivos de los instrumentos habilitados. Sin sesión válida, solo tareas fuera de rueda. |
| Barrido de precios | 10 minutos de inicio a inicio. Comparar con 15. Configurar aparte duración de barras, ventanas de indicadores y antigüedad tolerada de cotización. |
| Noticias | Todos los días, histórico primero; incremental cada 60 minutos (configurable), solo dentro del rango diario Desde/Hasta (decisiones 96 y 98), sin relación con la apertura. En Simulación se usa el reloj virtual; en Real, el efectivo. Los cortes de cobertura y fechas de noticias son reales. |
| Calibración | Diaria tras cierre y disponibilidad de datos. Se admiten pasadas adicionales para horizontes ya vencidos. |
| Alertas y tablero | Frecuencia independiente del cálculo. Registrar cada corte, avisar de incidentes críticos al detectarlos. Interfaz a definir con infraestructura. |

Las frecuencias iniciales están acordadas y son configurables. Validar calendarios, disponibilidad y horarios con las fuentes antes de operar. Ejemplo ficticio con ventanas 10:30–16:30 y 11:00–17:00. El grafo tiene su propio horario diario (inicial 09:30–18:00 ART); solo se actualiza si corresponde por cobertura y frecuencia. A las 10:30 entra solo la primera empresa. A las 11:00 pueden entrar ambas. A las 16:30 cesan las nuevas órdenes de la primera. A las 17:00 se concilia el cierre de la segunda. La hora de apertura no garantiza cotización.

Programar los cierres aunque no coincidan con un intervalo. Si el barrido excede el intervalo, registrar demora y omitir cortes superpuestos. Retomar con datos vigentes sin reproducir órdenes atrasadas. Verificar la ventana nuevamente antes de enviar. Si coincide una actualización del grafo con un corte, priorizar conciliación y vencimientos, luego noticias y después análisis. Conservar una versión del grafo por corte y registrar su fecha efectiva. Si aparece una corrección material, invalidar el análisis afectado y recalcular antes de operar.

## 2. Seguimiento y dos barridos secuenciales

I-032 sustituye la tercera etapa de I-031. En V1 Roberto busca nuevas oportunidades en el chat. La aplicación solo analiza para compra instrumentos incorporados al seguimiento. El alta es un evento independiente del barrido.

| Evento | Comportamiento |
| --- | --- |
| Alta manual por nombre | Resolver contra el catálogo de instrumentos habilitados. Mostrar la especie y mercado identificados. Si hay varias coincidencias (por ejemplo acción y CEDEAR), pedir elegir. Si no hay coincidencia, informar y permitir corregir. Sin identificación inequívoca no se activa el seguimiento. |
| Compra externa confirmada en IOL | Al conciliar, descartar que sea una orden propia pendiente de vinculación. Registrar la ejecución externa y su lote según I-028, y usar el mismo procedimiento de alta. Si solo se observa una diferencia sin explicar, registrar el instrumento para seguimiento y mantener el bloqueo de I-030 hasta aclararla. |
| Instrumento ya registrado | Reutilizar la entrada por cuenta, mercado e instrumento. Una nueva compra conserva su propio lote. Repetir la conciliación no duplica lotes ni altas. |
| Venta total confirmada | Pasar a saldo de títulos cero y conservar seguimiento e historial. Una orden pendiente no equivale a venta. |

El seguimiento y la tenencia son independientes. Con cero acciones se evalúa compra. Con tenencia se evalúan ventas por lote y también posibles compras adicionales. El alta habilita análisis desde el próximo barrido de compras disponible, sin crear una orden. Se conserva como propuesta de I-031 diferir la recompra tras venta total hasta el siguiente corte. No se exige una caída de precio para volver a analizar ni se promedian lotes.

### Secuencia de cada corte

1. Recuperar el estado persistido y conciliar cuenta, saldo utilizable, tenencias, reservas, ejecuciones y pendientes de IOL. Al reiniciar resolver intentos inciertos antes de nuevos envíos. SEGUIMIENTO de I-030 sirve para revisar órdenes sin duplicarlas. Un fallo de consulta no demuestra cancelación. Confirmar estados, cantidades y parciales con pruebas de la API. Aplicar bloqueos de I-030.
2. **Ventas.** Recorrer instrumentos con tenencias y evaluar sus lotes. Tras vender parcialmente, conservar el saldo del lote. Tras la última ejecución confirmada que deja la posición en cero, mantener la empresa en seguimiento con su historial. Una orden pendiente no cambia la tenencia por sí misma.
3. **Compras.** Actualizar saldo confirmado y descontar compromisos una sola vez. Evaluar candidatas habilitadas, incluidas posiciones existentes cuando corresponda. Si no alcanza para una empresa, pasar a otra asequible. Agotado el saldo, terminar solo esta fase. Mantener el límite configurable inicial de una acción por operación y los controles de I-030.
4. Consolidar decisiones, esperas, pendientes, rechazos, ajustes e incidencias. Guardar progreso por barrido, fase e instrumento. Respetar los bloqueos recibidos. Volver a la agenda.

El seguimiento de órdenes se mantiene incluso sin saldo para compras. El alta por nombre y la conciliación reemplazan la exploración automática de mercado.

## 3. ADI por empresa

El ADI se invoca desde el nivel 5 o por pedido individual. La llamada baja de 3 a 2 a 1 y el resultado sube de 1 a 2 a 3. El nivel 3 solicita la proyección al 2, que coordina las técnicas del 1. Se reutilizan datos y resultados compatibles. Para un ADI individual se omite el recorrido del resto de la cartera. El REA consolida los ADI del corte. Ver [contrato de consulta](motor_decisiones_detalle.md#consulta-individual-i-032).

El análisis es común a ambas intenciones. Separamos las decisiones y los controles propios de cada fase.

![Flujo por instrumento y corte](../diagramas/empresa.svg)

- **Datos al corte.** No usar información posterior. Si falta una cotización vigente, registrar el motivo, pasar a la siguiente empresa y volver a intentar en el próximo corte. Mantener la conciliación de pendientes. Sin calendario confiable, impedir nuevas órdenes afectadas.
- **Noticias.** El [grafo](noticias.md) persiste entre jornadas. Recuperar novedades desde el último éxito, deduplicar, fechar fuentes y relaciones y extraer el subgrafo por empresa. No consultar Gemini por cada lote. Si falla la actualización, registrar antigüedad y usar la última versión solo dentro de tolerancia. Si falta un insumo obligatorio, diferir la decisión.
- **Curva anual.** Si está habilitada, en la primera consulta por instrumento y rueda obtener los doce meses de IOL. Verificar ajustes previos y eventos corporativos efectivos conocidos al corte. Conservar serie original, normalizada, factores y versión. Reutilizar durante la rueda. Invalidar al cambiar un factor relevante o corregirse la serie. Una noticia común no obliga a recalcular todo. Ante ajuste incierto, excluir la serie y diferir si resulta indispensable. La normalización de precios no modifica las cantidades de lotes por eventos corporativos, tarea de V2.
- **Niveles 1 y 2.** Compartir insumos compatibles. Python calcula técnicas y el proyector combina resultados con noticias, curva intradiaria e histórico habilitado. Pedir mínimo y máximo probables del tramo que queda hasta el cierre, hora de emisión, horizonte y fundamento. Conservar proyección principal y horizontes opcionales por separado. Si solo hay un extremo válido, no inventar el otro.
- **Nivel 3.** Para compra considerar el mínimo probable y para venta el máximo probable. Son referencias. El límite concreto depende de costos, liquidez, riesgo, delta y factibilidad. Se puede esperar. Reutilizar una proyección para ambas intenciones solo si cubre ambas con idéntico contexto. Guardar decisiones y solicitudes separadas. Si cambia el contexto, recalcular.
- **IOL.** Confirmar antes de imputar. Cancelar y reemplazar solo por remanente conciliado y dentro de la vigencia original. Si el estado es incierto, bloquear recursos y conciliar sin reenvío. Al cerrar la ventana revisar vencimientos y remanentes. No dar por vencida una orden sin evidencia ni forzar venta de lotes.

## 4. Frecuencia, informe y calibración

Murphy, *Technical Analysis of the Financial Markets*, capítulo 16, figuras 16.1 y 16.2, ilustra barras de 5 y 10 minutos. Elder, *Trading for a Living*, apartado sobre marcos temporales previo a la sección 43, combina una lectura de 10 minutos con contexto horario. Esos ejemplos orientan el análisis en varias escalas. La cadencia del programa es una elección de diseño.

Comparar en simulación barridos de 10 y 15 minutos sobre iguales instrumentos, ruedas, costos y datos disponibles a cada instante. Mantener fijas las barras y técnicas para aislar la frecuencia. Medir error de extremos, demora, señales repetidas, oportunidades omitidas, duración del barrido, cortes saltados y resultado neto simulado. Usar ruedas posteriores para validar antes de cambiar parámetros.

El [ADI](ADI.md) conserva el detalle por empresa. El [REA](REA.md) resume el corte y consolida la jornada. El futuro tablero permitirá abrir desde el REA el gráfico intradiario de cada empresa, con hora local en el eje horizontal y precio en el vertical. Superponer propuestas de compra y venta en hora y precio propuestos, ejecuciones parciales o totales en hora y precio reales, y estados de rechazo, cancelación o espera. Distinguir con símbolos y texto. Vincular motivo, lote, cantidad, orden y decisión. Mostrar mínimos, máximos, cierre y faltantes. Separar simulación y realidad.

Después de cada cierre, consultar pendientes cuyo horizonte terminó. Medir extremos desde la emisión hasta el vencimiento, excluyendo picos anteriores a la propuesta. Comparar objetivo, ejecución y resultado neto por separado. No inferir ejecución de un precio tocado. Si faltan datos recuperables, conservar pendiente y reintentar. No duplicar calibraciones en pasadas repetidas. Aplicar I-027. Las proyecciones futuras siguen pendientes aunque cierre la jornada.

## 5. Comprobaciones para la implementación

Probar con datos ficticios dos ventanas desfasadas, feriado, sesión abreviada, precio tardío, falta de saldo, venta parcial y total, cambio de factor anual, fallo del grafo, reinicio tras envío incierto, demora superior al intervalo y doble calibración. Probar además alta ambigua, alta repetida, compra externa con conciliación repetida, compra adicional con tenencia, permanencia tras venta total y ADI individual sin órdenes ni barrido general. Verificar orden de fases, aislamiento, una sola normalización por versión válida, conservación de seguimiento y ausencia de órdenes duplicadas. Validar el rendimiento secuencial antes de considerar hilos en V2.

## I-037 · Minuta 02 — normalización de proyección temporal

La definición funcional ya existente queda consolidada en [contrato vigente del nivel 2](contrato_nivel_2.md). Por intención y horizonte devolver escenario principal y alternativas sustentadas con recorrido cronológico, precios/rangos y tiempos estimados, objetivo destacado (mínimo COMPRA, máximo VENTA), incertidumbre, fundamentos, invalidación y estado. No reducir salida a un extremo aislado ni suprimir puntos relevantes del recorrido. No inventar alternativas ni tiempos; no confundir escenarios con estrategias ni combinar extremos incompatibles. Nivel 3 decide, nivel 1 aporta técnicas, nivel 5 coordina. V1 intradiaria; multihorizonte opcional condicionado. Persistir y calibrar por escenario y corte. Minuta 02 resuelta funcionalmente; contrato técnico definitivo y pruebas pendientes. Prevalece sobre formulaciones históricas incompatibles. No cambia operación actual ni minutas 03–05.

## I-038 · Minuta 03 cerrada — coexistencia de compras y ventas

Aprobado explícitamente por Roberto el 19/12/2026. Los objetivos de compra y venta de un mismo instrumento son independientes. Cada lote conserva cantidad, costo efectivo, fecha, historial, objetivo y seguimiento propios; la estrategia es global según I-039. El barrido de ventas precede al de compras, pero no exige que las ventas se ejecuten antes de emitir compras. La estrategia determina la conveniencia de cada operación; la existencia de una orden opuesta no constituye por sí sola motivo de bloqueo ni cancelación. Se permite coexistencia de órdenes activas si IOL lo admite y se cumplen los controles comunes de saldo efectivo, reservas, costos, concentración, cantidad máxima configurable y riesgo. Las ventas pendientes no liberan saldo ni exposición hasta confirmación y disponibilidad efectiva; las compras pendientes cuentan para exposición. No vender unidades ya comprometidas ni contabilizar compras pendientes como tenencias. Mantener un objetivo activo de compra por instrumento/cuenta y ventas sobre cantidades disjuntas según reglas vigentes.

Ejemplo ficticio: lote A existente con venta límite a 5200; compra de lote B a 4800. Si B se ejecuta primero, ambos lotes coexisten hasta que A se venda; la venta se atribuye al lote A internamente, no al costo promedio. Si A se ejecuta primero, B conserva su objetivo sujeto a reevaluación y controles. Si alguna orden vence, se rechaza o se ejecuta parcialmente, reconciliar estado real y reevaluar sin alterar el historial ni duplicar órdenes. No cruzar órdenes propias ni eludir restricciones del intermediario o mercado.

Pendiente técnico: verificar contrato de API IOL y comportamiento efectivo para órdenes opuestas simultáneas, reservas, estados, ejecuciones parciales y cancelaciones. Consulta de solo lectura del 19/12/2026 al historial del 10–19/12 confirmó acceso y estados de órdenes terminadas y vencidas, pero no evidenció coexistencia de órdenes opuestas. No se validaron ni emitieron órdenes para probarlo. No guardar datos privados de cuenta en el repositorio. Si IOL permite coexistencia, mantener ambas órdenes cuando sean admisibles; si no, conservar ambos objetivos internos y diferir la emisión incompatible, reevaluando en cada barrido. El mecanismo exacto de arbitraje y recuperación queda para desarrollo; no cancelar automáticamente una orden válida ni forzar operaciones. La prueba real deberá realizarse bajo autorización operativa correspondiente, sin crear operaciones artificiales solo para probar. Criterios de aceptación futuros: compra primero, venta primero, vencimiento, rechazo, ejecución parcial, reservas insuficientes, concentración excedida, restricción de IOL y reconciliación sin duplicados. Esta decisión supera propuestas anteriores de bloqueo general por instrumento; no cambia reglas de estrategias ni minutas 04–05. Cierre funcional, no certificación técnica ni autorización de operar ahora.


## I-039 · Minuta 04 cerrada — estrategia global

Aprobada por Roberto el 19/12/2026. Fuente normativa: [contrato funcional de estrategia global](estrategia_global.md). Una única estrategia activa y versionada para toda la aplicación, historial de vigencias, cambios entre ciclos completos. Todos los lotes se evalúan bajo la nueva estrategia sin migración ni modificación retroactiva. Atribuir órdenes inmediatas o programadas al instante de decisión de Broker, no a ejecución externa IOL; vincular decisiones, órdenes y ejecuciones. Reevaluar pendientes sin cancelación automática. Calibración individual y acumulada independiente, incluso con nuevos autores, sin efectos operativos ni información futura. Preservar evidencia y versiones. Supera referencias a estrategia por empresa o lote, incluida I-038 en ese aspecto exclusivamente. Minuta 04 cerrada funcionalmente; detalles técnicos y pruebas pendientes. Minuta 05 resuelta posteriormente en I-040.

## I-051 · [Acceso privado con Google](acceso.md)

El motor conserva su agenda o pausa aunque se cierre o expire la sesión web. Iniciar sesión no genera un corte ni habilita la operatoria. Las órdenes de pausa y reanudación desde el panel requieren autorización del servidor.

## I-059 · Reloj virtual separado de la operación real

Se incorpora un ambiente de prueba persistente por cuenta con fecha y hora ficticias y ritmo real 1:1, sin depender del calendario efectivo. La selección de horas de la simulación no cambia la agenda de producción. Los eventos horizontales de prueba reflejan fases transversales y cortes de diez minutos; no ejecutan Gemini, proyección, estrategia ni órdenes. Ver [manual](../manuales/simulacion.md). Los horarios de IOL real siguen pendientes de validación.

## I-078 · Gestión entre cortes

27/12/2026. Standby; no implementado. La decisión 215 se integró a version-1 vía PR #115: selección de recepción Online, 1, 5 o 10 min. Esto no acelera por sí solo el intermediario: la ejecución simulada sigue a resolución de barras de 5 min. Propuesta: vigilar en un flujo independiente las órdenes ya autorizadas (gatillo, stops según autor, mercado abierto, reservas, cancelaciones y ejecuciones) con eventos o la cadencia de datos configurada, sin reevaluar los motores completos. No implica enviar órdenes reales a IOL. Preservar reglas, orden temporal, no duplicar ejecuciones, y explicitar ausencia de eventos/datos. Replay solo con la resolución genuina registrada; no inventar precios, volumen ni trayectoria dentro de una barra. Pendiente confirmar diseño y pruebas antes de implementar.

## I-079 · Ritmo operativo y resumen visual

27/12/2026. En debate; no implementar. El titular propuso cortes de 1 o 2 min, pero manteniendo marcas de gráfico agrupadas en 10 min. Separar cuatro relojes: recepción de datos, vigilancia de órdenes, análisis/decisiones y presentación. Conservar todas las decisiones/operaciones con hora real y acceso al detalle; resumir visualmente los cortes y no ocultar ejecuciones. Conservar los marcos de las técnicas (10/60 min de Elder) y sus barras cerradas, sin generar señal por una barra parcial no autorizada. Medir duración completa N1–N3 y gestión en 20 empresas, no extrapolar sin prueba la medición mecánica histórica de 0,5 s (decisión 148). No bajar frecuencia de IA ni asumir que una serie histórica de 5 min soporta simulación de 1 min. Definir configuración y comportamiento si un corte no termina antes del siguiente.

**Precisión del debate (titular, 27/12/2026):** la frecuencia de operaciones bursátiles no podrá ser menor que el mínimo recomendable para los motores de interpretación elegidos; ese mínimo dependerá del número de empresas, del ciclo completo medido, de los motores N2/N3 y del margen necesario para no solapar trabajos. Mostrar ambos valores (configurado y mínimo/efectivo), validar en servidor y reevaluar al cambiar motor, lista de empresas o rendimiento. El detalle de presentación de cortes puede ser cada 10 min aun con decisiones a 1/2 min: conservar marcas temporales reales de órdenes/fills y detalles de todas las decisiones. La vigilancia de órdenes ya creadas puede seguir automáticamente la cadencia de datos disponible sin invocar un nuevo análisis bursátil. Ejemplo ficticio: una compra condicionada a superar un precio podrá activarse al recibir el dato permitido y no al próximo corte, con los controles de liquidez, reservas, antigüedad y demás reglas vigentes. Si los datos históricos solo tienen barras de 5 min, no simular decisiones o fills a 1 min con precios inexistentes. Estas precisiones se mantienen en standby, sin programar.

**Criterio aclarado por el titular:** la recepción de datos precede a la vigilancia y al análisis. Los intervalos operativos no pueden ser menores que la cadencia de datos disponible; con Online no existe un intervalo fijo de captura, pero deben haber novedades válidas. La vigilancia de órdenes sigue los datos automáticamente y puede correr en paralelo con el análisis bursátil, sin reanalizar precios repetidos ni solapar ciclos completos de decisión. La frecuencia mínima efectiva de análisis es el mayor entre la resolución/cadencia de datos disponible y el mínimo recomendable del motor (considerando empresas y duración medida). El resumen visual sigue independiente. Resolver sincronización de estado, saldo, reservas, cancelaciones y versiones de órdenes con exclusión transaccional o cola serializada, para que ambos hilos no dupliquen ni actúen sobre lotes modificados. No iniciar desarrollo todavía.

**Autorización de desarrollo (27/12/2026; [#116](https://github.com/robertosl77/broker/issues/116), [#118](https://github.com/robertosl77/broker/issues/118)).** Primera fase en `debate-ritmo-y-riesgo`: vigilancia de órdenes simuladas y stops con barras cerradas de cinco minutos, excluida de la llamada al motor, serializada con el análisis y limitada al próximo corte pendiente; marca persistente para no repetir. La frecuencia de operación solicitada se eleva al mínimo de datos y motor (estimaciones actuales, margen 25 %, cantidad máxima configurada). El agrupamiento gráfico tiene su propio parámetro; cada análisis sigue accesible. Pendiente medición completa y extensión genuina a 1–2 minutos/eventos, incluyendo reproducción histórica verificable. No dar esa extensión por implementada.

**Extensión a 1 y 2 minutos (29/12/2026, decisión 261).** Implementada con precios reales. La frecuencia la trae cada estrategia (`configuracion.frecuencias`) y se impone al elegir el autor; desde la decisión 265 la traen todos y Parámetros muestra la que rige. Las barras de las técnicas no cambian. Las simulaciones siguen cada 5 minutos o más, porque sus precios vienen así.

## Revisión de reposo por día sin rueda (31/12/2026)
Consulta del titular tras probar la primera entrega del grafo empresarial: [decisión 270](../decisiones.md) y 241. Validación en `version-1`: desde las 10:45, si existe conexión IOL con estado correcto y ninguna cotización guardada del día, `reposo.feriado` entra en reposo (excepto tareas pendientes, simulaciones o pedidos explícitos). El parámetro de espera tras apertura del Nivel 4 es diferente; los 15 minutos sin rueda son internos (`SIN_RUEDA`). Mientras la consulta de precios está en horario (`mercado.en_horario`, 10:30–18:00 y 60 s de tolerancia), `jornada.mirar_mercado` vuelve a consultar cada 900 s al detectar feriado. Si llegan precios, vuelve a trabajar. Si IOL no responde correctamente no se presume feriado. **Discrepancia pendiente de aclarar:** 270(i) documenta reconsultas hasta 18:30, pero el hilo de precios limita la consulta a su horario hasta 18:00 más tolerancia; 18:30 es el límite general del reposo. No se modifica comportamiento sin aprobación.

**Aclaración del titular (31/12/2026):** los 15 minutos para detectar ausencia de rueda no deben quedar hardcodeados; deben pertenecer a Parámetros → Ritmo y ejecución. No confundir con `nivel4.cierre_sin_operaciones_min`, que controla la inactividad tras iniciarse una rueda, ni con `nivel4.espera_apertura_min`, que retrasa las decisiones. Propuesta a confirmar antes de implementar: dos parámetros generales del sistema (espera de la primera cotización desde la apertura y frecuencia de consulta en reposo, ambos inicialmente 15 min), manteniendo el parámetro de cierre anticipado separado. Usar la misma configuración en la decisión de reposo, el hilo IOL y todos los estados de pantalla; no considerar feriado una falla de comunicación. Pendiente autorización de desarrollo.

**Aprobación de Roberto (31/12/2026, [#140](https://github.com/robertosl77/broker/issues/140), decisión 287):** implementar los tres controles juntos, con ayuda visual como el resto de Ritmo y ejecución. Espera inicial y reconsulta son parámetros globales, valores iniciales 15 min; cierre anticipado existente conserva el suyo. Se aclaró que 18:30 es margen de actividad de agenda, no ampliación de la ventana de precios IOL (18:00 + 60 s). La condición de reposo sigue distinguiendo una conexión fallida de una respuesta sin precios. Ver [manual del nivel 5](../manuales/nivel5.md#ritmo-y-ejecución-i-078--i-079-116--118).
