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

## Configuración de acceso

Registrar un cliente web propio de Broker en [Google Identity](https://developers.google.com/identity/gsi/web/guides/get-google-api-clientid) con los orígenes locales http://localhost y http://localhost:8000. Configurar en el proceso web el ID del cliente y el identificador estable sub de la cuenta del titular comprobado por un canal privado. No usar el correo como sub. El alta inicial asistida todavía no está implementada. Nunca pegar tokens de identidad, contraseñas o claves en el repositorio.

```powershell
$env:BROKER_GOOGLE_CLIENT_ID = Read-Host 'ID de cliente web'
$env:BROKER_GOOGLE_SUB = Read-Host 'Identificador verificado del titular'
$env:BROKER_ORIGIN = 'http://localhost:8000'
.\.venv\Scripts\python.exe -m uvicorn backend.api:create_app --factory --host 127.0.0.1 --port 8000
```

Ingresar en http://localhost:8000 desde el navegador del mismo equipo. No exponer este servidor de prueba a Internet. Sin ambas variables, se muestra el ingreso cerrado. Solo el titular permitido recibe una sesión de una hora. La sesión se invalida en el servidor al salir. El cierre del panel no cambia la pausa.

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
