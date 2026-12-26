# Motor mecánico: intérprete Python sin IA (niveles 2 y 3)

Estado: en `version-1` desde el 21/12/2026 (decisión 120; el titular lo llamó «mecánico»). Es una alternativa más para elegir, sobre todo para practicar: no reemplaza a Ollama ni a Gemini.

## Para qué sirve
Reemplazar a Ollama o Gemini como motor interpretador con un Python que lee las mismas técnicas y aplica las reglas de la estrategia vigente (Murphy). Sin placa de video, sin cuota y en milisegundos por corte. La IA no se borra: es una opción más en «Parámetros» y queda la que mejor mida.

## Cómo se usa
1. Iniciar sesión como dueño y abrir **Parámetros › Motor de interpretación**.
2. Poner **Intérprete del nivel 2** = `mecánico` y **Quién propone en el nivel 3** = `mecánico`. Se pueden combinar con la IA (por ejemplo, nivel 2 Python y nivel 3 Gemini).
3. Iniciar una simulación. No aparece el aviso de «preparando corte»: no hay nada que precalcular.
4. Tocar un corte en el gráfico de una empresa: el recuadro muestra el valor estimado, la dirección y el motivo, escritos por Python en castellano simple.

Con la estrategia Murphy el motor aplica **solo reglas de Murphy** (decisión 124). Los agregados propios se usan únicamente si la estrategia vigente los declara: hoy, «Roberto IA», que es un borrador y no está activa.

## Nivel 2: cómo proyecta con Murphy
| Paso | Regla | De dónde sale |
|---|---|---|
| Dirección | La tendencia del marco mayor disponible (1M, 1W o 1D). El resto de las técnicas la confirma o la contradice: se muestra en los fundamentos y no vota. Lateral: NEUTRA. | P1, P2, P3 |
| Objetivo de COMPRA | El soporte más cercano por debajo del precio: niveles del nivel 1, líneas de tendencia, medias móviles u objetivo de un patrón bajista confirmado. | PR1, PR2 |
| Objetivo de VENTA | La resistencia más cercana por encima, u objetivo de un patrón alcista confirmado. | PR1, PR2 |
| Salida prevista (compra) | La resistencia más cercana por encima del precio actual. Sin ella no hay salida. | PR1, PR2 |
| Sin nivel | INDETERMINADO: no se inventa un precio. | PR3 |
| Stop | 1 % (la tolerancia de soportes y resistencias) del otro lado del nivel. Va en `precio_invalidacion`. | R2, I1; caps. 4 y 16 |

El **horario** no sale de Murphy: es una estimación de Broker para poder dibujar la proyección. No interviene en la decisión y se aclara en cada proyección. Lo que se muestra como mínimo y máximo del día se limita aparte a lo alcanzable, sin hora ni orden (decisión 183); la compra sigue en el soporte.

Sin precio, sin barras para medir la volatilidad o con la rueda cerrada: INDETERMINADO.

## Nivel 3: cómo decide con Murphy
- **Compra**: solo con dirección alcista (D1); con tendencia bajista o lateral espera. También espera si la tendencia está rota (el cierre perdió el último mínimo o una línea con tres toques) o si el RSI diario diverge en contra (decisión 134). También espera si ya hay una compra pendiente, si hay un lote de la empresa en pérdida (G1), si no hay stop (R2), si no hay venta prevista o si el beneficio no llega a 3 veces el riesgo (R1). Beneficio y riesgo se miden en precios, sin comisiones. Si pasa: compra inmediata si el precio ya está en el soporte, programada en el soporte si no. Cantidad: la máxima por compra, sin pasar del saldo y, si ya hay lotes, menos que el último (G1). Un lote con la venta programada sigue contando hasta que se vende; vendido, se puede volver a comprar en el día.
- **Venta**: el lote más barato, inmediata si el precio ya llegó al máximo previsto, programada en ese máximo si no. La ganancia mínima la controla Python después (decisión 101). No vende por stop: los lotes esperan (decisión 108).
- **Orden pendiente**: se mantiene si el precio nuevo está dentro de la tolerancia (1 %); si no, se modifica o se cancela. Es de Broker para todas las estrategias (decisión 106), no de Murphy.

## Aziz: operar en el día
Decisión 127. Código: `backend/nivel2/aziz.py`, `backend/nivel3/proponente_aziz.py` y `backend/nivel3/salidas.py`. La estrategia elige estos módulos con `modulo_mecanico`.

