@echo off
rem MorseN'Chess - lance le serveur du Dobot et ouvre la page
cd /d "%~dp0"
python -c "import serial" 2>nul || (
  echo Installation de pyserial...
  python -m pip install --user pyserial
)
start "" http://localhost:8000
python serveur.py
pause
