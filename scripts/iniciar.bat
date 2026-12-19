@echo off
setlocal EnableExtensions DisableDelayedExpansion
pushd "%~dp0.." || exit /b 1

if not exist ".venv\Scripts\python.exe" (
    echo Falta el entorno de Python. Ejecute instalar.ps1 desde la raiz.
    goto :error
)
if not exist "frontend\dist\index.html" (
    echo Falta compilar el panel. Consulte scripts\AYUDA.txt.
    goto :error
)
".venv\Scripts\python.exe" -m scripts.iniciar
if errorlevel 1 goto :error
popd
exit /b 0

:error
echo Revise el mensaje anterior y scripts\AYUDA.txt.
popd
pause
exit /b 1
