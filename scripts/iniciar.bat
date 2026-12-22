@echo off
setlocal EnableExtensions DisableDelayedExpansion
pushd "%~dp0.." || exit /b 1

if not exist ".venv\Scripts\python.exe" (
    echo Falta el entorno de Python. Ejecute primero scripts\instalar.bat.
    goto :error
)

echo [1/3] Dependencias de Python...
".venv\Scripts\python.exe" -m pip install --quiet --disable-pip-version-check -r requirements.txt
if errorlevel 1 (
    echo No se pudieron instalar las dependencias de Python.
    goto :error
)

echo [2/3] Panel web...
where npm.cmd >nul 2>nul
if errorlevel 1 (
    if exist "frontend\dist\index.html" (
        echo AVISO: Node.js no esta instalado. Se usa el panel ya compilado, que puede estar desactualizado.
        goto :start
    )
    echo Falta Node.js para compilar el panel. Instale Node.js 24 y vuelva a ejecutar.
    goto :error
)
if not exist "frontend\node_modules" (
    call npm.cmd --prefix frontend ci --no-audit --no-fund
    if errorlevel 1 (
        echo No se pudieron instalar las dependencias del panel.
        goto :error
    )
)
call npm.cmd --prefix frontend run build
if errorlevel 1 (
    echo No se pudo compilar el panel.
    goto :error
)

:start
echo [3/3] Iniciando Broker...
".venv\Scripts\python.exe" -m scripts.iniciar
if errorlevel 1 goto :error
popd
exit /b 0

:error
echo Revise el mensaje anterior y scripts\AYUDA.txt.
popd
pause
exit /b 1
