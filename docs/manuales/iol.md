# IOL: precios reales, sincronización y repaso de cierre

Decisiones [135, 136, 142, 143, 144, 145, 146, 147, 148, 149, 150, 151, 152, 158 y 174](../decisiones.md). Broker analiza cada corte con los precios reales de IOL. **Nunca envía una orden**: lo que decide se muestra como propuesta.

## Requisitos

- Tu usuario y tu clave de IOL (los mismos de la web). No hace falta contratar ni activar nada.
- Broker abierto, y la PC sin suspenderse, de 10:30 a 18:00 de lunes a viernes.
- Un motor elegido en Parámetros › Motor de interpretación (Ollama, Ollama express, Gemini o mecánico).

## Uso

1. Parámetros › **Mi cuenta de IOL**: usuario, clave y «Conectar». Si IOL los rechaza, no se guardan. Queda «Conectado a IOL con la cuenta …». Cada cuenta de Broker tiene una sola de IOL; para usar otra, tocá «Desconectar» y conectá la nueva.
2. Broker opera con la estrategia que elegiste en **Estrategia y plazo**. Es de tu cuenta: las demás tienen la suya (decisión 168). Las demás se miran en el gráfico y se comparan en la tabla de calibración, sin operar.
3. Pasá a **Real**. El primer corte sale pocos minutos después de recibir precios.

## Qué se ve

- **Precios en vivo**: Broker recibe cada operación de IOL apenas ocurre. La franja lo dice: «operación por operación» o, si esa conexión no anda, «uno por minuto». En ese caso el motivo queda en el Registro y Broker reintenta solo. En una empresa que opera poco, una parte plana puede ser real: no hubo operaciones.
- **Franja de estado**: verde, en orden; azul titilante, trabajando; ámbar, aviso; rojo, problema; gris, inactivo. «Pausar» detiene los análisis de tu cuenta; los precios se siguen guardando.
- **Resumen**: en Real es tu cuenta de IOL: saldo disponible, lo invertido (lo que pagaste por las acciones que todavía tenés), cuánto ganarías o perderías si vendieras ahora y «Tu plata hoy»: el saldo más tus acciones y CEDEARs al precio actual (decisión 203). No suma bonos, dólares ni lo que IOL acredita en 24 horas. Se lee solo cada minuto con la pantalla abierta. Si IOL se corta, queda el último dato con su hora, en ámbar. En Simulación, el mismo bloque muestra los valores simulados.
- **Órdenes**: tus compras y ventas en IOL del último año (las 50 más nuevas).
- **Propuestas**, en la barra de arriba: lo que Broker habría comprado o vendido. Se calcula con tu saldo de IOL, menos lo que ya tiene propuesto y sin cerrar. No se envía a IOL ni cambia tu saldo. «Espera el precio» es una compra o venta que se haría si la acción llega a ese valor.
- **Gráfico y decisiones**: la curva tiene un precio por minuto y, entre uno y otro, el mínimo y el máximo de lo operado (decisión 174). Suma puntos en cada corte (10 minutos). Lo que se movió el día ocupa la mayor parte del alto; si el mínimo o el máximo previsto quedan lejos, los renglones de los bordes están más apretados. Los precios escritos son exactos. La línea punteada es lo que prevé el nivel 2 con las reglas del autor que estás mirando, con el **mínimo** y el **máximo** previstos escritos. Con Murphy salen dos líneas, una hacia cada precio, porque no se sabe cuál llega primero (decisión 183). En los demás la hora es estimada; a la derecha del último precio, las horas tienen su propia escala. Si el autor no calcula alguno de los dos, no se inventa y el detalle del corte dice por qué; Connors no calcula ninguno. Si cambiás de estrategia, los cortes anteriores conservan la que tenían. Tocá un corte para ver por qué decidió.
- **Semanal** y **Mensual**, entre «Intradiaria» y «Anual»: un punto por semana o por mes, el último cierre, sin el precio de hoy. Los círculos son los máximos y mínimos que Broker compara; debajo dice si la tendencia es alcista, bajista, lateral o está rota, o que falta historia. Es igual en Simulación (decisiones 180 y 181). Murphy mira primero la mensual y, si no la puede calcular, la semanal.
- **Según cada estrategia**: los botones de arriba del gráfico muestran la misma jornada como la habría hecho cada una, con su resultado del día en pesos **en la empresa elegida** (decisión 158; el total de todas está en «Calibración»). El punto verde marca la que opera; elegir otro botón no la cambia. El azul titilante, que todavía se está calculando. Cambian la línea de proyección, sus dos precios y su acierto. Dos autores pueden coincidir en un precio si miran el mismo nivel. Se actualizan segundos después de cada corte. Al abrir Broker o cambiar empresas o parámetros se recalculan, y puede llevar unos minutos.
- **Calibración**: «En vivo» es lo que hizo Broker con tu motor. La comparación usa tus empresas, tu saldo de IOL y tus preferencias (decisión 168). Desde las 18:10 se suman las demás estrategias, recorridas con los mismos precios y el motor mecánico. Se van calculando durante la rueda, cada una a su frecuencia, y a las 18:10 solo se completa lo que falte (decisión 282).
  - *Error de precio*: entre paréntesis, lo que se habría equivocado quien dijera «no cambia». Broker sirve si es menor.
  - *Error del mínimo / máximo*: cuánto se alejaron de los reales, desde cada corte hasta el cierre. Con Murphy, entre paréntesis, el cálculo anterior (decisión 183). Reemplaza en Murphy al error de precio y a la dirección, que quedan con «—».
  - *Momento*: 100 es haber comprado en el mínimo del día o vendido en el máximo.
