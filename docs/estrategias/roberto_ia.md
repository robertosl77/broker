# Roberto IA — bitácora evolutiva intradiaria

**Estado:** diseño/calibración continua, no modifica el motor. Titular: Roberto. [Issue #123](https://github.com/robertosl77/broker/issues/123), I-083. Referencias: [decisiones 190, 207, 216 y 221](../decisiones.md), [ficha de estrategias](../fichas/estrategias.md), [entrada alternativa I-076, #114](https://github.com/robertosl77/broker/issues/114).

## Criterios acordados y vigentes

- Preservar estrategias de autores conforme a sus fuentes; comparar con las nuestras sin alterar sus reglas por preferencias personales.
- Objetivo propio: procurar comprar cerca de mínimos alcanzables y capturar subidas vendiendo cerca de máximos alcanzables; no exigir acertar extremos futuros. Venta por lote independiente. Interpretación de «vender al menor precio» en el dictado: buscar mayor precio de salida; dejar constancia de la posible ambigüedad.
- Decisión 190: si hay un lote comprado y el precio continúa cayendo, Roberto IA puede evaluar nuevas entradas más bajas y gestionar cada lote de forma independiente, según sus señales, saldo, reservas, concentración (207) y demás controles comunes. No supone recuperación garantizada ni compras automáticas o ilimitadas.
- Decisión 300 (reemplaza la 216): pérdida máxima por lote, en porcentaje de lo que costó y con ambas comisiones. Con cero nunca se vende perdiendo (229) y lo ganado no agrega margen (299); no limita pérdidas no realizadas. La ganancia mínima ordinaria se aplica conforme al control común. No convertir un límite de pérdida realizado en garantía de seguridad.
- Decisión 235 (28/12/2026): comprar solo en los valles, en el tercio de abajo del recorrido de los cierres semanales de 13 semanas. Programada, solo para Roberto IA. El tercio y las semanas son elección del asistente, a validar.
- I-076/#114: evaluar entrada alternativa al precio observado y al gatillo de confirmación para una sola intención, con exclusión/ajuste, cantidad total no duplicada y validaciones de ejecución; pendiente de diseño y aprobación para programar.

## Registro de observaciones · 27/12/2026

Registro cualitativo de simulaciones observadas (27 y 28/12/2026). Los datos privados y los reportes entregados por el titular no se copian al repositorio.

| Referencia | Observación del titular | Evidencia técnica / aprendizaje | Estado para Roberto IA |
| --- | --- | --- | --- |
| R-01 | Le gusta la secuencia compra cerca del mínimo y venta durante la recuperación. | Una curva favorable puede tener neto negativo: medir ambas comisiones, resultado realizado, delta y precio de equilibrio; la ganancia bruta no basta. | Preferencia confirmada; criterio de calibración. |
| R-02 | No le gusta que se programe comprar por encima de la cotización al decidir. | En Elder, el gatillo por encima del máximo de la barra es la tercera pantalla, no una orden limitada ordinaria; puede bajar mientras subsista la tendencia favorable. Distinguir precio observado, gatillo y fill; una cotización sin volumen no garantiza ejecución. | Evaluar I-076/#114; no cambiar Elder. |
| R-03 | Rechaza compras cuyo precio ejecutado se aleja todavía más del precio observado/programado. | Una barra puede abrir/saltar por encima del gatillo. Medir separadamente distancia de programación y deslizamiento, volumen y costo de oportunidad. Un rango estrecho puede no cubrir comisiones ni siquiera en el máximo posterior. | Hipótesis: cómo acotar ejecución y evaluar viabilidad neta antes de entrar, por debatir. Desde el 01/01/2027 hay una suba máxima para comprar, de todos los autores (decisión 298). |
| R-04 | Quiere evaluar nuevas compras a precios menores cuando un lote quedó pendiente y el precio baja. | Elder G1 no agrega mientras algún lote todavía pueda perder; distingue confirmar tendencia/onda de contar con protección de la posición anterior. Una señal de caída baja de precio tampoco basta si el oscilador no cumple la zona (en la implementación actual, ambas líneas K y D bajo el umbral de sobreventa salvo divergencia válida). | Decisión 190 permite evaluar nuevas compras en la estrategia propia; analizar criterios de mínimo/rebote, señales y exposición. No extrapolar reglas de un autor. |
| R-05 | Pregunta por qué cancelar una compra pendiente en vez de reprogramarla a menor precio. | Elder cancela si se invalida su tendencia de una hora; a veces la cancelación evita una caída adicional. Conviene distinguir caída con posibilidad de recuperación y deterioro persistente. | Evaluar si reaparece una oportunidad a precio menor con evidencia contemporánea y controles, no comprar siempre automáticamente ni mantener pendientes inválidas. Regla exacta pendiente de debate. |
| R-06 | Aprueba la entrada programada situada prácticamente en el precio observado, seguida de una salida durante la recuperación; rechaza la entrada cuyo gatillo se aleja del precio observado pese a existir intención de compra. | Ambos casos pueden surgir de la misma tercera pantalla de Elder: el gatillo se calcula con el máximo de la última barra cerrada más un escalón. Si el precio está junto al máximo, la distancia es mínima; si cae dentro de la barra, la distancia puede ser mayor. Distinguir intención de entrada, confirmación y ejecución efectiva. Medir distancia absoluta y relativa, tiempo hasta ejecución, deslizamiento y neto tras ambas comisiones. No confundir una entrada próxima a la cotización con una garantía de ganancia. | Preferencia confirmada para calibrar Roberto IA e I-076/#114. Comparar entradas cercanas al precio observado y al gatillo según la evidencia contemporánea; sin límite de distancia ni nueva regla operativa aprobados. No modificar Elder. |

| R-07 | Para Roberto IA acuerda estudiar dos órdenes alternativas bajo una sola intención: entrada cercana al precio actual y entrada al gatillo de recuperación; una ejecución cancela o ajusta la otra. Cuestiona que la intención confirmada se materialice inicialmente en una orden a precio superior. | En Elder, el gatillo de ruptura pendiente y la intención de entrada son estados distintos. Una orden de compra condicionada al alza puede quedar programada antes de la ruptura y activarse cuando ocurre, sin esperar un nuevo análisis integral; esperar a detectar la ruptura antes de emitir la orden también puede agregar latencia o deslizamiento. Ninguna alternativa garantiza el precio de ejecución. | Acuerdo de diseño documental OCO para I-076/#114; sin autorización de desarrollo. Mantener el libro de Elder y de cada otro autor como marco normativo. |

| R-08 | Rechaza una compra ejecutada cerca de una cresta de la curva y considera que, si ya se quiere comprar, aprovechar un precio observado inferior reduce el costo de entrada. | Caso distinto de R-02: la distancia entre precio observado y gatillo era mínima, pero ya al corte el máximo alcanzable proyectado por N2 quedaba por debajo del equilibrio con comisiones de ida y vuelta intradiarias. N3 permitía comprar conforme a la decisión 101 (neto esperado informativo; delta exigido al vender); la estimación de compra usa el costo de venta ordinario, por lo que corresponde distinguirlo del intradiario. No utilizar la cresta posterior como información disponible al decidir ni afirmar que una cotización más baja garantiza ejecución. | Para Roberto IA, estudiar por separado proximidad al mínimo, costo de confirmar y factibilidad neta del recorrido previsto antes de comprar; comparar con I-076/#114, sin imponer todavía un veto ni cambiar la decisión 101 o las reglas de Elder. |

| R-09 | Le preocupa que el patrimonio total de la simulación caiga pese al delta de pérdida diaria en cero y rechaza compras seguidas de ventas al mismo precio que consumen utilidades mediante comisiones. | Distinguir saldo disponible, reservas, resultado neto realizado y valor actual de lotes abiertos. La decisión 216 limita el neto realizado por empresa y jornada, no garantiza el patrimonio ni veta compras. En el ejemplo comparado, las pérdidas por ventas quedaban cubiertas por una ganancia previa de la misma rueda; el acumulado de las órdenes reportadas seguía positivo. La comparación de autores tiene cartera simulada independiente, no explica el saldo de la estrategia activa. Revisar el conflicto entre objetivo técnico de marco mayor, alcance intradiario proyectado y relación beneficio/riesgo efectiva con ambas comisiones. El reporte muestra parámetros actuales; no certifica retroactivamente toda la simulación. | Auditar la reconciliación del patrimonio con neto realizado y abierto, así como factibilidad de entrada (R-08); comparar estrategias con desglose de comisiones y exposición. No se define un límite de pérdida no realizada ni un nuevo veto de compra; separar las reglas personales de la decisión 216 y de las de los autores. |

| R-10 | El titular insiste en investigar por qué la simulación no crece y rechaza entradas cerca de máximos con expectativa insuficiente, aun si la señal técnica es válida. Solicita volver a Elder como prioridad; Murphy queda pendiente. | La auditoría diferencia referencia técnica y alcance de rueda, comisiones, autorización de compra/venta y resultado patrimonial. En Elder, el criterio G1 de equilibrio de lotes previos requiere verificar protección económica y posibilidad efectiva de ejecutar el stop; ver [auditoría Elder](elder_auditoria_n2.md). | Priorizar auditoría de Elder. Para Roberto IA, conservar la preferencia de evaluar oportunidad neta y exposición; ninguna nueva regla personal aprobada. |

| R-11 | Rechaza perder gran parte de la utilidad de ventas anteriores por una nueva compra programada al alza desde un valle. Quiere que la estrategia propia estudie aprovechar el precio observado y evite entradas cuya economía no justifique el viaje. | La compra condicionada al alza requiere confirmación de Elder; no equivale a una compra limitada ordinaria. Un precio menor reduce costo, pero no garantiza ejecución ni beneficio. En el caso, el alcance proyectado era inferior al equilibrio de la entrada programada; al cambiar la marea, la pérdida de la salida consumió buena parte de la utilidad realizada previa. | Reforzar R-02/R-08 y evaluación de OCO I-076/#114, distinguiendo entrada más barata de entrada inviable. Sin aprobar un nuevo veto de compra, umbral de ganancia o regla de venta. |

## Método de calibración y próximos pasos

Al recibir cada observación del titular, conservar fecha y referencia de la simulación de forma segura, clasificar conducta favorable/desfavorable, identificar nivel técnico y comprobar evidencia y fidelidad al autor antes de atribuir un fallo. Agregar una entrada a esta bitácora o complementar la anterior; enlazar su issue/decisión si existe. Separar siempre criterio aprobado, idea a debatir e implementación efectiva. Si se detecta un error de infraestructura, distinguirlo de la regla personal y registrar aparte.

Para una futura evaluación, usar las mismas ruedas, cortes, comisiones, resolución, límites de exposición, saldo y volumen. Comparar precio de programación/ejecución, oportunidad de entrada/salida, resultados netos, capital retenido, pérdida abierta y órdenes no ejecutadas. Probar alternativas sin información futura, tanto en días alcistas/laterales como bajistas. No confundir pérdida no realizada con pérdida evitada; no evaluar una estrategia únicamente por un caso ganador. No se establece un nuevo criterio de entrada, stop, venta, cantidad ni límite de pérdida hasta acordarlo con el titular.

### R-12 · Eficiencia de capital y comprobación de decisiones (28/12/2026)

El titular quiere que la estrategia personal aprenda en paralelo de sus observaciones de cada autor: preservar preferencias favorables/desfavorables y evidencia sin desviar la auditoría activa de Elder ni exigir revisión de cada anotación. Le preocupa la escasa rentabilidad sostenida y el capital ocioso incluso con compras unitarias. Estudiar utilización de capital junto con rendimiento neto, exposición y calidad de las señales; no forzar compras para consumir saldo ni aumentar automáticamente el universo o tamaño. Comparar alternativas sobre las mismas ruedas y controles, distinguiendo ausencia de señal, restricción de riesgo, orden no ejecutada y capital retenido. Preferencia de diseño a evaluar, no nueva regla aprobada ni implementación.

### R-13 · Venta que espera una ganancia que valga la pena (28/12/2026)

El titular aprueba como «trabajo preciso y correcto» esta conducta de Elder en la simulación del 18/12: AAPL, 2 acciones, ganancia mínima de $ 300 por acción y límite de pérdida en $ 0. La señal de venta estaba desde las 12:20, pero el neto era de $ 190, $ 349 y $ 388 en total, menos que los $ 600 pedidos; vendió a las 12:35 a $ 29.400, con unos $ 627. El máximo hasta las 12:55 fue $ 29.440. A las 11:40 el stop habría perdido $ 883 y el límite en $ 0 lo retuvo. Rechaza las ventas que dejan pérdida o menos que el mínimo (CSCO, QCOM y GEV; decisión 229). Preferencia para la estrategia propia: vender cerca de un pico y solo con la ganancia mínima. Es un caso ganador: no demuestra que retener el stop convenga en general.

### R-14 · Vender al final del día lo que ya gana, aunque no llegue al mínimo (30/12/2026)

I-087. Regla propuesta por el titular para Roberto IA. **Solo anotada: no está programada** y no cambia a los demás autores. Empieza a regir cuando se trabaje en la estrategia propia (titular, 30/12/2026); hasta entonces queda en espera.

**Qué pide.** Llegando al final de la rueda, si una compra de ese día ya está en ganancia (franja verde clara, comisiones descontadas) pero no alcanza la ganancia mínima, aprovechar un pico y venderla igual. Busca dos cosas: que la acción no quede «mal comprada» para la jornada siguiente y pagar menos comisión, porque la venta en el día está bonificada (decisión 102).

**La contra, señalada por él mismo.** Al otro día podría abrir más arriba y dejar una venta mucho mejor.

**Ejemplo,** simulación del 14/12/2026 con Elder y ganancia mínima de $ 500: GGAL, 12 acciones, orden de compra a $ 5.015,01. A las 13:20 el precio era $ 5.045 y poco antes había entrado en la franja clara sin llegar a la intensa. Muestra la situación de precio; todavía no era el final de la rueda.

| Se vende | Gana desde | Llega a $ 500 desde |
| --- | --- | --- |
| En el día | $ 5.051,45 | $ 5.093,14 |
| Otro día, con la comisión común | $ 5.082,21 | $ 5.124,15 |

Las cuentas usan 0,6655 % para comprar y para vender otro día, y 0,0605 % (ESTIMADO) para vender en el día. Al pasar de jornada, el precio desde el que se gana sube unos $ 31 por acción.

**A definir por el titular, sin elegir todavía:**

1. Desde qué hora se considera «final del día».
2. Si alcanza cualquier ganancia, por chica que sea, o hay un piso.
3. Cómo convive con la ganancia mínima por venta, que hoy rige en el nivel 4 por encima de todos los autores (decisiones 229 y 254), y con los $ 50 por acción propios de Roberto IA (190 b). Tal como están, las dos frenarían esta venta. También sería una excepción a esperar sin plazo (decisión 108) y a R-13, donde prefirió vender solo con la ganancia mínima.

Antes de programarla conviene medirla con días reales, contando también las veces en que esperar al día siguiente habría dejado más.

### R-15 · Etiquetar cada compra: «del día» o «para mantener» (30/12/2026)

I-088. **Solo anotada: no está programada** y no cambia a los demás autores.

**Qué planteó el titular.** «Una herramienta mix que logre detectar cuándo una acción es buena para el corto plazo y cuándo es buena para mantenerla.»

**Propuesta del asistente, que el titular aceptó anotar.** Cada compra nace con una etiqueta y se vende con las reglas de esa etiqueta:

- «Del día»: toma la ganancia corta y sale.
- «Para mantener»: no se vende por la primera ganancia; se la deja correr hasta que se dé vuelta la tendencia semanal.

La etiqueta se decide al comprar. No se pasa a «para mantener» una compra porque quedó perdiendo.

**A definir, sin elegir todavía:**

1. Con qué señales se decide cada etiqueta. No está medido que Broker las distinga bien.
2. Qué pasa con una compra «del día» que llega al cierre perdiendo. Hoy espera sin plazo (decisión 108) y con límite de pérdida en $ 0 no se vende (229).
3. Cómo convive con R-14, que también trata las compras del día al final de la rueda, y con la ganancia mínima por venta (254).
4. Roberto IA declara hoy solo el plazo intradiario; los plazos más largos están previstos para la versión 2 (127).

Es distinta de la batalla de estrategias ([I-089](../ideas.md), [#93](https://github.com/robertosl77/broker/issues/93)), donde el nivel 3 compara a varios autores.

### R-16 · Proyección que se inclina según la tendencia (26/12/2026)

**Estado:** programada solo en la rama `laboratorio_roberto-proyeccion-direccional` (commit `f4b842e`), sin aprobar. No rige. Issues #104 y #123.

- **Problema:** la proyección de Roberto IA abre lo mismo hacia arriba y hacia abajo, aunque la tendencia sea clara. Además, el cálculo cambia de golpe cuando se juntan 12 barras del día.
- **Propuesta:** correr el mínimo y el máximo previstos hacia el lado de la tendencia, hasta un 50 %, y pasar de a poco de la volatilidad de los días anteriores a la del día. Suma la tendencia de 5 minutos.
- **No cambia** las reglas de compra ni de venta, pero sí puede cambiar el precio de venta, que sale de la proyección.
- **Medición:** solo siete cortes reconstruidos de una rueda, con menor error medio pero no en todos. No alcanza para aprobarla.
- **Al retomarla:** rehacerla sobre `version-1`, que desde entonces cambió (198 y 235), y medirla con días reales. En la rama figura como decisión 201 y versión 0.3.0, números que en `version-1` ya son de otra cosa.

### R-17 · Comprar en el valle repetido del día (30/12/2026)

I-090. El titular pidió incluir esta opción cuando se haga Roberto IA. **Solo anotada: no está programada ni medida.**

- **Qué pide.** Si en la rueda hubo un valle profundo, dejar una orden de compra esperando cerca de ese precio, por si se repite.
- **Ejemplo.** METR, 30/12/2026: un valle de unos $ 2.342 cerca de las 11:16 y otro casi igual a las 13:33. Entre los dos el precio volvió a la zona de $ 2.400. Es un solo caso, visto después de ocurrido.
- **A medir con ruedas pasadas:** cuántas veces el precio rebota en el segundo valle y cuántas sigue de largo.
- **A definir:** qué hacer si rompe el piso, y cómo se combina con la espera de 5 % y 0,5 % (190) y con comprar solo en la parte baja de la semana (235).
- **A comprobar:** si en un pico tan breve hay cantidad suficiente para cumplir la orden.

### Ratificación de la fuente normativa (01/01/2027)

El titular volvió a enfatizar durante la consulta sobre las cuatro alternativas de la segunda pantalla de Elder que cada autor debe regirse por su libro y que Broker debe proveer la infraestructura, datos y marcos necesarios; no ajustar las reglas del autor para acomodarlas a limitaciones de la aplicación. Ver [revisión de Elder](elder.md#revisión-de-las-cuatro-alternativas-01012027). Es una ratificación metodológica, no una nueva regla de compraventa de Roberto IA; sin alterar preferencias operativas.

### Separación de alternativas de Elder (01/01/2027)

Roberto prefiere que el sistema compare alternativas por sí mismo y que la
calibración registre cuál escogió y por qué no escogió las otras, sin exigir
al usuario conocimientos técnicos para configurar la decisión. Aprobó como
transición conservar Estocástico lento en N3 y preparar N1/N2 para consultas
separadas mediante el JSON existente. Ver decisión 295 y #147. La comparación
de las cuatro alternativas y su evaluación de proyección siguen pendientes;
no constituye una regla de Roberto IA ni altera sus operaciones.

**Continuación (01/01/2027):** Roberto aprobó que N3 compare las cuatro
alternativas Elder y conserve todos los cálculos, motivos de descarte y
decisión final, también si fue esperar, para revisar la calibración.
Decisión 296, #148. Es una preferencia de diseño y auditoría; no activa
ninguna nueva regla de Roberto IA.
