#!/bin/sh
# MorseN'Chess : lance l'application en plein écran (mode kiosque).
# Si l'application est fermée, elle se relance toute seule,
# sauf si un encadrant l'a quittée (bouton « Quitter », qui crée le fichier STOP).
DIR=/home/pi/morsechess
cd "$DIR" || exit 1
rm -f STOP


xset s off; xset -dpms; xset s noblank

while [ ! -f STOP ]; do
  # serveur local (application + bras robotique) : relancé s'il s'est arrêté
  if ! pgrep -f "[s]erveur.py" >/dev/null; then
    (python3 "$DIR/serveur.py" >>/tmp/morsechess-serveur.log 2>&1 &)
    sleep 2
  fi
  sed -i 's/"exited_cleanly":false/"exited_cleanly":true/; s/"exit_type":"Crashed"/"exit_type":"Normal"/' \
    /home/pi/.config/chromium/Default/Preferences 2>/dev/null
  chromium-browser --kiosk --noerrdialogs --disable-infobars --disable-session-crashed-bubble --disable-translate \
    --disable-pinch --overscroll-history-navigation=0 \
    --incognito --check-for-update-interval=31536000 \
    http://127.0.0.1:8080/index.html
  sleep 1
done