- **Historia diaria**: hasta 5 años, según lo que entregue IOL. Los años anteriores al último los usan solo la tendencia semanal y la mensual (decisión 179). Si una empresa cambió su cantidad de acciones, los precios anteriores se pasan a acciones de hoy, solo con cambios comprobados (YPFD, AAPL, NVDA, AVGO, MSFT, FCX y TSM; decisiones 177 y 179). Un CEDEAR nuevo, como GEV, empieza el día en que salió.
- **Lo que tenés en IOL**: tus acciones y CEDEARs en pesos y si Broker los vendería. Lo que compres a mano aparece en el corte siguiente.
- **Copiar NVDA** (el nombre cambia con la empresa): copia solo la empresa y la estrategia que estás viendo arriba, para pegarla en el chat con Claude. Es texto corto: la configuración con que se decidió, precios del día, los últimos 60 cierres diarios, un cierre por semana y uno por mes de toda la historia con su tendencia (decisión 182), las reglas de la estrategia con el capítulo del libro, lo que dio cada técnica, cada decisión con su motivo, lo previsto y las propuestas. Sirve para preguntar «¿por qué actuó así?», al final del día o en el medio. Tampoco lleva saldo, acciones ni datos de la cuenta (decisión 176).
- **Calibración** (en la barra de arriba, junto a Parámetros): lo mismo que «Copiar», de todas las empresas juntas, según la estrategia que estás viendo. **Copiar todas** lo deja listo para pegar; **Descargar** baja el mismo texto en un archivo. Es del último día analizado, más los cierres anteriores. Con muchas empresas conviene descargarlo y adjuntarlo: el panel muestra cuánto pesa (decisión 188). Cada orden cancelada dice cuándo y por qué se canceló, y si otra la reemplazó (decisión 214).
- **Con qué técnica se decidió** (decisión 283): en «Copiar» y «Calibración» cada decisión, también las esperas, empieza con su técnica y las del nivel 1 que la sostienen: «Técnica: Marea de 60 minutos [nivel 1: marea 60min]». «Regla» es una norma, no una lectura del gráfico; «la frenó Broker», un límite de dinero tuyo.
  - *Todos los autores, por técnica de compra*, al principio de «Calibración»: cuánto dejó cada técnica de cada autor, hoy y en total, contando aparte lo que quedó sin vender. Incluye al que opera y a los comparados.
  - *Lo que hizo cada autor hoy en esta empresa*: sus compras y ventas, y por qué técnica no compró, con la cantidad de cortes.
  - Las jornadas anteriores al 30/12/2026 no tienen este dato.
