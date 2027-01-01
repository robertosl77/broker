# Primer arranque de Broker V1

[PR #16](https://github.com/robertosl77/broker/pull/16) · [Issue #15](https://github.com/robertosl77/broker/issues/15) · [Rama version-1](https://github.com/robertosl77/broker/tree/version-1) · [Acceso](../fichas/acceso.md) · [Orquestador](../fichas/orquestador.md)

## Alcance

Primera entrega ejecutable con datos ficticios. Sirve para comprobar acceso privado, navegación del REA al ADI, gráficos, historial, agenda y pausa persistente. **No envía órdenes ni recibe datos reales.** El motor arranca pausado en la primera instalación. El rótulo «Simulación» identifica escenarios de prueba, no un simulador validado de mercado.

## Arranque diario en Windows

Después de instalar y configurar el acceso, ejecutá [scripts/iniciar.bat](../../scripts/iniciar.bat) y abrí la dirección que muestra la consola (http://localhost:8000 si no se cambió). El [lanzador](../../scripts/iniciar.py) inicia la API con el panel compilado y el motor en una sola consola. Ctrl+C detiene ambos procesos. No inicies también las consolas manuales descritas más abajo. Si configuraste las variables en una sesión de PowerShell, ejecutá el BAT desde esa misma sesión. Ver [AYUDA.txt](../../scripts/AYUDA.txt) y [tarea #17](https://github.com/robertosl77/broker/issues/17).

## Instalación nativa

En una PC o virtual nueva: clonar el repositorio, pasar a la rama `version-1` y ejecutar [scripts/instalar.bat](../../scripts/instalar.bat). Usa Python 3.11, 3.12 o 3.13 si ya está instalado (lanzador `py` o `python` del PATH, prefiere 3.13); si falta Python o Node.js los instala con winget (luego pide volver a ejecutarlo), crea `.venv`, instala dependencias, compila el panel, crea `.env` preguntando el Client ID de Google y el correo del dueño ([preparar_env.py](../../scripts/preparar_env.py)), inicializa la base y ofrece arrancar. Es repetible y no borra la base ni lo cargado en `.env`. Ver decisión 118. Al final pregunta si instalar Ollama, opcional: [scripts/instalar_ollama.bat](../../scripts/instalar_ollama.bat) `[MODELO]` lo instala y baja el modelo (por defecto `granite4.2:3b`, para máquinas sin placa de video) y [scripts/medir_ollama.bat](../../scripts/medir_ollama.bat) `[MODELO] [HH:MM]` mide cuánto tarda un corte de 5 empresas, con Broker cerrado (decisión 119).

Instalación con PowerShell: usar Python 3.12, Node.js 24 y npm. Abrir PowerShell en la raíz del repositorio. No se necesita Docker. Para PostgreSQL usar una base vacía y exclusiva de prueba con permisos de creación de tablas. Proporcionar la URL de SQLAlchemy con el controlador postgresql+psycopg mediante la variable privada BROKER_DEMO_DB en ambos procesos y durante la instalación. Sin esa variable se usa SQLite en broker-demo.db junto al código, excluido de Git.

```powershell
.\instalar.ps1
```

Equivalente manual si no se permiten scripts de PowerShell, verificando cada resultado antes de continuar.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
.\.venv\Scripts\python.exe -m backend.store
```

La creación inicial es repetible sin borrar la pausa ni duplicar el histórico. No ejecutar inicializaciones concurrentes. Para otra versión del esquema se necesitarán migraciones. Usar una base nueva para cada ensayo incompatible.

## Puerto de Broker

La dirección y el puerto salen de `BROKER_ORIGIN` en `.env`; sin esa línea es `http://localhost:8000`. El mismo valor se autoriza en Google. Si otro programa ocupa el puerto, el lanzador avisa y no abre. Los pasos para cambiarlo están en [AYUDA.txt](../../scripts/AYUDA.txt), «CAMBIAR EL PUERTO DE BROKER» ([decisión 178](../decisiones.md)).

## Configuración administrativa de Google (una sola vez)

Se aplica el modelo de [LibreriaIngles](https://github.com/robertosl77/LibreriaIngles/blob/HEAD/backend/.env.example): un único Client ID de la aplicación, definido por el administrador de Google Cloud, independiente de las cuentas que ingresen.

1. El administrador crea el cliente OAuth web de Broker en [Google Cloud](https://console.cloud.google.com/auth/clients). Autoriza los orígenes JavaScript `http://localhost` y `http://localhost:8000` (o el puerto elegido en `BROKER_ORIGIN`). Si el proyecto está en pruebas, habilita los usuarios de prueba exigidos por Google o configura su público antes de desplegarlo. No se requiere Client Secret.
2. Copiar [`.env.example`](../../.env.example) a `.env` en la raíz si todavía no existe. En lo referente a Google, completar únicamente:

   ```dotenv
   BROKER_GOOGLE_CLIENT_ID=123-ejemplo.apps.googleusercontent.com
   ```

   El valor del ejemplo es ficticio. Eliminar las variables antiguas `BROKER_GOOGLE_OWNER_EMAIL` y `BROKER_GOOGLE_SUB`; ya no tienen ningún efecto. Las variables del proceso tienen prioridad sobre el archivo.
3. Al actualizar, detener Broker, obtener los cambios y recompilar con `npm.cmd --prefix frontend run build` (o ejecutar `instalar.ps1` si faltan dependencias). Reiniciar con `scripts/iniciar.bat`. La inicialización crea las nuevas tablas por cuenta sin borrar las anteriores.
4. Abrir la dirección que muestra la consola y pulsar **Acceder con Google**. Cualquier cuenta Google que pueda autenticarse en ese cliente y presente un token válido con correo verificado obtiene su cuenta de Broker. No hay formulario, código de alta, correo preconfigurado, permisos administrativos automáticos ni segundo ingreso.
5. El backend registra el identificador estable `sub` con una clave interna única y recupera la misma cuenta en ingresos posteriores, incluso si cambia el correo. Las sesiones y sus permisos pertenecen a esa cuenta; nunca se toma el usuario de un campo enviado por el navegador. Si falta el Client ID de la aplicación, el acceso permanece cerrado.

**Duración de la sesión (desarrollo local):** en Parámetros › Mi sesión, elegí de 1 a 168 horas y guardá. El valor inicial es 24 horas. Al guardar se reinicia el plazo del navegador actual y queda recordado para futuros ingresos. Cerrar el navegador o suspender la PC no reinicia el plazo: se cuentan horas reales. Si actualizaste desde una versión anterior, iniciá sesión una vez para recibir la nueva duración o cambiá el valor mientras tu sesión anterior siga vigente. El acceso por HTTPS conserva una hora. Cerrar sesión invalida el acceso de inmediato; no hay renovación automática por actividad del panel.

**Si no deja ingresar:** la sesión de Broker vence al cumplirse su plazo incluso si la PC estuvo suspendida. Al regresar, iniciar sesión con Google. Broker muestra «Validando acceso con Google…» y después «Comprobando la sesión de Broker…»; si falla, informa el motivo y permite reintentar. **Comprobar sesión** permite recuperar el acceso si Google ya abrió una sesión pero la consulta posterior falló. Si la base está ocupada o no disponible, esperar unos segundos y volver a intentar. El ingreso tiene prioridad sobre las próximas escrituras de la simulación y sus comparaciones en SQLite, sin detenerlas ni cambiar su velocidad (decisión 293). Una escritura que ya está en curso termina normalmente. Si persiste, guardar el mensaje y reiniciar Broker con Ctrl+C y scripts/iniciar.bat. No borrar archivos de base ni reinstalar. El motor no depende de la sesión web, aunque un reinicio sí detiene temporalmente el proceso. Broker tolera hasta 60 segundos de diferencia entre la hora de la PC y la de Google (decisión 213); si es mayor, sincronizar la hora de Windows. El 401 inicial de `api/status` sin sesión es esperado; el 404 de `favicon.ico` no impide ingresar y el aviso `Cross-Origin-Opener-Policy` por sí solo no prueba un problema de Google. Si sigue fallando, indicar los códigos de POST /api/auth/google y GET /api/status, el texto visible y el mensaje categorizado de consola, sin credenciales ni cookies (decisión 292).

### Aislamiento y actualización desde el esquema anterior

Cada cuenta nueva recibe una copia independiente de los escenarios ficticios, en pausa. El motor recorre las cuentas registradas y procesa sus agendas independientemente de sus sesiones de navegador. La pausa opera sobre todas las empresas de la cuenta actual, no sobre las de otros usuarios. Los cortes, órdenes y posiciones contenidos en ellos, registro, sesiones y estado se consultan y modifican exclusivamente por cuenta derivada de la sesión. Un cambio de cuenta en otra pestaña invalida las acciones con el contexto anterior. Los rechazos de autenticación sin identidad fiable se registran en el log técnico, nunca en el historial de otro usuario.

Si existe un `sub` previamente vinculado en la tabla antigua, al autenticarse exclusivamente ese mismo `sub` se copian sus datos de demostración, pausa e historial a su cuenta nueva. No se asignan los datos antiguos a la primera persona que ingrese. Si no hay vínculo persistido, las tablas antiguas permanecen archivadas sin acceso por web. Las sesiones antiguas quedan invalidadas. No borrar la base: conservar respaldo privado antes de futuras migraciones. El Client ID histórico no se usa.

> Desde la decisión 135 el modo Real usa precios de IOL sin enviar órdenes: ver [IOL](iol.md). Lo que sigue describe la simulación.

V1 todavía es una demostración con datos ficticios; no hay credenciales de IOL/Gemini ni operaciones reales. Su implementación deberá utilizar el mismo aislamiento por cuenta para secretos, órdenes, cartera, estrategia y configuración, sin compartirlos. No publicar este lanzador local en Internet sin los controles de infraestructura correspondientes.

## Simulación dinámica y vista real

Ver el [manual de simulación I-059](simulacion.md). La página ofrece selector Simulación/Real, hora inicial, reloj virtual 1:1, agenda horizontal y cortes dinámicos durante la rueda ficticia. El modo Real no conectado no presenta los datos de ejemplo.

## Motor independiente

Desde otra consola en la misma carpeta y con la misma base de datos, ejecutar lo siguiente.

```powershell
.\.venv\Scripts\python.exe -m backend.worker
```

El proceso consulta su estado cada cinco segundos. Sin rueda simulada iniciada, no genera nuevos cortes. El panel informa si recibió señal reciente, distingue la pausa de la ventana horaria y permite cambiar la habilitación. Cada cambio queda en Registro. Cerrar el navegador deja el proceso activo. Cerrar la consola del motor lo detiene. Aún no está instalado como servicio de Windows.

Para probar feriados se puede definir BROKER_DEMO_HOLIDAYS en ambas consolas con fechas AAAA-MM-DD separadas por comas. Horario de prueba 10:30 a 18:00 sobre el reloj virtual de la rueda elegida, incluso días no hábiles; el cierre tiene su propio corte. Al reanudar se genera un corte de prueba por intervalo de diez minutos, sin reproducir períodos omitidos. El selector conserva el corte elegido al llegar otro. Al detener un proceso con Ctrl+C, el otro sigue independiente.

## Recorrido de comprobación

1. Elegir el 18/12/2026 a las 15:30. Con cuatro órdenes ejecutadas y dos pendientes debe haber $ 127.490 disponibles y $ 900 realizados. La posición abierta muestra $ 120 tras los costos de compra. El prototipo anterior mostraba la diferencia bruta de $ 130.
2. Seleccionar EDN. Abrir las marcas C y V, el objetivo de $ 1.290 y el detalle de lotes. Cambiar entre anual e intradiaria. La media utiliza cinco barras de cinco minutos. Las variaciones sin suficientes observaciones se muestran con un guion.
3. Elegir el corte de las 12:10. La compra programada de GGAL figura pendiente. En el de las 15:30 ya aparece ejecutada. Cambiar de corte no reejecuta el motor.
4. Pausar, cerrar sesión, reiniciar los procesos e ingresar nuevamente. La pausa debe conservarse. Los botones afectan la agenda actual incluso si se está viendo un corte histórico.
5. Si aparece «Sin señal del motor», verificar la segunda consola y la base compartida. Si no hay panel, compilar el frontend y reiniciar la API. Ante ingreso rechazado comprobar origen, cliente y titular. No desactivar la validación.

## Pruebas sin cuentas reales

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
```

El test de navegador se omite si Playwright no está instalado. Para incluirlo, instalar playwright con pip, ejecutar python -m playwright install chromium dentro del entorno y repetir pytest con el frontend compilado. También se puede indicar un ejecutable mediante CHROMIUM_BIN. Las pruebas reemplazan la identidad de Google solo dentro del servidor efímero de prueba.

## Confirmación de pausa

Al pulsar **Pausar Broker**, se abre un diálogo integrado a la interfaz. Explica que se detiene la agenda de todas las empresas de la cuenta actual y que no cancela órdenes ya enviadas a IOL. **Cancelar** (también con Escape) cierra el diálogo sin cambiar el estado. **Confirmar pausa** envía la solicitud utilizando el contexto de cuenta y revisión vigentes; si cambiaron, se pide revisar el estado. El foco inicial de teclado está en Cancelar y se restaura al cerrar. Reanudar sigue siendo inmediato. No usar alertas o confirmaciones nativas de JavaScript en la interfaz.

## Límites de esta entrega

Actualizado el 28/12/2026. Broker lee precios reales de IOL, simula con días reales o al azar, aplica las estrategias de cada autor y registra calibración y auditoría. **No envía órdenes a IOL:** en Real muestra propuestas. Antes de iniciar una simulación, el panel muestra un escenario ficticio de ejemplo. Quedan pendientes el envío real de órdenes y su conciliación, y las pruebas desatendidas en la VM.

### Verificación de I-057

TypeScript/Vite y 12 pruebas de backend correctas: alta automática sin correo ambiental, dos usuarios independientes, sesiones, acceso cruzado rechazado, contexto de pestaña, concurrencia y migración exclusiva del antiguo titular. Se actualizaron las pruebas de navegador; Chromium no está instalado funcionalmente en el entorno. Pendiente comprobar Google real en Windows y PostgreSQL. Sin inversiones reales.

## Comprobar qué versión se levantó

Al ingresar, el panel escribe en la consola del navegador (F12 → Console) tres líneas que empiezan con `[Broker]`: el commit del **panel compilado**, el del **servidor en ejecución** y el del **código en disco**. Un `+cambios` indica archivos modificados sin commitear.

Se muestran dos advertencias:
- «El código en disco es posterior al servidor en ejecución»: falta reiniciar Broker.
- «El panel compilado no coincide con el servidor»: falta compilar el frontend y recargar.

La ruta `GET /api/version` exige sesión y devuelve lo mismo.

Procedimiento de prueba:
1. Detener Broker (cerrar la consola) y ejecutar `git pull origin version-1`.
2. Iniciar con `scripts\iniciar.bat` (instala y compila lo necesario) e ingresar.
3. Abrir la consola del navegador (F12) y filtrar por `Broker`.
4. Comprobar que los tres commits coinciden con el último de la rama y que no hay advertencias.
5. Sin reiniciar Broker, hacer `git pull` de un commit nuevo y recargar la página: aparece el aviso de reinicio.
6. Si se compiló a mano sin reiniciar el servidor tras otro commit, aparece que el panel compilado no coincide. Con el BAT no debería ocurrir.
