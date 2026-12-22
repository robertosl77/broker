@echo off
rem Prueba el interprete Python (decision 120) sin abrir Broker ni enviar ordenes.
rem Muestra un corte de ejemplo empresa por empresa y despues la medicion de 20 dias del escenario.
rem Uso: probar_interprete.bat                      -> ejemplo del corte de las 11:30
rem      probar_interprete.bat 14:00                -> ejemplo de otro corte
rem      probar_interprete.bat 11:30 granite4.2:8b  -> compara Python, Claude y Ollama en los mismos cortes (lento)
setlocal
set "HORA=%~1"
if "%HORA%"=="" set "HORA=11:30"
set "MODELO=%~2"
set "PYTHONIOENCODING=utf-8"
chcp 65001 >nul
pushd "%~dp0.." || exit /b 1
if "%MODELO%"=="" (
    ".venv\Scripts\python.exe" -m scripts.medir_interprete --interpretes mecanico,prueba --ejemplo %HORA%
) else (
    ".venv\Scripts\python.exe" -m scripts.medir_interprete --interpretes mecanico,ollama --modelo %MODELO% --dias 1 --horas 11:30,14:00 --respuestas scripts\respuestas_claude_2026-11-02.json --ejemplo %HORA%
)
popd
pause
