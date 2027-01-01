# I-051 · Acceso privado con Google

[Mapa](../ideas.md) · [Decisiones](../decisiones.md) · [Tarea #13](https://github.com/robertosl77/broker/issues/13)

## Propósito y alcance

El 19/12/2026 el titular pidió proteger la aplicación mediante su cuenta de Google. En V1 se prevé un único titular habilitado. El acceso multiusuario queda como evolución futura. El requisito alcanza la interfaz web, consultas directas a la API, controles del motor y cualquier canal de actualización, también cuando se accede desde la propia VM.

La identificación se hace con Google. No se necesita leer Gmail, contactos o Drive. No pedir la contraseña de Google. Iniciar sesión tampoco conecta automáticamente IOL ni concede acceso a Gemini.

## Recorrido del usuario

1. Sin sesión, mostrar únicamente el nombre de Broker y el botón «Continuar con Google». No precargar saldos, gráficos, símbolos, alertas ni datos de configuración. Un enlace directo a un ADI requiere el mismo control.
2. El servidor comprueba la identidad y la habilitación antes de abrir una sesión de Broker. Un usuario válido de Google sin permiso ve «Esta cuenta no tiene acceso a Broker» y puede cambiar de cuenta. Un ingreso cancelado o fallido deja el panel cerrado y permite reintentar.
3. Con acceso, abrir la jornada o restaurar la ruta interna autorizada. Mostrar la cuenta en el menú del panel con la opción «Cerrar sesión». Consultar el estado real del motor sin alterar la agenda.
4. Al salir o vencer la sesión, invalidar la sesión en el servidor, cerrar las conexiones del panel, limpiar los datos de pantalla y volver al ingreso. Al volver atrás o recuperar otra pestaña, verificar la sesión antes de mostrar datos. Evitar la caché compartida de respuestas privadas.

## Controles propuestos para la implementación

- Registrar un cliente web propio de Broker con los orígenes permitidos por ambiente. Para desarrollo local revisar la configuración de localhost. Para acceso remoto usar HTTPS. No reutilizar credenciales de otro proyecto.
- Verificar en el backend el token de identidad mediante una biblioteca mantenida. Comprobar firma, emisor, destinatario del entorno y vencimiento. Validar el origen de la solicitud y la protección contra falsificación según el flujo elegido. No confiar en un correo o identificador enviado sin verificar por el navegador.
- Vincular la identidad verificada mediante el identificador estable de Google (`sub`) y comprobar que su registro interno esté habilitado. Como propuesta, preparar la vinculación del titular por un canal administrativo privado. No otorgar la titularidad al primer visitante. Si no hay titular configurado, denegar el acceso. No publicar el correo o identificador en GitHub.
- Usar una sesión propia revocable con vencimiento, cookie HttpOnly, política SameSite adecuada y Secure en HTTPS. Proteger las acciones que cambian estado contra solicitudes falsificadas. Revalidar permisos en cada solicitud y canal de eventos. Sin sesión válida, responder 401 en la API privada. Con identidad conocida sin permiso, denegar con 403.
- Mantener en el servidor los secretos de IOL y Gemini protegidos y separados de la sesión web. No devolver secretos completos al navegador ni incluirlos en el log, errores o capturas. Registrar accesos, denegaciones, cierre y cambios de configuración con referencias internas y fecha, sin tokens.

## Relación con la autonomía I-050

La sesión controla el acceso humano. El motor usa su propia configuración operativa persistente. Cerrar el navegador, cerrar sesión, vencer una cookie o fallar un nuevo ingreso con Google no detiene ni reanuda Broker. Una pausa manual sigue vigente al volver a ingresar. Si el motor pierde acceso a IOL, aplicar [I-040](informacion_incompleta.md). La continuidad de las credenciales de cada proveedor debe probarse independientemente del inicio de sesión con Google.

## Evolución posible a varios usuarios

Prever un propietario interno para las conexiones, configuración, estrategia, agenda, cartera, lotes, órdenes, reservas, historial, alertas y calibración. Si se habilitan varios usuarios, cada uno configurará sus propias conexiones IOL y Gemini. Nunca utilizar las de otra cuenta como alternativa. Obtener el ámbito autorizado desde la sesión verificada y comprobarlo también en tareas programadas, cachés, exportaciones y eventos.

En V1 la pausa y la estrategia siguen siendo globales para toda la aplicación. Antes de habilitar varios titulares, definir el alcance por cuenta de estos controles y los permisos administrativos. La separación propuesta no habilita el registro público ni cambia el comportamiento vigente.

## Pruebas de aceptación a realizar durante el desarrollo

| Caso | Resultado esperado |
| --- | --- |
| Abrir una ruta privada, API o canal de eventos sin sesión | Ningún dato privado ni control disponible. |
| Usar otra cuenta Google válida, incluso en la primera visita | Acceso denegado y ninguna alta automática. |
| Presentar un token vencido o dirigido a otra aplicación | No crear sesión. |
| Ingresar con el titular habilitado | Ver el corte guardado y el estado actual sin disparar un nuevo ciclo. |
| Cerrar sesión e intentar volver o reutilizarla | Sin datos ni acciones permitidas. El motor conserva su estado anterior. |
| Vencer la sesión con el motor pausado o activo | Mantener la pausa o la agenda según corresponda. |
| Futuro multiusuario con dos cuentas ficticias | Impedir acceso cruzado por identificador, configuración, log o proceso en segundo plano. |

## Referencias e historial

Antecedente interno: [LibreriaIngles](https://github.com/robertosl77/LibreriaIngles) y su [guía funcional](https://github.com/robertosl77/LibreriaIngles/blob/HEAD/docs/guia_mvp_funcional.md). Tomar como referencia la identidad estable y las conexiones individuales. El acceso local sin Google de ese proyecto queda excluido del panel con datos reales.

Referencias para desarrollo: [cliente web](https://developers.google.com/identity/gsi/web/guides/get-google-api-clientid), [validación de identidad en el servidor](https://developers.google.com/identity/gsi/web/guides/verify-google-id-token) y [gestión de sesiones](https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html).

Registro funcional del 19/12/2026. Quedan para implementación el alta privada del titular, la configuración de entornos y las pruebas. El prototipo con datos ficticios no implementa autenticación.

## I-055 · Alta inicial implementada (antecedente sustituido por I-056)

El asistente anterior utilizaba un código temporal de consola y formulario de alta. Se conserva el antecedente en el historial Git.

## I-056 · Configuración centralizada y acceso con un clic (antecedente sustituido por I-057)

El administrador configura el Client ID exclusivo de Broker y la cuenta permitida de la instalación V1 en el `.env` privado. No se solicita Client ID, correo ni código en el navegador. La cuenta administradora de Google Cloud no necesita coincidir con la cuenta usuaria. Un único clic en el botón oficial de Google autentica y, en el primer ingreso del correo previamente autorizado y verificado, registra su `sub` y crea la sesión. La cuenta no autorizada no puede reclamar el panel. Se conserva el `sub` existente y se ignora el Client ID histórico almacenado en base. La configuración ausente mantiene cerrado el acceso. Los endpoints de alta anterior y el código de consola se retiran. Ver [manual](../manuales/version-1.md) y [tarea #18](https://github.com/robertosl77/broker/issues/18).

En el futuro todos los usuarios usarán el mismo Client ID sin configuración técnica individual. La apertura efectiva a varias cuentas exige aislamiento previo de datos y permisos. No incorpora login sin Google ni amplía el alcance de V1.

## I-057 · Autenticación y registro por usuario

El titular elimina explícitamente toda cuenta individual de la configuración ambiental. El único parámetro Google es `BROKER_GOOGLE_CLIENT_ID`, administrado centralmente. Se reemplaza la restricción de titular único de I-051 e I-056 y cualquier requisito anterior de preautorizar el correo dentro de Broker. El registro se efectúa automáticamente al verificar un token Google válido y correo verificado. El identificador estable `sub` es único y se vincula con un identificador interno. Las sesiones, controles, cortes y eventos de demostración están aislados por cuenta; el motor recorre cuentas y cada pausa afecta a todas las empresas de esa cuenta. Los datos antiguos solo migran al `sub` persistido correspondiente; sin propietario verificable se conservan archivados. No habilita acceso de usuario a configuraciones administrativas de Google Cloud. No implementar credenciales ni ejecución real en esta tarea. Ver [manual](../manuales/version-1.md) y [tarea #18](https://github.com/robertosl77/broker/issues/18).

## Recuperación después de suspensión o vencimiento (decisión 292)

El 01/01/2027 se reportó que luego de suspender la PC el panel queda en «Validando acceso…» aun al recargar. La sesión propia de 60 minutos mantiene su vencimiento; el problema es no completar o informar el reingreso. El panel coordina las consultas de sesión, diferencia validación de Google de comprobación de la cookie de Broker y permite reintentos. Los límites de la espera interactiva son independientes de la agenda (ver decisión 292). Un 503 distingue fallas de conectividad de Google y bloqueos/no disponibilidad de la base. La captura del latido mostró un OperationalError, cuya causa concreta sigue pendiente de confirmación en Windows. Ver [manual](../manuales/version-1.md#configuración-administrativa-de-google-una-sola-vez) y [#18](https://github.com/robertosl77/broker/issues/18).

### Competencia de escrituras durante la simulación acelerada (decisión 293)

El diagnóstico de 292 confirmó un acceso bloqueado por la base y el titular relacionó el caso con simulación acelerada. Se establece prioridad cooperativa de ingreso frente al motor simulado y las escrituras de comparaciones paralelas en SQLite; los trabajos retoman sin cambiar la velocidad ni la pausa. La prioridad se comunica mediante señales temporales por intento junto al archivo local de base (no contienen datos de sesión ni se guardan como conocimiento). No se interrumpe un corte que ya escribe. Ver [#18](https://github.com/robertosl77/broker/issues/18); pendiente prueba en Windows.

### Duración configurable de sesión en desarrollo local (decisión 294)

En Parámetros › Mi sesión, cada usuario puede elegir 1–168 horas reales; se parte de 24 horas en localhost por HTTP. El guardado explícito renueva el plazo de la sesión actual en la base y la cookie, y los siguientes ingresos usan la preferencia persistida. Las sesiones anteriores o de otros navegadores no se prolongan automáticamente. No hay renovación por consultas automáticas ni acceso indefinido. En HTTPS se conserva la duración de una hora y no está disponible este ajuste local. No modifica las credenciales de IOL, la estrategia, la simulación ni la pausa. Ver [#18](https://github.com/robertosl77/broker/issues/18) y [manual](../manuales/version-1.md).
