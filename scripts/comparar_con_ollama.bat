@echo off
rem Compara Python, Claude y Ollama como interprete del nivel 2 con las mismas 20 consultas
rem (2/11, cortes 11:30 y 14:00, 5 empresas, compra y venta). No abre Broker ni envia ordenes.
rem Cerrar Broker y no correrlo junto con otra prueba de Ollama: Ollama atiende de a una consulta.
rem Uso: comparar_con_ollama.bat                 -> granite4.2:8b
rem      comparar_con_ollama.bat granite4.2:3b   -> otro modelo
rem      comparar_con_ollama.bat granite4.2:8b http://192.168.0.10:11434   -> Ollama en otra maquina
setlocal
set "MODELO=%~1"
if "%MODELO%"=="" set "MODELO=granite4.2:8b"
set "URL=%~2"
if "%URL%"=="" set "URL=http://127.0.0.1:11434"
set "PYTHONIOENCODING=utf-8"
chcp 65001 >nul
pushd "%~dp0.." || exit /b 1
echo Consultando a Ollama en %URL% con %MODELO%: 20 consultas, puede tardar unos 10 minutos sin mostrar nada...
".venv\Scripts\python.exe" -m scripts.medir_interprete --interpretes mecanico,ollama --modelo %MODELO% --url %URL% --dias 1 --horas 11:30,14:00 --respuestas scripts\respuestas_claude_2026-11-02.json
popd
pause