Solo opera **acciones en juego** (decisión 129): las que abrieron con un salto de 2 % o más y operan más volumen que el habitual. En las demás espera y lo dice en el motivo.

Además exige una **noticia propia de la empresa** (decisión 189), buena o mala, de hoy o de la rueda anterior. Si se cumple todo lo demás y falta la noticia, no compra y el motivo lo dice. Con precios inventados no la exige. Se controla en `backend/nivel3/tendencia_noticias.py`, con cualquier motor.

**Compra** (inmediata, solo si se cumple alguna; si se cumplen varias, la de mejor relación entre ganancia y riesgo):

| Estrategia | Cuándo | Meta | Stop |
|---|---|---|---|
| ABCD | Subió, retrocedió y el piso del retroceso aguanta | El máximo anterior | Debajo del piso |
| Media móvil | Viene subiendo y frena en la media de 9 barras | Sin meta: sigue hasta que pierde la media | Debajo de la media de ese momento |
| VWAP | Está arriba del VWAP y frena en él | Próximo nivel | Debajo del VWAP de ese momento |
| Soporte | Frena en un soporte | Próximo nivel | Debajo del soporte |
| De rojo a verde | Sube hacia el cierre anterior con volumen alto | El cierre anterior, vende todo | Debajo del VWAP de ese momento |
| Ruptura de apertura | Recién supera el rango de los primeros minutos | Próximo nivel | Debajo del VWAP de ese momento |

La meta se fija al comprar y no cambia. En media móvil, VWAP y soporte compra solo si el precio sigue pegado al nivel (decisión 133).

Además pide 2 a 1, no arriesgar más del 2 % de la cuenta, y no agregar a una posición que pierde. No compra desde las 17:30.

**Venta**: la mitad en el primer nivel y el resto en el siguiente; vendida la mitad, el stop sube al precio de entrada. Si el precio cae debajo del stop, o desde las 17:40, vende todo aunque pierda. El stop se revisa en cada barra de 5 minutos (decisión 134) y la venta sale al precio de la siguiente, que puede ser más bajo.

La ganancia mínima de «Parámetros» rige para las ventas en un nivel, no para el stop ni para el fin de la rueda. Con «Permitir vender en pérdida» en «No» (decisión 199) rige también para esas: la acción se conserva.

## Connors: comprar la caída y esperar el rebote
**BORRADOR** (decisión 130): hecho con un resumen, no con el libro. Código: `backend/nivel2/connors.py` y `backend/nivel3/proponente_connors.py`.

- **Compra:** ayer cerró en su mínimo de 10 días y por encima de su media de 200 → orden 5 % por debajo de ese cierre. Una sola compra abierta por empresa.
- **Venta:** desde las 17:40, si el precio está por encima de su media de 5 días y no se pierde. La orden sale con límite en el precio de ese momento; a las 17:50 acompaña al precio si hace falta. Si no se ejecuta, se vuelve a mirar al día siguiente.
- **Sin stop:** si baja, se conserva sin plazo.
- El porcentaje de caída y los días se cambian en Parámetros › Técnicas del nivel 1.

Prueba automática: `python -m pytest -q tests/test_connors.py`.

## Elder: triple pantalla
Decisión 191. Del libro *Trading for a Living*, sección 43. Código: `backend/nivel2/elder.py`, `backend/nivel3/proponente_elder.py`, `backend/nivel3/stop_elder.py` y `backend/velas.py` (barras de 10 minutos y de una hora).

- **Compra:** el gráfico de una hora sube (EMA13 o histograma MACD seleccionado) y el oscilador de 10 minutos elegido confirma el retroceso (por defecto ambas líneas del Estocástico lento debajo de 30 o divergencia alcista nueva). Broker deja una orden que espera a que el precio **suba** un centavo por encima del máximo de la última barra. Mientras siga cayendo, la orden baja.
- **Stop:** debajo del mínimo de la barra anterior o de la de compra. Solo sube: cuando la suba supera lo que mide una barra en promedio, cuida la mitad de lo ganado.
- **Venta:** Señal discrecional del oscilador elegido (por defecto ambas líneas del Estocástico en 70 o más, o divergencia bajista nueva) o precio en la línea de arriba del canal, con la ganancia mínima de Parámetros. Vende aunque pierda si toca el stop, si la hora se da vuelta o desde las 17:40, salvo que en Parámetros esté elegido no vender en pérdida (decisión 199).
- **Riesgo:** 2 % de la cuenta por operación; con 6 % perdido en el mes deja de comprar hasta el siguiente.
- **Proyección:** las dos líneas del canal, mínimo y máximo.
- Necesita **dos ruedas anteriores guardadas**. Broker las trae al agregar la empresa (decisión 195). Sin ellas espera y lo dice.

