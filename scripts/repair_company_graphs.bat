@echo off
cd /d "%~dp0.."
".venv\Scripts\python.exe" -m scripts.repair_company_graphs %*
pause
