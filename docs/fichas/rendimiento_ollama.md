# I-063 · Laboratorio de rendimiento de Ollama (21/12/2026)

**Estado:** pruebas autorizadas por el titular, no cambio funcional aprobado.
**Rama:** `laboratorio_ollama-rendimiento` desde `version-1` (9424b22). **Destino eventual: version-1**, solo cuando el titular elija las alternativas y autorice integración. Excepción específica al procedimiento normal; main/develop no se modifican. Issues [#55](https://github.com/robertosl77/broker/issues/55), [#69](https://github.com/robertosl77/broker/issues/69), [#70](https://github.com/robertosl77/broker/issues/70). Coordinar I-067/I-068/I-069, sin introducir un segundo contrato operativo de noticias.

## Objetivos acordados

- Objetivo máximo: **60 s de tiempo transcurrido por empresa y corte**, considerando N2, N3 y las revisiones que correspondan; separar medición de análisis de noticias fuera del corte y cuantificar su contención/consumo. No reducir calidad de proyección/decisión para cumplir el tiempo.
- Ideal adicional: 2–3 minutos para 20 empresas, con margen frente al intervalo configurable de 10 minutos. Un minuto por empresa secuencial no basta para esa escala; medir ciclo completo y p95/máximo de cada empresa, no promedios aislados.
- Optimizar para el hardware del titular; 8B actual como referencia, 3B alternativo si conserva calidad y no deriva a CPU. Probar contexto 8192/4096 sin truncamiento; comparar frío/caliente, permanencia del modelo, longitud de salida, instrucciones, 1/2 consultas simultáneas. Los hilos no crean otra GPU: medir throughput, cola, VRAM y tiempo de pared, no suponer aceleración lineal.
- Analizar noticias al variar evidencia relevante por empresa **y rubro**; pueden tener signos opuestos. Probar primero Ollama, fuera del corte; evaluar alternativa configurada Gemini si es insuficiente. No tocar cuotas, claves ni el trabajo V2 #64; una tarjeta específica de selección es una opción pendiente, no una decisión. Medir carga de preparación y competencia por GPU frente a cada corte, sin ocultarla.
- Prioridad elevada: proyectar una sola vez por instrumento/corte; recuperar extremos de cada escenario sin mezclar recorridos y considerar orden temporal. Preservar I-037 y decisión 100 hasta aprobación explícita; actualización integral de bases, contrato, esquema, manual y pruebas al seleccionar solución.
- Prioridad elevada: evitar N3 cuando una condición determinística es suficiente, sin suprimir revisiones ni convertir datos faltantes en una decisión favorable. Conservar controles, evidencia, latidos, I-040 y ausencia de órdenes reales.

## Primera entrega experimental

El motor conserva los prompts, contratos y agenda. Solo se amplió telemetría de Ollama en esta rama (carga, evaluación del prompt, generación, caché, reenvíos y tiempo fuera de total reportado; este último puede incluir cola/transporte). No se habilitó una estrategia alternativa en el motor.

El laboratorio de consola usa datos ficticios, no consulta Gemini, no abre DB y no crea órdenes. El perfil `analizado` usa un prototipo de análisis por rubro compartido y empresa, con cache en memoria aislado por cuenta/ámbito/huella/modelo/contexto/versión de prompt. La evidencia de igual contenido puede reusarse aunque avance la versión global; invalida cambios relevantes y vencimientos y no usa análisis posterior al corte. Los IDs de los casos ficticios son solo ilustrativos; persistencia real, IDs estables, trazas de rutas/fuentes, vigencia derivada del grafo, I-040 y scheduler fuera de corte se deben completar junto con #69. Los resultados del laboratorio se guardan opcionalmente como JSON local; no acreditan calidad del producto ni backtest histórico.

La proyección común usa el constructor y conversiones de N2, un prompt/esquema experimental de recorrido compartido, y deriva dos resultados. Extremos no defendibles quedan nulos; rechaza puntos fuera del corte/horizonte/escala y recorridos desordenados. El filtro conservador de N3 solo se prueba para compras con escenarios completos sin rebote posterior a su mínimo; todas las alternativas y su orden importan; revisión de órdenes no se omite. No autoriza ninguna política de inversión nueva.

## Evidencia inicial

13 pruebas unitarias pasaron: proyección compartida, conversiones y contratos, alternativas, cronología, objetivo no defendible, filtro y revisiones, signos contradictorios, identidad/reuso, corte y caducidad, referencias, telemetría. Transporte IA sustituido por fixtures. No hay Ollama ni dependencias completas del motor en el entorno de prueba (se usó un sustituto mínimo de requests únicamente para importar los módulos puros); no se ejecutó la suite completa ni se midió GPU real.

En carga sintética de capacidad con 20 instrumentos (5 curvas ficticias de Broker + 15 variantes artificiales), ambos lados, una revisión por lado adicional y dos repeticiones, perfil analizado, sin rebote, 621 llamadas simuladas exitosas, incluyendo 21 preparaciones de noticias (20 empresas + 1 rubro). Por barrido: 120 consultas actuales, 100 proyección común, 80 común + filtro. Son conteos de un escenario de estrés, no tiempos de inferencia; en un corte real, la existencia de una orden de compra pendiente excluye una compra nueva, y el filtro no siempre aplica. El segundo barrido reutilizó los 21 contextos sin volver a inferir noticias. Se ejecutó además una matriz ficticia de 5 empresas y cuatro perfiles: 326 llamadas sin fallos. El laboratorio ensaya hilos a través del cliente; esto no prueba que el servidor Ollama procese en paralelo.

## Criterios antes de aprobar

1. Ejecutar sobre la PC del titular una prueba real emparejada con el 8B actual, una empresa y luego varias. Registrar versión, modelo, contexto, GPU/CPU efectiva, entradas/salidas, duración por fase, tiempos completos por empresa y por corte, errores, truncamientos, p95 y máximo. Mantener un caso control sin filtro.
2. Variar un factor a la vez (contexto, permanencia, modelo, paralelo, proyección común, filtro, análisis precalculado); repetir en cortes y cargas representativas. No concluir por una muestra pequeña. Separar preparación de noticias del costo intradiario, medir el coste completo cuando coinciden.
3. Comparar contratos y resultados con datos idénticos al corte; reproducir I-069 con datos históricos verificables y conservar resultados originales. Evaluar dirección, extremos, orden, tiempos, error de precio, referencias, abstenciones, validaciones/revisiones; no considerar una mejora la pérdida de información, errores de escala, salidas inválidas o una clasificación inventada. Acordar tolerancias y muestra antes de calibrar.
4. Con el titular seleccionar solo cambios que mantienen/mejoran calidad y rendimiento, documentar las bases afectadas. Nunca integrar automáticamente. Sin pruebas en hardware real, estado pendiente.


## Medición real 01 · PC del titular (21/12/2026)

Mismo modelo Granite 4.2 8B (Q4_K_M, 8.8B parámetros), Ollama 0.40.25, contexto 8192, runner llamacpp. Reportado cargado antes/después; size y size_vram iguales a 6.567.525.088 bytes. No implica uso efectivo de GPU al 100% durante inferencia. Una empresa EDN, fixture, perfil completo, sin revisiones, un hilo.

| Flujo | Primera consulta | Bytes sistema + usuario | Bytes noticias | Tiempo de espera | Resultado |
| --- | --- | ---: | ---: | ---: | --- |
| actual | N2 COMPRA | 20.742 | 15.055 | 180,000 s | timeout; empresa 188,282 s |
| comun | N2_COMUN AMBAS | 20.604 | 15.055 | 180,016 s | timeout; empresa 180,109 s |

Ambas pruebas fallaron en la primera inferencia; sin respuesta completa, sin tokens ni desglose de fases, sin N3 y sin comparación de calidad. Dos registros ERROR por ejecución corresponden a una consulta fallida y su validación propagada: no son dos consultas. El menor tiempo de pared del grupo común no acredita aceleración. Las noticias representan ~73% de los bytes de entrada; hipótesis de costo elevado del contexto, todavía no causa comprobada. No extender el timeout como solución.

Siguiente control: mismo modelo/contexto/corte/empresa/flujo actual, COMPRA únicamente, perfil sin-noticias, timeout de seguridad 90 s para limitar la espera. Si falla también, comprobar una consulta mínima y carga/cola/actividad de GPU antes de cambiar arquitectura. Si responde, comparar perfil resumen y luego evaluación precalculada y flujo común. Mantener calidad, no usar resultados sin noticias para operar. No integrar cambios.


## Medición real 02 · Control sin noticias (21/12/2026)

EDN ficticia, misma configuración 8B Q4_K_M, 8192, modelo cargado, N2 actual COMPRA, timeout 90 s. La primera consulta devolvió JSON pero **no pasó la validación semántica del laboratorio**; no hubo N3.

| Métrica | Resultado |
| --- | ---: |
| Entrada sistema + usuario | 5.166 bytes |
| Tokens entrada / cache | 2.002 / 4 |
| Carga | 0,019 s |
| Evaluación prompt | 16,160 s |
| Generación | 59,980 s |
| Tokens salida / velocidad | 1.428 / 23,81 tokens/s |
| Total servidor / pared consulta | 76,739 / 76,766 s |
| Tiempo de empresa (interrumpido antes de N3) | 76,860 s |

Generación ~78% del tiempo de servidor; la carga no es el cuello de botella en esta prueba. El razonamiento explícito no estaba activo (thinking_chars=0) y finalizó por stop. En el escenario principal el objetivo declarado 1235,00 no aparece en su recorrido (mínimo 1236,80); en el alternativo 1238,00 tampoco coincide con el mínimo 1238,20. Ambos momentos de objetivo son texto libre en vez de horarios de los extremos. Error de consistencia, no error de sintaxis JSON; no se acredita una proyección válida ni ahorro de ciclo. La entrada de noticias agrava el problema pero quitarla no basta para cumplir 60 s.

Siguiente experimento autorizado de la rama: `comun-breve` conserva dirección, escenarios, fundamentos, incertidumbre, invalidación y defendibilidad, solicita solo los hitos futuros relevantes (HH:MM local, precio en pesos, tipo breve), no repite punto conocido de corte ni extremos calculables. Python reconstruye fecha/zona y precio inicial, convierte unidades y deriva los mínimos/máximos por escenario, con sus momentos; sin inventar hitos o fuentes. No limita artificialmente cantidad de escenarios ni puntos, pide explicación concisa sin duplicar evidencia; no se usa num_predict para truncar. El validador rechaza hora, escala, falta de evidencia o inconsistencia. `--solo-n2` permite medir proyección y validar ambos contratos sin esperar N3; no evalúa el objetivo total de 60 s por empresa. Comparación breve vs actual es exploratoria (cambia flujo y representación); después emparejar contra común no abreviado y verificar precisión I-069. No se modificó N2/N3 operativo.

Pruebas locales del laboratorio: 18 unitarias OK (5 nuevas de expansión de formato y casos inválidos); 106 consultas fixture, 160 validaciones N2 sin error en matriz de cinco empresas y cuatro perfiles/flujos, incluyendo preparación de noticias. Sin GPU real ni suite completa; medir formato breve en PC, luego separar costo de N3 y probar contexto noticioso compacto.


## Flujo `express` (21/12/2026, Claude)

Laboratorio, sin tocar el motor. Ataca lo que mostró la medición 02 (generar la respuesta = 78 % del tiempo):

| Cambio | Antes (flujo actual) | Express |
| --- | --- | --- |
| Consultas por empresa y corte (compra + venta, con revisión) | 6 (2 N2 + 2 N3 + 2 revisiones) | **1** |
| Salida del N2 | recorrido ISO completo, objetivo, momento, incertidumbre, fundamentos e invalidación en texto (1.428 tokens medidos) | dirección + puntos de giro `HH:MM`/precio + invalidación numérica + `usa` (lista cerrada) + una frase de ≤ 20 palabras |
| Entrada | JSON con el prompt largo del N2 (~9 KB con noticias analizadas) | texto compacto: una línea por técnica, curva como lista de precios, una línea de noticias por ámbito (~2,7 KB) |
| Mínimo y máximo | los escribe el modelo (en la medición 02 no coincidían con su propio recorrido) | los calcula Python del recorrido del modelo, con su horario |
| Nivel 3 | una consulta por intención y otra por orden pendiente | **Python** con las mismas reglas que hoy se le dictan al modelo (proponente determinístico vigente) |

- Las instrucciones fijas van primero y son iguales para todas las empresas: Ollama puede reutilizar su caché del prompt (`prompt_eval_cached_count`).
- Python rechaza: horas fuera del corte o después de 16:30, puntos desordenados, precios fuera de escala, proyección sin motivo o sin evidencia citada, falta de escenario principal. Un rechazo es error (I-040), no espera.
- Con estado PARCIAL los objetivos quedan nulos; con INDETERMINADO no hay escenarios. No se trunca la salida con `num_predict`.
- Inventario (sin IA), 5 empresas, perfil analizado, con revisión: actual 6 consultas por empresa y ~9,2 KB por consulta N2; express 1 consulta y ~2,7 KB.
- Pendiente medir en la PC del titular: tiempo por empresa, validez de la salida y comparación de calidad con el flujo actual sobre el mismo corte (I-069). Estimación previa (no medida): ~150 tokens de salida ≈ 6–8 s más la lectura de la entrada.
- Para integrar al motor haría falta decisión del titular: el nivel 3 dejaría de consultar a la IA (hoy decisión 85 y siguientes).
- Observación: en la medición 02 la lectura de la entrada fue de ~124 tokens/s (2.002 tokens en 16 s), lenta para esa placa; conviene revisarlo aparte (backend Vulkan, contexto 8192).
- **Medición real express 01 (21/12, PC del titular):** 84,6 s, pero lectura de la entrada 5,6 s (933 tokens) y escritura 4,8 s (135 tokens, 28 tokens/s). Los ~74 s restantes fueron de Ollama preparando la gramática del esquema (`anyOf` para admitir null en los escenarios). La medición 02, sin `anyOf`, tuvo menos de 1 s de diferencia. Corregido: principal siempre objeto y `alternativos` como lista, sin `anyOf` ni `additionalProperties`. La salida fue PARCIAL sin principal y Python la rechazó; con el esquema nuevo el principal es obligatorio.
- **Medición real express 02:** 41 s sin errores (lectura 6,9 s; escritura 17,4 s para 466 tokens; ~16,6 s de preparación de la gramática JSON). El modelo armó una grilla de 11 puntos cada 15 min en vez de solo los giros, y respondió PARCIAL, así que quedaron sin objetivos y el nivel 3 no fue evaluable. Cambios: respuesta en líneas de texto sin esquema (Python la valida igual de estricto y un formato roto es error), como máximo 5 puntos que sean giros, y la duda va en la confianza, no en el estado. `--formato-express json` conserva la variante JSON para comparar.
- **Medición real express 03 (texto):** sin errores; lectura 6,8 s y escritura 4,8 s (129 tokens), pero 75 s en total. Error mío: el modelo copió los valores del ejemplo del prompt; se reemplazó por marcadores `<…>`. Los ~64 s sin explicar aparecen también sin esquema, así que no eran (solo) la gramática: sospecha de espera en cola de Ollama por otro proceso (Broker corriendo). El script ahora registra `primer_fragmento_s` y `sin_explicar_s`.
- **Medición real express 04 (Broker apagado):** **10,9 s en total** (lectura 5,8 s de 1.112 tokens, 355 reutilizados de caché; escritura 4,1 s de 126 tokens a 30 tokens/s; 0,9 s de diferencia). Confirmado: los 16–74 s anteriores eran espera en cola porque el servidor de Broker usaba Ollama al mismo tiempo. Formato de texto correcto y sin copiar el ejemplo. Falló la validación porque citó «medias_moviles», «macd» y «curva_5min» en vez de los nombres exactos: ahora la entrada lista la evidencia disponible y Python acepta el nombre sin el marco o con agregados; lo que no existe se descarta.
- Consecuencia de diseño: Ollama atiende una consulta por vez. Si las noticias (I-068) o algo más usan Ollama durante el corte, el corte espera; hay que medirlo o programarlas fuera del corte.
- **Medición real express 05 (5 empresas, sin noticias, Broker apagado):** **41,7 s el corte completo**; 5,2 s a 9,4 s por empresa (p95 9,4 s). Las instrucciones fijas quedan en caché entre empresas (621 de 1.149 tokens). Escritura ~140 tokens a 30 tokens/s ≈ 4,6 s; lectura de la parte nueva ≈ 4,3 s (~125 tokens/s, lenta para la placa: revisar aparte). Proyección para 20 empresas ≈ 3 min. 4 de 5 válidas; AAPL escribió «abajo ->» (resto del marcador) y se rechazó: ahora «-», «->» o vacío = sin precio. YPFD y AAPL respondieron PARCIAL → nivel 3 no evaluable. Calidad: algunos motivos contradicen los datos (p. ej. «RSI en sobrecompra moderada» con RSI neutral); falta la comparación de calidad contra el flujo actual (I-069) antes de integrar.
- **Medición real 06 (preparación de noticias, formato original):** rubro 42 s; EDN 88 s (lectura de 5.166 tokens = 70 s, ~73 tokens/s; escritura 440 tokens = 17 s); GGAL agotó los 90 s. Esto no frena el corte si corre una vez por hora fuera de él, pero ocupa la única cola de Ollama: un corte que coincida espera. Se agregó `analizar_contexto_express` (usado con `--flujo express`): un hecho por línea con su impacto, descripciones repetidas referidas a la primera, respuesta en 7 líneas de texto con hasta 5 IDs clave. Inventario: entrada media de 13,2 KB a 4,2 KB. Mismo contrato de salida y mismas validaciones (IDs existentes, signo con evidencia).
- **Medición real 07 (5 empresas con noticias analizadas, todo express):** preparación de noticias (rubro + 5 empresas) **92,9 s**, entre 12,5 y 17,7 s cada una, sin errores (antes: 42–88 s cada una y agotamiento del tiempo). **Corte de 5 empresas con noticias: 39,9 s**, entre 7,3 y 8,5 s por empresa, sin errores; las instrucciones fijas salen de caché (1.106 tokens). Problema de calidad: 4 de 5 respondieron PARCIAL (con recorrido BAJISTA) y el nivel 3 quedó sin objetivo. La estrategia (PR3) dice «sin objetivo defendible, INDETERMINADO»: el formato express ya no ofrece PARCIAL; la duda va en CONFIANZA. Siguen apareciendo motivos que no coinciden con los datos (RSI 65,65 llamado «sobrecompra» con umbral 70): revisar en la comparación de calidad.
- Se revirtió la quita de PARCIAL (commit 1b6592d): el titular recordó que la calidad no se negocia; cambiar el estado que puede devolver el modelo altera la salida y no estaba medido. Nueva herramienta `scripts/comparar_calidad.py` (actual vs express, mismos cortes, medidos contra el resto real del día del escenario). Integrar solo si la calidad es igual o mejor.
- **Comparación 01 (3 empresas × 11:30 y 14:00):** el flujo actual quedó 0 de 6, porque todas sus proyecciones N2 fallaron la validación estricta del laboratorio: objetivo que no es el extremo de su propio recorrido, horario del objetivo que no corresponde y horas que no son ISO. El motor hoy solo exige el contrato, así que las habría aceptado. La comparación no era justa, porque express se valida estricto por construcción. Ahora `comparar_calidad` corre con `--validacion produccion`: sigue como el motor y anota los defectos semánticos aparte (`con_defectos_semanticos`). Express: 6 de 6 válidas, error medio del mínimo 0,96 % y del máximo 1,84 %, 1 contradicción con el RSI, 8,8 s por empresa.
- **Comparación 02 (3 empresas × 11:30 y 14:00, validación de producción):** 6 casos por flujo.
  | Métrica | Actual | Express |
  | --- | ---: | ---: |
  | Segundos por empresa | 167,6 | **9,2** |
  | Válidas | 6 | 6 |
  | Con defectos semánticos (objetivo fuera de su recorrido, horas no ISO) | 6 | **0** |
  | Error medio del mínimo | 1,11 % | **0,96 %** |
  | Error medio del máximo | 2,53 % | **1,84 %** |
  | Dirección acertada (por proyección) | 6/12 | 2/12 |
  | Contradicciones con el RSI (métrica corregida) | 1 | 1 |
  | Compras propuestas / ejecutadas / suba máx. media | 6 / 5 / 2,23 % | 2 / 2 / 1,65 % |
  - El flujo actual dio **siempre** ALCISTA en la proyección de compra y BAJISTA en la de venta, para la misma empresa y el mismo corte: se contradice. Su 6/12 en dirección viene de eso, no de acertar. Express tuvo una sola proyección por empresa: acertó 1 de 6 empresas (el precio subió en 5 de 6 casos y express proyectó baja en 4).
  - La primera versión de la métrica de contradicciones contaba negaciones («sin sobrecompra») como afirmaciones: el actual daba 6 falsos positivos. Corregida.
  - Conclusión provisoria: express es igual o mejor en extremos y coherencia, y peor en dirección. La muestra es chica (6 casos, un día sintético): no alcanza para afirmar «igual o mejor». Siguiente: 3 días × 3 horas × 5 empresas.
- **Regla del titular (21/12):** la IA es el motor interpretador y se queda; reemplazarla por Python solo vale si iguala o mejora su calidad, y no se vuelve a proponer quitarla. Por eso el flujo express ahora consulta a la IA también en el nivel 3 (`--n3-express ia`, valor por defecto): mismas reglas que el prompt vigente, entrada en texto (~200 bytes) y respuesta en 6 líneas, validada con `proponente.validar` / `validar_revision` del motor. `--n3-express python` queda solo para comparar. Por empresa: 1 consulta N2 + 1 N3 por intención (+ revisiones), en lugar de 2 N2 + 2 N3.
- Virtual de la empresa (solo CPU, decisión 119 d): con el flujo actual y granite4.2:3b, 529 s el corte de 5 empresas y 5 proyecciones INDETERMINADO. Se mide express ahí con `--modelo granite4.2:3b`.
- **Virtual, express 01 (granite4.2:3b, solo CPU, 5 empresas, sin noticias):** **94,5 s el corte** (contra 529 s del flujo actual en la misma virtual): N2 ~14 s por empresa con caché (lectura ~80 tokens/s, escritura ~15,7 tokens/s; la primera empresa 36,9 s porque cargó el modelo, 11,7 s). Las 5 respondieron INDETERMINADO, igual que con el flujo actual: es el modelo 3b, no el formato. Además dejó los marcadores en PRINCIPAL y el lector lo tomó como error: corregido, con INDETERMINADO los recorridos se ignoran (como ya decía el contrato). Siguiente: granite4.2:8b en la virtual (el mismo modelo con el que se midió la calidad en la PC); estimado sin medir ~35–40 s el N2 por empresa en CPU.
- **Virtual, express 02 (granite4.2:8b en CPU, 5 empresas):** las 5 proyecciones salieron COMPLETO (el 3b daba INDETERMINADO). N2 ~36 s por empresa (lectura ~35 tokens/s, escritura ~7 tokens/s; carga inicial 22,8 s), N3 ~14 s por consulta. Corte de 5 empresas: 322,6 s, aunque 4 empresas cortaron en el N3 de compra. **Error mío:** al resumir el prompt del N3 omití la regla «Cantidad: entero mayor que cero» y el modelo puso CANTIDAD 0 en las compras; restituida. Estimado del corte completo sin errores: ~66 s por empresa (N2 + 2 N3) ≈ 5,5 min las 5 (no medido). Persisten motivos que citan cosas que no recibió («ruptura confirmada»).
- **Virtual, express 03 (8b en CPU):** **375 s el corte de 5 empresas** (6,3 min; ~67 s por empresa: N2 ~37 s + N3 ~15 s por intención). 4 de 5 sin errores; EDN volvió a poner CANTIDAD 0 (primera consulta N3, sin caché): el marcador de la línea ahora dice explícitamente «1 o más con COMPRAR/VENDER/MODIFICAR». Las proyecciones son idénticas a las de la PC con el mismo modelo y temperatura 0: la calidad se puede comparar en la PC (con GPU) y vale para la virtual. Hallazgo de calidad del N3 con IA: en GGAL y PAMP vendió INMEDIATA por debajo del maximo_previsto, contra la regla (debía ser PROGRAMADA); hay que ver si el N3 actual comete el mismo error antes de concluir.

- **Comparación 03 (5 empresas × 3 horas × 3 días = 45 casos, PC del titular, granite4.2:8b):**
  | Métrica | Actual | Express | Sin mover el precio |
  | --- | ---: | ---: | ---: |
  | Segundos por empresa | 153,5 | **13,3** | – |
  | Error medio del mínimo | 1,00 % | **0,91 %** | 1,10 % |
  | Error medio del máximo | 2,01 % | **1,53 %** | 1,62 % |
  | Casos con defectos (objetivo fuera de su recorrido, puntos no evaluables) | 45 | **0** | – |
  | Compra y venta con direcciones opuestas en el mismo corte | 45 | **0** | – |
  | Contradicciones con el RSI | 12 | **5** | – |
  | Compra del nivel 3 que cumple la regla | 31 de 41 | **45 de 45** | – |
  | Venta del nivel 3 que cumple la regla | 14 de 45 | **30 de 45** | – |
  | Compras ejecutadas / suba máxima media posterior | 34 / 1,68 % | 33 / 1,56 % | – |
  - Dirección: express acertó 16 de 45 empresas y proyectó baja en 33, cuando el precio subió en 27. El actual responde siempre ALCISTA en compra y BAJISTA en venta, así que su «45 de 90» no mide nada. Express no demuestra que acierte la dirección.
  - «Sin mover el precio» supone que el mínimo y el máximo son el último precio. Express lo mejora por poco; en 30 de 45 su máximo es el último precio. El actual queda peor en el máximo: en 35 de 45 lo pone por debajo del último precio.
  - Venta de express: las 15 veces que el máximo previsto estaba por encima del último precio, vendió INMEDIATA diciendo que «ya alcanzó». En 13 de esas 15 el precio llegó después al máximo previsto.
  - Límites: escenario ficticio, y los cortes de un mismo día no son independientes. Compara los flujos entre sí; no mide capacidad de predicción (I-069).
- **Ajustes posteriores a la comparación 03 (solo laboratorio, sin medir con Ollama todavía):** (1) la regla de venta dice explícitamente cuándo es inmediata y cuándo programada, y la entrada trae hecha la comparación entre el último precio y el máximo; (2) las medias dicen «precio POR ENCIMA/POR DEBAJO de la media» en lugar de «relacion ARRIBA», que el modelo usó como argumento bajista (posible causa del sesgo, sin confirmar). `comparar_calidad` suma cumplimiento de la regla del nivel 3, direcciones opuestas y la vara «sin mover el precio». Se mide con `--flujos express` sobre los mismos 45 casos.

## Pasado a version-1 (22/12/2026, decisión 155)

Express es una opción de los niveles 2 y 3: `backend/nivel2/express.py` y `backend/nivel3/express.py`. El laboratorio de esta rama conserva su propia copia, con cierre 16:30, para poder repetir las comparaciones anteriores; un cambio del motor se hace en `backend/`. Siguen sin medirse con Ollama los dos últimos ajustes y los precios reales de IOL.
