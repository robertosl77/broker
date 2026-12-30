@echo off
rem Vuelve a cargar los dias pasados de cada empresa con el detalle mas fino que de Yahoo (decision 268).
rem Uso: doble clic, con Broker cerrado. Hace una copia de la base antes de empezar.
rem No toca lo grabado con IOL, tus empresas ni tus simulaciones. Se puede repetir.
setlocal EnableExtensions DisableDelayedExpansion
set "PYTHONIOENCODING=utf-8"
chcp 65001 >nul
pushd "%~dp0.." || exit /b 1
".venv\Scripts\python.exe" -m scripts.recargar_dias %*
if errorlevel 1 echo No se completo. Lee el mensaje de arriba.
popd
pause
