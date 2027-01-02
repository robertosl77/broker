# I-060 · Agenda compacta y grafo real de noticias

> **Vigente desde decisión 303 (02/01/2027):** la adquisición del grafo es exclusivamente mediante las fuentes gratuitas; las secciones anteriores referentes al recolector IA y su cola describen comportamiento histórico. Ver [uso vigente](#adquisición-gratuita-decisión-303--151).

> **Alcance y pendientes:** la investigación histórica e incremental, la cobertura, la confirmación de inicio I-040, el subgrafo por instrumento y el registro de eventos corporativos están implementados (ver la sección [I-011](#i-011--investigación-histórica-e-incremental-cobertura-y-confirmación-de-inicio)). Siguen pendientes la integración con Ollama/nivel 3, el adaptador autenticado de IOL y el normalizador anual. Ver la [auditoría funcional del grafo](../fichas/revision_grafo_noticias_v1.md).

[Tarea #20](https://github.com/robertosl77/broker/issues/20) · [Simulador](simulacion.md)

## Actualización y uso

Detener Broker, actualizar exclusivamente version-1, instalar la nueva dependencia de cifrado con `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`, compilar `npm.cmd --prefix frontend run build` y ejecutar `scripts\iniciar.bat`. El lanzador crea las tablas nuevas; no requiere borrar la base ni cambiar OAuth o el .env.

En la barra compacta pulsar **Hora simulada** para ajustar la hora inicial por campo o con las flechas. Pausar antes de reiniciar una rueda. La hora avanza 1:1 aunque se cierre el desplegable. **Línea de tiempo** abre el stepper con estados y detalles de cada fase; El botón junto al reloj integra estado y acción: **En pausa · Reanudar** (amarillo) o **Habilitado · Pausar** (verde si el motor responde, rojo y Sin señal si no). No hay desplegable de estado ni botón duplicado; pausar conserva su confirmación. En Real el botón no se muestra mientras IOL no esté integrado. **Real** oculta el control virtual y muestra el reloj ART real del servidor y agenda propia. Cambiar entre Simulación y Real conserva la ejecución de la simulación, pero cambia el reloj que el servidor usa para la agenda del grafo (decisión 98). La selección se guarda por cuenta. La agenda real aún usa horarios de referencia, no un calendario bursátil validado; no hay envíos a IOL. Los controles pausa/reanudación existentes corresponden a la rueda de prueba.

## I-061 · Configuración central de una IA de noticias (revisión)

[Tarea #21](https://github.com/robertosl77/broker/issues/21). Se mantiene una sola conexión administrativa para todos los usuarios, **sin compartir los grafos**. La configuración previa con prioridades y respaldo queda reemplazada. No modifica OAuth ni el motor de órdenes.

### Alta y cambio

1. El administrador de la instalación ingresa con su cuenta Google incluida en `BROKER_AI_ADMIN_EMAILS` (configuración administrativa independiente de OAuth; nunca introducir las cuentas de usuarios comunes en el .env).
2. En **Parámetros › Motor de interpretación** (decisión 99; si no hay conexión, el grafo muestra «Ir a Parámetros») se presentan solamente proveedor, API key y modelo. Se elige Gemini, OpenAI o Claude, se introduce la clave y se pulsa **Buscar modelos**. El backend consulta el catálogo del proveedor utilizando esa clave; no se ejecuta una generación en este paso. Se filtran modelos no textuales conocidos y se permite refrescar el catálogo, sin depender de una lista estática.
3. Elegir un modelo de la lista y guardar. El catálogo no prueba disponibilidad de búsqueda web, compatibilidad con el formato del grafo ni cuota de generación. Para comprobarlo pulsar **Generar grafo** o esperar la siguiente consulta programada. Una generación puede consumir cuota o generar cargos. No se agrega un proveedor alternativo automáticamente.
4. Cada clave tiene un **nombre** (por ejemplo, el proyecto de Google) y muestra sus últimos cuatro caracteres, para reconocerla (decisión 251). Con **Cambiar** se edita el nombre o el modelo: la lista de modelos se carga sola con la clave guardada, que se conserva. Solo **Reemplazar** pide escribir otra. Cambiar solo el nombre no toca nada más; cambiar el modelo vuelve a habilitar la clave y reintenta las búsquedas fallidas. Con **+ Agregar otra clave** el dueño suma claves (por ejemplo de otros proyectos de Google, cada uno con su cuota): se usan en orden y, si una se queda sin cuota o es rechazada, se sigue con la siguiente (decisión 107). Si se cambia el proveedor, se requiere su nueva clave. Se puede eliminar una clave con confirmación. Si el proveedor lista un modelo pero esa clave no puede usarlo, después de la primera consulta se ve «Esta clave no tiene acceso a…»: hay que elegir otro modelo.
5. Solo puede haber una conexión. Si la base de una instalación anterior contiene varias, se suspende la consulta y se pide eliminar las sobrantes de manera explícita; no se elige una automáticamente. Una conexión antigua deshabilitada no se activa sin guardar nuevamente.
6. Las credenciales se cifran mediante Fernet con la clave local `.broker-secrets.key` (ignorada por Git) o `BROKER_SECRETS_KEY` en producción. El backend no devuelve la API key (solo sus últimos cuatro caracteres, y únicamente al dueño), ni registra respuestas HTTP crudas. No se comparten claves con usuarios comunes. La base y la clave maestra deben protegerse separadamente.

Referencia de implementación: LibreriaIngles, `frontend/src/app/shared/model-picker.component.ts` y `backend/app/ai/providers.py` (consultas de catálogo paginadas; se toma este patrón exclusivamente, no se traslada la prioridad ni failover de esa aplicación).

### Adaptadores y fuentes

- Google Gemini: catálogo `GET /v1beta/models` y filtro generateContent; generateContent con google_search y luego JSON.
- OpenAI: catálogo `GET /v1/models`, filtro de modelos de texto; Responses API con web_search, anotaciones url_citation y JSON.
- Anthropic Claude: catálogo paginado `GET /v1/models`; Messages API con web_search_20250305, citas web_search_result_location y JSON.
- Documentación: https://ai.google.dev/api/models, https://developers.openai.com/api/reference/resources/models/methods/list, https://platform.claude.com/docs/en/api/models/list.

La primera generación debe devolver segmentos con referencias reales; la segunda transforma esa evidencia en un grafo JSON. Se exige evidencia de grounding, URLs HTTPS, nodos únicos y relaciones con referencias válidas. Un modelo incompatible o sin cuota no puede producir un OK ficticio.

### Grafo individual y tratamiento de fallos

- `broker_news_account_state` almacena el grafo y estado por cuenta autenticada. No se lee ni distribuye el antiguo grafo global. Se conserva el bloqueo común únicamente para serializar las consultas al proveedor y proteger cambios de configuración; se reutiliza por hasta 55 minutos solo un grafo de la misma cuenta y modelo en consultas automáticas. No se comparten carteras, grafos ni noticias resultantes entre usuarios.
- En V1 actual, la investigación utiliza el universo fijo ficticio de cinco instrumentos del simulador (I-062); aún no hay catálogo editable por usuario ni integración del universo de IOL. Cada tarea investiga un instrumento y una ventana, no una búsqueda general. Los sectores y relaciones se obtienen del propio resultado. La fecha de adquisición siempre es real; no usar evidencia posterior a un instante simulado como si hubiese estado disponible antes.
- Ante error de cuota/credenciales, esperar 60 minutos; red/error, 5 minutos. Conservar último grafo propio válido y mostrar incidencia. No probar otros proveedores. La consulta manual permanece restringida al administrador y opera únicamente sobre su propio grafo.
- Rutas administrativas autenticadas: `GET/POST /api/news/connections`, `POST /api/news/models`, `POST /api/news/connections/delete`, `POST /api/news/refresh`. `GET /api/status` entrega el grafo de la cuenta de la sesión. Se conservan las tablas anteriores sin eliminar datos; no se migra automáticamente el grafo global ni claves individuales. Prioridad/activación quedan como columnas internas de compatibilidad, sin controles para el usuario.

### Validación

Pruebas de autorización, credenciales cifradas, límite de una conexión, reemplazo, aislamiento de grafos, retención ante fallos, catálogo paginado simulado y adaptadores de citas. Ruff y compilación TypeScript/Vite. Pendiente verificar UI en Windows y realizar consultas con credenciales reales; ninguna API real fue consumida en las pruebas. Para actualizar, detener Broker, `git pull origin version-1`, `npm.cmd --prefix frontend run build` y ejecutar el BAT habitual. No hay dependencias nuevas ni cambios de .env.

### Ajuste visual de la línea de tiempo

Los conectores van de centro a centro, debajo de los círculos y encima del fondo de los botones; no desaparecen al pasar el puntero, seleccionar o navegar con teclado. Los segmentos entre dos eventos completados se muestran en verde; los restantes conservan la línea gris continua. La apertura simulada muestra el horario previsto (10:30), diferenciándolo de la hora de registro si se inició el ejercicio más tarde.

### Horario efectivo de IOL: pendiente de validación

IOL publica las 10:30 ART como inicio para acciones y CEDEARs ([ayuda de IOL](https://iol.invertironline.com/User/Articulo?articleId=12477317483419)). Esto no certifica la primera cotización nueva que entrega su API. BYMA publicó horarios vigentes desde el 02/11/2026 ([comunicado 19031](https://www.byma.com.ar/comunicados/com19031-horarios)); hay diferencias por plazo de liquidación y temporada, según [Banco Piano](https://www.bancopiano.com.ar/Inversiones/Servicios/Noticias/Nota/nuevos-horarios-de-negociacion-byma). El horario de cierre de 16:30 del simulador sigue siendo ficticio. Para integración real verificar en una rueda hábil, mediante consultas de solo lectura antes y después de las 10:30, timestamp de última cotización/operación, puntas y volumen por instrumento y plazo, distinguiendo información del cierre anterior de novedades de preapertura y primera operación. No habilitar decisiones de mercado solo por recibir una respuesta HTTP exitosa. Sin modificar horarios, ciclos ni órdenes en este ajuste estético.

### Corrección: claves de autorización de Gemini y diagnóstico del catálogo

El error local `400 {"detail":"Ingresá una API key válida."}` se producía antes de consultar al proveedor: la validación anterior imponía un alfabeto que excluía el punto. Google AI Studio emite claves de autorización desde mayo de 2026; la API admite estas credenciales, incluidas las que comienzan con AQ. Se trata cada clave como un token opaco: entre 15 y 4096 caracteres ASCII visibles, sin espacios internos ni caracteres de control. La misma validación se aplica al buscar modelos y guardar la conexión. Se conserva cifrado, cabecera x-goog-api-key y permisos administrativos, sin revelar claves.

El formulario ahora muestra errores de catálogo específicos: rechazo local, permisos o credenciales, cuota, estado HTTP del proveedor, tiempo de espera, TLS o respuesta inesperada. No se muestra el cuerpo crudo del proveedor, solo códigos conocidos y mensajes controlados de Broker. El ancho máximo del formulario es 820 px; proveedor de hasta 200 px, clave con el espacio restante y selector de modelos acotado junto al botón. En móviles los controles se apilan.

Referencia: https://ai.google.dev/gemini-api/docs/api-key y https://ai.google.dev/api/models. Pruebas de integración con claves ficticias con y sin punto y respuesta de proveedor simulada; sin utilizar claves reales. Prueba de navegador agregada (pendiente ejecución debido a que Chromium no dispone de su binario en el entorno de desarrollo).


### Visualización y avance del grafo

La actualización muestra tres etapas comprobables por el backend: consulta de fuentes, construcción de nodos y relaciones, y validación. La barra cuenta etapas terminadas, no porcentaje de tiempo ni una estimación inventada del proveedor. El estado se consulta con el refresco periódico existente; si la consulta falla se informa la incidencia y se conserva el grafo anterior. No requiere migración de base.

La fecha de actualización real y el modelo quedan visibles, sin referencias a simulación en el visor. El mismo grafo actual de la cuenta se muestra en ambos modos; eso no autoriza usar información futura como evidencia en una calibración de instantes anteriores. Los colores representan categorías y no recomendaciones: azul empresa, verde noticia/hecho, marrón sector y violeta contexto/otros. Al seleccionar un nodo se destacan únicamente las relaciones directas entrantes y salientes y sus vecinos, sin alterar los colores de categoría. El panel lateral muestra detalle, fuentes y vínculos directos navegables; se elimina la lista duplicada y su área de desplazamiento. La lista global de relaciones y fuentes permanece plegable. No se incorporan reglas de decisión ni se modifican credenciales, estrategias u operaciones.

## Cargar noticias con otra IA (decisiones 186 y 272)

Sirve cuando las claves de Broker se quedaron sin cuota, o sin tener ninguna configurada. Issue [#20](https://github.com/robertosl77/broker/issues/20).

1. En **Noticias**, pulsar **Cargar con otra IA**. El período viene elegido en «lo pendiente», desde donde falta la actualización incremental; también hay 3, 7 o 30 días. Elegir las empresas, y pulsar **Copiar pedido**.
2. Pegarlo en cualquier IA **con búsqueda web activada** (ChatGPT, Claude, Gemini u otra).
3. Copiar la respuesta completa, pegarla en Broker (o **Elegir archivo**) y pulsar **Revisar**. Broker abre cada enlace; todavía no guarda nada.
4. Leer el resumen: noticias por empresa, enlaces comprobados y descartes con su motivo. En **Ver las noticias** está el enlace de cada una.
5. Pulsar **Cargar en Broker**. Si algo falló, **Copiar corrección para la IA** da el texto para pedirle que lo arregle.

**Qué exige Broker.** Que la IA declare que buscó en internet; por cada noticia, una fuente con enlace a la nota y fecha de publicación que no sea futura; que esté unida a una empresa o a un sector. Se descarta lo que no cumple. Si más de la mitad de los enlaces no existen, se rechaza todo.

**Enlace sin comprobar.** Muchos diarios no dejan entrar a programas, o la página no muestra el título ni la frase citada. Esas noticias se pueden cargar, pero quedan marcadas. Un enlace comprobado prueba que la nota existe, no que lo que la IA contó de ella sea exacto.

**Qué queda registrado.** En Registro, la IA usada, cuántas noticias nuevas, cuántas fuentes y la versión del grafo. En el grafo, cada fuente dice que se cargó a mano, con qué IA y si se comprobó.

**Actualización incremental.** La carga reemplaza la búsqueda de Gemini en las empresas y el período del pedido: esas búsquedas pasan a hechas y el aviso «Faltan las noticias del día anterior» se da por cubierto en lo que corresponda. Antes de cargar, Broker dice si queda cumplida o qué empresas faltan. Si se pide de a pocas empresas, cada carga cumple las suyas. No cuentan las respuestas a pedidos copiados antes de la decisión 272, porque no dicen qué período buscaron. Si la IA buscó y no encontró nada nuevo, también se carga: queda la búsqueda hecha. La incremental investiga hoy cinco empresas (EDN, GGAL, YPFD, PAMP y AAPL; #26). La ronda siguiente la intenta Gemini a la hora de siempre.

**Qué no hace.** No completa la carga histórica. No borra ni reemplaza lo anterior: suma. No hay botón para deshacer una carga. El pedido lleva los símbolos de las empresas seguidas y los títulos de noticias ya cargadas; no lleva saldo, tenencias ni datos de la cuenta.

**Para desarrollo.** `backend/news_external.py`; `GET` y `POST /api/news/external`. Mismo formato de grafo; las fuentes suman `origin: "externa"`, `ai` y `linkCheck` (`ok` o `sin_comprobar`), y `provider` es `EXTERNA`. En estas cargas `intensity` es alta, media, baja o null y `duration`, dia, semanas, meses, permanente o null. La respuesta lleva `period` (`from`, `to`); `news_queue.cover_by_hand` cumple las ventanas. Pruebas: `tests/test_news_external.py`.

## I-011 · Investigación histórica e incremental, cobertura y confirmación de inicio

Tareas [#22](https://github.com/robertosl77/broker/issues/22) a [#33](https://github.com/robertosl77/broker/issues/33). Todo funciona sin navegador, con proveedores simulados en las pruebas y sin emitir órdenes. Una cuenta solo ve y modifica su propio grafo y su propia cola.

### Cómo funciona

1. **Alta del universo.** Por cada instrumento nuevo se planifica una sola vez el histórico de 12 meses en ventanas de un mes (13 por instrumento; 65 para los cinco de prueba). Esa planificación no se repite y no se reconstruye lo ya investigado.
2. **Histórico.** Procesa primero la ventana más reciente de cada instrumento y luego retrocede (así el día anterior queda cubierto con una tarea por instrumento). Avanza dentro de la agenda de Broker (decisión 270), de a una tarea, respetando una espera mínima entre consultas al proveedor central. Una cuota agotada espera 60 minutos, una falla de red 5 minutos; la tarea fallida vuelve a la cola sin duplicarse y sin contarse como cubierta.
3. **Novedades (decisiones 96 y 98).** Solo al completar todo el histórico activo se habilita la actualización incremental. Cada vez que vence la frecuencia (inicial 60 minutos), dentro del horario ART configurado (inicial 09:30–18:00), consulta noticias de empresas en seguimiento o con tenencias, su rubro y vínculos relevantes, dentro de la agenda de Broker (decisión 270): en Real, los días de bolsa de 8:00 a 18:30; en Simulación, mientras corre. Si queda una ronda pendiente se completa antes de iniciar otra. Fuera del horario no se crean nuevas rondas ni se inician consultas incrementales; al volver, se recupera desde el último corte registrado conservando pendientes. En Simulación el rango horario se compara con la hora virtual de la rueda, en Real con la hora ART efectiva; las fechas y cortes investigados son siempre reales. Sin rueda simulada se usa el reloj real. La frecuencia transcurrida se proyecta al reloj seleccionado, sin reiniciar las rondas al cambiar de modo. Sigue funcionando con el navegador cerrado mientras Broker esté levantado.
4. **Cobertura.** Solo una tarea completada con su versión del grafo cubre su ventana. Una búsqueda cuya ejecución comprobó el proveedor y no halló novedades cubre la ventana; una consulta fallida o sin prueba de búsqueda deja el intervalo desconocido. Reutilizar un grafo nunca acredita cobertura.
5. **Baja y alta.** Dar de baja un instrumento detiene su investigación pero conserva todo lo aprendido. Si vuelve, se retoma lo pendiente.
6. **Versiones.** Cada incorporación genera una versión inmutable. Una **entidad** (empresa, sector, institución, persona o contexto sin fecha) es un único nodo por nombre, sin importar mayúsculas, acentos o «S.A.»; si llega con otra descripción, esta se conserva en «Qué es». Un **hecho** se identifica por su contenido; si otro medio lo repite, suma una fuente al mismo hecho. Las fechas desconocidas quedan en «Desconocida»: nunca se reemplazan por la fecha de consulta. La fecha de publicación solo se registra si la fuente la declara y no es futura.

### Confirmación de inicio (I-040)

Al iniciar la jornada se verifica que el **día anterior completo** tenga cobertura de noticias para cada instrumento. Si falta, el panel **Noticias** muestra el faltante y pregunta si se continúa con la información disponible.

- **Operar con las noticias disponibles** (antes «Continuar») vale solo para esa jornada y ese faltante. Si el faltante cambia o llega otra jornada, se vuelve a preguntar.
- **Esperar a que termine** (o **No operar por ahora** si no hay carga en marcha; antes «No continuar»), o no responder, no habilita nada.
- Si la cobertura se recupera, la jornada se revalida sola y queda registrado.
- Responder nunca levanta la **pausa manual**.
- Rutas: `GET /api/news/startup` y `POST /api/news/startup` (la respuesta incluye la brecha mostrada).

**Simulación:** mientras el aviso esté sin responder no se puede **Reanudar** (el servidor responde 409 y el panel lo explica) y el worker no avanza cortes. El estado `newsGateOpen` queda para el motor de decisiones, que todavía no existe.

**Calendario:** los feriados de mercado los proveerá IOL (`MARKET_CALENDAR`, aún sin integrar). No condicionan la investigación de noticias.

### Consulta para los niveles 2 y 3

`prepare_projection` entrega un JSON con el subgrafo del instrumento al corte pedido, **sin contactar a la IA de noticias**: relaciones directas e indirectas por distancia, vigencia al corte (las vencidas no se entregan; las futuras ya conocidas se marcan), impactos como estimaciones, fuentes, versión del grafo, cobertura, omisiones y eventos corporativos con su estado. Un corte anterior a la primera versión informa ausencia de evidencia. `needs_recalculation` indica si una incorporación o corrección posterior cambió el conocimiento usado por una decisión aún no enviada. El grafo no decide ni emite órdenes.

**En los cortes (decisión 100).** Con el intérprete del nivel 2 en `ollama` o `gemini`, el nivel 3 arma en cada corte el subgrafo de cada empresa (`backend/nivel3/noticias.py`) y el nivel 2 lo recibe junto con las técnicas. Usa la versión del grafo incorporada hasta la hora del corte, hasta dos pasos desde la empresa (empresa → sector → regulación) y como máximo «Noticias por empresa en cada análisis» (Parámetros › Noticias, ESTIMADO 25). Al modelo le llegan hechos con id, fecha, confirmación, alcance (directo o indirecto) y cantidad de fuentes, sin enlaces. En el recuadro del corte se ve «Noticias consideradas: N hechos» y, si el modelo citó una noticia en sus fundamentos, su título. Con `prueba` no se leen noticias.

### Eventos corporativos (I-012)

Los splits y contrasplits anunciados en las noticias entran a un registro versionado como **pendientes**. Solo un registro independiente de un proveedor de cotizaciones autorizado los verifica; el modelo de noticias nunca lo es y un split no se deduce de una caída de precio. Mientras haya un evento sin verificar ya efectivo, la curva no puede darse por normalizada. El adaptador autenticado de IOL y el normalizador aún no existen: hasta entonces todo permanece pendiente y ninguna serie se ajusta. Dividendos: sin regla definida.

### Configuración opcional

| Variable | Valor inicial | Uso |
| --- | --- | --- |
| `BROKER_NEWS_INCREMENTAL_MINUTES` | 60 | Frecuencia inicial de las novedades; la pantalla la reemplaza (5 a 1440 minutos) |
| `BROKER_NEWS_TASK_GAP_SECONDS` | 60 | Espera mínima entre consultas al proveedor |

### Procedimiento de prueba

1. Detener Broker (cerrar la consola) y ejecutar `git pull origin version-1`.
2. Iniciar con `scripts\iniciar.bat`, que instala dependencias y compila el panel, e ingresar con la cuenta administradora (`BROKER_AI_ADMIN_EMAILS`).
3. En **Parámetros › Motor de interpretación**, guardar proveedor, clave y modelo si todavía no están.
4. Abrir **Noticias**. Con una cuenta sin cobertura aparece «Faltan las noticias del día anterior» con los cinco instrumentos.
5. Esperar unos minutos con Broker en ejecución. Dentro del cuadro del aviso, **Carga histórica** muestra la barra y el contador, que sube («n de 65 tareas») y cada instrumento muestra hasta dónde está cubierto.
6. En una simulación pausada, intentar **Reanudar** con el aviso sin responder: no reanuda y explica el motivo. Pulsar **Operar con las noticias disponibles** en el aviso: cambia a «se opera con noticias incompletas», la pausa manual no cambia y ahora sí se puede reanudar.
7. Repetir con otra jornada o cuenta usando **Esperar a que termine** (o **No operar por ahora** si no hay carga en marcha): el aviso permanece y no se habilita nada.
8. En **Noticias** buscar un nodo por nombre o seleccionarlo en su zona (Empresa, Noticia o hecho, Sector, Contexto). El detalle muestra «Qué es», «Datos», «Fuentes» y las relaciones salientes y entrantes. Verificar además Verificar fecha del hecho, vigencia, confirmación, fuentes y la publicación declarada o «Desconocida».
9. Forzar una falla (clave inválida o sin conexión): la agenda muestra «ventanas fallidas» y no «OK».
10. Como administrador, en **Parámetros › Noticias**, cambiar la frecuencia (por ejemplo a 30), Desde y Hasta, y guardar cada valor. El detalle del grafo muestra el horario diario, todos los días, y una única próxima actualización cuando el histórico está completo. El fin es exclusivo; si las horas coinciden se habilitan las 24 h y si Hasta es anterior a Desde el rango cruza medianoche. Una cuenta común no puede editar estos parámetros globales. Verificar sábado y domingo dentro de horario, luego fuera de horario: no se agrega ninguna ronda hasta reabrir la ventana. Si hay un lote anterior sin terminar no se acumula otro.
11. En **Noticias** pulsar **Descargar grafo (JSON)**: baja `grafo-noticias-AAAAMMDDHHMM.json` con el grafo, el avance de la investigación y un resumen de completitud (fechas, vigencia, confirmación, impactos y posibles duplicados). No contiene claves.
12. Mirar el punto de color junto a «Noticias», en la barra: ámbar si existe una incidencia o actualización pendiente dentro de horario, azul parpadeante únicamente si hay una consulta efectiva (histórica o incremental, según corresponda), gris si está inactivo, sin configurar o espera el horario con pendientes, verde si las tareas están completas sin incidencias. Con histórico 65/65 e incremental 0/35 nunca debe indicar carga histórica. Pasar el mouse muestra el motivo.
13. Ejecutar `python -m pytest -q`; los casos de aceptación están en `tests/test_news_cycle.py`, `test_news_startup.py`, `test_news_context.py` y `test_corporate_registry.py`.

### Límites conocidos

- La consulta real con grounding de cada proveedor y su comportamiento con el modelo elegido requieren una prueba controlada con clave real (ninguna prueba automática consume cuota).
- El motor Ollama, el adaptador de IOL (incluido su calendario de feriados) y el normalizador anual no existen todavía; sus contratos de entrada están listos.
- `tests/test_panel.py` falla en este entorno antes y después de estos cambios (cantidad de marcadores del gráfico de precios); no está relacionado con noticias.

### Verificar el reloj de la actualización (decisión 98)

1. Con el histórico completo y novedades pendientes, fijar la simulación a un minuto antes de Desde (por ejemplo 09:29) aunque la hora real esté fuera de rango. El detalle indica Hora simulada y próxima actualización 09:30.
2. Al entrar al rango debe retomar los pendientes; contrastar que el campo «Noticias reales · actualizado» y los períodos de investigación permanezcan en hora real.
3. Reiniciar la simulación después de Hasta aunque el reloj real esté dentro del rango: no iniciar una consulta incremental nueva. Seleccionar Real: la agenda vuelve a seguir el reloj ART efectivo, sin perder el grafo ni cambiar la rueda.
4. Si no hay otra ventana alcanzable en la jornada simulada, el detalle lo informa; iniciar otra simulación o seleccionar Real. La frecuencia no se reinicia artificialmente al cambiar de hora.

## Tendencia de noticias en cada corte (decisión 189)
Al tocar un corte en el gráfico, debajo del motivo se lee si las noticias van a favor o en contra de la empresa, con el título y la fecha de la última. No cambia la decisión, salvo con Aziz, que no compra si falta la noticia.

**Cómo probar**
1. Cargar una noticia de una empresa con «Cargar con otra IA» o esperar la próxima búsqueda.
2. Esperar el corte siguiente y tocarlo en el gráfico de esa empresa: aparece «Noticias: a favor de la empresa» o la que corresponda.
3. En una empresa sin noticias dice que Broker no tiene ninguna.
4. Prueba automática: `python -m pytest -q tests/test_tendencia_noticias.py`.

## Probar fuentes gratuitas (decisión 249)

`scripts\probar_noticias.bat` compara GNews, Marketaux, Yahoo y Ámbito para 17 empresas fijas, en los últimos 7 días. No cambia nada de Broker.

1. Crear una cuenta gratis en gnews.io y otra en marketaux.com, y copiar la clave de cada una.
2. Ejecutar el BAT y pegar cada clave cuando la pide. Conviene pegar con el botón derecho del mouse. Se ve un * por letra; la clave no se guarda ni sale en el reporte. Se comprueba en el momento y, si la fuente la rechaza, dice el motivo y la vuelve a pedir. Con Enter, esa fuente se saltea.
3. Se abre la carpeta `reportes` con `noticias-AAAA-MM-DD-HHMM.txt`: una tabla por empresa y, abajo, cada nota con su fecha y su enlace.

La tabla cuenta como propia solo la nota que nombra a la empresa en el título o el resumen; las otras figuran con «?». Gasta 17 de los 25 pedidos diarios de Marketaux y 17 de los 100 de GNews. Si una clave o un cupo falla, o la red bloquea el sitio, deja de pedir a esa fuente. Dice que parece un bloqueo de la red cuando, en lugar de los datos, contesta una página web.

**Para desarrollo.** `scripts/probar_noticias.py`; pruebas en `tests/test_probar_noticias.py`.

## Fuentes gratuitas, en horario (decisiones 255 y 259)

| Fuente | Primera búsqueda | Lo nuevo | Clave | Empresas |
|---|---|---|---|---|
| GNews | 8:00 | — (el plan gratis llega con 12 horas de atraso) | sí, gratis en gnews.io, para uso personal | argentinas |
| Ámbito | 8:15 | 10:15 si la primera no salió bien, y cada hora, de 11:30 a 16:30 | no | argentinas |
| Yahoo | 8:30 | 10:15 si la primera no salió bien, y cada hora, de 11:30 a 16:30 | no | CEDEARs y argentinas que cotizan en Estados Unidos |

- **Clave:** Parámetros › Noticias › «Cargar la clave de GNews». La ve y la cambia solo el dueño. Al guardar se comprueba con un pedido; si la red no deja entrar a GNews, se guarda y lo avisa.
- **Línea de tiempo:** en Real, un círculo por fuente. Verde: conectó. Ámbar: trajo una parte o vuelve a probar. Rojo: no pudo en ese horario. Gris: no le tocó o falta la clave. Al tocarlo se lee cada búsqueda del día. A las 8:45 va «Grafo de noticias», que dice si hoy se armó, con cuáles fuentes y cuántas notas nuevas (decisión 256).
- **Grafo:** se ven las notas de los últimos 7 días, hasta 10 por empresa, con la leyenda «sin interpretar». Broker busca solo en días de rueda, con Broker abierto.
- **No influyen** en compras ni en ventas, y no cubren las noticias del día anterior (I-040).
- **Código:** `backend/news_feeds.py` consulta los sitios, `backend/news_free.py` maneja horarios, clave, línea de tiempo y grafo. Las notas están en `broker_free_news_notes` y cada búsqueda en `broker_free_news_runs`. No agregarlas a `news_graph_versions`: es lo que leen las estrategias.

### En la simulación (decisión 260)

El grafo es el mismo en Real y en Simulación. Al iniciar una simulación, Broker busca de verdad en las tres fuentes y sigue el reloj simulado durante el primer día, aunque la bolsa esté cerrada. Los círculos se ven en su línea de tiempo.

- Si reiniciás, o hacés otra simulación el mismo día, las búsquedas de antes de la apertura no se repiten: el círculo queda cumplido con lo que ya se trajo (decisión 311). Dentro de la rueda, Ámbito y Yahoo vuelven a buscar si pasaron 55 minutos.
- En pausa no busca.
- Con el reloj acelerado, la hora simulada se detiene en 8:00, 8:15 y 8:30 hasta que termina cada búsqueda, 45 segundos reales como mucho (decisión 263).
- «Falta la clave» debajo de GNews: el dueño la carga en Parámetros › Noticias.
- Si simulás un día pasado, las noticias son de hoy: completan el grafo, pero no explican aquel día ni cuentan en las decisiones. La pantalla lo avisa.
- **Código:** `pendiente_simulado` en `backend/news_free.py`. `broker_free_news_sim_runs` guarda qué búsqueda cubrió cada horario de cada simulación. En `broker_free_news_runs`, un horario negativo es de una búsqueda pedida por una simulación.

### De qué trata cada nota (decisión 257)

| Valor en el grafo (`topic`) | Se ve como | Ejemplos de palabras |
|---|---|---|
| `directivos` | Directivos | renunció el presidente, names a new, CEO sold, insider buying |
| `justicia` | Justicia o delito | juicio, allanaron, detenido, paquete bomba, lawsuit, court, probe |
| `dividendo` | Dividendo o recompra | dividendo, recompra de acciones, declares a dividend, buyback |
| `opinion` | Opinión o recomendación | analistas, precio objetivo, better buy, price target, upgrade, vs. |
| `resultados` | Balance y resultados | balance trimestral, ganancia neta, earnings, record revenue, guidance |
| `regulacion` | Gobierno y regulación | aranceles, retenciones, tarifas, decreto, tariffs, export curbs |
| `servicio` | Fallas, paros y accidentes | apagón, corte de luz, paro, incendio, outage, recall |
| `negocio` | Inversiones, acuerdos y productos | inversión, RIGI, contrato, adquisición, acquires, teams up, launches |
| `mercado` | Movimiento de la acción | acciones suben, cayeron los ADRs, stock falls, 52-week high |
| `sin_clasificar` | Sin clasificar | ninguna coincide |

Se ve al tocar una nota del grafo, en «Tema». La lista completa y el orden están en `backend/news_topics.py`. Se calcula al mostrar el grafo: si se ajusta una palabra, se corrigen también las notas ya guardadas. Ninguna estrategia lo lee.

### Las noticias en la calibración (decisión 258)

En Real, «Calibración», «Copiar» y «Descargar jornada» llevan las búsquedas de ese día y las notas que llegaron, con su tema y las palabras que lo decidieron. Las «Sin clasificar» van aparte. Al copiar una sola empresa se suman las notas de las otras de su rubro, si el grafo de la cuenta dice cuál es. Las notas se guardan un año.

### Navegar y revisar la calidad (decisión 302)
Dentro de Noticias, seleccioná un nodo empresa o buscalo por su nombre. Si hay un perfil guardado identificable en seguimiento o archivo, aparece **Ver grafo empresarial**; abre el visor de empresa existente. Cerralo para volver al mismo nodo. Si no hay perfil o la identidad es ambigua, se indica sin iniciar consultas nuevas. El contador de asociaciones nota–empresa indica qué parte de las últimas notas gratuitas se muestra; no certifica que se hayan encontrado todas las noticias. **Vecindad** limita el dibujo a los vecinos del nodo seleccionado, **Sin enlaces** muestra los aislados y **Todos** restablece la vista. Fechas de publicación y del hecho no son equivalentes. Los enlaces de paso requieren verificar su destino. El botón **Actualizar grafo** de IA encola una solicitud, completa antes el histórico pendiente y respeta los reintentos; no es una llamada IA inmediata independiente de la agenda.

## Adquisición gratuita (decisión 303 · #151)

- **Parámetros › Noticias:** se configura la clave de GNews; Ámbito y Yahoo no necesitan esa clave ni la de Gemini. La frecuencia de novedades de Ámbito y Yahoo y su rango horario se configuran aquí. GNews conserva una ronda diaria por cuota. La ventana de consulta se puede ajustar (4 días inicialmente, entre 1 y 30); no se garantiza recuperar todas las notas de ese período.
- **Noticias › Actualizar grafo:** solicita la actualización de las fuentes disponibles en segundo plano, usando la misma lógica de la agenda. No necesita Gemini. Se reutilizan consultas recientes y se limitan los reintentos; una fuente caída no invalida las demás. También funciona fuera del horario de rueda.
- **Histórico disponible:** asociaciones nota–empresa guardadas, con fecha de la más antigua y más nueva; no un porcentaje de todo lo publicado. Las notas se acumulan y retienen un año. Descargar JSON incorpora las notas gratuitas retenidas; el mapa conserva su límite visual de notas recientes.
- **Actualización incremental:** estado y resultado real de las fuentes, alcance solicitado y fechas realmente obtenidas; detalle por proveedor y errores. Una consulta exitosa puede tener cero novedades o no cubrir todas las empresas. La carga no espera a que termine la antigua investigación histórica.
- Las fuentes se consultan para el catálogo de seguimiento, archivadas y posiciones conocidas; cada proveedor tiene su alcance. Una nota puede mencionar a varias empresas, sin inferir por ello impacto positivo/negativo. Los grafos previos y la opción **Cargar evidencia manual** se conservan. No hay recolección IA automática ni indicador de progreso de la cola anterior.
- **I-040:** los proveedores gratuitos no permiten acreditar cobertura completa del día anterior. Si se configuró preguntar o esperar, la protección sigue activa para el faltante; operar con cobertura incompleta requiere la política o confirmación acordada. Las noticias actuales no se convierten en evidencia de un día simulado anterior.
- **Motor de interpretación:** Gemini queda en su sección de parámetros para interpretar, no obtener noticias. N7 contextual aún pendiente.

Actualizar desde version-1 con Broker detenido y recompilar el frontend. Las tablas nuevas son aditivas; no borrar la base ni las credenciales. Pruebas con respuestas simuladas; verificar fuentes reales desde el detalle de la actualización.

### Copiar el grafo (decisión 305 · #153)
Cuando hay un grafo, pulsá **Copiar grafo** (a la izquierda de **Descargar JSON**). Copia el mismo JSON completo de la exportación, incluidas las notas gratuitas retenidas, sin claves. Al terminar aparece «Copiado»; ya se puede pegar en el chat o editor. Si el navegador no puede copiar o la sesión venció, se informa el fallo; se puede reintentar o descargar el archivo. No actualiza las fuentes.

### Identidad y posibles duplicados empresariales (decisión 307)
Buscá por el nombre o alias de una empresa en el visor. Si su perfil está contrastado y la coincidencia es única, las menciones agrupadas muestran el nombre del emisor y sus relaciones reunidas; seleccioná el nodo para ver el ID y los alias, y navegar al grafo empresarial si existe un destino único. Cuando diga «Sin identidad empresarial contrastada» o «Identidad ambigua», el grafo no realizó una fusión por similitud; los posibles duplicados se muestran en el detalle, con enlaces a los otros nodos. No significan que deban reunirse. Si la empresa está archivada o en seguimiento y no tiene perfil contrastado, se puede solicitar o reintentar su grafo empresarial por los controles existentes. Las mismas reglas se aplican al JSON copiado o descargado. El visor usa información real actual; no cambia los datos históricos ni las órdenes.

### Acontecimientos y artículos relacionados (decisión 308)
En el grafo aparecen tres conceptos diferentes: artículo/noticia, afirmación previa y acontecimiento candidato. El acordeón **Acontecimientos candidatos** muestra los grupos hallados, cuántos artículos están vinculados y coincidencias que requieren revisión. Pulsá un grupo para ver los artículos y afirmaciones que posiblemente describen ese hecho, sus URL, fechas, entidades referidas y motivos de agrupación. Desde un relato se puede volver al acontecimiento. El filtro **Acontecimientos** acota el mapa a esos grupos y sus vecinos; las líneas discontinuas color terracota son vínculos candidatos, no efectos económicos. Seleccionar una empresa sigue permitiendo abrir su grafo empresarial.

Los relatos originales siguen disponibles aunque no tengan grupo. Las coincidencias pendientes no se fusionan; un conflicto de cifras, fecha o estado del acontecimiento no se interpreta como identidad. Distintas URL pueden reproducir la misma fuente y la fecha de publicación no se usa como fecha del hecho. Los grupos son una hipótesis de conciliación, no noticias confirmadas, ni recomendaciones de operación; se recalculan ante nueva información. En Copiar grafo/Descargar JSON se exportan los vínculos y sus fundamentos junto a las fuentes originales; el alcance completo puede producir agrupaciones adicionales. No altera la línea de tiempo ni los motores.
