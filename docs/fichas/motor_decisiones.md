# Motor de decisiones de inversión

> **I-040 · Minuta 05 cerrada.** Aplicar la [política de información incompleta](informacion_incompleta.md) para fallas críticas, confirmación inicial, continuidad parcial y registro de incidencias. Prevalece sobre pautas anteriores incompatibles.

> **Vigencia I-039:** [contrato de estrategia global](estrategia_global.md). Una estrategia operativa para toda la aplicación; ninguna asignación por empresa o lote. Las referencias históricas incompatibles quedan superadas.

> **Vigencia I-038:** la coexistencia de objetivos de compra y venta está aprobada; la emisión simultánea depende de IOL y controles comunes. Ver decisión I-038 al final.

> **Vigencia I-037:** consultar el [contrato funcional del nivel 2](contrato_nivel_2.md) para la salida temporal y escenarios. Las formulaciones históricas incompatibles quedan superadas.

[Mapa de ideas](../ideas.md) · [ADI](ADI.md) · [Proyección](proyeccion.md) · [Estrategias](estrategias.md) · [Calibración](calibracion.md)

## I-014 · 2026-12-19 · Estudio abierto, crucial

No cerrar todavía el diseño del nivel tres. Separar conceptualmente la proyección de precios de la decisión de inversión, pero estudiar a fondo sus contratos, responsabilidades y diseño interno antes de cerrar arquitectura. Nombres propuestos: proyector_precio.py (nivel dos) y motor_decisiones.py (antes evaluador_operacion.py, nivel tres).

## Flujo y acceso a datos

El nivel cuatro recibe empresas e intención de venta o compra, obtiene intradiaria y último precio de IOL, solicita al componente de históricos la curva normalizada si es la primera consulta de la rueda y reutiliza la persistida después. El grafo de noticias ya está disponible con cobertura conocida. Prepara la entrada del nivel dos, que funciona como caja negra con salida JSON. El nivel cuatro coordina la proyección del nivel dos y el motor del nivel tres; el detalle de invocaciones queda pendiente. Evitar conexiones y consultas duplicadas a IOL: compartir una capa lógica de acceso y entregar los datos de mercado, cuenta, lotes, costos y demás información necesaria al consumidor; definir quién obtiene cada dato y cuándo.

El nivel dos debe persistir evidencia de entradas, técnicas ejecutadas, resultados, estrategia (Murphy, Roberto–ChatGPT u otras), versión, fundamentos, horizonte y corte, para auditoría y calibración.

## Proyecciones y horizontes

Estudiar ampliar el contrato de proyección para distinguir intradiario, corto, mediano y largo plazo, con objetivos, horizonte, incertidumbre, fundamentos y condiciones de invalidación propios. No confundir un precio objetivo futuro con un objetivo alcanzable durante la rueda. El contexto anual no implica por sí solo una proyección anual.

Ejemplo hipotético: rango anual 1000–5000, precio actual 1000–1100, objetivo 4800. Si el objetivo corresponde a otro horizonte, no asumir que una venta programada intradiaria a 4800 es viable, ni vender inmediatamente ignorando el potencial futuro. Evaluar mantener, vender, esperar o compras adicionales según contexto, intención, riesgo y horizonte. No establecer una regla automática a partir de este ejemplo.

## Empresa, instrumento y lotes

Estudiar clasificación de inversiones por horizonte y finalidad, tanto a nivel de empresa/instrumento como por lote, sin imponer un único horizonte a todas las posiciones de una empresa. Una posición de plazo mayor puede quedar excluida de ventas intradiarias ordinarias sin quedar fuera del monitoreo: reevaluar cambios de tendencia, noticias, deterioro de fundamentos, objetivos y oportunidades de compra adicional o negociación de otros lotes.

Ejemplo hipotético: compra de lote A a 2000, caída a 1000 y compra de lote B, posterior subida intradiaria a 3000. Evaluar vender ambos, uno solo o mantenerlos, considerando objetivos independientes, costos, riesgo y potencial restante. Vender B y mantener A es una posibilidad ilustrativa, no una regla. Verificar cómo IOL admite ventas parciales y cómo se imputan lotes y costos contables; distinguir asignación estratégica interna de ejecución real del broker.

