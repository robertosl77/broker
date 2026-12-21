@echo off
rem Prueba aislada de Gemini con la misma consulta que se le hace a Ollama (idea I-065). No cambia nada de Broker.
rem Uso: probar_gemini.bat            -> corte simulado de las 11:00, solo Gemini
rem      probar_gemini.bat 11:30 --ollama  -> otra hora y comparando con Ollama
setlocal
pushd "%~dp0.." || exit /b 1
".venv\Scripts\python.exe" -m scripts.probar_gemini %*
popd
pause
