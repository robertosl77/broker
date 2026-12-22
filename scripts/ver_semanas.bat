@echo off
rem Simula un anio seguido con la estrategia de Connors (borrador) y abre un reporte con cada compra y su venta.
rem No abre Broker, no toca su base y no envia ordenes. Los precios son inventados. Tarda uno o dos minutos.
rem Uso: ver_semanas.bat            -> 52 semanas, con precios nuevos cada vez
rem      ver_semanas.bat 26         -> otra cantidad de semanas (1 a 52)
rem      ver_semanas.bat 52 4821    -> repite los precios de esa curva (el numero figura en el reporte)
setlocal
set "PYTHONIOENCODING=utf-8"
chcp 65001 >nul
pushd "%~dp0.." || exit /b 1
set "REPORTE=reportes\semanas.html"
set "SEMANAS=%~1"
if "%SEMANAS%"=="" set "SEMANAS=52"
set "CURVA="
if not "%~2"=="" set "CURVA=--curva %~2"
".venv\Scripts\python.exe" -m scripts.ver_semanas --semanas %SEMANAS% %CURVA% --salida "%REPORTE%"
if errorlevel 1 (
    echo.
    echo No se pudo generar el reporte. Copia el mensaje de arriba.
) else (
    start "" "%REPORTE%"
)
popd
pause