## Alcance del motor

Estudiar las cuatro modalidades (compra/venta inmediata/programada) y esperar o mantener, respetando intención recibida y objetivos de cartera. Considerar precio actual, proyecciones por horizonte, costo y cantidad por lote, comisiones, capital disponible, exposición, riesgo, oportunidades alternativas y rendimiento global de cartera, no solo ganancia aislada. Determinar cuándo cambiar el horizonte de una posición y cuándo reactivar su evaluación intradiaria. No confundir recomendación con ejecución de órdenes.

## Pendientes

Estudio funcional y técnico específico antes de cerrar el nivel tres: horizontes y técnicas, criterios de decisión y riesgo, clasificación y transición de lotes, acceso a datos IOL, contratos JSON, persistencia, auditoría y calibración, autoridad para decidir y ejecutar, responsabilidades internas. No se aprueban reglas de inversión nuevas ni implementación; la planilla vigente permanece intacta.

## Jerarquía aprobada I-015

Jerarquía aprobada (I-015): nivel 2, proyector de precios; nivel 3, motor de decisiones (puede contener varios módulos Python especializados); nivel 5, barrido de empresas y coordinación de los niveles inferiores. Grafo de noticias y normalizador histórico permanecen transversales e independientes. El diseño interno del motor, contratos y ejecución de órdenes siguen pendientes.


## I-016 · 2026-12-19 · Arranque intradiario y calibración del motor

Diseñar la arquitectura para horizontes intradiario, corto, mediano y largo plazo, pero habilitar inicialmente solo el intradiario. Los demás quedan deshabilitados; su implementación y activación serán progresivas según evidencia. El primer mes se prioriza aprendizaje y calibración, no rentabilidad inmediata. Se propone simulación sin capital real; la autorización de operaciones reales y criterios de habilitación quedan pendientes.

El motor de nivel 3 necesita estado persistente: conservar proyecciones anteriores, fundamentos, horizonte, vigencia y condiciones de invalidación; distinguir fluctuaciones, correcciones y cambios de tendencia. No sustituir automáticamente un objetivo por la última proyección. Separar objetivo interno de orden IOL: vencimiento o cancelación de una orden no invalida por sí solo el objetivo; reevaluar antes de reenviar y verificar estado y vigencia reales en IOL. Ejemplo: objetivo 4800 a tres días, nueva proyección 1900 minutos después; estudiar si invalida la tesis, no asumirlo. Inspiración en tendencias simultáneas de Murphy, no atribuirle reglas operativas propias del sistema.

Propuesta: Ollama también en nivel 3 para interpretar proyecciones, antecedentes y alternativas, con módulos Python para cálculos de costos, rentabilidad, riesgo, disponibilidad y validaciones deterministas obligatorias antes de cualquier orden. Nivel 2 mantiene su función de proyección. Nivel 3 recibe empresa e intención, coordina datos y proyección; se propone que gestione envío de órdenes a IOL, pendiente de diseño y autorización. Ubicación de la coordinación de históricos por primera consulta aún abierta.

Comparar estrategias (Murphy, Roberto–ChatGPT y futuras) en ambos niveles con entradas equivalentes al mismo corte y registro de resultados. Simular decisiones de estrategias alternativas sin ejecutar órdenes duplicadas. Separar calibración de precisión de proyecciones y calidad de decisiones (rentabilidad neta, costos, riesgo y resultados acumulados). Definir métricas, muestra suficiente, controles y criterios de activación; un acierto aislado no demuestra eficacia. No se aprueban reglas concretas de inversión ni implementación.



## I-017 · Flujo funcional del nivel 3