- **La configuración dentro de la copia** (decisión 247): «Copiar», «Calibración» y «Descargar jornada» llevan todo lo que influye en las decisiones, ordenado por nivel: límites y costos del 4, ritmo del 5, motores, números propios del autor, técnicas y noticias.
  - Son los valores guardados en cada corte, no los de ahora. Si uno cambió durante la rueda se ve desde cuándo: «Ganancia mínima por operación: 50 pesos por venta desde las 10:30; 300 pesos por venta desde las 12:10». Antes de la decisión 254 (29/12/2026) ese importe se exigía por acción, aunque la copia de esos días diga «por venta».
  - Un cambio en Parámetros rige desde el corte siguiente. Lo que cambies después del último corte todavía no figura.
  - Las jornadas anteriores a esta mejora no tienen todo. Lo que falta sale aparte, en «NO QUEDÓ GUARDADO», con el valor de hoy solo como referencia. Un número entre corchetes, como [1], remite a los cortes que no tienen el dato.
  - No lleva el saldo, tus acciones, claves ni direcciones. Del máximo por empresa dice entre cuántas se reparte, no el importe.
  - En las compras dice para cuántas acciones alcanzaba (decisión 248): «Podía comprar: 3 por el saldo; 5 por el máximo de la empresa». Cuenta hasta tu cantidad máxima por compra: con 10, si alcanzaba para más dice «10 o más». Se escribe la primera vez y cuando cambia.
  - Prueba: cambiar la ganancia mínima en medio de una simulación, esperar un corte, copiar y verificar que figuren los dos valores con su hora.
- **Descargar jornada**: archivo con precios y decisiones del día, de todas las empresas, para revisarlo con Claude. Lleva los datos de los cuatro gráficos (Intradiaria, Semanal, Mensual y Anual), no las imágenes (decisión 182). No lleva saldo, acciones, operaciones ni datos de la cuenta. Sirve también para [simular ese día en otra PC](simulacion.md) (decisión 173).

Ejemplo ficticio: comprás 3 GGAL a mano a las 10:45. En el corte de las 10:50 aparecen con su costo y «Esperaría». Si Broker te las había propuesto en un corte anterior, la propuesta pasa a decir «La compraste en IOL» y no se descuenta dos veces de tu saldo. Si después las vendés a mano, también se cierra.

## Días en que la bolsa cierra antes

IOL no avisa el horario del día. Si durante 15 minutos ninguna de tus empresas opera, Broker da la rueda por cerrada (decisión 194): hace un último corte sin decisiones, vence lo pendiente, lo avisa y deja de analizar. Los precios se siguen tomando: si vuelven las operaciones, analiza en el corte siguiente. Las propuestas vencidas no se recuperan; las puede volver a hacer.

- **Ejemplo**: el 24/12/2026 la bolsa cerró a las 15:00, con algunas operaciones hasta las 15:15. Broker habría dejado de analizar en el corte de las 15:30.
- **Cuándo no lo reconoce** y sigue hasta las 18:00, como antes: con menos de 5 empresas que operen seguido, si faltaron precios en esos 15 minutos (internet, IOL o la PC), o si abriste Broker menos de media hora antes del cierre.
- **Qué no hace**: saber desde la mañana que ese día cierra antes. La proyección, y las estrategias que venden todo antes del cierre, siguen contando con las 18:00.
- **Los días siguientes**: esa rueda termina en su última operación. Lo que quedó grabado después no se borra, pero no cuenta para la tendencia de una hora ni para las demás técnicas de Elder (decisión 236).
- El plazo se cambia en Parámetros › Ritmo y ejecución (dueño), de 15 a 120 minutos.

## Agregar o archivar empresas

Con **Real** elegido, en el bloque **Empresas**, a la izquierda del gráfico. Cada cuenta tiene su lista y la cambia sin tocar la de las demás (decisión 168), de hasta 20 empresas. El máximo lo cambia el dueño en Parámetros › Empresas en seguimiento; bajarlo no archiva ninguna. Hasta que agregás o archivás algo, ves la que había cuando era una sola para todos. Si dos cuentas siguen la misma empresa, a IOL se le pide el precio una sola vez. La simulación tiene su propia lista, que se maneja igual (ver [simulación](simulacion.md)).

