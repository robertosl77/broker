# Nivel 2 · Proyector de precios

Motores: mecánico, Ollama, Ollama express o Gemini. El de prueba se retiró (decisión 139).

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
3. Intérprete caído o salida inválida: ERROR + incidencia CRITICA. Se interrumpe el corte (nivel 5, I-040).
4. Cada motor proyecta con las técnicas y las reglas de la estrategia vigente.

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

## Con Ollama express (decisión 155)

El mismo modelo local, con una consulta corta por empresa. En la PC del titular (granite4.2:8b) tardó 13 s por empresa contra 153 s de `ollama`, con menos error en el mínimo y el máximo; se midió con días simulados, falta con precios reales de IOL.

1. En **Parámetros › Motor de interpretación**, elegir «Ollama express» en **Intérprete del nivel 2** y en **Quién propone en el nivel 3**. La dirección, el modelo y el tiempo máximo son los mismos de Ollama.
2. El modelo devuelve un solo recorrido hasta el cierre. Python toma de ahí el mínimo (compra) y el máximo (venta), por eso alcanza con una consulta. Los dos precios se ven siempre; si el modelo solo prevé subas, el mínimo es el precio del corte, y al revés.
3. No lee noticias (leerlas tarda más que todo el resto del análisis). Para tenerlas en cuenta, usar Ollama o Gemini.
4. Un punto fuera del horario de la rueda se descarta y queda anotado en la incertidumbre. Una respuesta sin motivo, con horas desordenadas o con precios de otra escala interrumpe el corte, como con los otros motores.
5. Los demás autores que se ven arriba del gráfico siguen con el motor mecánico: no suman consultas.

Pruebas: `tests/test_ollama_express.py` (sin un Ollama real).

## Comparar los motores (decisión 161)

`scripts/comparar_motores.py` pone a mecánico, Ollama express, Ollama y un Ollama que razona ante los mismos casos: cada empresa en cuatro cortes de las últimas ruedas reales guardadas. No escribe en la base de Broker ni envía órdenes.

1. Tener Ollama abierto. Broker puede seguir abierto solo si no usa Ollama como motor; si lo usa, la prueba avisa y no empieza.
2. Desde la carpeta de Broker: `.venv\Scripts\python.exe -m scripts.comparar_motores`. Desde otra copia del código, agregar `--broker` con la carpeta de la instalación. Con `--simulado` usa días simulados: sirve para medir reglas, contradicciones y tiempo, no puntería. Si la rueda real se corrió en otra PC, tocar allí «Descargar jornada», copiar el archivo y agregar `--jornada` con su ubicación; ese archivo no lleva claves, saldos ni tenencias, y la base de esta PC no cambia.
3. Los dos motores lentos corren hasta cumplir `--minutos` (90). Con Ctrl+C se corta sin perder lo hecho, y el mismo comando sigue.
4. El resultado queda en `comparacion_motores.json`: solo precios del mercado y respuestas de los motores.

Pruebas: `tests/test_comparar_motores.py`.

## Con Gemini (decisión 90)
1. Verificar que el dueño tenga una conexión de Gemini activa en Parámetros › Motor de interpretación. Con varias claves, si una se queda sin cuota la misma consulta sigue con la siguiente (decisión 107); el corte se interrumpe solo si ninguna responde.
2. En **Parámetros › Motor de interpretación**, poner **Intérprete del nivel 2** = `gemini` (y, si se quiere, **Quién propone en el nivel 3** = `gemini`).
3. Iniciar una rueda simulada. Las mismas instrucciones, esquema y validaciones que con Ollama; en la prueba del 20/12 cada consulta tardó unos 2,5 s (Ollama, unos 29 s en la PC).
4. Si la cuota se agota (429), la clave es rechazada o no hay internet, el corte se interrumpe con una incidencia crítica. Para volver atrás, elegir `ollama` o `mecanico`.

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
4. En la cabecera del gráfico, «Proyecciones de (autor) N · Error medio · Dirección» resume las horas ya cumplidas de la empresa. El signo «?» explica cada número (decisión 158).
5. El botón «Proyección», debajo del gráfico, la oculta o la muestra (se recuerda por usuario).

### Con Murphy y con Elder: mínimo y máximo hasta el cierre (decisiones 183 y 197)
No muestran un recorrido. Dan el precio más bajo y el más alto que esperan hasta el cierre, limitados a lo que la acción se movió desde esa hora hasta el cierre en las últimas diez ruedas (decisión 198), sin decir cuál llega primero.
1. Elegir Murphy o Elder arriba del gráfico: del último precio salen dos líneas, una hacia «Mín.» y otra hacia «Máx.».
2. Mirar varios cortes seguidos: si el soporte (en Elder, la línea de abajo del canal) está lejos, el mínimo acompaña al precio en lugar de quedar fijo. Si está al alcance, puede repetirse.
3. En la cabecera, «Error del mínimo» y «Error del máximo» dicen cuánto se alejó. El «?» muestra lo mismo **con el cálculo anterior**. Cambian hasta que cierra la rueda.
4. En «Calibración», la columna «Error del mínimo / máximo» lo resume para todas las empresas; entre paréntesis, el cálculo anterior. Cuanto más bajo, mejor.
5. El detalle del corte separa las dos cosas: «Compraría en el soporte» es dónde operaría y «Proyección», lo que estima para el día.
Si la rueda termina antes de las 18:00, el rango sale más ancho de lo debido.

Pruebas: `python -m pytest -q tests/test_seguimiento.py`.

### Elder: selección de pantallas

En Parámetros, `tecnica.marea.indicador` elige EMA o MACD. Desde las decisiones 295–297, el Nivel 3 solicita las cuatro ondas con cualquier intérprete N2; el respaldo Estocástico lento corresponde al comparador mecánico N3, no a los motores IA. No hay selector del dueño. N2 recibe el oscilador en `estrategia.configuracion.parametros.oscilador_principal`, sin cambiar el contrato; calcula la segunda pantalla exclusivamente con esa lectura. Las otras permanecen informativas. Sin cobertura de la elegida, no activa compra ni reemplaza la señal. El rango mecánico conserva canal y alcance, sin inventar extremos específicos de cada oscilador. El log conserva la evidencia y el oscilador efectivo, y la calibración indica el usado. Ver [la base Elder](../estrategias/elder.md).

### Elder 1.2: pantallas y pronóstico independiente

El contrato N2 calcula las pantallas con Python para todos los motores. En
una compra, `onda_activa` indica el retroceso del oscilador y `activa` exige
también marea ascendente y gatillo/stop válido. `estado_pantallas` y
`estado_proyeccion` son independientes: si no hay pronóstico, queda el corte
sin objetivo estimado, no se inventa un mínimo/máximo. Si las pantallas
faltan, no habilitan una entrada nueva. Las IA solo complementan el pronóstico,
con `direccion_proyectada` separada de la marea. Ver
[corrección N2 fase 1](../estrategias/elder_correccion_n2_fase1.md).

### Aziz 0.5: nivel técnico y rango informativo

El mecánico mantiene sus metas técnicas, jugadas, stops y recorrido legado
para N3. Publica además `rango_informativo` separado, del corte al cierre
efectivo; el histórico de la misma hora tiene prioridad sobre volatilidad.
La calibración usa ese rango sin trayectoria, conserva los extremos
anteriores y anuncia si un soporte o resistencia está fuera del alcance.
Si no hay referencia técnica de un lado, ese extremo solo es estadístico
y no habilita una entrada/salida. Sin datos válidos no estima el rango.
Ver [auditoría Aziz](../estrategias/aziz_auditoria_n2_n3.md).
