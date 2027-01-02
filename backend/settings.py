"""Parámetros de funcionamiento editables desde la aplicación (decisión 46, #38).

Cada parámetro se declara una sola vez acá: clave, texto, unidad, tipo y valor inicial. El valor inicial es
None cuando las bases no definen uno: mientras falte, los controles de Python lo informan y no operan.
Los valores marcados ESTIMADO los pidió el titular como punto de partida y se ajustan desde la pantalla.
El delta mínimo no está acá: pertenece a la estrategia (I-034) y se declara en su JSON."""

import contextvars
import re
import time
from contextlib import contextmanager

import sqlalchemy as sa

from .store import account_settings, transaction
from .store import settings as table

# clave, texto, unidad, tipo, valor inicial, ayuda
DEFINITIONS = [
    ("nivel3.cantidad_maxima_compra", "Cantidad máxima por compra", "unidades", "int", 1,
     "Cuántas acciones compra Broker como máximo en cada operación (por corte y empresa)."),
    ("nivel4.suba_maxima_compra_pct", "Suba máxima para comprar", "% de más", "float", 5,
     "Si al momento de comprar el precio subió más que esto sobre el precio que tenía la orden, la compra se cancela. Ejemplo con 5: una compra programada a $ 7.640 se cancela si habría que pagar más de $ 8.022. Si ya se había comprado una parte, esa parte queda y se cancela el resto. Con 0 no se paga nada de más. Vacío: sin límite."),
    ("nivel3.ganancia_minima_operacion", "Ganancia mínima en el día", "centavos por venta", "int", 50_000,
     "Para lo que se compra y se vende el mismo día. Lo mínimo que te tiene que quedar en total en cada venta, ya descontadas las comisiones de comprar y de vender. Si ponés 300, la venta tiene que dejar 300, sea de 1 acción o de 10. Varias compras de una empresa pueden venderse juntas para llegar, si ninguna pierde. Con la pérdida máxima en 0 lo espera toda venta, también el stop y el fin de la rueda."),
    ("nivel3.ganancia_minima_otro_dia", "Ganancia mínima si pasó de día", "centavos por venta", "int", 500_000,
     "Lo mismo, para lo que compraste en una rueda anterior: esa venta ya paga la comisión completa. Vacío: rige la ganancia mínima en el día."),
    ("nivel4.perdida_maxima_lote_pct", "Pérdida máxima por lote", "% de lo que costó", "float", 1.5,
     "Hasta cuánto se puede perder al vender cada lote, con las dos comisiones incluidas. Ejemplo con 1,5: un lote que costó $ 100.000 puede venderse perdiendo hasta $ 1.500; si perdería más, espera. Cada lote cuenta por separado: no hay un máximo por día. Solo lo usan las salidas que ordena la estrategia (stop, cambio de tendencia, fin de la rueda); las demás ventas esperan la ganancia mínima. Con 0 nunca se vende perdiendo ni por debajo de la ganancia mínima. Vacío: sin límite."),
    ("nivel3.comision_compra_pct", "Costo de compra", "% del monto", "float", 0.6655,
     "Tarifa de IOL para acciones y CEDEARs: comisión 0,5 % + derechos de mercado 0,05 %, ambos más IVA. ESTIMADO solo en el tramo: se supone Gold (operado el mes anterior hasta $7,5 M); Platinum sería 0,4235 % y Black 0,1815 %."),
    ("nivel3.comision_venta_pct", "Costo de venta", "% del monto", "float", 0.6655,
     "Igual que la compra. Se usa al vender acciones compradas en una rueda anterior."),
    ("nivel3.comision_venta_intradia_pct", "Costo de venta en el día", "% del monto", "float", 0.0605,
     "Vender en el día lo comprado ese mismo día: IOL bonifica la comisión. ESTIMADO: se supone que los derechos de mercado se pagan igual (0,05 % + IVA). Con 0 se supone todo bonificado."),
    ("simulador.capital_inicial", "Capital inicial de la simulación", "centavos", "int", 10_000_000,
     "Saldo con el que arranca cada rueda simulada."),
    ("nivel4.frecuencia_cortes_min", "Cada cuánto decide si comprar o vender", "minutos", "minutos:1|2|5|10|15|20|30|60|75|90|120|180|240", 5,
     "Cambia sola al elegir otro autor en «Estrategia y plazo». Si la cambiás acá, vale hasta que elijas otro. Los precios se reciben en línea y, con cada uno, Broker mira si se cumple una orden o un stop: eso es igual para todos los autores y no depende de este valor. En Simulación nunca va más rápido que los precios de ese día: 1, 2 o 5 minutos en un día real, 5 en uno al azar."),
    ("nivel4.frecuencia_visual_cortes_min", "Frecuencia visual de cortes", "minutos", "minutos:5|10|15|20|30|60", 10,
     "Agrupa las marcas de análisis en el gráfico, independientemente del ritmo operativo. Todas las decisiones y órdenes conservan su hora y se pueden consultar dentro del grupo."),
    ("simulador.participacion_volumen_pct", "Parte del volumen de una barra que se puede ejecutar", "% del volumen", "float", 10,
     "ESTIMADO. Limita cuántas unidades de las solicitadas pueden ejecutarse en cada barra de 5 minutos. No decide cuántas se solicitan. Si hubo 4 unidades y elegís 10 %, se ejecutan 0 al redondear hacia abajo."),
    ("nivel4.espera_apertura_min", "Espera tras la apertura antes de decidir", "minutos", "int", 10,
     "ESTIMADO (decisión 79). Al abrir el mercado no hay historia del día: hasta que pase este tiempo los cortes solo observan. Con 10 minutos, y un corte cada 10, el primer corte con decisiones es el de las 10:40. En Simulación se cuenta desde el primer precio del día (decisión 280): con precios de Yahoo, que empiezan a las 11:00, el primero es el de las 11:10. Vale para todas las estrategias. Si el autor espera más para comprar, rige la espera más larga."),
    ("nivel4.espera_sin_rueda_min", "Espera de los primeros precios", "minutos", "range:1:120", 15,
     "Desde la apertura de la rueda. Si IOL responde correctamente pero no llega ninguna cotización con fecha de hoy en este tiempo, Broker entra en reposo. No es la espera para empezar a decidir ni se considera feriado cuando falla la conexión."),
    ("nivel4.reconsulta_sin_rueda_min", "Frecuencia de reconsulta sin rueda", "minutos", "range:1:120", 15,
     "Durante el reposo por falta de precios de hoy, cada cuánto se vuelve a consultar a IOL dentro del horario de la rueda. Si aparece un precio de hoy, vuelve automáticamente al ritmo habitual. Es independiente del autor y de la pausa manual."),
    ("nivel4.cierre_sin_operaciones_min", "Dar la rueda por cerrada si nadie opera durante", "minutos", "range:15:120", 15,
     "Solo para una rueda que ya comenzó: si durante este tiempo las cotizaciones siguen llegando, pero no hay operaciones nuevas en ninguna empresa y al menos 5 venían operando seguido, Broker reconoce un posible cierre anticipado, deja de analizar y vence lo pendiente. Si vuelven a operar, sigue solo. Una falla de datos no cuenta como cierre."),
    # Noticias (decisión 81): antes se configuraban dentro del grafo de noticias
    ("noticias.frecuencia_incremental_min", "Frecuencia de la actualización incremental", "minutos", "range:5:1440", 60,
     "Cada cuánto buscan novedades Ámbito y Yahoo tras la búsqueda inicial, dentro de su horario y del rango configurado. GNews conserva una ronda diaria por su cuota gratuita. No depende de un histórico completo."),
    ("noticias.hora_inicio_incremental", "Desde", "hora ART", "time", "09:30",
     "Inicio del rango permitido para novedades de Ámbito y Yahoo según el reloj seleccionado; no desplaza sus consultas iniciales de preparación."),
    ("noticias.hora_fin_incremental", "Hasta", "hora ART", "time", "18:00",
     "Fin del rango permitido para novedades de Ámbito y Yahoo, limitado además a sus horarios bursátiles. Si es anterior al inicio, el rango atraviesa la medianoche."),
    ("noticias.ventana_fuentes_dias", "Días de noticias a buscar", "días", "range:1:30", 4,
     "Ventana solicitada a GNews y filtro de fechas de Ámbito/Yahoo. No garantiza que el servicio entregue todas las notas del período; Yahoo y Ámbito solo devuelven las más recientes. No modifica las noticias ya guardadas."),
    ("noticias.si_faltan", "Si faltan noticias del día anterior", "preguntar / esperar / operar", "choice:preguntar|esperar|operar", "preguntar",
     "«preguntar»: Broker no opera y te pide confirmar cada jornada (I-040). «esperar»: no opera mientras falte cobertura verificada; las fuentes gratuitas no garantizan recuperarla. «operar»: opera con las noticias disponibles, sin preguntar."),
    ("noticias.elementos_por_empresa", "Noticias por empresa en cada análisis", "elementos del grafo", "range:5:60", 25,
     "ESTIMADO (decisión 100). Cuántos elementos del grafo de noticias (hechos, sectores y entidades relacionadas) recibe la IA por empresa y corte: primero lo más cercano a la empresa. No borra conocimiento: el resto se informa como omitido. Más elementos, consultas más largas."),
    # Ollama (decisión 75, #55): dirección y modelo configurables para pasar de la PC a la VM sin tocar código
    ("nivel2.interprete", "Intérprete del nivel 2", "mecánico / Ollama / Ollama express / Gemini", "choice:mecanico|ollama|ollama_express|gemini", "mecanico",
     "Motor que proyecta el precio. «Gemini»: la conexión de IA de interpretación de abajo (no obtiene noticias); «Ollama»: modelo local, con noticias y respuesta larga; «Ollama express»: el mismo modelo con una consulta corta por empresa, mucho más rápido y sin noticias; «mecánico»: Python con las reglas de la estrategia, sin IA y al instante (decisión 120). Si el motor falla, el corte se interrumpe (I-040)."),
    ("nivel3.proponente", "Quién propone en el nivel 3", "mecánico / Ollama / Ollama express / Gemini", "choice:mecanico|ollama|ollama_express|gemini", "mecanico",
     "Motor que propone comprar, vender o esperar. Mismas opciones que el nivel 2; Python siempre controla y puede vetar. Si el motor falla, el corte se interrumpe (I-040)."),
    ("ollama.url", "Dirección de Ollama", "URL", "url", "http://127.0.0.1:11434",
     "En la misma PC que Broker es http://127.0.0.1:11434. En la VM o en otro equipo, su dirección."),
    ("ollama.modelo", "Modelo de Ollama", "nombre", "model", None,
     "Nombre exacto como figura en «ollama list», por ejemplo el que se elija según la PC. Sin definir, Ollama y Ollama express no operan."),
    ("ollama.tiempo_maximo_s", "Tiempo máximo por consulta a Ollama", "segundos", "int", 120,
     "ESTIMADO. Pasado ese tiempo la consulta se da por fallida (incidencia crítica). Ajustar al medir en la PC."),
    ("ollama.contexto", "Contexto de Ollama", "tokens", "int", 8192,
     "ESTIMADO. Cuánto texto entra en cada consulta (técnicas, curva y reglas). Más contexto usa más memoria de video."),
    ("iol.empresas_maximo", "Máximo de empresas en seguimiento", "empresas", "range:1:50", 20,
     "Broker consulta a IOL una vez por minuto por cada empresa. Con muchas, IOL puede pedir esperar y faltar precios. Si lo bajás, no se archiva ninguna: no se agregan más hasta que haya lugar."),
    # decisión 116: lo que cada usuario ocultó del gráfico de la empresa; de entrada se ve todo. No va en la pantalla.
    ("grafico.ocultos", "Elementos ocultos del gráfico", "lista", "strlist:tendencia|niveles|patrones|medias|operaciones|ejecuciones|volumen|proyeccion|compras|ganancias|franja|franja_minima", [],
     "Lo que el usuario apagó en la leyenda del gráfico; se recuerda entre sesiones."),
    # Técnicas del nivel 1 (decisión 113): valores iniciales de la estrategia de Murphy; el dueño los ajusta
    ("tecnica.medias_moviles.periodos", "Períodos", "días", "intlist:1:250", [20, 50],
     "Días de cada media sobre cierres diarios, separados por coma. La primera es la corta y la última la larga."),
    ("tecnica.tendencia.ventana", "Ventana de máximos y mínimos", "barras", "range:1:50", 5,
     "Un cierre cuenta como máximo (o mínimo) si es el más alto (o bajo) de esta cantidad de barras antes y después."),
    ("tecnica.tendencia.cantidad", "Máximos y mínimos a comparar", "últimos", "range:2:5", 2,
     "Alcista si los últimos máximos y mínimos suben; bajista si bajan; si no, lateral. La línea del gráfico une esos puntos."),
    ("tecnica.soporte_resistencia.tolerancia_pct", "Tolerancia", "% del precio", "float", 1.0,
     "Máximos y mínimos a menos de esta distancia entre sí forman un mismo nivel."),
    ("tecnica.soporte_resistencia.toques", "Toques mínimos", "veces", "range:2:10", 2,
     "Cuántas veces tuvo que frenar el precio en un nivel para tomarlo como soporte o resistencia."),
    ("tecnica.patrones_precio.ruptura_pct", "Cruce decisivo del cuello", "% del precio", "float", 1.0,
     "Cuánto tiene que pasar el precio del otro lado del cuello para dar el patrón por confirmado, o por fallido si vuelve."),
    ("tecnica.patrones_precio.cierres", "Cierres seguidos", "días", "range:2:10", 2,
     "En el gráfico anual también alcanza con esta cantidad de cierres seguidos del otro lado del cuello, aunque no lleguen a ese porcentaje."),
    ("tecnica.rsi.periodo", "Período", "días o barras", "range:2:250", 14,
     "Cuántos cierres usa el índice: días en el gráfico anual y barras de 5 minutos en el intradiario."),
    ("tecnica.rsi.sobreventa", "Sobreventa", "de 0 a 100", "range:1:99", 30,
     "Por debajo de este valor se considera que la acción bajó de más."),
    ("tecnica.rsi.sobrecompra", "Sobrecompra", "de 0 a 100", "range:1:99", 70,
     "Por encima de este valor se considera que la acción subió de más. Tiene que ser mayor que la sobreventa."),
    ("tecnica.macd.rapida", "Media rápida", "días", "range:1:250", 12,
     "Días de la media exponencial corta. Tiene que ser menor que la lenta."),
    ("tecnica.macd.lenta", "Media lenta", "días", "range:2:250", 26,
     "Días de la media exponencial larga."),
    ("tecnica.macd.senal", "Señal", "días", "range:1:250", 9,
     "Días de la media de la línea MACD que sirve de señal."),
    ("tecnica.confirmacion_volumen.dias", "Comparar con", "días", "range:1:250", 20,
     "El volumen del último día cerrado se compara con el promedio de estos días anteriores."),
    ("tecnica.confirmacion_volumen.barras", "Comparar en el día con", "barras de 5 min", "range:1:200", 20,
     "ESTIMADO. En el gráfico intradiario, el volumen de la última barra se compara con el promedio de estas barras anteriores (20 barras son 100 minutos)."),
    # Técnicas de Aziz (decisión 127). VWAP y cierre anterior no llevan parámetros
    ("tecnica.soporte_resistencia_dia.tolerancia_pct", "Zona", "% del precio", "float", 0.4,
     "ESTIMADO. Cuánto mide la zona alrededor de un soporte o resistencia (Aziz usa 7 centavos en una acción de 20 dólares). Broker vende o descarta la compra si el precio cierra por debajo de esa zona."),
    ("tecnica.soporte_resistencia_dia.toques", "Toques mínimos", "veces", "range:2:10", 2,
     "Cuántas veces tuvo que frenar el precio en el día en un nivel para tomarlo como soporte o resistencia."),
    ("tecnica.medias_intradia.exponenciales", "Medias exponenciales", "barras", "intlist:1:250", [9, 20],
     "Períodos separados por coma. La primera es la rápida: Broker la usa como soporte cuando la acción viene subiendo."),
    ("tecnica.medias_intradia.simples", "Medias simples", "barras", "intlist:1:250", [50, 200],
     "Períodos separados por coma. Aparecen cuando hay barras suficientes."),
    ("tecnica.rango_apertura.minutos", "Minutos de apertura", "minutos", "range:5:60", 15,
     "Cuánto dura el rango inicial de la rueda. Aziz usa 5, 15 o 30 y prefiere 15 o 30."),
    ("tecnica.rango_apertura.atr_dias", "Movimiento diario habitual", "días", "range:2:60", 14,
     "ESTIMADO. Días que se promedian para saber cuánto se mueve la acción en un día común. El rango de apertura tiene que ser menor."),
    ("tecnica.patron_abcd.barras_sosten", "Barras que tiene que aguantar", "barras de 5 min", "range:1:12", 2,
     "ESTIMADO. Cuántas barras seguidas sin un mínimo nuevo hacen falta para dar por bueno el piso del retroceso."),
    ("tecnica.accion_en_juego.brecha_pct", "Salto de apertura", "%", "float", 2.0,
     "Cuánto tiene que abrir por encima o por debajo del cierre anterior."),
    ("tecnica.accion_en_juego.volumen_relativo", "Volumen contra lo habitual", "veces", "float", 1.0,
     "Lo operado en el día tiene que superar esta cantidad de veces lo habitual a esa hora."),
    ("tecnica.accion_en_juego.dias", "Comparar con", "días", "range:1:250", 20,
     "ESTIMADO. Días que se promedian para conocer el volumen habitual."),
    # Técnicas de Connors (decisión 130, borrador)
    ("tecnica.caida_dia.dias", "Mínimo de los últimos", "días", "range:2:60", 10,
     "El día anterior tiene que haber cerrado en el precio más bajo de estos días."),
    ("tecnica.caida_dia.caida_pct", "Caída en el día", "%", "float", 5.0,
     "Cuánto más tiene que caer hoy, contra el cierre anterior, para comprar. Connors midió 5, 7 y 10. Con menos, Broker compra más seguido."),
    ("tecnica.media_tendencia.periodos", "Promedio largo", "días", "intlist:1:250", [200],
     "Solo se compran acciones que cerraron por encima de este promedio."),
    ("tecnica.media_salida.dias", "Promedio corto", "días", "range:2:60", 5,
     "Se vende cuando la acción cierra por encima de este promedio."),
    # Roberto IA (decisión 190): criterio propio, elegido midiendo con precios reales de 2025 y 2026
    ("roberto.caida_pct", "Caída para comprar", "%", "range:1:50", 5,
     "Criterio propio, no sale de un libro. Cuánto tiene que caer la acción para la primera compra y, después, cuánto por debajo de la compra más barata sin vender para volver a comprar. Con menos compra más seguido y el saldo se agota antes."),
    ("roberto.rebote_pct", "Suba que confirma el mínimo", "%", "float", 0.5,
     "Criterio propio. Cuánto tiene que subir desde lo más bajo del día para creer que dejó de caer. Con 0 compra apenas llega a la caída, aunque siga bajando."),
    ("roberto.valle_pct", "Parte baja de la semana", "% del recorrido semanal", "range:1:100", 33,
     "Criterio propio. Solo compra si el precio está en esta parte de abajo, entre el cierre semanal más bajo y el más alto. Con 33, en el tercio de abajo; con 50, en la mitad. Con 100 no mira la semana."),
    ("roberto.valle_semanas", "Semanas que se miran", "semanas", "range:4:52", 13,
     "Criterio propio. Cuántas semanas hacia atrás cuentan para saber si el precio está alto o bajo."),
    # Técnicas de Elder (decisión 191)
    ("tecnica.marea.indicador", "Indicador de marea", "EMA / MACD", "choice:ema|macd", "ema",
     "EMA de 13 barras o pendiente del histograma MACD horario: alternativas del autor. Requiere más historia con MACD."),
    ("tecnica.marea.macd_rapida", "MACD rápido", "barras de una hora", "range:1:50", 12, "Período de EMA rápida del histograma horario."),
    ("tecnica.marea.macd_lenta", "MACD lento", "barras de una hora", "range:2:80", 26, "Período de EMA lenta del histograma horario."),
    ("tecnica.marea.macd_senal", "MACD señal", "barras de una hora", "range:1:30", 9, "Período de media exponencial de señal."),
    ("tecnica.marea.media", "Promedio", "barras de una hora", "range:2:30", 13,
     "Elder solo compra si este promedio sube. Con más barras cambia menos seguido y hace falta más historia."),
    ("tecnica.estocastico.periodo", "Período", "barras de 10 min", "range:2:30", 5,
     "Con cuántas barras se compara el último precio. Elder usa 5 para giros cortos."),
    ("tecnica.estocastico.suavizado", "Suavizado", "barras de 10 min", "range:1:10", 3,
     "Cuántas barras se promedian para que no dé señales por cualquier movimiento."),
    ("tecnica.estocastico.sobreventa", "Caída para comprar", "de 0 a 100", "range:1:99", 30,
     "Por debajo de este valor hubo una caída y Broker pone la orden de compra."),
    ("tecnica.estocastico.sobrecompra", "Suba para vender", "de 0 a 100", "range:1:99", 70,
     "Desde este valor Broker toma la ganancia, si alcanza la ganancia mínima."),
    ("tecnica.estocastico.ventana_divergencia", "Pivotes confirmados", "barras a cada lado", "range:1:10", 2,
     "ADAPTACIÓN. Confirma los extremos sin leer barras futuras; detecta divergencias de la línea D lenta."),
    ("tecnica.elder_ray.media", "Media exponencial", "barras de 10 min", "range:2:45", 13, "EMA que sirve de referencia a Bull y Bear Power."),
    ("tecnica.elder_ray.ventana_divergencia", "Pivotes confirmados", "barras a cada lado", "range:1:10", 2, "ADAPTACIÓN. Extremos locales confirmados."),
    ("tecnica.williams_r.periodo", "Período", "barras de 10 min", "range:2:30", 5, "Elder usa 4 o 5 barras en la triple pantalla."),
    ("tecnica.williams_r.sobreventa", "Sobreventa", "0-100 (100 abajo)", "range:1:99", 90, "Escala invertida del libro: cerca de 100 hay sobreventa."),
    ("tecnica.williams_r.sobrecompra", "Sobrecompra", "0-100 (0 arriba)", "range:1:99", 10, "Escala invertida del libro: cerca de 0 hay sobrecompra."),
    ("tecnica.williams_r.ventana_divergencia", "Pivotes confirmados", "barras a cada lado", "range:1:10", 2, "ADAPTACIÓN. Extremos locales confirmados."),
    ("tecnica.indice_fuerza.corta", "EMA corta", "barras de 10 min", "range:2:15", 2, "Índice de Fuerza sensible; requiere volumen fiable."),
    ("tecnica.indice_fuerza.larga", "EMA de contexto", "barras de 10 min", "range:3:45", 13, "Fuerza de contexto; se informa al completar la historia."),
    ("tecnica.indice_fuerza.ventana_extremo", "Ventana de nuevo mínimo", "barras previas de 10 min", "range:2:40", 10, "ADAPTACIÓN de la referencia multisemanal: no comprar en un nuevo mínimo de Fuerza."),
    ("tecnica.indice_fuerza.ventana_divergencia", "Pivotes confirmados", "barras a cada lado", "range:1:10", 2, "ADAPTACIÓN. Extremos locales confirmados."),
    ("tecnica.barra_previa.barras", "Barras que se promedian", "barras de 10 min", "range:5:60", 45,
     "ESTIMADO. Para saber cuánto mide una barra: cuando la suba lo supera, el stop pasa a cuidar lo ganado. 45 barras son una rueda."),
    ("tecnica.canal.media", "Promedio", "barras de 10 min", "range:2:15", 13,
     "La línea del medio del canal."),
    ("tecnica.canal.barras", "Barras que se miran", "barras de 10 min", "range:10:45", 45,
     "ESTIMADO. Con cuántas barras se ajusta el ancho del canal. 45 son una rueda."),
    ("tecnica.canal.contiene_pct", "Precios adentro", "%", "range:50:100", 95,
     "Qué parte de los precios tiene que quedar dentro del canal. Elder pide entre 90 y 95."),
]
BY_KEY = {d[0]: d for d in DEFINITIONS}
REQUIRED_MARKET_TIMINGS = ("nivel4.espera_sin_rueda_min", "nivel4.reconsulta_sin_rueda_min", "nivel4.cierre_sin_operaciones_min")
# decisión 78: lo que cada usuario decide para su operación. El resto es del sistema: solo el dueño
# (administrador) lo ve y lo cambia, y rige para todos.
USUARIO = ("grafico.ocultos", "nivel3.cantidad_maxima_compra", "nivel4.suba_maxima_compra_pct", "nivel3.ganancia_minima_operacion", "nivel3.ganancia_minima_otro_dia", "nivel4.perdida_maxima_lote_pct", "simulador.capital_inicial", "noticias.si_faltan")

