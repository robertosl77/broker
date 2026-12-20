# I-060 · Agenda compacta y grafo real de noticias

[Tarea #20](https://github.com/robertosl77/broker/issues/20) · [Simulador](simulacion.md)

## Actualización y uso

Detener Broker, actualizar exclusivamente version-1, instalar la nueva dependencia de cifrado con `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`, compilar `npm.cmd --prefix frontend run build` y ejecutar `scripts\iniciar.bat`. El lanzador crea las tablas nuevas; no requiere borrar la base ni cambiar OAuth o el .env.

En la barra compacta pulsar **Hora simulada** para ajustar la hora inicial por campo o deslizador. Pausar antes de reiniciar una rueda. La hora avanza 1:1 aunque se cierre el desplegable. **Línea de tiempo** abre el stepper con estados y detalles de cada fase; El botón junto al reloj integra estado y acción: **En pausa · Reanudar** (amarillo) o **Habilitado · Pausar** (verde si el motor responde, rojo y Sin señal si no). No hay desplegable de estado ni botón duplicado; pausar conserva su confirmación. En Real el botón no se muestra mientras IOL no esté integrado. **Real** oculta el control virtual y muestra el reloj ART real del servidor y agenda propia. El cambio de vista no modifica la ejecución de la simulación. La agenda real aún usa horarios de referencia, no un calendario bursátil validado; no hay envíos a IOL. Los controles pausa/reanudación existentes corresponden a la rueda de prueba.

## I-061 · Configuración central de proveedores de IA

[Tarea #21](https://github.com/robertosl77/broker/issues/21). Reemplaza la configuración por usuario de I-060 sin modificar OAuth, calendario ni operación de IOL.

Referencia: LibreriaIngles, `frontend/src/app/shared/connections-manager.component.ts`, `frontend/src/app/pages/ai-settings/ai-settings.component.ts`, `backend/app/ai/providers.py` y `backend/app/ai/service.py`: lista central de conexiones de plataforma, prioridad ascendente, credenciales cifradas, estado y failover con espera después de una incidencia. Broker adopta ese concepto y no copia la interfaz ni los servicios comerciales de ese repositorio.

### Alta inicial y administración

1. Detener Broker, actualizar version-1 y agregar al archivo local `.env` (no al ejemplo ni a Git) la variable `BROKER_AI_ADMIN_EMAILS=correo-administrador@gmail.com`. Se admiten varios correos separados por coma. Es una lista de administradores de la IA, **no** una lista de usuarios autorizados a ingresar; todos los usuarios Google verificados mantienen el acceso normal.
2. Recompilar el frontend y ejecutar `scripts/iniciar.bat`. Las tablas nuevas se crean al iniciar. No se requiere reinstalar dependencias si se instaló I-060.
3. Ingresar con una cuenta Google verificada incluida en esa lista. En **Grafo de noticias → Conexiones de IA**, agregar una conexión con proveedor, nombre, modelo, prioridad, clave y habilitación. El modelo sugerido es editable; debe tener capacidad de búsqueda web y salida de texto JSON. Prioridad 1 primero; igualdad resuelta de forma estable por identificador. Se admiten hasta ocho conexiones, incluidas varias de un mismo proveedor.
4. **Guardar conexión** no consulta a la IA. Para probar realmente el orden y la generación de noticias pulsar **Actualizar grafo**. Puede consumir cuota o generar cargos, incluyendo en los respaldos habilitados. No hay tarifa gratuita garantizada; múltiples claves de un mismo proyecto pueden compartir límites. Deshabilitar conexiones que no se autorice usar.
5. Editar nombre, modelo, prioridad, activación o reemplazar clave; al editar dejar la clave vacía para mantenerla. Eliminar exige confirmación. No se cambia el proveedor de una conexión existente: agregar otra. La edición usa revisión optimista; si hay una generación en curso se debe esperar. El listado no devuelve credenciales.
6. Un usuario normal solo ve estado y grafo común; no configura claves ni puede forzar consultas ni llamar las rutas administrativas. La generación automática sigue independiente de la sesión.

### Adaptadores y fuentes

- Google Gemini: generateContent con google_search y luego JSON; sugerido gemini-3.5-flash-lite.
- OpenAI: Responses API con web_search, anotaciones url_citation y luego JSON; sugerido gpt-5-mini.
- Anthropic Claude: Messages API con web_search_20250305, citas web_search_result_location y luego JSON; sugerido claude-sonnet-4-6.
- Documentación: https://ai.google.dev/gemini-api/docs/google-search, https://developers.openai.com/api/docs/guides/tools-web-search, https://developers.openai.com/api/docs/guides/structured-outputs y https://platform.claude.com/docs/en/agents-and-tools/tool-use/web-search-tool.

La primera solicitud debe devolver segmentos con referencias reales; la segunda transforma esa evidencia en un grafo JSON. Se exige evidencia de grounding, URLs HTTPS del proveedor, nodos únicos y relaciones con referencias válidas. Un modelo sin soporte de búsqueda, con clave inválida o cuota agotada no puede producir un OK ficticio. Los adaptadores no son simples nombres de proveedores; cada uno tiene un contrato HTTP propio. Los modelos sugeridos y cuotas dependen de disponibilidad y facturación de la cuenta; no se descubren automáticamente aún. No se cubren proveedores arbitrarios mediante URL libre.

### Rutina de generación, costos y persistencia

- Las noticias no dependen del usuario ni contienen datos de cartera, credenciales IOL u órdenes. La agenda de referencia 09:30 y cada hora se conserva. Se comparte un único grafo válido de plataforma con timestamp real y modelo/proveedor. Un bloqueo en base evita consultas simultáneas por varias cuentas y reutiliza el resultado automático hasta 55 minutos. La renovación manual es exclusiva del administrador y puede consumir cuota adicional.
- Ante error se registra el proveedor, estado y motivo seguro; se prueba el siguiente habilitado en orden. En espera: cuota/credencial 60 minutos; error/red 5 minutos. La edición de una conexión reinicia su espera; los proveedores no configurados o deshabilitados no se consultan. Si fallan todos, amarillo y se retiene el último grafo válido. No se muestran tokens restantes exactos: los límites son dependientes de la cuenta y no se han integrado métricas de consumo; se muestran errores de cuota y estado observado.
- Tablas nuevas `broker_news_connections` (conexiones centrales cifradas, prioridad, estado, revisión y espera), `broker_news_platform` (último grafo y bloqueo global) y `broker_news_attempts` (eventos por cuenta/slot). Las antiguas `broker_news_config` y `broker_news_graphs` permanecen sin uso ni migración automática; no se promueve una credencial de usuario a la plataforma. Volver a registrar las claves que se autoricen globalmente. Los datos anteriores no se borran sin autorización.
- Fernet y archivo local `.broker-secrets.key` excluido de Git; o `BROKER_SECRETS_KEY` gestionada externamente en producción. Proteger base y clave maestra mediante permisos del sistema y no compartirlas juntas. No se devuelve clave íntegra ni máscara, no se guarda en Git ni se vuelca respuesta cruda de errores al registro.
- Rutas autenticadas y con contexto de cuenta: `GET/POST /api/news/connections`, `POST /api/news/connections/delete` y `POST /api/news/refresh` restringidas al administrador. Se elimina `POST /api/news/config`. Estado y grafo común en `GET /api/status`. Protección de origen en escrituras.
- La fecha de adquisición es real; nunca se introduce en análisis o calibración histórica si es posterior al instante de decisión. Sin integración con el motor de órdenes.

## Validación

Ruff, compilación TypeScript/Vite y pruebas de backend con respuestas controladas: autorización, cifrado, prioridad, fallo de cuota y respaldo, reutilización del grafo por cuenta, conservación al fallar y adaptadores de citas OpenAI/Claude. Pendiente validar credenciales y modelos reales de los tres proveedores y diseño en Windows/Chromium. No hay garantía de disponibilidad o gratuidad de ninguna API.

### Ajuste visual de la línea de tiempo

Los conectores van de centro a centro, debajo de los círculos y encima del fondo de los botones; no desaparecen al pasar el puntero, seleccionar o navegar con teclado. Los segmentos entre dos eventos completados se muestran en verde; los restantes conservan la línea gris continua. La apertura simulada muestra el horario previsto (10:30), diferenciándolo de la hora de registro si se inició el ejercicio más tarde.

### Horario efectivo de IOL: pendiente de validación

IOL publica las 10:30 ART como inicio para acciones y CEDEARs ([ayuda de IOL](https://iol.invertironline.com/User/Articulo?articleId=12477317483419)). Esto no certifica la primera cotización nueva que entrega su API. BYMA publicó horarios vigentes desde el 02/11/2026 ([comunicado 19031](https://www.byma.com.ar/comunicados/com19031-horarios)); hay diferencias por plazo de liquidación y temporada, según [Banco Piano](https://www.bancopiano.com.ar/Inversiones/Servicios/Noticias/Nota/nuevos-horarios-de-negociacion-byma). El horario de cierre de 16:30 del simulador sigue siendo ficticio. Para integración real verificar en una rueda hábil, mediante consultas de solo lectura antes y después de las 10:30, timestamp de última cotización/operación, puntas y volumen por instrumento y plazo, distinguiendo información del cierre anterior de novedades de preapertura y primera operación. No habilitar decisiones de mercado solo por recibir una respuesta HTTP exitosa. Sin modificar horarios, ciclos ni órdenes en este ajuste estético.
