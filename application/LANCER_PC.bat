@echo off
rem MorseN'Chess - tester l'application avec le vrai Dobot branche en USB sur ce PC
cd /d "%~dp0"
python -c "import serial" 2>nul || (
  echo Installation de pyserial...
  python -m pip install --user pyserial
)
echo.
echo  1. Branche le Dobot en USB et allume-le : il est detecte tout seul (quelques secondes).
echo  2. Dans l'application : Jouer, "Je suis encadrant", code 4719, puis "Recaler le bras" (environ 20 s).
echo  3. Joue un coup : le bras le fait. Ferme cette fenetre pour tout arreter.
echo.
start "" http://127.0.0.1:8080/index.html
echo  Tes collegues : http://ADRESSE-IP-DE-CE-PC:8080/index.html (meme reseau)
ipconfig | findstr /i "IPv4"
echo.
python pi\serveur.py 8080 reseau
pause
