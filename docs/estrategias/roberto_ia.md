# Roberto IA — bitácora evolutiva intradiaria

**Estado:** diseño/calibración continua, no modifica el motor. Titular: Roberto. [Issue #123](https://github.com/robertosl77/broker/issues/123), I-083. Referencias: [decisiones 190, 207, 216 y 221](../decisiones.md), [ficha de estrategias](../fichas/estrategias.md), [entrada alternativa I-076, #114](https://github.com/robertosl77/broker/issues/114).

## Criterios acordados y vigentes

- Preservar estrategias de autores conforme a sus fuentes; comparar con las nuestras sin alterar sus reglas por preferencias personales.
- Objetivo propio: procurar comprar cerca de mínimos alcanzables y capturar subidas vendiendo cerca de máximos alcanzables; no exigir acertar extremos futuros. Venta por lote independiente. Interpretación de «vender al menor precio» en el dictado: buscar mayor precio de salida; dejar constancia de la posible ambigüedad.
- Decisión 190: si hay un lote comprado y el precio continúa cayendo, Roberto IA puede evaluar nuevas entradas más bajas y gestionar cada lote de forma independiente, según sus señales, saldo, reservas, concentración (207) y demás controles comunes. No supone recuperación garantizada ni compras automáticas o ilimitadas.
- Decisión 216: delta de pérdida neta realizada por empresa y jornada, con ambas comisiones. Con cero se pueden compensar pérdidas con ganancias realizadas de la misma empresa ese día; no limita pérdidas no realizadas. La ganancia mínima ordinaria se aplica conforme al control común. No convertir un límite de pérdida realizado en garantía de seguridad.
- I-076/#114: evaluar entrada alternativa al precio observado y al gatillo de confirmación para una sola intención, con exclusión/ajuste, cantidad total no duplicada y validaciones de ejecución; pendiente de diseño y aprobación para programar.

## Registro de observaciones · 27/12/2026

Registro cualitativo de simulaciones observadas. Los datos privados y los reportes entregados por el titular no se copian al repositorio.

| Referencia | Observación del titular | Evidencia técnica / aprendizaje | Estado para Roberto IA |
| --- | --- | --- | --- |
| R-01 | Le gusta la secuencia compra cerca del mínimo y venta durante la recuperación. | Una curva favorable puede tener neto negativo: medir ambas comisiones, resultado realizado, delta y precio de equilibrio; la ganancia bruta no basta. | Preferencia confirmada; criterio de calibración. |
| R-02 | No le gusta que se programe comprar por encima de la cotización al decidir. | En Elder, el gatillo por encima del máximo de la barra es la tercera pantalla, no una orden limitada ordinaria; puede bajar mientras subsista la tendencia favorable. Distinguir precio observado, gatillo y fill; una cotización sin volumen no garantiza ejecución. | Evaluar I-076/#114; no cambiar Elder. |
| R-03 | Rechaza compras cuyo precio ejecutado se aleja todavía más del precio observado/programado. | Una barra puede abrir/saltar por encima del gatillo. Medir separadamente distancia de programación y deslizamiento, volumen y costo de oportunidad. Un rango estrecho puede no cubrir comisiones ni siquiera en el máximo posterior. | Hipótesis: cómo acotar ejecución y evaluar viabilidad neta antes de entrar, por debatir; sin nuevo parámetro ni filtro aún. |
| R-04 | Quiere evaluar nuevas compras a precios menores cuando un lote quedó pendiente y el precio baja. | Elder G1 no agrega mientras algún lote todavía pueda perder; distingue confirmar tendencia/onda de contar con protección de la posición anterior. Una señal de caída baja de precio tampoco basta si el oscilador no cumple la zona (en la implementación actual, ambas líneas K y D bajo el umbral de sobreventa salvo divergencia válida). | Decisión 190 permite evaluar nuevas compras en la estrategia propia; analizar criterios de mínimo/rebote, señales y exposición. No extrapolar reglas de un autor. |
| R-05 | Pregunta por qué cancelar una compra pendiente en vez de reprogramarla a menor precio. | Elder cancela si se invalida su tendencia de una hora; a veces la cancelación evita una caída adicional. Conviene distinguir caída con posibilidad de recuperación y deterioro persistente. | Evaluar si reaparece una oportunidad a precio menor con evidencia contemporánea y controles, no comprar siempre automáticamente ni mantener pendientes inválidas. Regla exacta pendiente de debate. |

## Método de calibración y próximos pasos

Al recibir cada observación del titular, conservar fecha y referencia de la simulación de forma segura, clasificar conducta favorable/desfavorable, identificar nivel técnico y comprobar evidencia y fidelidad al autor antes de atribuir un fallo. Agregar una entrada a esta bitácora o complementar la anterior; enlazar su issue/decisión si existe. Separar siempre criterio aprobado, idea a debatir e implementación efectiva. Si se detecta un error de infraestructura, distinguirlo de la regla personal y registrar aparte.

Para una futura evaluación, usar las mismas ruedas, cortes, comisiones, resolución, límites de exposición, saldo y volumen. Comparar precio de programación/ejecución, oportunidad de entrada/salida, resultados netos, capital retenido, pérdida abierta y órdenes no ejecutadas. Probar alternativas sin información futura, tanto en días alcistas/laterales como bajistas. No confundir pérdida no realizada con pérdida evitada; no evaluar una estrategia únicamente por un caso ganador. No se establece un nuevo criterio de entrada, stop, venta, cantidad ni límite de pérdida hasta acordarlo con el titular.
