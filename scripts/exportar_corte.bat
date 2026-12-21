@echo off
rem Exporta la decision de Broker para una empresa en un corte (solo lectura). Ejemplo: exportar_corte.bat GGAL 10:50
setlocal
pushd "%~dp0.." || exit /b 1
".venv\Scripts\python.exe" -m scripts.exportar_corte %*
popd
pause
