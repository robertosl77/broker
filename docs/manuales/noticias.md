# I-060 · Agenda compacta y grafo real de noticias

[Tarea #20](https://github.com/robertosl77/broker/issues/20) · [Simulador](simulacion.md)

## Actualización y uso

Detener Broker, actualizar exclusivamente version-1, instalar la nueva dependencia de cifrado con `.\.venv\Scripts\python.exe -m pip install -r requirements.txt`, compilar `npm.cmd --prefix frontend run build` y ejecutar `scripts\iniciar.bat`. El lanzador crea las tablas nuevas; no requiere borrar la base ni cambiar OAuth o el .env.

En la barra compacta pulsar **Hora simulada** para ajustar la hora inicial por campo o deslizador. Pausar antes de reiniciar una rueda. La hora avanza 1:1 aunque se cierre el desplegable. **Línea de tiempo** abre el stepper con estados y detalles de cada fase; El botón junto al reloj integra estado y acción: **En pausa · Reanudar** (amarillo) o **Habilitado · Pausar** (verde si el motor responde, rojo y Sin señal si no). No hay desplegable de estado ni botón duplicado; pausar conserva su confirmación. En Real el botón no se muestra mientras IOL no esté integrado. **Real** oculta el control virtual y muestra el reloj ART real del servidor y agenda propia. El cambio de vista no modifica la ejecución de la simulación. La agenda real aún usa horarios de referencia, no un calendario bursátil validado; no hay envíos a IOL. Los controles pausa/reanudación existentes corresponden a la rueda de prueba.

## Configuración individual de Gemini

1. Ingresar con Google.
2. Abrir **Grafo de noticias → Configurar Gemini**.
3. Obtener una clave propia desde https://aistudio.google.com/apikey; verificar cuota y facturación de búsqueda. Introducirla solo en el formulario privado y pulsar **Guardar y consultar**. No incluirla en mensajes, Git o .env.
4. El servidor hace la consulta real. Si falta clave, cuota, conexión, evidencia o formato correcto, el estado es amarillo, se registra la incidencia y nunca aparece un grafo inventado. Si existía un grafo real anterior se mantiene con su fecha. El botón Actualizar grafo permite solicitar otra consulta.

Dos solicitudes por actualización: Gemini 3.5 Flash-Lite con Google Search y luego transformación de sus segmentos fundamentados a JSON semántico con nodos, vínculos e índices de fuentes. Se exige evidencia de grounding, URLs HTTPS provenientes del proveedor, referencias existentes, nodos únicos, relaciones válidas y límites de tamaño. Las relaciones representan interpretación de Gemini, no verificación humana ni recomendación. Ver documentación oficial https://ai.google.dev/gemini-api/docs/google-search y https://aistudio.google.com/docs/models/gemini-3.5-flash-lite. Pueden existir cargos por búsqueda o consumo de tokens según el proyecto. El visor permite seleccionar nodos y ver relaciones/fuentes; los datos obtenidos son de la fecha real, nunca de la hora virtual. No alimentan aún decisiones ni calibración; para una futura calibración solo usar evidencia disponible al momento de decisión y versionar grafos históricos.

## Ejecución, persistencia y seguridad

- Noticias de solo lectura, independientes del motor de órdenes, incluidas en simulación incluso con la agenda de trading pausada. La programación de referencia es 09:30 y cada hora hasta antes del cierre. En real se consulta de lunes a viernes dentro de esa franja de referencia; los feriados y calendario real siguen pendientes. Cada rueda virtual usa el último horario vencido, sin repetir los anteriores. Los slots se registran por cuenta, modo y fecha/rueda. Se comparte un grafo real reciente (menos de 55 minutos) para evitar consumo duplicado. Actualizar manualmente puede consumir cuota adicional. La consulta se ejecuta fuera del bloqueo de la cuenta; el motor sigue enviando su heartbeat. No se reintenta indefinidamente un slot fallido.
- Tablas `broker_news_config` (clave cifrada), `broker_news_graphs` (último grafo válido por cuenta, con evidencias y fecha real) y `broker_news_attempts` (estado de intentos y slots). El registro central conserva las incidencias. No se conservan todavía todas las versiones del contenido del grafo.
- Clave cifrada con Fernet, clave maestra local `.broker-secrets.key` excluida de Git; resguardar archivo y base con permisos de cuenta del sistema operativo. Para despliegues futuros usar `BROKER_SECRETS_KEY` como secreto de infraestructura común a API y worker, sin versionarlo. Si se pierde la clave maestra no se pueden recuperar las credenciales cifradas; reconfigurar de forma administrada. No compartir la base y clave maestra juntas. La interfaz no devuelve la clave (ni parcialmente) y los errores registrados no contienen respuesta cruda ni secretos.
- Rutas privadas `POST /api/news/config`, `POST /api/news/refresh`, estado en `GET /api/status`; autenticación y contexto de cuenta previos, protección de origen para escrituras. No se modifica Google OAuth ni se habilita acceso sin sesión.
- Eventos sintéticos de noticias antiguos quedan preservados en histórico pero se ignoran en el estado actual. Los demás eventos sintéticos siguen identificados como tales. Real no muestra resultados de prueba.

## Validación

Pruebas backend con Gemini sustituido por respuestas controladas: autenticación, aislamiento, cifrado, rechazo de respuesta no fundamentada, conservación de grafo ante fallo. Compilación TypeScript/Vite y Ruff. Pendiente una consulta efectiva con la clave del usuario, validación visual en Windows/Chromium y calendario/IOL. La implementación no constituye una validación del proveedor en producción.

### Ajuste visual de la línea de tiempo

Los conectores van de centro a centro, debajo de los círculos y encima del fondo de los botones; no desaparecen al pasar el puntero, seleccionar o navegar con teclado. Los segmentos entre dos eventos completados se muestran en verde; los restantes conservan la línea gris continua. La apertura simulada muestra el horario previsto (10:30), diferenciándolo de la hora de registro si se inició el ejercicio más tarde.

### Horario efectivo de IOL: pendiente de validación

IOL publica las 10:30 ART como inicio para acciones y CEDEARs ([ayuda de IOL](https://iol.invertironline.com/User/Articulo?articleId=12477317483419)). Esto no certifica la primera cotización nueva que entrega su API. BYMA publicó horarios vigentes desde el 02/11/2026 ([comunicado 19031](https://www.byma.com.ar/comunicados/com19031-horarios)); hay diferencias por plazo de liquidación y temporada, según [Banco Piano](https://www.bancopiano.com.ar/Inversiones/Servicios/Noticias/Nota/nuevos-horarios-de-negociacion-byma). El horario de cierre de 16:30 del simulador sigue siendo ficticio. Para integración real verificar en una rueda hábil, mediante consultas de solo lectura antes y después de las 10:30, timestamp de última cotización/operación, puntas y volumen por instrumento y plazo, distinguiendo información del cierre anterior de novedades de preapertura y primera operación. No habilitar decisiones de mercado solo por recibir una respuesta HTTP exitosa. Sin modificar horarios, ciclos ni órdenes en este ajuste estético.