# decisión 265: la trae el autor. Un cambio a mano es de la cuenta y se borra al elegir otra estrategia
DE_LA_ESTRATEGIA = ("nivel4.frecuencia_cortes_min",)
SOLO_SIMULACION = "Es la frecuencia de la estrategia que estás simulando. En Real sigue la tuya: se cambia cuando vuelvas a esa estrategia."


def scope(key):
    return "usuario" if key in USUARIO else "sistema"


def _coerce(kind, value):
    if kind == "time":
        if not isinstance(value, str) or not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", value):
            raise ValueError("Se esperaba una hora válida en formato HH:MM (00:00 a 23:59).")
        return value
    if value is None:
        return None
    if kind == "bool":
        if isinstance(value, bool):
            return value
        raise ValueError("Se esperaba sí o no.")
    if kind == "int":
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError("Se esperaba un entero mayor o igual a cero.")
        return value
    if kind == "float":
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0 or value > 100:
            raise ValueError("Se esperaba un porcentaje entre 0 y 100.")
        return float(value)
    if kind.startswith("range:"):
        low, high = (int(x) for x in kind.split(":")[1:])
        if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
            raise ValueError(f"Se esperaba un entero entre {low} y {high}.")
        return value
    if kind.startswith("strlist:"):
        allowed = kind[8:].split("|")
        if not isinstance(value, list) or not all(isinstance(v, str) and v in allowed for v in value):
            raise ValueError("Elementos inválidos.")
        return sorted(set(value))
    if kind.startswith("intlist:"):
        low, high = (int(x) for x in kind.split(":")[1:])
        if (not isinstance(value, list) or not value or len(value) > 5
                or not all(isinstance(v, int) and not isinstance(v, bool) and low <= v <= high for v in value)):
            raise ValueError(f"Se esperaba una lista de hasta 5 enteros entre {low} y {high}.")
        return sorted(set(value))
    if kind.startswith("choice:"):
        if value not in kind[7:].split("|"):
            raise ValueError("Opción inválida.")
        return value
    if kind.startswith("minutos:"):
        if isinstance(value, bool) or not isinstance(value, int) or str(value) not in kind[8:].split("|"):
            raise ValueError("Opción inválida.")
        return value
    if kind == "url":
        if not isinstance(value, str) or not re.fullmatch(r"https?://[A-Za-z0-9.\-]+(:\d{1,5})?/?", value.strip()):
            raise ValueError("Se esperaba una dirección como http://127.0.0.1:11434.")
        return value.strip().rstrip("/")
    if kind == "model":
        if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9._:/\-]{1,100}", value.strip()):
            raise ValueError("Nombre de modelo inválido.")
        return value.strip()
    raise ValueError("Tipo desconocido.")


