# I-059 · Simulación dinámica y agenda horizontal

[Tarea #19](https://github.com/robertosl77/broker/issues/19) · [Manual V1](version-1.md) · [Orquestador](../fichas/orquestador.md) · [Maquetado](../fichas/maquetado.md)

## Alcance y uso

El titular aprobó una aplicación con una única pantalla y selector Simulación / Real. El simulador es un ambiente de prueba independiente, no una obligación de simular antes de operar ni una habilitación de operaciones reales. La vista Real informa por ahora que IOL no está conectado; nunca muestra cotizaciones, dinero u órdenes ficticias como reales. Cambiar de vista no inicia operaciones ni cambia el reloj o la pausa de la simulación.

1. Actualizar la rama version-1. Detener la aplicación, recompilar con `npm.cmd --prefix frontend run build` y ejecutar `scripts/iniciar.bat`. El arranque crea las tablas nuevas sin borrar las anteriores.
2. Ingresar con Google y seleccionar **Simulación**. Antes de iniciar una rueda se conserva la vista histórica ficticia anterior; ya no genera cortes con el reloj real.
3. Abrir **Hora simulada** y elegir **Hora inicial**, por ejemplo 10:00, y pulsar **Iniciar simulación**. Se crea una rueda con fecha local argentina del inicio (se permite fin de semana o feriado ficticio), una referencia de precio por instrumento si aún no hay rueda, y la agenda simulada vencida hasta ese instante. El reloj comienza a avanzar inmediatamente. El motor arranca con ella (decisión 210).
4. Si la hora real de inicio es 22:04, a las 22:05 el reloj virtual marca 10:01. La fórmula es ancla virtual + tiempo transcurrido desde ancla real, sin aceleración, persistida en el servidor. No depende de la pestaña; continúa aunque se cierre sesión, se cierre el navegador o se reinicie la aplicación. Se usa la zona America/Argentina/Buenos_Aires. La simulación sigue día tras día hasta que se elija Nueva simulación (decisión 131, más abajo).
5. Durante la ventana de prueba se publica un corte de las empresas en seguimiento cada diez minutos virtuales completos. Las barras de las curvas son de cinco minutos y solo se exponen barras hasta el corte. El worker revisa cada cinco segundos reales y el panel consulta cada cinco segundos. Cuando se visualiza el último corte, el panel avanza automáticamente; si se selecciona un corte anterior se mantiene esa selección. El cambio de cuenta o de rueda invalida la selección y consulta anteriores.
6. **Nueva simulación** se puede usar en cualquier momento (decisión 76): reemplaza la rueda activa y arranca enseguida (decisión 210); el botón Nueva simulación crea otro identificador y conserva la ejecución previa en base. En esta versión no hay selector de cortes: el gráfico muestra siempre la jornada completa hasta el último corte, con una línea vertical por cada corte; al tocar una línea se abre debajo la evidencia de ese corte (precio, media de 5 barras, variaciones, volumen y las operaciones decididas desde el corte anterior, con su motivo); el selector de ruedas archivadas queda pendiente. En pausa el reloj se detiene; al reanudar sigue desde ahí (decisión 131).

## Agenda de ejercicio

Los horarios son datos de prueba, derivados del ejemplo de [orquestador](../fichas/orquestador.md) (no son horarios de mercado verificados). No dependen de cada empresa. Seleccionar un círculo de la franja horizontal muestra el detalle, horario previsto, efectivo y próxima ocurrencia si corresponde.

| Evento | Horario virtual de prueba | Qué se hace realmente en esta entrega |
| --- | --- | --- |
| Grafo de noticias | 09:30 y cada 60 minutos hasta antes de cierre | Consulta real de Gemini según I-060; amarillo sin clave o ante fallo. Los grafos anteriores ficticios no cuentan como evidencia. Ver [noticias](noticias.md). |
| Inicio de rueda | 10:30 | Habilitación de ventana ficticia. |
| Históricos | 10:30 (o arranque posterior) | Curvas anuales sintéticas para los instrumentos de prueba. |
| Ciclo de análisis | Desde las 10:30, cada 10 minutos o lo elegido en Parámetros (decisión 185) | Barrido completo de los niveles 1 a 4 con el intermediario simulado; muestra el resumen del corte (decisión 73, [manual del nivel 5](nivel5.md)). Amarillo mientras el nivel 2 use el intérprete de prueba; rojo si el corte se interrumpe. |
| Cierre de rueda | 18:00 | Último corte de cierre; cesan nuevos cortes. |
| Calibración | 18:10 | Las estrategias comparadas con los precios simulados del día (decisión 156). |

Estados de agenda: pendiente, OK simulado, con incidencias/pendientes y error. El log registra el identificador abreviado de la rueda y la hora virtual; el timestamp del log corresponde al instante efectivo real. Los estados son persistidos por rueda, no inferidos únicamente por hora. Las tareas vencidas en el inicio se preparan como escenario de arranque, y durante una pausa no se simulan nuevos ciclos. No hay consulta ni envío a IOL. Gemini sí se consulta de forma real según I-060.

## Persistencia y aislamiento

`broker_sim_runs` guarda ambas anclas y propietario, `broker_sim_active` referencia la rueda actual por cuenta, `broker_sim_cuts` y `broker_sim_events` contienen cortes y fases por rueda. El acceso se deriva de la sesión y se verifica contexto de cuenta/rueda; las escrituras usan revisión y bloqueo de la cuenta. Se conservan las tablas de la vista histórica anterior, sin reutilizarlas como datos de producción. Al reiniciar el programa se conserva la ancla, pausa y datos; no se salta a un día real.

## Pendientes de desarrollo

Integrar el contrato de IOL real y un proveedor simulado equivalente, modelar órdenes, ejecuciones, reservas y saldos simulados bajo el mismo motor real de proyección/estrategia/decisión; no usar el guion estático histórico como motor. Versionar grafo para calibración, integrar históricos normalizados, Ollama, políticas de fallos, calendario y calibración reales, con sus frecuencias configurables. Sin órdenes reales hasta contar con controles y autorización. Añadir consulta de ruedas archivadas, más escenarios y pruebas de fallos. La entrega I-059 implementó el reloj 1:1, serie sintética dinámica y agenda visual; I-060 añade noticias reales y barra plegable.

## Pruebas

Compilación TypeScript/Vite, Ruff y pruebas de backend: reloj 22:04 → 10:00, fin de semana, barras hasta el corte y prefijo estable, no duplicación por concurrencia, pausa/reanudación sin reproducir cortes, reinicio de rueda, aislamiento por cuenta, cierre/calibración sin ejecución ficticia de estrategia. Pruebas de navegador actualizadas para selector, agenda, reloj y tamaño móvil; faltan ejecutar en Windows/Chromium real y verificar PostgreSQL.

## Velocidad del reloj (decisiones 122 y 157)
1. Abrir «Hora simulada» en la barra de arriba.
2. Elegir la hora inicial (las flechas la mueven de a media hora; también se puede escribir) y la **Velocidad**: «x1 · tiempo real», «1 s = 1 min», «1 s = 5 min» o «x10 · 1 s = 10 min» (cada segundo es un corte) o «x15 · 1 s = 15 min» (unos 30 segundos por día).
3. Tocar «Nueva simulación». El reloj y los cortes avanzan a esa velocidad, sin saltear cortes, y el panel se actualiza cada segundo.
4. Con el motor «mecánico», un día dura lo que marca la velocidad. Con IA (Ollama, Ollama express o Gemini) el reloj se detiene en cada corte hasta que termina la consulta y no saltea ninguno (decisión 162): el día tarda lo que tarden las consultas, a cualquier velocidad acelerada. En «x1 · tiempo real» no espera: un corte que se atrasa más de 10 minutos se omite. Si se atrasa, hace los cortes de a tandas: la pausa y el cambio de estrategia entran entre una y otra (decisión 264).
Pruebas: `python -m pytest -q tests/test_velocidad.py`.

### Hasta dónde llega la velocidad (decisión 310)

La velocidad elegida es un máximo: si la PC no llega a analizar los cortes a ese ritmo, no saltea ninguno y el reloj espera. Pesan la cantidad de empresas y cada cuánto decide el autor (Elder y Aziz, cada 1 o 2 minutos). Por eso «1 s = 10 min» y «1 s = 15 min» pueden tardar lo mismo.

- Al iniciar, el primer corte espera a las noticias: unos 12 segundos la primera vez, menos si se buscaron hace menos de una hora.
- La comparación entre estrategias usa menos núcleos mientras la simulación anda y se completa cuando termina.
- La ventana de Broker muestra solo lo principal; con `BROKER_LOG_CONSOLE=todo` muestra todo, y la simulación anda más lenta.


## Una curva nueva en cada simulación (decisión 126)
1. Abrir «Hora simulada» y tocar «Nueva simulación»: cada vez trae otra curva del día y otro gráfico anual para todas las empresas.
2. Para comparar un cambio de parámetro sobre la misma curva, tildar **Repetir la misma curva** antes de tocar «Nueva simulación».
3. El número que aparece en «Curva actual» identifica la curva. Con él y la fecha se genera el reporte corte por corte: `scripts\ver_jornada.bat 2026-12-21 murphy 4821` ([manual](ver_jornada.md)).
Entre dos barras de 5 minutos la curva tiene un precio por minuto, también inventado (decisión 174). Se ve en el gráfico y ejecuta las órdenes programadas; las técnicas miran solo los precios de cada 5 minutos.

Los precios inventados se mueven al azar, sin tendencia (decisión 206). Las simulaciones empezadas antes, con un número de curva menor que 10.000, suben solas cerca de 1 % por día y conservan sus precios: no sirven para juzgar una estrategia. **Repetir la misma curva** sobre una de esas repite también esa suba.

Pruebas: `python -m pytest -q tests/test_curva.py tests/test_vivo.py`.

## Los días anteriores de cada empresa (decisión 195)
1. En la lista de empresas, tocar una. Debajo de sus datos dice cuántos días reales hay, por ejemplo «20 días reales».
2. Tocar el ícono del **calendario** («Ver días anteriores»): se ve la curva de cada día, su precio final y cuánto cambió contra el día anterior. Se elige con las flechas, tocando la fecha para abrir el calendario (decisión 233) o tocando una curva chica.
3. En «Real» se ven además las compras y ventas que esa cuenta hizo en IOL ese día (decisión 209): verde compra, azul venta. En «Simulación» solo se ve la curva. La ventana es para mirar: las simulaciones se inician en «Hora simulada».

Broker trae de Yahoo los últimos 59 o 60 días de bolsa al agregar la empresa, cada uno con el detalle más fino que Yahoo todavía tenga: cada 1 minuto el último mes, cada 2 hasta unos 47 días corridos y cada 5 los demás (decisión 268). A las que ya estaban se los trae solo, y conserva los que Yahoo deja de dar. Yahoo cubre de 11:00 a 17:00, por eso el máximo es 80 %. A las 17:00 el día se da por terminado y lo que se vende en el día se vende antes. Lo vuelve a pedir una vez por día, por si Broker estuvo apagado (decisión 196); si algo falló, «Reintentar» lo pide en el momento.

Si dice «Yahoo no respondió», Broker prueba solo cada cinco minutos. Yahoo no es un servicio oficial y puede cortarse: lo ya traído queda. Mientras falle, la pestaña «Alertas» lo avisa (decisión 232). La consola dice el motivo; si es `SSLError`, ver «Problemas habituales» en `scripts/AYUDA.txt` (decisión 231).
Si la red de esa PC no permite entrar a Yahoo, los días se pueden cargar desde un archivo con `scripts/dias_anteriores.bat` (decisión 234; pasos en `scripts/AYUDA.txt`).

**Volver a cargar todo de una vez:** cerrar Broker y hacer doble clic en `scripts\recargar_dias.bat` (decisión 268). Prueba Yahoo, copia la base y recarga cada empresa que se sigue; al final dice cuántos días quedaron cada 1, 2 y 5 minutos. No toca lo grabado con IOL ni borra los días que Yahoo ya no da. Si se corta, se ejecuta de nuevo y pide solo lo que falta. La copia queda al lado de la base, con «antes-de-recargar» en el nombre: se puede borrar cuando todo esté bien.

Código: `backend/historial.py` y `scripts/recargar_dias.py`. Pruebas: `python -m pytest -q tests/test_historial.py tests/test_recargar_dias.py`.

## Un día real en lugar de la curva al azar (decisión 173)
1. Abrir «Hora simulada». Está todo en una línea (decisión 210) y debajo una frase dice qué va a hacer. En **Precios**:
   - **Todos los días reales**: desde el más viejo guardado hasta el último.
   - **Reales desde una fecha**: aparece «Desde». Tocar la fecha abre el calendario, con los días que tienen precios reales habilitados; las flechas pasan al día real anterior o siguiente (decisión 233).
   - **Al azar**: precios inventados desde el principio.
2. En **Al terminar**, con días reales:
   - **Parar al final de cada día**: en cada cierre espera a «Reanudar» para pasar al siguiente.
   - **Parar después del último día**: recorre todos los días seguidos y para. **Reanudar** sigue con el día real siguiente, si ya se sumó uno; si no, pregunta si se quiere seguir al azar.
   - **Seguir al azar después del último día**: no pregunta nada y sigue hasta que se la pare.

   Con precios al azar: «Parar al final de cada día» o «Seguir hasta que la pares».
3. Elegir hora y velocidad y tocar «Nueva simulación»: arranca enseguida, aunque la anterior estuviera en pausa. Si falta responder el aviso de Noticias, queda en pausa y lo dice.

Vale para todas las empresas en seguimiento, con un solo saldo; la que no tiene precios de un día no se opera ese día. El saldo y las acciones pasan de un día al otro. Al azar es la misma simulación y los precios parten del último cierre real. En «Tu plata hoy» se ve por separado lo ganado con días reales y al azar.

**Los primeros días** la estrategia puede no tener días anteriores que mirar. La lista dice «Todavía no opera», sin punto rojo (decisión 212). Elder empieza el segundo día real, cerca del mediodía.

**Para dejarla de noche:** se puede cerrar el navegador y apagar la pantalla. Tienen que quedar abierta la ventana de Broker (`iniciar.bat`) y la PC prendida, sin suspenderse. Si se cierra esa ventana o se apaga la PC, al abrir Broker la simulación espera en pausa donde quedó (decisión 271). A la velocidad máxima, un día simulado tarda unos 33 segundos si la PC da abasto.

Los precios al azar muestran cómo se comporta Broker y cuánto puede variar la cuenta. No dicen cuánto se va a ganar ni qué estrategia es mejor. No conocen feriados. Una empresa sin ningún día real no se opera.

Los días salen de lo que trae de Yahoo (sección anterior) y de lo que Broker graba: uno por cada rueda en la que esté abierto, con IOL conectado. Lo grabado por Broker vale siempre, y Yahoo completa las horas en las que estuvo cerrado, de 11:00 a 17:00 (decisión 268). Cada autor opera a su ritmo, nunca más rápido que los precios de ese día; con Elder y Aziz los días de 1 y 2 minutos tardan bastante más en simularse. La rueda de hoy aparece cuando termina.

**Para usar en esta PC un día grabado en otra:** en la otra, en «Real», tocar «Descargar jornada» después de las 18:10; en esta, abrir «Hora simulada», tocar el ícono de la flecha hacia abajo («Traer un día de un archivo») y elegirlo. Si la simulación no sigue alguna de esas empresas, lo avisa: hay que agregarla en Empresas.

«Al azar, repetir los mismos» aparece cuando la simulación actual es al azar. Para repetir una simulación con días reales, elegir la misma fecha.

Límite: IOL entrega un año de historia hasta hoy y Broker la renueva cada día. Cuanto más viejo sea el día elegido, menos cierres anteriores tiene. En el archivo de «Descargar jornada» la historia va completa.
Código: `backend/dia_real.py`. Pruebas: `python -m pytest -q tests/test_dia_real.py`.

## Acciones en juego (decisión 129)
Cada simulación nueva trae una o dos acciones muy movidas: abren con un salto de 2,5 a 5 %, se mueven el doble y operan más. Son las únicas que compra Aziz. Hacia dónde van después es al azar. La curva 0 no tiene.

También trae una acción en caída: cerró en su precio más bajo de 10 días y se mueve el triple. Es la que suele comprar Connors (decisión 130), en una de cada cuatro simulaciones. La venta llega días después: hay que dejar correr la simulación.

## Días seguidos (decisión 131)
1. Elegir la hora inicial y la velocidad, y tocar «Nueva simulación». No hay que hacer nada más.
2. Al azar, con **Al terminar** en «Seguir hasta que la pares», a las 18:30 simuladas pasa a las 10:00 del día hábil siguiente. Con «Parar al final de cada día» (decisión 157) hace el cierre y la calibración, y a las 18:10 queda en pausa como «Día terminado»; «Reanudar» hace el día siguiente y vuelve a detenerse. La barra muestra el día: «mar 22/12 · 11:20:00».
3. Los precios siguen desde el cierre anterior y lo comprado queda en cartera. En la empresa aparece «De días anteriores, sin vender» y, al costado del gráfico, el precio de esa compra («C1 del 22/12»).
4. «Pausar» detiene también el reloj. Si se cierra Broker, al abrirlo sigue desde el último corte.
5. El gráfico muestra el último día; los anteriores se ven en «Anual» por su cierre. De los días pasados no se guarda cada corte, solo el del cierre.

El reporte `ver_jornada.bat` con el número de curva reproduce solo el primer día.
Pruebas: `python -m pytest -q tests/test_dias_seguidos.py`.

## Lo mismo que en Real (decisión 156)

La pantalla y la operatoria son las de Real. Cambia la fuente: la curva es inventada, no hay conexión con IOL, la plata inicial sale de Parámetros y el reloj se puede acelerar.

- **Estrategias.** Los botones sobre el gráfico muestran la misma jornada según cada una, con su resultado, su proyección y sus decisiones. El punto verde marca la que opera, que es la de Parámetros. Las demás son solo para mirar y usan el motor mecánico (`backend/expertos_sim.py`). Con el reloj acelerado van detrás de la simulación, incluso días, y se completan solas: la simulación no las espera (decisión 273). Se calculan en procesos aparte (`backend/comparar_sim.py`): en el Administrador de tareas se ven varios `python` más mientras compara. Al reabrir Broker siguen donde quedaron, y lo comparado en la simulación anterior se conserva al empezar otra (decisión 281).
- **Empresas.** Escribir el símbolo en el buscador del bloque **Empresas** y tocar **Agregar**; **Archivar** (el ícono de la caja, en el detalle que se despliega al tocarla) la quita y desde **Archivadas** se vuelve a seguir. Entra o sale en el corte siguiente. Es una lista aparte de la de Real (`backend/empresas_sim.py`) y es de tu cuenta: cambiarla no toca la de las demás (decisión 168). No se comprueba en IOL: revisar que el símbolo esté bien escrito. No se puede archivar una que tu simulación en curso tenga comprada o con una orden pendiente; con «Nueva simulación» queda libre. Lo que tengan otras cuentas no frena (decisión 159).
- **Precio de partida de una agregada.** El último cierre que Broker tenga guardado de IOL o, si no hay, uno inventado.
- **Calibración (la tabla y la de la barra), «Copiar», «Descargar jornada» y «Lo que tenés»** funcionan igual, con los datos de la simulación.
