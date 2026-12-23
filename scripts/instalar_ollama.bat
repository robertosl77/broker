@echo off
rem Instala Ollama (si falta) y descarga un modelo. Opcional: Broker funciona sin Ollama.
rem Uso: instalar_ollama.bat              -> modelo granite4.2:3b (el chico, para PC sin placa de video)
rem      instalar_ollama.bat granite4.2:8b -> otro modelo
rem Despues: scripts\medir_ollama.bat para medir cuanto tarda en esta maquina.
setlocal EnableExtensions DisableDelayedExpansion
set "MODELO=%~1"
if "%MODELO%"=="" set "MODELO=granite4.2:3b"

echo [1/3] Ollama...
call :buscar_ollama
if defined OLLAMA (
    echo     Ya instalado.
    goto :servidor
)
echo     Descargando el instalador de Ollama (ollama.com)...
curl.exe -L --fail -o "%TEMP%\OllamaSetup.exe" https://ollama.com/download/OllamaSetup.exe
if errorlevel 1 (
    echo No se pudo descargar. Bajalo a mano desde https://ollama.com/download e instalalo.
    goto :error
)
echo     Abriendo el instalador: segui sus pasos y volve a esta ventana al terminar.
start "" /wait "%TEMP%\OllamaSetup.exe"
call :buscar_ollama
if not defined OLLAMA (
    echo No se encontro Ollama despues de instalarlo. Cerra esta ventana y volve a ejecutar el BAT.
    goto :error
)

:servidor
echo [2/3] Esperando que Ollama este listo...
set /a INTENTOS=0
:esperar
"%OLLAMA%" list >nul 2>nul
if not errorlevel 1 goto :modelo
if %INTENTOS%==0 start "Ollama" /min "%OLLAMA%" serve
set /a INTENTOS+=1
if %INTENTOS% geq 30 (
    echo Ollama no responde. Abrilo desde el menu Inicio y volve a ejecutar el BAT.
    goto :error
)
timeout /t 2 /nobreak >nul
goto :esperar

:modelo
echo [3/3] Modelo %MODELO% (la primera vez descarga unos GB)...
"%OLLAMA%" pull %MODELO%
if errorlevel 1 (
    echo No se pudo descargar el modelo %MODELO%.
    goto :error
)
echo.
echo Listo. Para medir cuanto tarda en esta maquina, con Broker cerrado:
echo     scripts\medir_ollama.bat %MODELO%
pause
exit /b 0

:buscar_ollama
set "OLLAMA="
for /f "delims=" %%o in ('where ollama 2^>nul') do if not defined OLLAMA set "OLLAMA=%%o"
if not defined OLLAMA if exist "%LOCALAPPDATA%\Programs\Ollama\ollama.exe" set "OLLAMA=%LOCALAPPDATA%\Programs\Ollama\ollama.exe"
exit /b 0

:error
pause
exit /b 1