Entrada: instrumento e intención de compra o venta desde nivel 5.
1. Obtener datos IOL: cotización, intradiaria, cartera, lotes, capital y órdenes pendientes.
2. Preparar subgrafo de noticias disponible e histórico anual normalizado por rueda, reutilizando persistencia.
3. Invocar nivel 2 y recibir JSON de proyección y fundamentos.
4. Recuperar proyecciones anteriores, objetivos vigentes y decisiones previas.
5. Evaluar con módulos Python y Ollama según estrategia, rentabilidad, riesgo y tendencias.
6. Determinar operación inmediata, programada o esperar; precio, cantidad y lotes.
7. Validar restricciones, disponibilidad y estado de órdenes; gestionar envío a IOL únicamente cuando esté autorizada la operación real.
8. Persistir decisiones, fundamentos y resultados para calibración.

Horizonte inicial intradiario. Flujo funcional acordado como base de implementación futura; distribución interna, contratos y ejecución real aún pendientes. Pendientes: estrategias de decisión (crítico y próximo estudio), administración de lotes, capital y riesgo, seguimiento/modificación/cancelación de órdenes, memoria y vigencia de objetivos, calibración, simulación frente a operación real, errores y prevención de duplicados. Estudiar metodologías de Murphy y otros especialistas, distinguiendo reglas documentadas de adaptaciones propias. Traducir posteriormente a reglas, módulos Python e instrucciones Ollama.


## I-018 · 2026-12-19 · Estrategias configurables, operación real y evidencia

Decisión explícita del usuario: operación real desde el inicio, sin etapa de simulación operativa. Sustituye la propuesta de simulación inicial de I-016. No constituye autorización para enviar órdenes ahora; límites, controles y habilitación de ejecución pendientes. Comparación retrospectiva de estrategias durante calibración sí requerida, sin órdenes adicionales.

Registrar toda decisión, incluso esperar/no operar, con motivos, entradas al corte, versiones, configuración, proyecciones, órdenes, estados, ejecuciones y resultados reales. Visualizar al cierre para calibrar nivel 2 y nivel 3 por separado. Reejecutar estrategia alternativa con información disponible al corte original, sin datos futuros; comparar precio proyectado y decisión, distinguiendo resultados contrafactuales de ejecuciones reales.

Idea propuesta por usuario: componente Python generador de estrategias a partir de libros/documentación/metodologías mediante IA. Extraer principios, técnicas, reglas de proyección y decisión, invalidación e instrucciones Ollama; conservar referencias a fuente y distinguir inferencias/adaptaciones propias. Propuesta de nombre generador_estrategias.py. Resultado estructurado (JSON candidato, formato pendiente), revisión y validación antes de habilitar para operación real. No ejecutar código o instrucciones arbitrarias extraídas de documentos.

Propuesta complementaria: administrador_estrategias.py transversal a niveles 2 y 3 para registrar, configurar, versionar, habilitar y seleccionar estrategias, incluyendo Murphy y alternativas. Separar reglas comunes obligatorias de reglas particulares. Definir contrato, incorporación de nuevas estrategias, compatibilidad de técnicas, validación y selección por nivel; no asumir que un libro proporciona reglas completas o inequívocas. Diseño pendiente, sin implementación.

## I-024 · 2026-12-19 · Diseño detallado de decisiones y lotes

Ver [especificación detallada](motor_decisiones_detalle.md). Acuerdos: lotes independientes sin fusión ni promedio entre compras, ventas parciales, cierre confirmado, historial sin borrado físico y conciliación IOL. Ollama decide; Python ajusta cantidades al límite configurable, revalida, veta incumplimientos y ejecuta; registrar todo. Delta neto obligatorio, valor pendiente de contraste con Sheets. Proyecciones simultáneas y motor único multihorizonte aprobados condicionalmente a demostrar viabilidad; inicialmente solo operación intradiaria habilitada, sin liquidación diaria obligatoria bajo diseño multihorizonte. Calibración por horizonte y decisión, patrones I-023 pendientes. Permanencia de lote aún abierta. Esta decisión actualiza propuestas anteriores incompatibles; I-018 mantiene operación real inicial sin simulación operativa. No se implementa ni se modifica la planilla.