PERDIDA_VIEJAS = ("nivel3.delta_perdida_diaria_empresa", "nivel3.permitir_perdida")  # pesos por día (216 a 299) y sí/no (199)


def _heredar_perdida(saved):
    """Decisión 301: el límite pasó de pesos por día a porcentaje por lote. De lo viejo solo se conserva «nunca perder» (0) y «sin
    límite» (None); un importe no se convierte ni se lee como porcentaje: rige el valor inicial."""
    clave, (importe, permitir) = "nivel4.perdida_maxima_lote_pct", PERDIDA_VIEJAS
    if clave in saved:
        return
    if importe in saved:
        saved[clave] = BY_KEY[clave][4] if saved[importe] else saved[importe]
    elif permitir in saved:
        saved[clave] = None if saved[permitir] is True else 0


_RECORDADOS = contextvars.ContextVar("parametros_recordados", default=None)


@contextmanager
def recordar():
    """Mientras se analiza un corte los parámetros se leen de la base una sola vez (decisión 310): adentro de su transacción no cambian."""
    if _RECORDADOS.get() is not None:
        yield
        return
    ficha = _RECORDADOS.set({})
    try:
        yield
    finally:
        _RECORDADOS.reset(ficha)


def values(c, account_id=None):
    """Parámetros vigentes. Con `account_id`, las preferencias de ese usuario reemplazan a las generales."""
    recordados = _RECORDADOS.get()
    if recordados is None:
        return _leer(c, account_id)
    clave = id(c.engine), account_id
    if clave not in recordados:
        recordados[clave] = _leer(c, account_id)
    return dict(recordados[clave])


