# I-048 · Maquetado del panel de Broker

[Mapa](../ideas.md) · [Tarea #8](https://github.com/robertosl77/broker/issues/8) · [Bosquejo navegable](../maquetado/broker.html)

## Propósito y alcance

El 19/12/2026 el titular solicitó una interfaz orientada a observar qué evaluó el motor y qué ocurrió con cada operación. El diseño se presenta para revisión en la rama maquetado. Para probarlo, descargar el HTML y abrirlo en el navegador. Todos los importes, horarios, estados y curvas son ficticios. Funciona sin servicios, credenciales ni órdenes reales.

## Propuesta de navegación

1. **Jornada.** El [REA](REA.md) abre con fecha, corte y modo. Distinguir efectivo de inicio, saldo en cuenta, reservas, disponible, resultado realizado y resultado de posiciones abiertas. Contar órdenes ejecutadas por lado sin sumar las pendientes. Las fórmulas finales siguen en I-042.
2. **Empresas.** Buscar por nombre o símbolo en el universo configurado. Alternar cartera y empresas sin posición. Una tenencia admite simultáneamente análisis de venta y nueva compra. La búsqueda no habilita instrumentos ni dispara descubrimiento automático. En el celular, Cambiar expande la lista.
3. **Detalle integrado.** El [ADI](ADI.md) de la empresa seleccionada ocupa el área central. Alternar entre intradiaria y anual. La vista intradiaria muestra volumen relativo visual, tendencia, variaciones de 15, 30 y 60 minutos y objetivo pendiente desde el instante de decisión. La anual permite contextualizar el precio. La tendencia ilustrativa resume la serie visible y no justifica por sí misma decisiones anteriores.
4. **Órdenes.** Consultar por estado o sentido y volver al gráfico pulsando una fila. Conservar por separado hora de decisión, modalidad inmediata o programada, aceptación externa, ejecución y lote. La confirmación de recepción no acredita ejecución. En producción incluir cantidades parciales, precio efectivo, cancelaciones, rechazos y vencimientos. Un mismo identificador de orden con dos ejecuciones parciales sigue representando una orden.
5. **Alertas.** Acceder desde cualquier sección al motivo, alcance y efecto sobre el último corte. El ejemplo muestra una advertencia de Gemini. En el diseño final, enlazar al [log](log_central.md) con filtros y distinguir la interrupción crítica de la advertencia y la confirmación requerida según [I-040](informacion_incompleta.md).

## Cómo leer el ejemplo

Seleccionar EDN. La C de las 11:20 identifica la compra inmediata del lote B. La V de las 13:00 identifica la venta del lote A. La V de contorno discontinuo de las 14:30 indica la decisión de venta programada para el lote B. La marca está sobre el precio observado de 1.250 y el objetivo en 1.290. No hay venta ejecutada del lote B. Seleccionar una marca o su fila para ver el motivo. GGAL ilustra una compra programada posteriormente ejecutada.

El saldo simulado parte de 100.000. Ventas de 37.240 menos compras de 6.290 y gastos de 30 dejan 130.920 en cuenta. La reserva de 3.430 deja 127.490 disponibles. El resultado realizado de 900 suma los dos resultados netos de venta. Los 130 abiertos corresponden a variaciones de precio de EDN y GGAL antes de gastos de salida.

## Próxima revisión

Validar la distribución antes de diseñar el selector de cortes históricos, comparaciones de estrategia, calibración y configuración. Para un corte histórico se abrirá la evidencia guardada entonces, con técnicas, escenarios, noticias y vigencia de estrategia de ese instante. No recalcular al navegar. Prever estados sin datos, demoras, cortes incompletos y trazabilidad de alertas. No se proponen botones de compra o venta en el panel.

## Criterios de revisión

- Probar cartera, búsqueda, cambio de empresa, período y selección de decisiones.
- Abrir una orden pendiente y verificar que no cuente como ejecución. Abrir una programada ejecutada y comparar ambas horas.
- Revisar en escritorio y celular que los controles sean legibles y que toda marca tenga una fila equivalente.
- Comprobar que consultar la vista deje intacto el estado operativo del motor.