## I-025 · 2026-12-19 · Rentabilidad global y liberación de capital

> **30/12/2026, decisión 276:** esto pasa a ser un nivel propio, el 6. Lo vigente está en la [ficha](nivel6_compensacion.md); donde difieran, manda la ficha.

El usuario requiere evaluar ventas individuales en pérdida considerando ganancias netas realizadas de la jornada, resultado global positivo, proyección y capital liberado. No fusionar lotes ni obligar a vender. Propuesta: cálculo transversal consumido por nivel 3 y segunda revisión solicitada por nivel 5 tras barrido. Excepción al delta, controles y pendientes en [diseño detallado](motor_decisiones_detalle.md). Permanencia máxima aún abierta; no se implementa ni se autorizan órdenes.

## I-026 · 2026-12-19 · Prioridad V1 y alcance V2

Ver [detalle de acuerdos](motor_decisiones_detalle.md). V1 prioriza proyección intradiaria; nivel 2 separa proyección principal y atributo multihorizonte opcional, validado independientemente. Persistir estados consultables de calibración por proyección y decisión/operación, vencimientos y evidencia; no confundir ejecución con calibración. V2 aprobada para patrones de curvas I-023 (técnica nivel 1 consumida por nivel 2, extensibilidad y atribución propia explícita) y rentabilidad global I-025 (componente transversal, nivel 3 y segunda revisión nivel 5, antigüedad y tiempo en pérdida). No habilitar estas funciones V2 en V1. Permanencia y fallback aún pendientes; no se inicia implementación.

## I-027 · 2026-12-19 · Calibración, capital y lotes

Ver [detalle](motor_decisiones_detalle.md). Cuatro estados de calibración, métricas numéricas automáticas y carga manual solo opcional. V1 ventas primero, compras limitadas por saldo utilizable y máximo configurable por operación; detener solo barrido de compras al agotar fondos. V2 optimización global de capital y eventos corporativos. Conciliación de operaciones externas y posiciones iniciales, ventas conjuntas con identidad por lote, imputación manual por peor perspectiva sin pérdida cuando posible. Fills parciales y permanencia aún en discusión; recuperación por vencimiento propuesta V2. No se implementa.

## I-028 · 2026-12-19 · Cierre funcional de lotes

Ver [detalle](motor_decisiones_detalle.md). Una compra por orden/lote, fills confirmados, ventas conjuntas por prioridad de lote, remanentes y conciliación. API IOL documenta cantidades y estados; semántica real pendiente de prueba. Regla delegada para venta manual en pérdida: menor pérdida porcentual neta, antigüedad como desempate. Permanencia configurable sin venta automática; compensación V2. No se implementa.

## I-029 · 2026-12-19 · Ciclo de órdenes

Ver [detalle](motor_decisiones_detalle.md). Objetivo interno con vigencia máxima inicial de una semana configurable; distinguir orden externa y horizonte de proyección. Reemplazo aprobado mediante cancelación confirmada, conciliación de ejecuciones, revalidación y nueva orden por remanente; mismo objetivo y vencimiento original, historial completo para calibración. No reemplazar ante estado incierto. API y contratos pendientes de validación técnica. Ratificada I-028. No se implementa.

## I-037 · Minuta 02 — normalización de proyección temporal

La definición funcional ya existente queda consolidada en [contrato vigente del nivel 2](contrato_nivel_2.md). Por intención y horizonte devolver escenario principal y alternativas sustentadas con recorrido cronológico, precios/rangos y tiempos estimados, objetivo destacado (mínimo COMPRA, máximo VENTA), incertidumbre, fundamentos, invalidación y estado. No reducir salida a un extremo aislado ni suprimir puntos relevantes del recorrido. No inventar alternativas ni tiempos; no confundir escenarios con estrategias ni combinar extremos incompatibles. Nivel 3 decide, nivel 1 aporta técnicas, nivel 5 coordina. V1 intradiaria; multihorizonte opcional condicionado. Persistir y calibrar por escenario y corte. Minuta 02 resuelta funcionalmente; contrato técnico definitivo y pruebas pendientes. Prevalece sobre formulaciones históricas incompatibles. No cambia operación actual ni minutas 03–05.