def recordado(c, clave, leer):
    """Lo que dé `leer()`, una sola vez mientras dure `recordar`."""
    recordados = _RECORDADOS.get()
    if recordados is None:
        return leer()
    clave = id(c.engine), *clave
    if clave not in recordados:
        recordados[clave] = leer()
    return recordados[clave]


def _leer(c, account_id):
    saved = {r.key: r.value for r in c.execute(sa.select(table.c.key, table.c.value))}
    _heredar_perdida(saved)
    if account_id:
        personales = {r.key: r.value for r in c.execute(sa.select(account_settings.c.key, account_settings.c.value).where(
            account_settings.c.account_id == account_id, account_settings.c.key.in_((*USUARIO, *PERDIDA_VIEJAS))))}
        _heredar_perdida(personales)
        saved.update(personales)
    # una opción guardada que ya no existe (el motor «prueba», decisión 139) vuelve al valor de Broker
    return {key: saved[key] if key in saved and not _retirada(kind, saved[key]) and not (key in REQUIRED_MARKET_TIMINGS and saved[key] is None) else default for key, _, _, kind, default, _ in DEFINITIONS}


def _retirada(kind, value):
    return kind.startswith("choice:") and value not in kind[7:].split("|")


def get(c, key, account_id=None):
    if key not in BY_KEY:
        raise KeyError(key)
    return values(c, account_id)[key]