- **Agregar**: escribí en el buscador el símbolo como figura en IOL (por ejemplo, `BMA`) y tocá «Agregar» o Enter. Broker comprueba que sea una acción o un CEDEAR en pesos, baja su último año y la suma en el corte siguiente. Hace falta tener IOL conectado.
- **Agregada con la rueda en marcha**: lo anterior queda en blanco en el gráfico, porque IOL no entrega ese tramo. La apertura, el mínimo y el máximo del día sí se conocen. Con Aziz, ese día no hay rango de apertura. Para tener el día completo, agregala antes de las 10:30.
- **Días anteriores**: al agregarla, Broker trae de Yahoo sus últimos 59 o 60 días de bolsa, para que ninguna estrategia tenga que esperar (decisión 195). Se ven con el ícono del calendario, en el detalle de la empresa (ver [simulación](simulacion.md)). Los precios de hoy salen siempre de IOL.
- **Seguir mis favoritos de IOL**: casilla opcional en Parámetros › Empresas en seguimiento (decisión 166). Suma las acciones y CEDEARs de tus listas de favoritos y las revisa cada diez minutos. Si no hay lugar, nombra las que quedaron sin seguir. Una archivada no vuelve sola, y quitar un favorito en IOL no la archiva acá.
- **Filtros**: con el ícono a la derecha de «Empresas» se ven solo las de cartera, sin posición, con compras pendientes o archivadas. El filtro puesto queda escrito al lado del ícono.
- **Lista**: cada empresa ocupa un renglón y la lista se recorre con la rueda del mouse. El número junto al símbolo es lo que tenés en cartera; los puntos, lo de hoy que todavía no viste: verde, compra; azul, venta, como en el gráfico; rojo, algo raro (falló el análisis, no se pudo decidir, no llega el precio o IOL rechazó una orden). Si coinciden, se ven juntos (decisiones 184 y 204). Primero van las que tenés, después las que tuvieron movimiento hoy (decisión 163).
- **Archivar**: tocá la empresa; es el ícono de la caja, en su detalle. Deja de seguirse, conserva su historia y queda en «Archivadas», donde se reactiva con «Seguir». No se puede si la tenés en IOL. Una propuesta de Broker abierta no frena: la sigue hasta que se cierre o venza, en «Propuestas de Broker», sin proponer más compras de esa empresa.
- **Noticias**: no se buscan solas para las empresas nuevas, porque gastan tu cuota de Gemini. El motor mecánico las muestra en cada corte, y Aziz no compra sin una (decisión 189). Se pueden cargar a mano con otra IA.

## Problemas habituales

| Mensaje | Qué hacer |
|---|---|
| IOL rechazó el usuario o la clave | Revisalos. Si ya estabas conectado, tocá «Desconectar» y volvé a conectar |
| IOL no informa precios de hoy | Es feriado, o Broker estuvo apagado durante la rueda |
| Parece que la bolsa cerró antes | Nada: lo pendiente venció y Broker no analiza más. Si vuelven a operar, sigue solo (decisión 194) |
| No coincide con tus operaciones | IOL tiene menos acciones de las que dan tus operaciones del último año (por ejemplo, una transferencia). Broker no opina sobre esa empresa |
| IOL no encuentra ese símbolo | Copialo como figura en la web de IOL, en la bolsa de Buenos Aires |
| IOL no entregó tu saldo | Broker sigue con lo demás. Si se repite, consultá a IOL si tu cuenta lo permite por API |
| Yahoo no respondió | Faltan los días anteriores de esa empresa. Broker prueba solo cada cinco minutos y lo avisa en «Alertas», igual que una falla de IOL o de las noticias (decisión 232) |
| Falta un tramo del gráfico de hoy | Broker estuvo apagado o empezaste el día en otra PC. Con Broker abierto se completa solo con Yahoo, de 11:00 a 17:00 y con unos 25 minutos de demora; si ya cerró la rueda, recargá la página (decisión 237). Si la red bloquea Yahoo, el tramo queda en blanco |
| IOL pidió esperar | Broker guarda lo que alcanzó a leer, nombra las empresas sin precio y reintenta a los dos minutos. Si se repite, archivá algunas |

## Cómo funciona

Los días anteriores de cada empresa los trae `backend/historial.py` (tablas `broker_imported_days` y `broker_history_imports`).

Los tramos de la rueda sin precio los completa `backend/huecos.py` (decisión 237). Van aparte, en `broker_imported_days`, y se agregan al mostrar el gráfico: los cortes, las técnicas, «Copiar» y «Descargar jornada» quedan con lo que Broker conocía.

`backend/iol/`: `cliente.py` (consultas permitidas), `cuentas.py` (conexión cifrada por cuenta), `vivo.py` (cada operación, por la transmisión de IOL), `mercado.py` (muestras por minuto, barras de 5 minutos e historia diaria), `conciliacion.py` (lotes), `empresas.py` (empresas en seguimiento; la lista de cada cuenta, en `backend/listas.py`), `cierre.py` (reconoce que la bolsa cerró antes), `enlaces.py` (une tus operaciones con las propuestas), `jornada.py` (cortes) `repaso.py` (cierre) y `comparadas.py` (la jornada según cada estrategia). Tablas: `broker_iol_accounts`, `broker_iol_favorites`, `broker_market_ticks`, `broker_market_trades`, `broker_market_daily`, `broker_account_reviews`, `broker_watchlist` (catálogo y lista de partida), `broker_account_companies`, `broker_sim_strategy_cuts`, `broker_iol_links`. Los registros llevan `mode = real`. El stop de Aziz se mira al cierre de cada barra de 5 minutos.

