@echo off
rem Carga en Broker los dias anteriores de cada empresa desde un archivo, sin usar Yahoo (decision 234).
rem Uso: arrastra el archivo dias-anteriores-....json.gz sobre este BAT, con Broker cerrado.
rem No toca lo grabado con IOL, tus empresas ni tus simulaciones. Se puede repetir.
setlocal EnableExtensions DisableDelayedExpansion
set "PYTHONIOENCODING=utf-8"
chcp 65001 >nul
if "%~1"=="" (
    echo Falta el archivo. Arrastralo con el mouse y soltalo sobre este BAT.
    pause
    exit /b 1
)
pushd "%~dp0.." || exit /b 1
".venv\Scripts\python.exe" -m scripts.dias_anteriores cargar "%~f1"
if errorlevel 1 echo No se pudo cargar. Copia el mensaje de arriba.
popd
pause
