@echo off
REM DocChain - installazione come servizio Windows tramite NSSM (Non-Sucking Service Manager)
REM Scaricare nssm.exe da https://nssm.cc/download e copiarlo in questa cartella
REM (oppure in una cartella nel PATH) prima di eseguire questo script come Amministratore.

setlocal
cd /d "%~dp0"

if not exist "nssm.exe" (
    echo ERRORE: nssm.exe non trovato in questa cartella.
    echo Scaricalo da https://nssm.cc/download ed estrai nssm.exe qui accanto a questo file.
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo ERRORE: ambiente virtuale non trovato. Esegui prima run.bat una volta per crearlo.
    pause
    exit /b 1
)

set SERVICE_NAME=DocChain
set PYTHON_EXE=%~dp0.venv\Scripts\python.exe
set SERVER_SCRIPT=%~dp0server.py

echo Installazione servizio "%SERVICE_NAME%"...
nssm.exe install %SERVICE_NAME% "%PYTHON_EXE%" "%SERVER_SCRIPT%"
nssm.exe set %SERVICE_NAME% AppDirectory "%~dp0"
nssm.exe set %SERVICE_NAME% DisplayName "DocChain - Registro Tecnico Blockchain"
nssm.exe set %SERVICE_NAME% Description "Server DocChain multi-progetto (Flask). Avvio automatico, gira anche senza login utente."
nssm.exe set %SERVICE_NAME% Start SERVICE_AUTO_START
nssm.exe set %SERVICE_NAME% AppStdout "%~dp0service_stdout.log"
nssm.exe set %SERVICE_NAME% AppStderr "%~dp0service_stderr.log"
nssm.exe set %SERVICE_NAME% AppRotateFiles 1

echo.
echo Servizio installato. Per avviarlo ora:
echo   nssm.exe start %SERVICE_NAME%
echo Per rimuoverlo in futuro:
echo   nssm.exe remove %SERVICE_NAME% confirm
echo.
pause