def state(c, account_id=None, admin=False):
    """Lo que ve cada uno: el dueño, todo; un usuario común, solo sus preferencias."""
    current = values(c, account_id)
    from . import ritmo, strategies
    reglas = ritmo.de(c, account_id)
    current |= {k: reglas[k] for k in DE_LA_ESTRATEGIA}
    # decisión 103: un valor guardado desde la pantalla ya es del usuario; deja de mostrarse como estimado
    guardados = set(c.scalars(sa.select(table.c.key)))
    if account_id:
        guardados |= {k for k in c.scalars(sa.select(account_settings.c.key).where(
            account_settings.c.account_id == account_id)) if k in USUARIO}
    return [{"key": k, "label": label, "unit": unit, "type": kind, "value": current[k], "scope": scope(k),
             "default": default, "help": help_, "confirmed": k in guardados,
             **({"locked": SOLO_SIMULACION} if k in DE_LA_ESTRATEGIA and strategies.solo_para_simular(c, account_id) else {}),
            **({"effective": ritmo.efectiva(reglas), "reason": ritmo.motivo(reglas)} if k == ritmo.CLAVE else {})}
            for k, label, unit, kind, default, help_ in DEFINITIONS if admin or scope(k) == "usuario"]


def save(db, account, key, value, is_admin):
    """Sistema: solo el administrador. Preferencia de usuario: cada uno la suya. `None` = sin definir."""
    if key not in BY_KEY:
        raise KeyError(key)
    value = _coerce(BY_KEY[key][3], value)
    if key in ("nivel4.frecuencia_cortes_min", "nivel4.frecuencia_visual_cortes_min", *REQUIRED_MARKET_TIMINGS) and value is None:
        raise ValueError("Elegí una frecuencia.")
    now = time.time_ns() // 1_000_000
    if key in DE_LA_ESTRATEGIA:
        with db.connect() as c:
            if not is_admin(c, account):
                raise PermissionError
            from . import strategies
            if strategies.solo_para_simular(c, account):
                raise ValueError(SOLO_SIMULACION)
    if scope(key) == "usuario" or key in DE_LA_ESTRATEGIA:
        with transaction(db) as c:
            updated = c.execute(account_settings.update().where(
                account_settings.c.account_id == account, account_settings.c.key == key).values(
                value=value, updated_at=now)).rowcount
            if not updated:
                c.execute(account_settings.insert().values(account_id=account, key=key, value=value, updated_at=now))
        return value
    with transaction(db) as c:
        if not is_admin(c, account):
            raise PermissionError
        updated = c.execute(table.update().where(table.c.key == key).values(
            value=value, updated_at=now, updated_by=account)).rowcount
        if not updated:
            c.execute(table.insert().values(key=key, value=value, updated_at=now, updated_by=account))
    return value
