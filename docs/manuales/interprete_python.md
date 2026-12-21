# Motor mecánico: intérprete Python sin IA (niveles 2 y 3)

Estado: en `version-1` desde el 21/12/2026 (decisión 120; el titular lo llamó «mecánico»). Es una alternativa más para elegir, sobre todo para practicar: no reemplaza a Ollama ni a Gemini.

## Para qué sirve
Reemplazar a Ollama o Gemini como motor interpretador con un Python que lee las mismas técnicas y aplica las reglas de la estrategia vigente (Murphy). Sin placa de video, sin cuota y en milisegundos por corte. La IA no se borra: es una opción más en «Parámetros» y queda la que mejor mida.

## Cómo se usa
1. Iniciar sesión como dueño y abrir **Parámetros › Inteligencia artificial**.
2. Poner **Intérprete del nivel 2** = `mecánico` y **Quién propone en el nivel 3** = `mecánico`. Se pueden combinar con la IA (por ejemplo, nivel 2 Python y nivel 3 Gemini).
3. Iniciar una simulación. No aparece el aviso de «preparando corte»: no hay nada que precalcular.
4. Tocar un corte en el gráfico de una empresa: el recuadro muestra el valor estimado, la dirección y el motivo, escritos por Python en castellano simple.

## Nivel 2: cómo proyecta
| Paso | Regla | De dónde sale |
|---|---|---|
| Dirección | Cada señal suma +1 (suba) o −1 (baja): tendencia del marco mayor disponible (1M, 1W o 1D), tendencia del día (5 min), precio contra las medias móviles, MACD contra su señal, volumen que confirma, patrón confirmado y RSI en zona extrema (solo advierte). Con 2 o más netas: ALCISTA o BAJISTA; si no, NEUTRA. | P1, P2, P3 |
| Alcance | Cuánto puede moverse de acá al cierre: volatilidad de las barras de 5 minutos del día (o la diaria repartida en la rueda si hay menos de 13 barras) × raíz de las barras que quedan × raíz(2/π). | Estadística de los datos del corte |
| Objetivo de COMPRA | El soporte más cercano por debajo del precio que esté al alcance: niveles del nivel 1, líneas de tendencia, medias móviles u objetivo de un patrón bajista confirmado. Si no hay, el mínimo probable por volatilidad. | PR1, PR2 |
| Objetivo de VENTA | La resistencia más cercana por encima, u objetivo de un patrón alcista confirmado; si no hay, el máximo probable. | PR1, PR2 |
| Salida prevista (compra) | Desde el mínimo, la resistencia más cercana al alcance con lo que queda de rueda, o el máximo probable. | Decisión 85 |
| Horario | Lo que tarda en promedio un camino al azar en recorrer esa distancia, sin pasar de las 16:30. Se aclara en la incertidumbre que es una estimación. | Decisión 120 |
| Stop | 1 % (la tolerancia de soportes y resistencias) del otro lado del nivel; sin nivel, el doble del recorrido probable. Va en `precio_invalidacion`. | R2, I1 |

Sin precio, sin barras para medir la volatilidad o con la rueda cerrada: INDETERMINADO.

## Nivel 3: cómo decide
- **Compra**: espera si ya hay una compra pendiente, si la dirección es bajista (no se compra contra la tendencia), si hay un lote de la empresa en pérdida (G1), si no hay stop (R2) o si el beneficio esperado no llega a 3 veces el riesgo (R1), las dos cosas ya descontadas las comisiones (la venta con la comisión intradiaria bonificada). Si pasa: compra inmediata si el precio ya está en el mínimo, programada en el mínimo si no. Cantidad: la máxima por compra, sin pasar del saldo y, si ya hay lotes, la mitad del último (G1).
- **Venta**: el lote más barato, inmediata si el precio ya llegó al máximo previsto, programada en ese máximo si no. La ganancia mínima la siguen controlando los controles de Python. No vende por stop: los lotes esperan (decisión 108).
- **Orden pendiente**: se mantiene si el precio nuevo está dentro de la tolerancia (1 %); si no, se modifica o se cancela.

## Cómo medir la calidad
`python -m scripts.medir_interprete` recorre 20 días del escenario, las 5 empresas y 10 cortes por día, y compara cada proyección con lo que pasó después. Con `--interpretes python,ollama --modelo …` agrega Ollama a la misma corrida (en la PC del titular).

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
- Siempre espera en compras: es la regla R1 de la estrategia. Se cambia en la estrategia (`ratio_beneficio_riesgo_minimo`), no en el intérprete.

## Pruebas
`python -m pytest -q tests/test_interprete_python.py` (contrato con el escenario en varios horarios, niveles al alcance, dirección, reglas de compra y venta, revisión de órdenes y una rueda simulada completa con los dos niveles en Python).
