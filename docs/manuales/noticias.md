# I-060 · Agenda compacta y grafo real de noticias

> **Alcance y pendientes:** el visor actual no completa la investigación histórica ni el mantenimiento incremental de I-011. Ver la [auditoría funcional del grafo](../fichas/revision_grafo_noticias_v1.md).

[Tarea #20](https://github.com/robertosl77/broker/issues/20) · [Simulador](simulacion.md)

## Actualización y uso

Detener Broker, actualizar exclusivamente version-1, instalar la nueva dependencia de cifrado con `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`, compilar `npm.cmd --prefix frontend run build` y ejecutar `scripts\iniciar.bat`. El lanzador crea las tablas nuevas; no requiere borrar la base ni cambiar OAuth o el .env.

En la barra compacta pulsar **Hora simulada** para ajustar la hora inicial por campo o deslizador. Pausar antes de reiniciar una rueda. La hora avanza 1:1 aunque se cierre el desplegable. **Línea de tiempo** abre el stepper con estados y detalles de cada fase; El botón junto al reloj integra estado y acción: **En pausa · Reanudar** (amarillo) o **Habilitado · Pausar** (verde si el motor responde, rojo y Sin señal si no). No hay desplegable de estado ni botón duplicado; pausar conserva su confirmación. En Real el botón no se muestra mientras IOL no esté integrado. **Real** oculta el control virtual y muestra el reloj ART real del servidor y agenda propia. El cambio de vista no modifica la ejecución de la simulación. La agenda real aún usa horarios de referencia, no un calendario bursátil validado; no hay envíos a IOL. Los controles pausa/reanudación existentes corresponden a la rueda de prueba.

## I-061 · Configuración central de una IA de noticias (revisión)

[Tarea #21](https://github.com/robertosl77/broker/issues/21). Se mantiene una sola conexión administrativa para todos los usuarios, **sin compartir los grafos**. La configuración previa con prioridades y respaldo queda reemplazada. No modifica OAuth ni el motor de órdenes.

### Alta y cambio

1. El administrador de la instalación ingresa con su cuenta Google incluida en `BROKER_AI_ADMIN_EMAILS` (configuración administrativa independiente de OAuth; nunca introducir las cuentas de usuarios comunes en el .env).
2. En **Grafo de noticias → Configurar IA** se presentan solamente proveedor, API key y modelo. Se elige Gemini, OpenAI o Claude, se introduce la clave y se pulsa **Buscar modelos**. El backend consulta el catálogo del proveedor utilizando esa clave; no se ejecuta una generación en este paso. Se filtran modelos no textuales conocidos y se permite refrescar el catálogo, sin depender de una lista estática.
3. Elegir un modelo de la lista y guardar. El catálogo no prueba disponibilidad de búsqueda web, compatibilidad con el formato del grafo ni cuota de generación. Para comprobarlo pulsar **Generar grafo** o esperar la siguiente consulta programada. Una generación puede consumir cuota o generar cargos. No se agrega un proveedor alternativo automáticamente.
4. Para cambiar proveedor/modelo/clave, usar **Configurar IA → Cambiar configuración**; una clave vacía conserva la existente únicamente si el proveedor no cambia. Si se cambia el proveedor, se requiere su nueva clave. Se puede eliminar la configuración con confirmación.
5. Solo puede haber una conexión. Si la base de una instalación anterior contiene varias, se suspende la consulta y se pide eliminar las sobrantes de manera explícita; no se elige una automáticamente. Una conexión antigua deshabilitada no se activa sin guardar nuevamente.
6. Las credenciales se cifran mediante Fernet con la clave local `.broker-secrets.key` (ignorada por Git) o `BROKER_SECRETS_KEY` en producción. El backend no devuelve la API key, ni registra respuestas HTTP crudas. No se comparten claves con usuarios comunes. La base y la clave maestra deben protegerse separadamente.

Referencia de implementación: LibreriaIngles, `frontend/src/app/shared/model-picker.component.ts` y `backend/app/ai/providers.py` (consultas de catálogo paginadas; se toma este patrón exclusivamente, no se traslada la prioridad ni failover de esa aplicación).

### Adaptadores y fuentes

- Google Gemini: catálogo `GET /v1beta/models` y filtro generateContent; generateContent con google_search y luego JSON.
- OpenAI: catálogo `GET /v1/models`, filtro de modelos de texto; Responses API con web_search, anotaciones url_citation y JSON.
- Anthropic Claude: catálogo paginado `GET /v1/models`; Messages API con web_search_20250305, citas web_search_result_location y JSON.
- Documentación: https://ai.google.dev/api/models, https://developers.openai.com/api/reference/resources/models/methods/list, https://platform.claude.com/docs/en/api/models/list.

La primera generación debe devolver segmentos con referencias reales; la segunda transforma esa evidencia en un grafo JSON. Se exige evidencia de grounding, URLs HTTPS, nodos únicos y relaciones con referencias válidas. Un modelo incompatible o sin cuota no puede producir un OK ficticio.

### Grafo individual y tratamiento de fallos

- `broker_news_account_state` almacena el grafo y estado por cuenta autenticada. No se lee ni distribuye el antiguo grafo global. Se conserva el bloqueo común únicamente para serializar las consultas al proveedor y proteger cambios de configuración; se reutiliza por hasta 55 minutos solo un grafo de la misma cuenta y modelo en consultas automáticas. No se comparten carteras, grafos ni noticias resultantes entre usuarios.
- En V1 actual, la consulta utiliza el universo fijo ficticio de cinco instrumentos del simulador; aún no hay catálogo editable por usuario ni integración del universo de IOL. Pendiente alimentar el prompt con instrumentos y sectores de la cuenta cuando estén disponibles. La fecha de adquisición siempre es real; no usar evidencia posterior a un instante simulado como si hubiese estado disponible antes.
- Ante error de cuota/credenciales, esperar 60 minutos; red/error, 5 minutos. Conservar último grafo propio válido y mostrar incidencia. No probar otros proveedores. La consulta manual permanece restringida al administrador y opera únicamente sobre su propio grafo.
- Rutas administrativas autenticadas: `GET/POST /api/news/connections`, `POST /api/news/models`, `POST /api/news/connections/delete`, `POST /api/news/refresh`. `GET /api/status` entrega el grafo de la cuenta de la sesión. Se conservan las tablas anteriores sin eliminar datos; no se migra automáticamente el grafo global ni claves individuales. Nombre/prioridad/activación quedan como columnas internas de compatibilidad, sin controles para el usuario.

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
