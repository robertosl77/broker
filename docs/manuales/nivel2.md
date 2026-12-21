# Nivel 2 · Proyector de precios

Estado: primera versión con intérprete de prueba (decisiones 63 y 64, issue #52). Todavía no usa Ollama.

## Qué hace
Para un instrumento, una intención (COMPRA o VENTA) y un corte: pide las técnicas de la estrategia vigente al nivel 1, interpreta los resultados válidos y devuelve un JSON con el escenario principal y, si hubiera, alternativas sustentadas. Es una caja negra: lo que entra y lo que sale queda en el log central (nivel «2»).

## Salida
```
{estado: COMPLETO | PARCIAL | INDETERMINADO | ERROR, motivo, intencion, horizonte, corte, instrumento,
 estrategia{id,version}, interprete{nombre,version},
 insumos{usados[], ausentes[{tecnica,marco,codigo,motivo}]},
 escenarios[{id, principal, direccion, recorrido_temporal[{hora,precio,tipo}], objetivo_precio,
             momento_objetivo, incertidumbre, fundamentos[], invalidacion[], referencias_evidencia[]}]}
```

## Reglas
1. No se inventan alternativas, horarios, probabilidades ni extremos; lo no sustentado va nulo.
2. Evidencia insuficiente: INDETERMINADO. No es una incidencia del nivel 2; la causa queda como incidencia del nivel 1.
3. Intérprete caído o salida inválida: ERROR + incidencia CRITICA. Se interrumpe el corte (nivel 4, I-040).
4. El intérprete de prueba solo traduce la posición respecto de las medias móviles; no estima objetivos.

## Cómo probar
1. Ejecutar `python3 -m pytest -q tests/test_nivel2.py tests/test_cycle.py`.
2. Verificar que pasan los casos de proyección parcial, dirección alcista, bajista y neutra, indeterminado, salida inválida, fallo del intérprete y ciclo con ventas antes que compras.
3. Para ver el registro de un corte real de la simulación: iniciar la simulación y consultar `broker_central_log` filtrando `level = '2'`.


## Intérprete con Ollama (decisión 75)

1. Instalar Ollama en la PC (ollama.com/download, instalador de Windows) y comprobar con `ollama --version`.
2. Descargar el modelo elegido con `ollama pull <modelo>` y verificar que figure en `ollama list`.
3. En Broker, abrir **Parámetros** y cargar: **Modelo de Ollama** con el nombre exacto de `ollama list`; **Dirección de Ollama** si no corre en la misma PC; y **Intérprete del nivel 2** = `ollama`.
4. Iniciar una rueda simulada y reanudar. En la consola del servidor, cada línea `N2 ... RESULTADO` trae la proyección; el detalle en el log incluye `ollama.segundos` de cada consulta.
5. Si Ollama no está encendido, falta el modelo o tarda más que el tiempo máximo, el corte se interrumpe con una incidencia crítica que explica la causa (por ejemplo «Descargarlo con ollama pull …»). Para volver atrás, poner el intérprete en `prueba`.

Qué recibe el modelo: técnicas válidas del nivel 1, las últimas 36 barras de 5 minutos y las reglas de nivel 2 de la estrategia vigente. Qué devuelve: el mismo contrato que el intérprete de prueba, revisado por el validador de Python. Pruebas: `tests/test_ollama.py` (sin un Ollama real).

## Con Gemini (decisión 90)
1. Verificar que el dueño tenga una conexión de Gemini activa en Parámetros › Sistema › Inteligencia artificial. Con varias claves, si una se queda sin cuota la misma consulta sigue con la siguiente (decisión 107); el corte se interrumpe solo si ninguna responde.
2. En **Parámetros › Inteligencia artificial**, poner **Intérprete del nivel 2** = `gemini` (y, si se quiere, **Quién propone en el nivel 3** = `gemini`).
3. Iniciar una rueda simulada. Las mismas instrucciones, esquema y validaciones que con Ollama; en la prueba del 20/12 cada consulta tardó unos 2,5 s (Ollama, unos 29 s en la PC).
4. Si la cuota se agota (429), la clave es rechazada o no hay internet, el corte se interrumpe con una incidencia crítica. Para volver atrás, elegir `ollama` o `prueba`.

## Noticias (decisión 100)

Con `ollama` o `gemini`, la consulta incluye el campo `noticias`: el subgrafo de la empresa al corte, armado por Python sin consultar a ninguna IA (ver [noticias](noticias.md#consulta-para-los-niveles-2-y-3)). Las instrucciones piden tratarlas como evidencia, distinguir hechos de rumores y estimaciones, no convertir un impacto indirecto en causa confirmada y citar por id la noticia que influya. La versión del grafo, su huella y la cobertura quedan en el registro del nivel 2 y en la decisión.

Cómo probar: con el grafo cargado y el intérprete en Gemini u Ollama, iniciar una simulación, esperar el primer corte con decisiones y tocar su línea en el gráfico de una empresa. Debe aparecer «Noticias consideradas: N hechos» (o «Sin noticias de la empresa en el grafo»).

## Con Python, sin IA (decisión 120)
Elegir **Intérprete del nivel 2** = `mecánico` (motor Python). Lee las siete técnicas de Murphy, calcula dirección, objetivo, horario y recorrido sin consultar a nadie y en milisegundos. Detalle, reglas y medición: [Intérprete Python](interprete_python.md).

## Seguimiento de la proyección de la hora siguiente (decisión 121)
En cada corte Broker guarda lo que el nivel 2 previó para la hora siguiente de cada empresa y lo compara con lo que hizo el precio.
1. Iniciar una simulación con cualquier motor y esperar dos o tres cortes.
2. En el gráfico de la empresa, la línea punteada azul «Proyección HH:MM» sale del último corte y llega una hora más adelante. Al pasar el mouse se ven el resultado y los motivos.
3. Tocar un corte anterior: la línea pasa a ser la de ese corte, encima de lo que pasó de verdad. Al pie del recuadro del corte, «Proyección de la hora siguiente» muestra el error medio y si acertó la dirección; al desplegarlo, los motivos.
4. En la cabecera del gráfico, «Proyecciones: N · error medio · dirección» resume las horas ya cumplidas de la empresa.
5. El botón «Proyección», debajo del gráfico, la oculta o la muestra (se recuerda por usuario).
Pruebas: `python -m pytest -q tests/test_seguimiento.py`.
