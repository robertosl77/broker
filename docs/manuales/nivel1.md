# Nivel 1 · Técnicas de análisis

Estado: primera entrega (decisiones 51 a 54, issue #40). Sin interfaz todavía.

## Qué hace
Calcula técnicas determinísticas en Python sobre datos que recibe y devuelve un JSON por técnica. No sabe si los datos son simulados o reales. No decide ni interpreta: el nivel 2 interpreta los resultados válidos.

## Estructura
```
backend/nivel1/
  contrato.py     formato de entrada y salida, estados, serie conocida al corte
  registro.py     catálogo de técnicas disponibles
  ejecutor.py     ejecuta una técnica o las que declara una estrategia
  tecnicas/       un módulo por técnica (medias_moviles, tendencia, soporte_resistencia, patrones_precio, rsi, macd, confirmacion_volumen: todo el catálogo de Murphy)
backend/simulation_inputs.py   traduce el escenario simulado al formato de entrada
```

## Entrada
```
{tecnica, parametros, corte, instrumento{simbolo, moneda},
 datos{ultimo{precio,hora}, intradiaria{marco,barras[]}, anual{marco,normalizada,version,barras[]}, grafo}}
```

## Salida
```
{tecnica, version, marco, parametros, corte, instrumento,
 estado: VALIDO | OMITIDO | FALLIDO, incidencia, codigo, motivo, cobertura{marco,requeridas,disponibles,desde,hasta},
 resultado, referencias_evidencia}
```

## Reglas
1. Las técnicas y sus parámetros las declara la estrategia (`nivel_1.tecnicas`, ver `docs/estrategias/murphy.json`).
2. Sin parámetro declarado la técnica se omite; no hay valores por defecto atribuidos al autor. Los parámetros generales de la estrategia con el prefijo de la técnica (`rsi_sobreventa` en `configuracion.parametros`) la completan; si la técnica declara el mismo parámetro, manda el de la técnica (decisión 110).
3. Solo se usa información disponible al corte: en 1D, días cerrados anteriores al del corte.
4. Lo declarado que aún no existe en el catálogo se omite con motivo.
5. Un fallo en una técnica no detiene las demás.
6. Todo resultado distinto de VALIDO es una incidencia (`incidencia: true`) con `codigo` (PARAMETRO_AUSENTE, DATOS_AUSENTES, COBERTURA_INSUFICIENTE, ULTIMO_AUSENTE, TECNICA_NO_REGISTRADA, MARCO_NO_ADMITIDO, PARAMETRO_INVALIDO, SIN_VARIACION, ERROR_INTERNO) y motivo. La gravedad no la decide la técnica sino la estrategia (obligatoria o complementaria). Registro central: `backend/central_log.py` (#50).

## Técnicas disponibles
| Técnica | Marco | Parámetros | Resultado |
|---|---|---|---|
| medias_moviles | 1D | `periodos` (lista de enteros) | medias, posición del último valor respecto de cada una, orden de la corta y la larga |
| rsi | 1D, 5min | `periodo` (entero); `sobreventa` y `sobrecompra` (opcionales, juntos) | `rsi` (0 a 100, dos decimales), `rsi_anterior`, `sentido` (SUBE, BAJA, IGUAL), `zona` (SOBREVENTA, NEUTRAL, SOBRECOMPRA; nula sin umbrales), `umbrales`, `hasta` |
| macd | 1D | `rapida`, `lenta`, `senal` (enteros, rapida < lenta) | `macd`, `macd_senal`, `histograma` y `histograma_anterior` (centavos), `histograma_sentido` (AMPLIA, REDUCE, IGUAL), `posicion` respecto de la señal, `linea_cero`, `cruce_senal` y `cruce_cero` (ALCISTA, BAJISTA o nulo), `hasta` |
| confirmacion_volumen | 1D, 5min | `dias` (1D) y `barras` (5min) | `volumen`, `volumen_promedio`, `relacion`, `sobre_promedio`, `precio` (SUBE, BAJA, IGUAL), `confirmacion` (CONFIRMA_SUBA, CONFIRMA_BAJA, SIN_CONFIRMACION), `hasta` |
| tendencia | 1D, 1W, 1M (y 5min para el gráfico) | `ventana`, `cantidad` | `tendencia` (ALCISTA, BAJISTA, LATERAL), `maximos_sentido` y `minimos_sentido` (SUBEN, BAJAN, MIXTOS), `maximos` y `minimos` usados, `soporte` y `resistencia` (valor de cada línea en la última barra), `linea_tendencia`, `ultimo_cierre`, `hasta`; con `cambio_de_rol` (opcional, decisión 242), `rol` de cada línea: SOPORTE o RESISTENCIA |
| soporte_resistencia | 1D, 5min | `ventana` (de la técnica de tendencia), `tolerancia_pct`, `toques` | `niveles` (valor, toques, último toque), `soporte` y `resistencia` más cercanos al último precio con `distancia_pct`, `ultimo`, `hasta`; con `cambio_de_rol` (opcional, decisión 242), `rol` de cada nivel |
| patrones_precio | 1D, 5min | `ruptura_pct`, `cierres`; `ventana` (de Tendencia), `tolerancia_pct` (de Soportes y resistencias), `dias` y `barras` (de Confirmación por volumen) | `patrones` (tipo, dirección, `estado`, `apto`, `motivos`, puntos, `ruptura`, `confirmacion`, `tendencia_previa`, `volumen`, `cuello`, `altura`, `objetivo` o nulo, `objetivo_alcanzado`) y `activo` (el que manda) |
| vwap | 5min | – | `valor` (precio medio del día según el volumen), `posicion` |
| medias_intradia | 5min | `exponenciales`, `simples` (listas) | `medias` con barras suficientes, `faltan`, `tendencia` |
| cierre_anterior | 1D | – | `valor`, `color` (ROJO o VERDE) |
| rango_apertura | 5min | `minutos`, `atr_dias` | `maximo`, `minimo`, `rango_valido`, `atr`, `ruptura`, `reciente` |
| patron_abcd | 5min | `barras_sosten` | `estado` (SIN_PATRON, FORMANDOSE, SOSTENIDO), puntos `a`, `b`, `c` |
| accion_en_juego | 5min | `brecha_pct`, `volumen_relativo`, `dias` | `brecha_apertura_pct`, `volumen_relativo`, `en_juego` (con Aziz es obligatorio para comprar, decisión 129) |
| caida_dia | 1D | `dias`, `caida_pct` | `cierre_anterior`, `en_minimo`, `limite`, `alcanzada` (Connors, decisión 130) |
| media_salida | 1D | `dias` | `nivel`, `valor`, `posicion`; el precio de ahora cuenta como cierre de hoy (Connors, decisión 130) |
| tendencia_semanal | 1D | `semanas` | `tendencia`, dos `picos`, dos `valles`, `perforo_el_valle`; solo semanas terminadas (Murphy en su plazo, decisión 285) |
| retroceso | 1D | `dias`, `compra_pct`, `espera_pct`, `limite_pct` | `minimo` importante, `maximo` desde entonces, `nivel` de compra, `limite` y todos los `minimos` confirmados (ídem) |
| ruptura_semanas | 1D | `dias`, `dias_recorrido` | `maximo` y `minimo` de las cuatro semanas previas, `rompio`, `recorrido` (ídem) |
| marea | 60min | `media`, `indicador`, períodos MACD | Pendientes de EMA e histograma MACD; `marea` elegida (Elder) |
| estocastico | 10min | `periodo`, `suavizado`, umbrales, ventana de divergencia | K y D lentos, zona y divergencias (Elder) |
| elder_ray | 10min | EMA, ventana de divergencia | Bull/Bear Power, retroceso y divergencias |
| williams_r | 10min | período, umbrales, ventana de divergencia | %R invertido 0–100, zona y divergencias |
| indice_fuerza | 10min | EMA corta/larga, ventanas de extremo y divergencia | Fuerza ponderada por volumen fiable, retroceso y divergencias |
| barra_previa | 10min | `barras` | `maximo`, `minimo`, `gatillo`, `stop`, `recorrido` promedio (Elder) |
| canal | 10min | `media`, `barras`, `contiene_pct` | `abajo`, `media`, `arriba`, `ancho_pct` (Elder) |

Las tres de Murphy en su plazo usan el mínimo y el máximo de cada rueda (bloque `extremos`) y, si faltan, el cierre.

Las siete de Elder leen el bloque `velas`: barras cerradas de 10 minutos y de una hora, con las de las 5 ruedas anteriores. `barra_previa` usa la de 2 minutos cuando hay precios minuto a minuto (`velas.minuto`, decisión 262).

Las seis anteriores a las dos de Connors son de la estrategia de Aziz (decisión 127). Como la curva trae un solo precio por barra, el VWAP usa ese precio; con máximo y mínimo usa el precio típico.

### Tendencia (Murphy, M:4)
Un cierre es máximo si supera a los `ventana` cierres anteriores y ninguno de los `ventana` siguientes lo supera (mínimo, al revés). Solo cuenta si ya tiene esas barras posteriores, así que la técnica reacciona con retraso: una suba fuerte sin retrocesos no cambia la tendencia hasta que se confirma un máximo o un mínimo nuevo. Se comparan los últimos `cantidad`: alcista si máximos y mínimos suben, bajista si bajan, lateral en otro caso. La línea de tendencia une los mínimos en una alcista y los máximos en una bajista, prolongada hasta la última barra. En el gráfico se corta en el borde del área de precios (decisión 160). Semanal y mensual agrupan los días cerrados (cierre del último día de cada semana o mes); con un año de datos el mensual casi nunca alcanza y se omite. El gráfico de la empresa dibuja la línea con esta misma regla sobre lo que se ve (intradiario o anual) y marca los puntos usados; en lateral dibuja los dos bordes. En «Semanal» y «Mensual» no la recalcula: muestra el resultado 1W o 1M de esta técnica (decisiones 180 y 181). Con Murphy, ventana 5 y cantidad 2 (aprobados por el titular, ajustables).

`rota` avisa que el último cierre perdió el último mínimo de una alcista (o superó el último máximo de una bajista), o cruzó su línea si tiene al menos tres toques, por más de la tolerancia de soportes y resistencias (decisión 134).

El RSI informa `divergencia` (BAJISTA o ALCISTA) comparando sus valores en los dos últimos máximos o mínimos del precio.

### Soportes y resistencias (Murphy, M:4)
Toma los máximos y mínimos confirmados con la misma regla y la misma `ventana` que la tendencia (la tarjeta lo aclara: «La ventana de máximos y mínimos se toma de la técnica Tendencia»). Los que quedan a menos de `tolerancia_pct` entre sí forman un nivel; cuenta si tiene al menos `toques` puntos. Máximos y mínimos se mezclan: un soporte roto pasa a ser resistencia. Informa el soporte más cercano por debajo del último precio y la resistencia más cercana por encima; si no hay niveles, la técnica es válida y lo dice (nulos). El gráfico dibuja esos dos niveles como líneas horizontales punteadas (soporte celeste, resistencia magenta, decisión 116) con el botón «═ Soporte y resistencia». Técnicas que comparten parámetros los declaran en `COMPARTIDOS` del módulo. Con Murphy: tolerancia 1 % y 2 toques (aprobados por el titular, ajustables).

### Patrones de precio (Murphy, M:5-6)
Doble techo, doble piso y hombro-cabeza-hombro (normal e invertido), sobre los máximos y mínimos alternados de la tendencia. «Casi iguales» = dentro de la tolerancia de soportes y resistencias; un patrón más bajo que esa tolerancia no se informa. Un doble techo o piso armado con puntos de un hombro-cabeza-hombro no se informa aparte, y si el precio supera el extremo del patrón queda anulado.

Estados (decisión 164):

| Estado | Qué pasó |
|---|---|
| FORMANDO | Ningún cierre cruzó el cuello |
| RUPTURA | Lo cruzó, todavía no de forma decisiva |
| CONFIRMADO | Lo cruzó por `ruptura_pct` (1 %) o, solo en días, con `cierres` (2) seguidos |
| SUSPENDIDO | Estaba confirmado y un cierre volvió a pasar el cuello; si lo pierde otra vez, vuelve a CONFIRMADO |
| FALLIDO | Lo recuperó con el mismo filtro. Es definitivo |

Un patrón es `apto` si está CONFIRMADO, tenía una tendencia previa que revertir y, en los alcistas, la ruptura vino con más volumen que el promedio. Lo que no se puede medir (NO_MEDIBLE, SIN_DATOS) se informa y no descarta. Solo un patrón apto tiene `objetivo` (regla PR1: la altura proyectada desde el cuello en el punto de la ruptura); a los demás `motivos` les dice qué les falta. `activo` es el apto más reciente que no llegó a su objetivo; si no hay, el más reciente que no falló.

El gráfico usa la misma regla (`frontend/src/patrones.ts`) y dibuja ese patrón con el botón «◇ Patrón»; `tests/test_patrones.py` comprueba con 300 curvas que los dos coincidan. Triángulos, banderas, cuñas y el resto quedan para V2 (I-071).

### RSI (Murphy, M:10)
Índice de fuerza relativa de Wilder: la primera media de subas y bajas es simple sobre `periodo` cambios y después se suaviza (media anterior × (periodo − 1) + cambio nuevo, dividido periodo). Hacen falta `periodo + 1` cierres. En 1D usa solo días cerrados, así que el valor no cambia durante la rueda; en 5min usa las barras hasta el corte, por lo que en los primeros cortes del día se omite por cobertura (con Murphy, 14 períodos: unos 75 minutos desde la apertura). Si el precio no se movió en todo el tramo se omite con SIN_VARIACION en vez de inventar un 50. Con Murphy: periodo 14, sobreventa 30, sobrecompra 70 (estos dos vienen de `configuracion.parametros`). El nivel 2 recibe el valor y la zona; la técnica no decide comprar ni vender. Murphy pide usar el oscilador subordinado a la tendencia (principio P3).

### MACD (Murphy, M:10)
Diferencia entre la media exponencial rápida y la lenta de los cierres diarios, su línea de señal (media exponencial de esa diferencia) y el histograma (MACD menos señal). Cada media exponencial usa el factor 2 / (n + 1) y arranca con la media simple de sus primeros n valores. Hacen falta `lenta + senal − 1` cierres (con Murphy, 12, 26 y 9: 34 días). Solo días cerrados, así que no cambia durante la rueda. Informa los cruces del último día (con la señal y con la línea de cero) y si el histograma se amplía o se reduce; no decide. Los importes van en centavos y el nivel 2 los pasa a pesos antes de enviarlos a la IA.

### Confirmación por volumen (Murphy, M:7)
El volumen debería crecer en el sentido del movimiento. Compara el volumen de la última barra (último día cerrado en 1D; última barra de 5 minutos hasta el corte en 5min) con el promedio de las `dias` o `barras` anteriores. Si está por encima del promedio y el precio subió respecto de la barra anterior, CONFIRMA_SUBA; si bajó, CONFIRMA_BAJA; si el volumen no supera el promedio, SIN_CONFIRMACION. Sin datos de volumen se omite con DATOS_AUSENTES; con volumen cero en todo el tramo, SIN_VOLUMEN. En la simulación el volumen diario es inventado, como el resto del escenario.

## Parámetros de las técnicas
Se ajustan en Parámetros › Técnicas del nivel 1 (solo el dueño): una tarjeta por técnica con sus parámetros. Los valores iniciales son los de Murphy; el volumen usa 20 días (pedido del titular) y 20 barras de 5 minutos (estimado). Lo guardado ahí manda sobre la estrategia (`tecnica.<id>.<parametro>`, decisión 113) y queda en el log de cada técnica, así la calibración sabe con qué valores se calculó. El período de las medias móviles también cambia las líneas del gráfico. Limitación de V1: los valores son únicos para toda la aplicación aunque se cambie de estrategia; en V2 serán por estrategia (I-072).

Pendientes: más patrones (I-071, V2), marcos 1W, 1M y 5min (#44), persistencia y log (#45), grafo (#46), ejecución puntual visible (#47), nivel 2 (#48).

## Cómo probar
1. Instalar dependencias de desarrollo: `pip install -r requirements-dev.txt`.
2. Ejecutar `python3 -m pytest -q tests/test_nivel1.py`.
3. Verificar que pasan los 29 casos (medias: cálculo, parámetro ausente, cobertura insuficiente, sin información posterior, técnica no registrada, fallo interno, estrategia de Murphy y datos simulados; RSI: valor de referencia, zonas, intradiario hasta el corte y omisiones; MACD: recta con retraso exacto, giro con cruce de la señal y omisiones; volumen: confirmación de suba y baja, intradiario y omisiones; ajustes del dueño; tendencia: alcista, bajista, lateral, sin información posterior y agrupación semanal; soportes y resistencias: niveles agrupados, ventana compartida y omisiones; patrones: doble techo, doble piso, hombro-cabeza-hombro y anulación).

## Registro en el log central
`central_log.record_level1(c, cuenta, resultados, day, mode, cut, strategy, strategy_version)` guarda por cada técnica un RESULTADO (con parámetros, cobertura y lo calculado, para la calibración) y, si no fue VALIDO, una INCIDENCIA enlazada. `central_log.follow(...)` cambia el seguimiento (ABIERTA, EN_REVISION, RESUELTA) sin borrar la causa. `central_log.query(...)` filtra por jornada, nivel, componente, tipo, código, instrumento y técnica; `pending=True` oculta las resueltas sin perderlas. Prueba: `python3 -m pytest -q tests/test_central_log.py`.

Ver [base Elder](../estrategias/elder.md) para parámetros, cobertura y origen del volumen.