## I-038 · Minuta 03 cerrada — coexistencia de compras y ventas

Aprobado explícitamente por Roberto el 19/12/2026. Los objetivos de compra y venta de un mismo instrumento son independientes. Cada lote conserva cantidad, costo efectivo, fecha, historial, objetivo y seguimiento propios; la estrategia es global según I-039. El barrido de ventas precede al de compras, pero no exige que las ventas se ejecuten antes de emitir compras. La estrategia determina la conveniencia de cada operación; la existencia de una orden opuesta no constituye por sí sola motivo de bloqueo ni cancelación. Se permite coexistencia de órdenes activas si IOL lo admite y se cumplen los controles comunes de saldo efectivo, reservas, costos, concentración, cantidad máxima configurable y riesgo. Las ventas pendientes no liberan saldo ni exposición hasta confirmación y disponibilidad efectiva; las compras pendientes cuentan para exposición. No vender unidades ya comprometidas ni contabilizar compras pendientes como tenencias. Mantener un objetivo activo de compra por instrumento/cuenta y ventas sobre cantidades disjuntas según reglas vigentes.

Ejemplo ficticio: lote A existente con venta límite a 5200; compra de lote B a 4800. Si B se ejecuta primero, ambos lotes coexisten hasta que A se venda; la venta se atribuye al lote A internamente, no al costo promedio. Si A se ejecuta primero, B conserva su objetivo sujeto a reevaluación y controles. Si alguna orden vence, se rechaza o se ejecuta parcialmente, reconciliar estado real y reevaluar sin alterar el historial ni duplicar órdenes. No cruzar órdenes propias ni eludir restricciones del intermediario o mercado.

Pendiente técnico: verificar contrato de API IOL y comportamiento efectivo para órdenes opuestas simultáneas, reservas, estados, ejecuciones parciales y cancelaciones. Consulta de solo lectura del 19/12/2026 al historial del 10–19/12 confirmó acceso y estados de órdenes terminadas y vencidas, pero no evidenció coexistencia de órdenes opuestas. No se validaron ni emitieron órdenes para probarlo. No guardar datos privados de cuenta en el repositorio. Si IOL permite coexistencia, mantener ambas órdenes cuando sean admisibles; si no, conservar ambos objetivos internos y diferir la emisión incompatible, reevaluando en cada barrido. El mecanismo exacto de arbitraje y recuperación queda para desarrollo; no cancelar automáticamente una orden válida ni forzar operaciones. La prueba real deberá realizarse bajo autorización operativa correspondiente, sin crear operaciones artificiales solo para probar. Criterios de aceptación futuros: compra primero, venta primero, vencimiento, rechazo, ejecución parcial, reservas insuficientes, concentración excedida, restricción de IOL y reconciliación sin duplicados. Esta decisión supera propuestas anteriores de bloqueo general por instrumento; no cambia reglas de estrategias ni minutas 04–05. Cierre funcional, no certificación técnica ni autorización de operar ahora.


## I-039 · Minuta 04 cerrada — estrategia global

Aprobada por Roberto el 19/12/2026. Fuente normativa: [contrato funcional de estrategia global](estrategia_global.md). Una única estrategia activa y versionada para toda la aplicación, historial de vigencias, cambios entre ciclos completos. Todos los lotes se evalúan bajo la nueva estrategia sin migración ni modificación retroactiva. Atribuir órdenes inmediatas o programadas al instante de decisión de Broker, no a ejecución externa IOL; vincular decisiones, órdenes y ejecuciones. Reevaluar pendientes sin cancelación automática. Calibración individual y acumulada independiente, incluso con nuevos autores, sin efectos operativos ni información futura. Preservar evidencia y versiones. Supera referencias a estrategia por empresa o lote, incluida I-038 en ese aspecto exclusivamente. Minuta 04 cerrada funcionalmente; detalles técnicos y pruebas pendientes. Minuta 05 resuelta posteriormente en I-040.

