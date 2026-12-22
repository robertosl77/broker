# IOL: precios reales, sincronización y repaso de cierre

Decisiones [135, 136, 142, 143, 144, 145 y 146](../decisiones.md). Broker analiza cada corte con los precios reales de IOL. **Nunca envía una orden**: lo que decide comprar o vender queda simulado.

## Requisitos

- Tu usuario y tu clave de IOL (los mismos de la web). No hace falta contratar ni activar nada.
- Broker abierto, y la PC sin suspenderse, de 10:30 a 18:00 de lunes a viernes.
- Un motor elegido en Parámetros › Inteligencia artificial (Ollama, Gemini o mecánico).

## Uso

1. Parámetros › **Mi cuenta de IOL**: usuario, clave y «Conectar». Si IOL los rechaza, no se guardan. Queda «Conectado a IOL con la cuenta …». Cada cuenta de Broker tiene una sola de IOL; para usar otra, tocá «Desconectar» y conectá la nueva.
2. Broker opera con una única estrategia, la de **Estrategia y plazo**. Las demás se miran en el gráfico y se comparan en la tabla de calibración, sin operar.
3. Pasá a **Real**. El primer corte sale pocos minutos después de recibir precios.

## Qué se ve

- **Franja de estado**: verde, en orden; azul titilante, trabajando; ámbar, aviso; rojo, problema; gris, inactivo. «Pausar» detiene los análisis de tu cuenta; los precios se siguen guardando.
- **Mi cuenta de IOL**: tu saldo disponible en pesos, lo que valen tus acciones y CEDEARs y, al abrir «Mis operaciones en IOL», tus compras y ventas del último año (las 50 más nuevas). Se lee en cada corte y con «Actualizar». Es aparte de «Prueba de Broker», que usa plata simulada.
- **Gráfico y decisiones**: la curva va minuto a minuto y suma puntos en cada corte (10 minutos). IOL dibuja cada operación, por eso su curva tiene más picos; el mínimo y el máximo del día sí se incluyen. La línea punteada es lo que prevé el nivel 2 para la hora siguiente: es la misma con cualquier estrategia y va hacia donde apunta la tendencia. El detalle del corte muestra ese valor y, aparte, el precio de la estrategia. Si cambiás de estrategia, los cortes anteriores conservan la que tenían. Tocá un corte para ver por qué decidió.
- **Según cada estrategia**: los botones de arriba del gráfico muestran la misma jornada como la habría hecho cada una, con su resultado del día en pesos. El punto verde marca la que opera; elegir otro botón no la cambia. El azul titilante, que todavía se está calculando. Si dos esperan en el mismo corte, el gráfico se ve igual y cambia el motivo en el detalle. Se actualizan segundos después de cada corte. Al abrir Broker o cambiar empresas o parámetros se recalculan, y puede llevar unos minutos.
- **Calibración**: «En vivo» es lo que hizo Broker con tu motor. Después de las 18:05 se suman las demás estrategias, recorridas con los mismos precios y el motor mecánico.
  - *Error de precio*: entre paréntesis, lo que se habría equivocado quien dijera «no cambia». Broker sirve si es menor.
  - *Momento*: 100 es haber comprado en el mínimo del día o vendido en el máximo.
- **Lo que tenés en IOL**: tus acciones y CEDEARs en pesos y si Broker los vendería. Lo que compres a mano aparece en el corte siguiente.
- **Descargar jornada**: archivo con precios y decisiones del día para revisarlo con Claude. No lleva saldo, acciones, operaciones ni datos de la cuenta.

Ejemplo ficticio: comprás 3 GGAL a mano a las 10:45. En el corte de las 10:50 aparecen con su costo y «Esperaría». Las compras simuladas de Broker no se mezclan con esas.

## Agregar o archivar empresas

Con **Real** elegido, en el bloque **Empresas**, a la izquierda del gráfico. Es una lista única para toda la aplicación, de 1 a 10 empresas, y la cambia solo el dueño. La simulación sigue con sus cinco de ejemplo.

- **Agregar**: escribí en el buscador el símbolo como figura en IOL (por ejemplo, `BMA`) y tocá «Agregar» o Enter. Broker comprueba que sea una acción o un CEDEAR en pesos, baja su último año y la suma en el corte siguiente. Hace falta tener IOL conectado.
- **Agregada con la rueda en marcha**: lo anterior queda en blanco en el gráfico, porque IOL no entrega ese tramo. La apertura, el mínimo y el máximo del día sí se conocen. Con Aziz, ese día no hay rango de apertura. Para tener el día completo, agregala antes de las 10:30.
- **Seguir mis favoritos de IOL**: casilla opcional en el mismo bloque. Suma las acciones y CEDEARs de tus listas de favoritos y las revisa cada diez minutos. Si no entran por el tope, lo dice. Una archivada no vuelve sola, y quitar un favorito en IOL no la archiva acá.
- **Archivar**: el botón aparece al pasar el mouse por la empresa o elegirla. Deja de seguirse, conserva su historia y queda en «Archivadas», donde se reactiva con «Seguir». No se puede mientras tenga una compra simulada sin vender o una orden pendiente. No toca lo que tengas en IOL, que aparece sin opinión.
- **Noticias**: no se buscan solas para las empresas nuevas, porque gastan tu cuota de Gemini. El motor mecánico no las usa.

## Problemas habituales

| Mensaje | Qué hacer |
|---|---|
| IOL rechazó el usuario o la clave | Revisalos. Si ya estabas conectado, tocá «Desconectar» y volvé a conectar |
| IOL no informa precios de hoy | Es feriado, o Broker estuvo apagado durante la rueda |
| No coincide con tus operaciones | IOL tiene menos acciones de las que dan tus operaciones del último año (por ejemplo, una transferencia). Broker no opina sobre esa empresa |
| IOL no encuentra ese símbolo | Copialo como figura en la web de IOL, en la bolsa de Buenos Aires |
| IOL no entregó tu saldo | Broker sigue con lo demás. Si se repite, consultá a IOL si tu cuenta lo permite por API |
| IOL pidió esperar | Broker espera cinco minutos y sigue |

## Cómo funciona

`backend/iol/`: `cliente.py` (consultas permitidas), `cuentas.py` (conexión cifrada por cuenta), `mercado.py` (muestras por minuto, barras de 5 minutos e historia diaria), `conciliacion.py` (lotes), `empresas.py` (empresas en seguimiento), `jornada.py` (cortes) `repaso.py` (cierre) y `comparadas.py` (la jornada según cada estrategia). Tablas: `broker_iol_accounts`, `broker_iol_favorites`, `broker_market_ticks`, `broker_market_daily`, `broker_market_reviews`, `broker_watchlist`, `broker_strategy_cuts`. Los registros llevan `mode = real`. El stop de Aziz se revisa cada 5 minutos, pero recién al llegar el corte de 10.

Volumen: IOL no documenta si el volumen diario viene en pesos o en acciones. Broker lo deduce comparándolo con lo operado en el día y lo pasa a acciones. «Descargar jornada» indica qué dedujo (`annual_volume_source`).

Límites: comisiones estimadas en los lotes de IOL (el listado no las trae), solo acciones y CEDEARs en pesos, y opinión solo sobre las empresas en seguimiento.