Cómo probar: en Simulación, elegir Elder en «Parámetros › Estrategia y plazo» o, con otra elegida, tocarlo en «Resultado estimado por estrategia». Verificar que la compra diga «si sube a» y que cada reemplazo tenga un precio menor.

Alternativas en Parámetros: Elder-Ray, Williams %R, Índice de Fuerza (solo volumen validado). No votan entre ellas. [Base técnica](../estrategias/elder.md).

Prueba automática: `python -m pytest -q tests/test_elder.py tests/test_elder_n1_n2.py`.

## Roberto IA: esperar el menor precio
**BORRADOR** (decisión 190). Código: `backend/nivel3/proponente_roberto.py`. Reglas del titular; los dos porcentajes son criterio propio.

- **Compra:** una acción cuando el precio está 5 % por debajo de lo más alto entre el cierre anterior y la rueda de hoy, y ya subió 0,5 % desde lo más bajo del día.
- **Si sigue bajando:** vuelve a comprar cuando cae otro 5 % por debajo de la compra más barata sin vender. Sin tope por empresa: el límite es el saldo.
- **Venta:** cada lote con su propia orden, en el máximo previsto o, si no alcanza, en el menor precio que deja $ 50 netos por acción (o la ganancia mínima de Parámetros, si es mayor). Nunca perdiendo. Se pone una venta nueva por empresa en cada corte, empezando por el lote más barato.
- **No usa** stop, 3 a 1 ni tendencia. Si la acción no se recupera, el lote queda sin plazo y esa plata, trabada.
- Se cambian en Parámetros › Roberto IA: «Caída para comprar» y «Suba que confirma el mínimo».

Desde 0.3.0, Roberto IA mantiene `objetivo_por_volatilidad` y `senales_netas_minimas` y habilita `proyeccion_direccional`:

- N1 solicita tendencia de 5 min junto a 1M, 1W y 1D. Si faltan pivotes confirmados, informa cobertura insuficiente; no anticipa pivotes.
- N2 mezcla las varianzas de los retornos diarios (hasta 60, divididos por las barras de una rueda) e intradiarios de 5 min; la participación intradiaria es `min(0.95, retornos/24)` cuando existe histórica. Antes de dos retornos usa la histórica; si no hay histórica válida, exige 12 retornos intradiarios con desvío positivo.
- Sesgo direccional: hasta ±50% del alcance logarítmico base, escalado por consenso de señales netas, eficiencia de los últimos 12 retornos (desplazamiento neto dividido por recorrido absoluto) y cobertura de esa hora. Tendencia neutra o indeterminada implica sesgo cero. Si los precios contradicen la dirección, se atenúa el sesgo.
- El alcance de baja es el alcance base por `(1 - sesgo)`, y el de suba por `(1 + sesgo)`. Se conservan los niveles técnicos alcanzables y se usa el extremo por volatilidad solo si faltan. La salida posterior a un mínimo se estima con el tiempo restante y el alcance de suba, sin superar el techo global. No es una predicción de que ocurrirán ambos extremos en ese orden.
- El sesgo y la fuente de volatilidad se registran en los fundamentos. Los parámetros numéricos son hipótesis conservadoras de implementación, pendientes de calibración multirrueda y fuera del libro de Murphy. N3 no cambia sus condiciones de compra o venta; sí puede recibir objetivos de venta diferentes.

Detalle y pruebas: [base de proyección Roberto IA](../estrategias/roberto_ia.md).

Prueba automática: `python -m pytest -q tests/test_roberto_ia.py`. Para ver varias semanas con precios al azar: `python -m scripts.ver_semanas --estrategia roberto_ia --semanas 4`.

### Opciones del motor sin uso
`compra_en_lateral`, `comisiones_en_beneficio_riesgo` y `agregado_maximo_del_ultimo_lote` siguen disponibles en `configuracion.parametros`, pero desde la decisión 190 ninguna estrategia las usa.

## Cómo medir la calidad
`python -m scripts.medir_interprete` recorre 20 días del escenario, las 5 empresas y 10 cortes por día, y compara cada proyección con lo que pasó después. Con `--interpretes python,ollama --modelo …` agrega Ollama a la misma corrida (en la PC del titular).

