@echo off
rem Primera instalacion de Broker en una PC o virtual nueva (Windows 10/11).
rem Uso: clonar el repo, cambiar a la rama version-1 y hacer doble clic en scripts\instalar.bat.
rem Es repetible: si algo ya esta instalado, lo saltea. No borra la base ni el .env.
setlocal EnableExtensions DisableDelayedExpansion
pushd "%~dp0.." || exit /b 1

echo ============================================
echo   BROKER - primera instalacion
echo ============================================
echo.

echo [1/6] Python (3.11 a 3.13) y Node.js...
set "FALTA_ALGO="
call :buscar_python
if not defined PY (
    set "FALTA_ALGO=1"
    call :instalar Python.Python.3.13 "Python 3.13" "https://www.python.org/downloads/windows/"
) else (
    for /f "delims=" %%v in ('%PY% --version') do echo     %%v ya instalado.
)
where npm.cmd >nul 2>nul
if errorlevel 1 (
    set "FALTA_ALGO=1"
    call :instalar OpenJS.NodeJS.LTS "Node.js" "https://nodejs.org/"
) else (
    for /f "delims=" %%v in ('node --version') do echo     Node.js %%v ya instalado.
)
if defined FALTA_ALGO (
    echo.
    echo Cuando terminen las instalaciones, CERRA esta ventana y volve a ejecutar
    echo scripts\instalar.bat para que Windows tome los programas nuevos.
    goto :fin_pausa
)

echo [2/6] Entorno de Python (.venv)...
if exist ".venv\Scripts\python.exe" (
    echo     Ya existe.
) else (
    %PY% -m venv .venv
    if errorlevel 1 (
        echo No se pudo crear el entorno de Python.
        goto :error
    )
)

echo [3/6] Dependencias de Python...
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 (
    echo No se pudieron instalar las dependencias de Python.
    echo Si la red usa proxy, configurelo y vuelva a ejecutar.
    goto :error
)

echo [4/6] Panel web (puede tardar unos minutos)...
call npm.cmd --prefix frontend ci --no-audit --no-fund
if errorlevel 1 (
    echo No se pudieron instalar las dependencias del panel.
    goto :error
)
call npm.cmd --prefix frontend run build
if errorlevel 1 (
    echo No se pudo compilar el panel.
    goto :error
)

echo [5/6] Archivo de configuracion .env...
".venv\Scripts\python.exe" -m scripts.preparar_env
if errorlevel 1 (
    echo No se pudo preparar el archivo .env.
    goto :error
)

echo [6/6] Base de datos...
".venv\Scripts\python.exe" -m backend.store
if errorlevel 1 (
    echo No se pudo inicializar la base de datos.
    goto :error
)

echo.
echo ============================================
echo   Instalacion terminada.
echo   Para arrancar Broker: scripts\iniciar.bat
echo   y abrir la direccion que muestra esa ventana
echo ============================================
echo.
choice /c SN /m "Instalar tambien Ollama (opcional, para usar IA local)"
if not errorlevel 2 call "%~dp0instalar_ollama.bat"
choice /c SN /m "Iniciar Broker ahora"
if errorlevel 2 (
    popd
    exit /b 0
)
popd
call "%~dp0iniciar.bat"
exit /b %errorlevel%

:buscar_python
rem Usa el primer Python 3.11, 3.12 o 3.13 que encuentre: lanzador py o python del PATH.
set "PY="
for %%c in ("py -3.13" "py -3.12" "py -3.11" "python") do (
    if not defined PY (
        %%~c -c "import sys; sys.exit(0 if sys.version_info[:2] in ((3, 11), (3, 12), (3, 13)) else 1)" >nul 2>nul
        if not errorlevel 1 set "PY=%%~c"
    )
)
exit /b 0

:instalar
rem %1 = paquete de winget, %2 = nombre, %3 = pagina de descarga manual
where winget >nul 2>nul
if errorlevel 1 (
    echo     Falta %~2 y esta PC no tiene winget.
    echo     Descargalo e instalalo desde %~3
    exit /b 0
)
echo     Falta %~2. Instalando con winget...
winget install --id %~1 -e --accept-source-agreements --accept-package-agreements
if errorlevel 1 (
    echo     winget no pudo instalar %~2. Descargalo desde %~3
)
exit /b 0

:error
echo.
echo Revise el mensaje anterior y scripts\AYUDA.txt.
:fin_pausa
popd
pause
exit /b 1
