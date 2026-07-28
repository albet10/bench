@echo off
REM DocChain - launcher Windows (doppio clic per avviare il server)
cd /d "%~dp0"

if not exist ".venv" (
    echo Creazione ambiente virtuale Python...
    python -m venv .venv
)

call .venv\Scripts\activate.bat
pip install -q -r requirements.txt

echo.
echo ============================================
echo   DocChain - avvio server su http://localhost:5000
echo   Per accesso da rete locale: http://IP-PC:5000
echo   Chiudere questa finestra per fermare il server.
echo ============================================
echo.

python server.py

pause
