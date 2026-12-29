@echo off
rem Prueba que noticias trae cada fuente gratuita para las 17 empresas. No cambia nada de Broker ni usa ninguna IA.
rem Pide las claves de GNews y Marketaux al empezar: no se ven, no se guardan y no salen en el reporte.
setlocal
set "PYTHONIOENCODING=utf-8"
chcp 65001 >nul
pushd "%~dp0.." || exit /b 1
".venv\Scripts\python.exe" -m scripts.probar_noticias
if errorlevel 1 (
    echo.
    echo No se pudo terminar la prueba. Copia el mensaje de arriba.
) else (
    start "" "reportes"
)
popd
pause
