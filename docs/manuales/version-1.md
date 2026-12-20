# Primer arranque de Broker V1

[PR #16](https://github.com/robertosl77/broker/pull/16) · [Issue #15](https://github.com/robertosl77/broker/issues/15) · [Rama version-1](https://github.com/robertosl77/broker/tree/version-1) · [Acceso](../fichas/acceso.md) · [Orquestador](../fichas/orquestador.md)

## Alcance

Primera entrega ejecutable con datos ficticios. Sirve para comprobar acceso privado, navegación del REA al ADI, gráficos, historial, agenda y pausa persistente. **No envía órdenes ni recibe datos reales.** El motor arranca pausado en la primera instalación. El rótulo «Simulación» identifica escenarios de prueba, no un simulador validado de mercado.

## Arranque diario en Windows

Después de instalar y configurar el acceso, ejecutá [scripts/iniciar.bat](../../scripts/iniciar.bat) y abrí http://localhost:8000. El [lanzador](../../scripts/iniciar.py) inicia la API con el panel compilado y el motor en una sola consola. Ctrl+C detiene ambos procesos. No inicies también las consolas manuales descritas más abajo. Si configuraste las variables en una sesión de PowerShell, ejecutá el BAT desde esa misma sesión. Ver [AYUDA.txt](../../scripts/AYUDA.txt) y [tarea #17](https://github.com/robertosl77/broker/issues/17).

## Instalación nativa

Usar Python 3.12, Node.js 24 y npm. Abrir PowerShell en la raíz del repositorio. No se necesita Docker. Para PostgreSQL usar una base vacía y exclusiva de prueba con permisos de creación de tablas. Proporcionar la URL de SQLAlchemy con el controlador postgresql+psycopg mediante la variable privada BROKER_DEMO_DB en ambos procesos y durante la instalación. Sin esa variable se usa SQLite en broker-demo.db junto al código, excluido de Git.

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

## Configuración inicial de acceso

Tomar como referencia la [guía de LibreriaIngles](https://github.com/robertosl77/LibreriaIngles/blob/HEAD/docs/guia_mvp_funcional.md) y su [backend/.env.example](https://github.com/robertosl77/LibreriaIngles/blob/HEAD/backend/.env.example). Broker conserva la autenticación obligatoria.

1. Si ya instalaste una versión anterior, detené Broker y ejecutá nuevamente `instalar.ps1` para instalar python-dotenv y recompilar la pantalla.
2. En [Google Cloud](https://console.cloud.google.com/auth/clients), configurá el consentimiento y creá un cliente OAuth de tipo aplicación web para Broker. En orígenes JavaScript autorizados agregá `http://localhost` y `http://localhost:8000`. Si Google exige usuarios de prueba, agregá tu propia cuenta al proyecto. Copiá el Client ID. No se requiere Client Secret para este flujo.
3. Opcionalmente copiá [el archivo .env.example](../../.env.example) a `.env` en la raíz. Podés completar `BROKER_GOOGLE_CLIENT_ID` para que aparezca precargado. Conservá `BROKER_GOOGLE_SUB` vacío para usar el asistente. Las variables de entorno ya definidas tienen prioridad sobre el archivo.
4. Ejecutá `scripts/iniciar.bat`. Cuando no hay titular, la consola muestra un código de alta aleatorio válido durante quince minutos. Abrí http://localhost:8000, ingresá el Client ID, tu correo y ese código. Seleccioná «Vincular cuenta» y elegí tu cuenta de Google.
5. El servidor verifica el token, su audiencia y el nonce asociado al alta; exige correo verificado y coincidente. Registra una única identidad por su `sub` en la base de Broker. El código no se almacena. A continuación usá «Continuar con Google» para ingresar.
6. Los próximos arranques usan la identidad registrada. No tenés que volver a introducir el código ni el Client ID. Si vence el código antes del alta, reiniciá el BAT.

La identidad guardada en la base tiene prioridad sobre la configuración manual anterior. Si todavía no hay registro, se admite la configuración legacy mediante BROKER_GOOGLE_CLIENT_ID y BROKER_GOOGLE_SUB ya verificado. No hay un endpoint de cambio o recuperación del titular: cualquier migración requiere una intervención administrativa privada y preservación de la base. No borres la base para resolver un problema de ingreso.

El asistente se habilita solo desde el lanzador local que genera el código, con la API vinculada a loopback. No habilitarlo en servidores remotos. Cerrar sesión no cambia la pausa ni la agenda. Nunca guardar `.env`, tokens ni códigos de alta en Git.

## Motor independiente

Desde otra consola en la misma carpeta y con la misma base de datos, ejecutar lo siguiente.

```powershell
.\.venv\Scripts\python.exe -m backend.worker
```

El proceso consulta su estado cada 15 segundos. El panel informa si recibió señal reciente, distingue la pausa de la ventana horaria y permite cambiar la habilitación. Cada cambio queda en Registro. Cerrar el navegador deja el proceso activo. Cerrar la consola del motor lo detiene. Aún no está instalado como servicio de Windows.

Para probar feriados se puede definir BROKER_DEMO_HOLIDAYS en ambas consolas con fechas AAAA-MM-DD separadas por comas. Horario sintético de lunes a viernes de 10:30 a 16:30, hora argentina, sin incluir el cierre. Al reanudar se genera un corte de prueba por intervalo de diez minutos, sin reproducir períodos omitidos. El selector conserva el corte elegido al llegar otro. Al detener un proceso con Ctrl+C, el otro sigue independiente.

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

## Límites de esta entrega

Los precios, volúmenes, órdenes, fundamentos, noticias de ejemplo y horarios son ficticios. Cada día es un escenario independiente. Las variaciones, medias, reservas y saldos sí se calculan. Los cortes nuevos solo registran observaciones sintéticas. No hay inferencia de Ollama, grafo de Gemini, ejecución de estrategias, calibración ni conexión con IOL. No activar Murphy mientras siga como borrador. Quedan pendientes la integración de proveedores, la conciliación de órdenes, el calendario oficial, la persistencia operativa con migraciones, el despliegue desatendido y las pruebas en la VM y con Google real.
