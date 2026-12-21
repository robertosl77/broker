@echo off
setlocal
cd /d "%~dp0.."
if not exist ".venv\Scripts\python.exe" (
  echo No se encontro .venv. Ejecutar primero la instalacion de Broker.
  exit /b 1
)
".venv\Scripts\python.exe" -m scripts.diagnostico_ollama_broker %*
exit /b %errorlevel%
