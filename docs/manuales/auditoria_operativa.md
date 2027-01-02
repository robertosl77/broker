# Auditoría de decisiones e informe de la simulación

[Decisión 226](../decisiones.md) · [#50](https://github.com/robertosl77/broker/issues/50) · [Log central](../fichas/log_central.md)

## Consultar un corte

1. Abrir la jornada, elegir la empresa, la fecha y la estrategia que se quiere ver.
2. Pulsar el icono del corte del gráfico (si agrupa varios cortes, seleccionar la hora exacta).
3. En **Auditoría de la decisión**, ver el dato original de precio, autor, motor, propuesta, stop, saldo, cantidad, veredicto y neto estimado. Para una nueva compra mecánica de Elder, las tres pantallas y las comprobaciones efectivamente recorridas muestran el estado y los valores; las posteriores a una espera aparecen como no evaluadas. Los parámetros y resultados de Nivel 1, la interpretación N2 y los controles N3 se despliegan por separado.
4. Las órdenes vinculadas muestran sus ejecuciones y comisiones hasta el último corte guardado de la jornada, no información disponible en la programación. Se distinguen compras condicionadas AL_SUBIR de la ejecución. El precio de equilibrio usa la comisión ordinaria de venta aplicada por el control de compra y los costos registrados, redondeado hacia arriba, únicamente como referencia; no veta nada.

Ejemplo ficticio: acción en $100 con gatillo $101 y stop $99; una señal válida autoriza programar, no asegura que el mercado active el gatillo ni el precio de ejecución. Si G1 frena por un lote anterior, saldo y R1 se muestran no evaluados, no como fallos.

Las estrategias comparadas no se presentan como si hubieran operado. En jornadas antiguas, el cierre puede contener solo un resumen; cuando la orden enlaza el log original, se recupera ese ID, sin combinar registros de ruedas distintas. Si falta N1 o no existe una decisión en la selección, se informa. No se recalcula evidencia de un corte con las técnicas actuales. Salidas obligadas pueden no usar N2. Los stops intermedios registrados también figuran por hora real de decisión en el informe, aunque el gráfico no dibuje otra marca.

## Informe de la corrida

En Simulación, menú **Calibración → Informe de la simulación**. Sin elegir fechas abarca la corrida seleccionada completa. Para un intervalo inclusivo, tocar **Desde** y **Hasta** y elegir en el calendario entre los días guardados de esa corrida; **Desde la primera jornada** y **Hasta la última jornada** quitan la fecha (decisión 233). Pulsar **Preparar informe**. El resumen muestra evaluaciones, esperas, órdenes nuevas, órdenes con ejecución (una vez por orden), ejecuciones (incluidas parciales), motivos, saldo y evolución. Pulsar **Descargar informe integral** para el JSON con desglose por jornada/empresa/autor, decisiones compactas, órdenes y fills. El detalle técnico completo se consulta en cada corte, no se repite íntegro en la exportación. Los datos ya guardados no exigen reiniciar ni detener la corrida; la evidencia detallada aparece a partir de la actualización. Una nueva corrida sustituye la seleccionable, como antes; descargar el informe antes de reemplazarla.

Todos los importes del JSON están en centavos de ARS salvo los porcentajes. Los saldos y resultados de cada cierre son acumulados, no se suman entre jornadas. El realizado es neto de comisiones; el abierto valora los lotes con precios guardados y no incluye una comisión futura de salida. Si faltan cotizaciones, se indica; la diferencia de conciliación puede reflejar redondeos o cobertura incompleta. La cobertura indica cuántas decisiones tienen captura original y cuántas solo resumen; los días sin registro íntegro no certifican ausencia de oportunidades. El informe incluye importes simulados y debe guardarse de forma privada; la descarga de calibración habitual permanece sin cambios.

## Verificación

- Pruebas SQLite de valores precalculados, compactación, motivos no evaluados, deduplicación, parciales, fechas, aislamiento por corrida y API.
- Compilación TypeScript/Vite.
- Dos pruebas heredadas de Elder sobre el permiso legado de pérdidas y el cierre sin posiciones fallan también en el commit base; no se alteran esas reglas en esta entrega. No equivale a certificar la rentabilidad del autor.

### Comparación Elder (decisiones 296–297)

En una decisión Elder, con cualquier combinación de motores, abrir **Elder · comparación de las cuatro alternativas**.
El resumen indica qué motor interpretó, cuál propuso N3 (o ninguna) y el motivo. En IA, se conservan sus motivos individuales. Si N2 solo entrega recorrido, se indican sus extremos sin extrapolar. Cada fila
despliega la proyección original, propuesta, plan económico, número de
muestras, resultado esperado y descarte. Si ya terminó la ventana de una
muestra, aparece «Resultado posterior», separado de la información conocida
al decidir. El cierre del bloque contiene la decisión N4; órdenes y fills
siguen en su sección original. Las ventas obligadas pueden no mostrar el
comparador porque no deben esperar a N2. En el JSON del informe integral,
`decisiones[].comparacion_elder` contiene las cuentas compactas y
`muestras_elder` las observaciones posteriores al corte, hasta la fecha del
informe; el neto virtual no se suma al saldo ni a operaciones reales.