Volumen: IOL no documenta si el volumen diario viene en pesos o en acciones. Broker lo deduce para cada empresa, comparándolo con lo operado en el día, y lo pasa a acciones. El motivo de Aziz muestra los dos números que compara. «Descargar jornada» indica qué dedujo (`annual_volume_source`).

Límites: comisiones estimadas en los lotes de IOL (el listado no las trae), solo acciones y CEDEARs en pesos, y opinión solo sobre las empresas en seguimiento.

## Actualización de datos y cortes

Los precios llegan en línea, operación por operación, con una consulta de respaldo por minuto. Es igual para todos los autores y no se elige (decisión 266). Cuándo se ejecutan los niveles 1 a 3 lo define la frecuencia del autor. En línea depende de la transmisión de IOL y de que el instrumento opere; no garantiza latencia cero. Los históricos ya guardados no cambian.

La vigilancia de órdenes y stops con datos reales (I-078) es un hilo independiente del análisis: mira minuto a minuto con cualquier autor. No adelanta un corte pendiente y usa el bloqueo de la cuenta. La ejecución es simulada; no envía órdenes a IOL. Un minuto se conoce 60 segundos después de terminar su hora: lo de las 11:33 se mira a las 11:34. Si se decide cada 1 o 2 minutos, tus tenencias y tu saldo se siguen leyendo cada 5.

## A cuánto compré

En el gráfico intradiario de hoy, a la derecha, «Compra 28/12 $ …» es el precio pagado por lo que seguís teniendo en IOL (decisión 244). Es igual con cualquier estrategia y se apaga con «Mis compras», al pie. Una flecha indica que ese precio queda fuera de la escala que se ve.

La franja verde clara va desde el precio en que empezás a ganar con lo que tenés en IOL, ya descontadas las comisiones, hacia arriba (decisión 250). El precio exacto figura al costado y al pie, en «Ganás desde». La más intensa empieza donde llegás a tu ganancia mínima de Parámetros (decisiones 252 y 254: en total, no por acción).

## Cambio de día

Desde las 00:00 de un día de lunes a viernes, el gráfico pasa a la fecha de hoy y queda vacío a la espera de los primeros precios (decisión 241). La línea punteada es el último precio conocido. La jornada anterior se abre desde el calendario o con la flecha «‹». Sábados y domingos se sigue viendo la última jornada; en un feriado vuelve a verse a las 10:45, cuando IOL ya debería haber informado precios. Un día sin datos no se puede elegir en el calendario.

Para verificarlo: dejar Broker abierto en Real y mirarlo después de medianoche, o abrirlo antes de las 10:30. En reposo el cambio puede demorar un minuto.

Código: `preparado` y `vista_preparada` en `backend/iol/jornada.py`; el corte de las 00:00 se arma al mirarlo y no se guarda.

## Agenda y reposo

En Real, Broker trabaja los días de bolsa según la línea de tiempo: noticias desde las 8:00, rueda de 10:30 a 18:00 y calibración a las 18:10. Después descansa hasta las 8:00 del próximo día de bolsa (decisión 270). Se lee «En reposo» y no hay que hacer nada para reactivarlo. Sigue esta agenda aunque estés mirando Simulación.

Una simulación trabaja desde que le das play hasta que termina, con su comparación entre autores. En pausa o sin iniciar, nada. Si cerrás Broker con una en marcha, al abrirlo te espera en pausa donde quedó (decisión 271).

**Calibración que faltó.** Si Broker no estaba abierto a las 18:10, el círculo «Calibración» queda en ámbar y dice de qué día falta. «Hacer ahora» la empieza; tarda unos minutos y usa como mucho la mitad de un núcleo. Si no aparece el botón, esta PC no tiene los precios de ese día.

**Feriados.** Si a las 10:45 no llegó ningún precio, Broker descansa y vuelve a mirar cada 15 minutos.

No es lo mismo que «Pausar»: el reposo no detiene la jornada siguiente. Si la PC sigue cargada de noche, revisá si quedó una simulación en marcha y pausala.

Para verificarlo: abrir Broker en Real después de las 18:30; la franja dice «En reposo» y la consola, «Broker en reposo».

Código: `backend/reposo.py` (horarios y qué trabaja) y `backend/iol/repaso.py` (calibración); los hilos del motor esperan con `reposo.dormir`.
