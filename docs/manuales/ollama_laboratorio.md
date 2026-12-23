# Laboratorio Ollama · rama laboratorio_ollama-rendimiento

Ver la [ficha experimental I-063](../fichas/rendimiento_ollama.md). No iniciar el motor ni modificar parámetros de Broker para el inventario. Para mediciones reales, evitar que otro proceso o el motor de simulación compita por GPU en la prueba de referencia; medir esa competencia por separado. No descargar ni cambiar modelos automáticamente.

Desde la raíz de la rama en Windows, con el entorno de Broker preparado:

```bat
scripts\probar_ollama.bat --inventario --empresas 5 --flujo todos --perfil analizado --revision
.venv\Scripts\python.exe -m unittest discover -s tests -p test_ollama_experimentos.py
```

Medir primero el modelo actual con una empresa, ambos lados y una variante por vez. Ollama debe estar encendido y tener el modelo instalado:

```bat
ollama list
ollama ps
scripts\probar_ollama.bat --modelo granite4.2:8b --contexto 8192 --empresas 1 --perfil completo --flujo actual --repeticiones 3 --salida ollama_base.json
scripts\probar_ollama.bat --modelo granite4.2:8b --contexto 8192 --empresas 1 --perfil completo --flujo comun --repeticiones 3 --salida ollama_comun.json
```

- `--perfil`: completo (subgrafo), resumen (fixture compacto, no resumen IA real), analizado (consulta Ollama de noticias, reutilizada durante el ensayo), sin-noticias (control), todos.
- `--flujo`: actual, comun (una proyección para ambos lados), comun-filtro (además filtro N3), todos. Los dos experimentales requieren ambas intenciones.
- `--contexto 4096`, `--keep-alive 30m`, `--num-predict N`, `--modelo granite4.2:3b`: comparar uno por vez. Una salida truncada es fallo, no ahorro. No usar 3B como sustituto sin prueba de calidad.
- `--paralelo 2`: dos empresas concurrentes por cliente; el servidor puede encolarlas. Comparar contra 1, controlar VRAM, CPU y `ollama ps`. Si se quiere probar concurrencia del servidor, configurar Ollama separadamente de acuerdo con el equipo; este script no cambia variables del servidor.
- `--empresas 20`: 5 curvas ejemplo de Broker más 15 variantes artificiales para capacidad. No son cotizaciones reales ni muestra de calidad. `--revision` añade una revisión ficticia por lado además de la decisión nueva como carga de estrés; no replica la lógica exacta del ciclo.
- `--inventario --fixture sin-rebote`: prueba filtro sin inferencia. Sin `--inventario`, llama realmente al servidor; los datos siguen siendo ficticios.
- `--salida archivo.json`: guarda métricas de fase, tiempos por empresa/grupo y resultados de IA ficticios del ensayo. Mantener logs locales, no subir información personal. Se rechazan referencias inexistentes y resultados de contrato incorrectos; la validez del contrato no acredita predicción correcta.

Se puede repetir la matriz (con orden alternado de perfiles/flujos). El análisis de noticias del perfil analizado se prepara aparte antes del grupo, al primer uso; las repeticiones lo reutilizan si coincide el contexto. La hora sintética de disponibilidad del análisis corresponde al caso ficticio, **no** acredita que el análisis existiera en una rueda histórica real. Medir adicionalmente ambos procesos contendiendo en el equipo antes de tomar una decisión de arquitectura.

Objetivo: máximo 60 s por empresa y, como ideal, 2–3 min por barrido de 20 empresas; no confundir estos objetivos con resultados comprobados.


## Prueba N2 breve (tras actualizar la rama)

```bat
scripts\probar_ollama.bat --empresas 1 --perfil sin-noticias --flujo comun-breve --solo-n2 --timeout 90
```

`comun-breve` representa los hitos futuros con hora HH:MM y precio/tipo, reconstruye en Python el punto conocido y los objetivos. `--solo-n2` muestra VALIDACION_N2 para compra y venta, sin ejecutar N3 o revisiones. El grupo marca alcance solo_n2 y deja nulo el cumplimiento del ciclo completo. Comparar contra `--flujo comun --solo-n2` cuando sea necesario. No se truncó salida ni se redujo la calidad por un límite fijo.


## Flujo express (una consulta por empresa)

```bat
scripts\probar_ollama.bat --empresas 1 --perfil sin-noticias --flujo express --timeout 90
```

Compara con la medición 02 (mismo perfil sin noticias). Después: `--empresas 5`, y `--perfil analizado` para ver el costo con noticias analizadas. En el resumen, `N2_EXPRESS` es la única consulta a Ollama; `N3_PYTHON` y `N3_REVISION_PYTHON` son decisiones de Python, sin IA.


## Comparación de calidad: actual contra express

```bat
.venv\Scripts\python.exe -m scripts.comparar_calidad --empresas 3 --horas 11:30,14:00
```

Corre los dos flujos sobre los mismos cortes (Broker apagado) y los mide contra lo que el escenario ficticio hizo después del corte: validez, objetivos, error del mínimo y del máximo, dirección, contradicciones del motivo con el RSI, y decisión del nivel 3 con su resultado hipotético. También informa si la orden del nivel 3 cumple la regla (inmediata si ya llegó al objetivo, programada si no), si compra y venta proyectan direcciones opuestas y el error de suponer que el precio no se mueve. Con `--flujos express` mide solo express. Guarda `comparacion_calidad.json`; `--desde-archivo` recalcula el informe sin volver a consultar. El flujo actual tarda varios minutos por empresa. Criterio del titular: integrar solo si la calidad es igual o mejor.


## Nivel 3 del flujo express

Por defecto el nivel 3 también consulta a la IA (`--n3-express ia`), con respuesta breve en líneas. `--n3-express python` aplica las mismas reglas sin IA, solo para comparar calidad. En la virtual (solo CPU) agregar `--modelo granite4.2:3b`.