Con Murphy solo (decisión 124, 21/12/2026), sobre los mismos 1.000 cortes: 884 con objetivo, error del mínimo 1,05 % y del máximo 1,01 %, 122 compras propuestas, 48 ejecutadas y −1,34 % de resultado medio. La curva es inventada: no dice nada de cómo le iría a Murphy en el mercado.

Las mediciones que siguen son anteriores a la decisión 124, con los agregados que hoy están en «Roberto IA».

Primera medición (21/12/2026, escenario sintético, 1.000 cortes por empresa):

| Intérprete | Con objetivo | Error del mínimo | Error del máximo | Mínimo tocado | Compras |
|---|---|---|---|---|---|
| quieto (no se mueve) | 1000 | 1,32 % | 1,15 % | 92 % | – |
| azar (solo volatilidad) | 1000 | 0,89 % | 0,78 % | 52 % | – |
| **python** | **1000** | **0,96 %** | **0,85 %** | **66 %** | **0** |
| prueba | 0 | – | – | – | – |

Lectura: siempre entrega objetivo (el de prueba nunca) y erra bastante menos que suponer que el precio se queda quieto. No compró nunca: el beneficio/riesgo nunca llegó a 3 a 1. Sin esa regla habría comprado 637 veces con un resultado medio de −1,17 % por operación, porque el escenario es un camino al azar y ahí nadie puede ganar después de comisiones. Los soportes del escenario no significan nada (por eso «azar» queda apenas mejor): para saber si la lectura técnica aporta hace falta historia real.

### Contra Claude como intérprete (21/12/2026)
Las 20 consultas de un día (2/11, cortes 11:30 y 14:00, 5 empresas, compra y venta) se exportaron con `--exportar` exactamente como las recibiría Ollama, sin nada posterior al corte, y las respondió un agente Claude (Opus 5.5) con las mismas instrucciones. Un agente por corte, para que el de las 11:30 no viera las barras de la tarde. Las respuestas quedan en `scripts/respuestas_claude_2026-11-02.json` y se miden con `--respuestas`.

| Intérprete | Error del mínimo | Error del máximo | Mínimo tocado | Dirección |
|---|---|---|---|---|
| quieto | 1,21 % | 1,29 % | 80 % | – |
| azar | 0,96 % | 0,61 % | 40 % | 1 de 3 |
| **python** | **0,93 %** | **0,60 %** | 50 % | 1 de 3 |
| claude | 1,06 % | 0,80 % | 60 % | 3 de 6 |
| ollama (granite4.2:8b, PC del titular) | 1,16 % | 2,50 % | 67 % | 4 de 10 |

Ollama: 9 de 10 cortes con objetivo de compra y de venta; en uno no dio objetivo. Se pasa mucho en el máximo (2,50 %): promete subas que no ocurren.

Lectura: Python erra prácticamente lo mismo que «azar» (solo la volatilidad, sin niveles de Murphy: 0,96 % y 0,61 %). Su ventaja sobre las IA viene de medir bien cuánto se mueve la acción, no de la lectura técnica; en un escenario al azar eso es lo esperable. Si los niveles de Murphy aportan algo solo se puede ver con datos reales.

Con 10 cortes por intérprete es una muestra chica. Claude pone los objetivos más cerca del precio (más prudente) y por eso erra más el recorrido; Python acierta mejor la amplitud. Claude no informa `precio_invalidacion`, así que el proponente Python espera siempre por R2: el nivel 3 no se puede comparar así. `comparar_con_ollama.bat [MODELO] [DIRECCION]` arma esta tabla.

## Seguimiento en la rueda
Con la decisión 121 cada corte guarda la proyección de la hora siguiente y la compara con la realidad: ver [nivel 2](nivel2.md#seguimiento-de-la-proyección-de-la-hora-siguiente-decisión-121). Sirve para calibrar este motor y los de IA con la misma vara.

## Problemas habituales
- «No hay barras suficientes para medir cuánto se mueve la acción»: falta la historia diaria y todavía no hay 13 barras del día.
- Espera en casi todas las compras: suele ser la regla R1 de la estrategia (`ratio_beneficio_riesgo_minimo`).
- «Sin objetivo defendible no se inventa un precio (PR3)»: no hay soporte por debajo o resistencia por encima del precio.

## Pruebas
`python -m pytest -q tests/test_interprete_python.py` (contrato con el escenario en varios horarios, niveles al alcance, dirección, reglas de compra y venta, revisión de órdenes y una rueda simulada completa con los dos niveles en Python).
