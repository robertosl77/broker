# Nivel 5 · Barrido del corte y panel de la simulación

[Decisiones 73 y 230](../decisiones.md) · [Nivel 4, cuidado del dinero](nivel4.md) · [Orquestador](../fichas/orquestador.md) · [Issue #54](https://github.com/robertosl77/broker/issues/54) · [Simulador de operaciones](intermediario.md)

## Qué hace

En cada corte (la frecuencia la trae el autor elegido y se ve en Parámetros › «Ritmo y ejecución», decisiones 185, 261 y 265) el nivel 5 (`backend/cycle.py`):

1. Le pide al intermediario simulado que ejecute lo que el mercado permitió desde el corte anterior.
2. Recorre primero las ventas (empresas con lotes libres) y después las compras de las empresas en seguimiento (en la simulación, las cinco de ejemplo). Cada lote lo vende el autor que lo compró; comprar, solo el autor en uso ([decisión 269](estrategias.md#cambiar-de-autor-con-algo-abierto-decisión-269)). Por cada una el [nivel 4](nivel4.md) pide la decisión del autor al nivel 3 y le aplica los límites de dinero.
3. Si falla algo crítico, interrumpe el corte y anota lo que quedó sin evaluar (I-040).
4. Al cierre vence lo pendiente. También si la bolsa cerró antes de hora: ese corte no decide nada (decisión 194, [detalle](iol.md#días-en-que-la-bolsa-cierra-antes)).
5. Registra el **resumen del corte** en el log central (nivel 5, tipo RESULTADO).

Si el motor estuvo detenido y se saltearon cortes, no los reproduce: anota una incidencia `CORTES_OMITIDOS` con la lista y sigue con el corte vigente.

## Qué se ve en el panel

Con una rueda simulada iniciada, el panel ya no usa el escenario escrito a mano:

- **Saldo, reservado, neto realizado, resultado abierto y gastos** salen del simulador. «Inicio» es el parámetro `simulador.capital_inicial`.
- **Órdenes**: cada orden enviada, con su estado real (Pendiente, Parcial «x de y», Ejecutada, Vencida), su lote y el motivo del nivel 3.
- **Resultado de la empresa**: debajo del nombre, el neto realizado (ventas ejecutadas, ya descontados los costos), el resultado abierto (lotes en cartera al último precio, antes de los costos de salida) y el total.
- **Objetivos**: debajo del gráfico hay un objetivo por cada orden pendiente, con su lote («Objetivo V3 · $ …»): una compra pendiente como máximo por empresa y una venta por lote abierto. Al elegir uno (o la orden en la lista) se resalta su línea y las demás quedan tenues.
- **Lotes numerados**: cada compra se marca C1, C2… dentro de la empresa y la venta de ese lote lleva el mismo número (V1…). Una línea punteada une la compra con su venta: verde con ganancia neta, roja con pérdida, gris si la venta no se ejecutó todavía (decisión 74).
- **Ganancia de cada venta** (decisión 245): junto a cada venta del gráfico se ve lo que deja en pesos, con las comisiones de comprar y de vender descontadas. «≈» indica que todavía no se vendió: es lo que dejaría a su precio programado. En rojo, pérdida. Se apaga y se prende con «Ganancia de cada venta», al pie del gráfico. Al pasar el mouse aparece el detalle. Se prueba en `tests/test_nivel4.py`.
- **Desde dónde se gana** (decisión 250): la franja verde clara empieza en el precio al que vender todo lo que hay en cartera deja de perder, con las dos comisiones descontadas. Con varias compras, al pasar el mouse se ve el precio de cada una. La franja más intensa (decisiones 252 y 254: en total, no por acción) empieza donde la venta de todo deja en total la ganancia mínima de Parámetros; con 0 no aparece. Cada una se apaga y se prende al pie del gráfico. Se prueba en `tests/test_nivel4.py` y `tests/test_iol.py`.
- **Ancho de la pantalla** (decisión 246): el contenido llega hasta los bordes de la ventana. Dentro del gráfico, el lugar para los nombres de las líneas aparece solo si el autor usa soportes, patrones o medias, o si hay una compra de otro día. Prueba: elegir Elder y después Murphy en una empresa sin compras anteriores; con Elder la curva llega casi hasta los precios.
- **Líneas hasta los precios** (decisión 253): el tramo con puntos que va del último corte a la columna de precios repite el último valor de cada técnica; no es un pronóstico. Prueba: con Elder, apagar una línea desde la leyenda y comprobar que también desaparece su tramo con puntos.
- **Gráfico**: sobre cada línea de corte aparece la decisión para la empresa elegida: **C** compra enviada, **V** venta enviada, **E** esperar, **?** no evaluable, **!** interrumpido. Al pasar el mouse se ven las dos intenciones del corte.
- **Evidencia del corte** (tocar una línea): además de precio y variaciones, las decisiones del nivel 3 con su motivo y el resumen del barrido.
- **Agenda**: el ciclo de análisis muestra el resumen del barrido.

## Cómo probarlo

1. Actualizar `version-1`, recompilar con `npm.cmd --prefix frontend run build` y arrancar con `scripts/iniciar.bat`.
2. Entrar en **Simulación**, iniciar una rueda a las 10:30 y pulsar **Reanudar Broker**. El corte de las 10:30 solo observa: las decisiones empiezan a las 10:40 (parámetro «Espera tras la apertura antes de decidir», ESTIMADO 10 minutos, decisión 79).
3. Esperar dos o tres cortes y tocar uno para ver la decisión y sus motivos.
4. En la consola del servidor aparece una línea `N5 RESULTADO` por corte.

## Pruebas automáticas

`tests/test_nivel4.py`: resumen en log y panel, cortes omitidos sin reproducción, panel con órdenes, lotes y saldo del simulador (con un nivel 2 falso que da objetivos), neto de una venta y acumulación del historial de decisiones.

## Ritmo y ejecución (I-078 / I-079, #116 / #118)

Tres capas (decisión 266):

1. **Precios.** En línea, con base de un minuto, iguales para todos los autores. Con cada precio se mira si se cumple una orden o un stop, sin volver a analizar.
2. **Operaciones.** Comprar, vender o esperar. La frecuencia la trae el autor: Elder 2 minutos, Aziz 1, Murphy 10, Connors y Roberto IA 5. Se ve en «Cada cuánto decide si comprar o vender»; un cambio a mano vale hasta elegir otro autor.
3. **Marcas del gráfico.** Cada 10 minutos. No cambian cuándo se opera. La marca resume su tramo: «E» si no hubo operaciones; «C», «V» o las dos si las hubo. Al tocar un ícono, abajo se listan todas esas compras o ventas (decisión 267). El punto de cada compra o venta va sobre la línea del precio, donde llega al precio en que se hizo (decisión 274, `frontend/src/enLaLinea.ts`).

- **Motor lento.** Con Ollama se puede decidir más espaciado; la tarjeta lo dice.
- **Qué cambia al ir cada 1 o 2 minutos.** El precio que se mira y el momento en que se compra o se vende. El stop de Aziz sigue siendo el cierre de una barra de 5 minutos.
- **Barras del autor** (decisión 262). Cada estrategia dice en `barras_min` con qué barra entra. Elder pone la compra y el stop con la de 2 minutos; Aziz mira en la de 1 si el precio frenó en un nivel. La hora, los 10 minutos y los niveles de 5 minutos siguen igual. Sin precios minuto a minuto (Simulación), se usan las de siempre.
- **Volumen.** La parte que se puede tomar es por barra de 5 minutos: mirar más seguido no consigue más acciones.
- **Simulación, comparación entre autores y repaso de cierre:** cada autor con su frecuencia, pero nunca menos de 5 minutos. Por eso en Real lo que hizo el autor elegido puede no coincidir con lo que muestra la comparación.
- **Gráfico.** Sigue el precio de IOL cada 5 segundos, con cualquier autor y sin esperar a su próxima decisión. Ese tramo es solo dibujo: cada autor decide en su corte. Las órdenes se dibujan en el minuto en que se cumplieron.
- **Base de datos.** Las listas del día se guardan solo en el último corte. A 1 minuto y con 18 empresas son unos 160 MB por rueda.

Código: `backend/ritmo.py` (relojes), `configuracion.frecuencias` de cada estrategia, `iol/mercado.py` (precios por minuto), `intermediario/simulado.py` (`_por_minuto`). Pruebas: `tests/test_ritmo.py` y `tests/test_minuto.py`.

Prueba manual, con la bolsa abierta: elegir Murphy y ver que la línea avanza entre una decisión y otra; elegir Elder y ver «Gatillo barra previa · 2min» entre las técnicas del gráfico.

## Zoom del gráfico

- Colocar el cursor sobre la zona que se quiere examinar y mantener Ctrl mientras se gira la rueda hacia arriba o abajo. Se amplía o reduce alrededor de ese punto, entre 100 % y 600 %, sin modificar las órdenes ni los análisis.
- Los botones − y + actúan sobre el centro del gráfico; al pulsar el porcentaje se vuelve a 100 %. La rueda sin Ctrl desplaza la página normalmente.
- Las etiquetas, la curva y los marcadores se amplían juntos; fuera del área visible quedan recortados mientras hay zoom. El cambio de empresa, jornada o plazo restablece la vista. Las actualizaciones dentro de esa vista conservan la escala.
- Prueba manual: ampliar cerca de una compra y verificar su coincidencia con la curva, reducir, restablecer, cambiar empresa y comprobar que fuera del gráfico Ctrl + rueda conserva el comportamiento del navegador.
- Prueba automatizada: desde frontend, con Node 22.18 o posterior, ejecutar `node --test tests/chartZoom.test.mjs` y `npm run build`.

## Consultar jornadas anteriores (I-084)

1. En Jornada, abrir **Jornada del gráfico**, junto al gráfico de la empresa.
2. Tocar la fecha para abrir el calendario mensual. Solo los días con jornadas guardadas para esa rueda y modo están habilitados; los demás se ven atenuados y no se pueden seleccionar. Las flechas dentro del calendario cambian de mes dentro del rango histórico; las que están junto a la fecha saltan a la jornada guardada anterior o siguiente. Cambiar de empresa o de autor mantiene la fecha. **Volver a actual** vuelve al último snapshot; el reloj no se modifica. Prueba: con `node --test frontend/tests/calendarioJornadas.test.mjs`, verificar fechas faltantes, cruce de año, febrero y habilitación al crecer el historial.
3. **Calibración**, **Copiar empresa**, **Copiar todas** y **Descargar jornada** operan sobre el día y autor visualizados. Verificar sus etiquetas de fuente, autor y fecha.
4. La vista histórica es de solo lectura. El cierre conserva las marcas de cortes disponibles, decisiones, proyecciones y lotes de entonces. Si un corte completo se compactó, se muestra la decisión conservada en el cierre.
5. Las comparaciones se conservan desde esta versión; las que ya se borraron figuran sin datos. No se recorren de nuevo para presentarlas como evidencia anterior. Al iniciar una nueva simulación se conserva el comportamiento de seleccionar solo la rueda activa.

## Técnicas del autor visualizado (I-085)

- Seleccionar un autor en el gráfico (no es lo mismo que cambiar la estrategia operativa en Parámetros).
- Murphy: verificar las medias diarias declaradas y demás técnicas de su marco. Elder: no deben aparecer las MM20/50 de Murphy; deben aparecer la marea, el canal, los niveles de la barra previa y exclusivamente el oscilador configurado, si hay datos.
- Desde la decisión 295 el gráfico nuevo de Elder muestra Estocástico lento, selección temporal de N3; ya no existe el selector de Parámetros. Los días guardados conservan el oscilador histórico. Si no alcanza la historia, se explica el faltante.
- Las líneas adicionales se pueden ocultar desde sus etiquetas. Los osciladores disponen de panel propio bajo el precio. Las referencias diarias son niveles del marco diario, no precios de ejecución.
- Al llegar un corte nuevo, las líneas y el oscilador anteriores siguen a la vista hasta tener los nuevos (decisión 228): no deben desaparecer ni moverse la página. «Stop barra previa» es oscuro y punteado; el verde es solo del precio. Prueba: `node --test frontend/tests/graficoTecnicas.test.mjs`.
- Antes de que abra la rueda (Simulación empieza a las 7:00), con Elder y un día de precios reales: ninguna línea debe salir por la izquierda del gráfico ni cruzar la lista de empresas. «Gatillo barra previa» y «Stop barra previa» empiezan donde empieza el precio.
- Los parámetros técnicos se guardan desde esta versión. Si no estaban guardados, las técnicas se reconstruyen con parámetros actuales; las decisiones y órdenes históricas siguen siendo las originales. 
- Pruebas: `python -m unittest discover -s tests -p test_grafico_tecnicas.py`, `pytest tests/test_jornadas_vista.py`, `npm run build --prefix frontend`. Para la validación manual, recorrer al menos dos días, elegir uno anterior y comprobar que las tres exportaciones indican ese día y autor mientras el reloj continúa.

### Inicio, ausencia y cierre anticipado de rueda ([#140](https://github.com/robertosl77/broker/issues/140))
En Parámetros → Ritmo y ejecución hay tres controles de sistema con ayuda visual:
- **Espera de los primeros precios** (15 min iniciales): desde las 10:30, si IOL responde pero no hay precios del día, entra en reposo al vencer la espera.
- **Frecuencia de reconsulta sin rueda** (15 min iniciales): desde la última consulta, vuelve a comprobar durante la ventana de precios; si recibe precio del día, retoma automáticamente. No modifica la frecuencia del autor.
- **Dar la rueda por cerrada si nadie opera durante** (15 min iniciales): exige rueda iniciada, cotizaciones continuadas sin operaciones y un universo suficiente que antes operaba seguido. No equivale a falta de conexión.
La espera del Nivel 4 antes de decidir operaciones sigue siendo otra configuración. El ejemplo de volumen es una simulación; las barras de tiempos de rueda son ilustrativas. Los precios se consultan entre 10:30 y 18:00 con tolerancia final de 60 s; a las 18:30 termina el margen de agenda. Decisión 287.