## I-080 · Límite común de pérdidas

27/12/2026. Propuesta en debate; no modifica código ni reglas de autores. El titular pidió un límite de pérdida global configurable, distinto del delta de ganancia, ante secuencias de stops seguidos. Distinguir: (1) pérdida máxima tolerada por posición/operación, que puede activar una salida protectora pero no garantizar el precio de ejecución; (2) límite acumulado neto por empresa durante la rueda, que bloquearía nuevas compras de esa empresa; (3) límite acumulado neto de cuenta durante la rueda, que bloquearía nuevas compras generales. Definir si se implementa uno o más, importe en pesos/porcentaje, si se mide pérdida neta realizada o también valoración de posiciones respecto del comienzo del día (sin doble contabilizar), y reinicio. Considerar costos de ambas puntas, operaciones parciales, salto de precios, límite alcanzado, órdenes pendientes y permiso global de vender en pérdida. Un límite nunca debe impedir una salida protectora por el solo motivo de que ya excedió el máximo; no afirmar que elimina deslizamiento. Si el usuario no permite vender en pérdida, no modificar ese permiso sin aprobación. Relacionado con I-025, I-034, decisiones 101, 127 y 199. Probar con datos ficticios/replay, comparar con estrategia intacta, no fijar valores de riesgo ni enviar operaciones reales. Pendiente debate y autorización.

**Aclaración del titular (27/12/2026):** prefiere reemplazar el interruptor «Permitir vender en pérdida» por un único parámetro de delta de pérdida, evitando dos controles redundantes. Acordar semántica antes de programar: cero podría conservar el comportamiento de no autorizar ventas con pérdida neta; un valor positivo habilitaría pérdidas con un presupuesto explícito y debería impedir nuevas compras al alcanzarse el umbral, sin bloquear salidas protectoras por haberlo excedido. Definir unidad y ámbito (por operación, empresa/rueda o cuenta/rueda), tratamiento de posiciones abiertas, migración de las preferencias vigentes y significado de un valor sin límite. La propuesta no garantiza que la pérdida realizada no supere el umbral si el mercado salta. Standby: no cambiar la aplicación hasta resolver estas cuestiones.

**Precisión del debate (titular, 27/12/2026):** el delta de pérdida único, expresado como presupuesto configurable, se orienta a un saldo neto acumulado *realizado* por empresa y jornada: ventas con ganancia y ventas con pérdida, descontando ambas comisiones y asignando costo de lote a cantidades vendidas. Una ganancia ficticia de $2.000 y una pérdida de $500 dejan +$1.500, no una pérdida acumulada de $500; con presupuesto de $100 se alcanza el umbral al llegar a −$100. Se podría recuperar el margen mediante ganancias posteriores de esa empresa en la misma rueda. Aclaración pendiente: al agotar el presupuesto, ¿bloquear nuevas compras hasta recuperar margen con lotes ya abiertos o comenzar otra rueda, o admitir una nueva compra de recuperación según la estrategia incluso con presupuesto agotado? La segunda opción no garantiza limitar la pérdida diaria; prohibir salidas protectoras puede dejar capital atrapado. No confundir un umbral de bloqueo de nuevas entradas con un límite garantizado de pérdida efectiva. Con cero se mantiene la prohibición explícita de ventas netas negativas, incluida la pérdida no realizada que eso puede generar. Acordar tratamiento de órdenes pendientes y exposición abierta, alcance y migración antes de implementar. Este debate no autoriza cambios operativos.

