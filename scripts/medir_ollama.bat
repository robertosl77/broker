@echo off
rem Mide cuanto tarda Ollama en esta maquina con las consultas reales de los niveles 2 y 3 (5 empresas, un corte
rem simulado). No cambia nada de Broker. Cerrar Broker antes: Ollama atiende de a una consulta y la medicion se ensucia.
rem Uso: medir_ollama.bat                         -> granite4.2:3b, corte de las 11:00
rem      medir_ollama.bat granite4.2:8b 11:30     -> otro modelo y otra hora
setlocal
set "MODELO=%~1"
if "%MODELO%"=="" set "MODELO=granite4.2:3b"
set "HORA=%~2"
if "%HORA%"=="" set "HORA=11:00"
pushd "%~dp0.." || exit /b 1
".venv\Scripts\python.exe" -m scripts.probar_gemini %HORA% --solo-ollama --modelo %MODELO% --timeout 600
popd
pause
