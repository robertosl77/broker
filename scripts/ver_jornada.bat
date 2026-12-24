@echo off
rem Simula una jornada completa y abre un reporte para mirarla corte por corte (analisis de la compra).
rem No abre Broker, no toca su base y no envia ordenes. La misma fecha da siempre la misma jornada.
rem Uso: ver_jornada.bat              -> la jornada de hoy
rem      ver_jornada.bat 2026-12-21   -> la de otra fecha (AAAA-MM-DD)
rem      ver_jornada.bat 2026-12-21 aziz         -> con otra estrategia: murphy (por defecto), aziz, connors, elder o roberto_ia
rem      ver_jornada.bat 2026-12-21 murphy 4821   -> con la curva de una simulacion de Broker
setlocal
set "PYTHONIOENCODING=utf-8"
chcp 65001 >nul
pushd "%~dp0.." || exit /b 1
set "REPORTE=reportes\jornada.html"
set "ESTRATEGIA=%~2"
if "%ESTRATEGIA%"=="" set "ESTRATEGIA=murphy"
set "CURVA=%~3"
if "%CURVA%"=="" set "CURVA=0"
if "%~1"=="" (
    ".venv\Scripts\python.exe" -m scripts.ver_jornada --salida "%REPORTE%"
) else (
    ".venv\Scripts\python.exe" -m scripts.ver_jornada --fecha %~1 --estrategia %ESTRATEGIA% --curva %CURVA% --salida "%REPORTE%"
)
if errorlevel 1 (
    echo.
    echo No se pudo generar el reporte. Copia el mensaje de arriba.
) else (
    start "" "%REPORTE%"
)
popd
pause