**Definición del titular al cerrar la disyuntiva compras/ventas:** el límite diario neto por empresa es un veto de *venta en pérdida*, no un bloqueo global de nuevas compras. Con delta positivo L, una venta negativa propuesta solo se autoriza si el balance realizado de la empresa durante esa rueda más el neto de esa venta (comisiones de ambas puntas y costo proporcional del lote incluidos) queda en −L o por encima. Una venta que produciría un saldo inferior queda retenida/no emitida y el lote permanece para reevaluación; no simular una ejecución ficticia. Ventas con ganancia quedan sujetas al delta de ganancia vigente, y pueden recuperar el margen; si ya hay saldo inferior al umbral por ejecución/deslizamiento, una venta rentable no queda prohibida por este límite. Cada estrategia conserva sus reglas de entradas y recompras: Elder no agrega exposición a un lote que aún puede perder según G1; Roberto IA puede acumular según sus propias reglas y el saldo, cantidad máxima y tope comunes vigentes (no implica compras ilimitadas). El autor puede solicitar un stop, pero esta política global puede retenerlo: registrar explícitamente señal del autor frente al veto del sistema, sin llamarlo ejecución fiel del stop. No confundir límite de pérdida realizada con límite de pérdida económica de posiciones abiertas: la pérdida latente puede exceder ampliamente el delta. Pendiente confirmar semántica de delta cero cuando hay ganancias previas (prohibir toda venta individual negativa, como el permiso anterior, o permitir compensación hasta saldo diario cero); reservar margen para ventas simultáneas y recalcular cantidad/precio a ejecución, incluyendo deslizamiento; definir reanudación al día siguiente. Sin implementación hasta autorización.

**Confirmación del titular (27/12/2026): delta cero permite compensar pérdidas con ganancias del mismo día y empresa.** La regla es uniforme para todo valor L ≥ 0: cuando se propone una venta individual neta negativa, se autoriza si el saldo neto realizado por esa empresa y jornada más el resultado neto previsto de esa venta es ≥ −L. Con L=0, una ganancia previa de $2.000 permite una venta neta negativa de $500 (saldo $1.500); si el saldo es cero, no permite una venta neta negativa. Una venta positiva sigue las reglas/disposiciones de ganancia y del autor, aunque el saldo previo esté por debajo del límite, para permitir recuperar margen. Se sustituye el interruptor «Permitir vender en pérdida» por este único presupuesto; prevalece esta aclaración sobre las propuestas anteriores de tratar cero como veto de toda pérdida individual. Las compras conservan reglas del autor y límites comunes. Definir migración sin alterar silenciosamente las preferencias antiguas, precio mínimo/reserva de margen para ventas pendientes y parciales; no confundir pérdidas realizadas con latentes ni garantizar recuperación. Definición funcional confirmada; desarrollo en standby hasta pedido expreso.

**Cambio del titular (28/12/2026, decisión 229):** delta cero prohíbe toda venta neta negativa, aunque haya ganancias del día. Reemplaza la confirmación anterior para el valor cero.

**Cambio del titular (01/01/2027, decisión 299):** el límite deja de ser un saldo neto. Suma solo las ventas en pérdida del día y lo ganado no agrega margen; compensar pasa al [nivel 6](nivel6_compensacion.md). Reemplaza el saldo neto de los párrafos anteriores.

**Cambio del titular (02/01/2027, decisión 301):** el límite pasa a ser un porcentaje de lo que costó cada lote (inicial 1,5 %) y deja de contarse por empresa y por día.

**Autorización de desarrollo (27/12/2026; [#117](https://github.com/robertosl77/broker/issues/117)).** El titular confirmó el balance neto realizado por empresa y ordenó avanzar. Primera implementación en `debate-ritmo-y-riesgo`: control común previo y al ejecutar cada parcial, usando costo residual reconstruido de las ejecuciones (también legadas); no compromete utilidades previstas. El orden de procesamiento de barras es cronológico. Las ventas pendientes se revalidan contra el resultado efectivo, no reciben una reserva de ganancia futura. Una venta retenida mantiene el lote. Compra según autor y controles existentes. La migración respeta el Sí explícito como ilimitado y el No como cero; sin valor legado explícito, cero es el valor inicial propuesto. No se envían órdenes reales.

## I-089 · Batalla de estrategias (30/12/2026)

Idea del titular, solo anotada: que el nivel 3 compare autores del día y de más plazo para decidir, por empresa y por lote, si se mantiene o se opera en el día. Ver la [ficha](batalla_estrategias.md).
