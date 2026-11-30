# MorseN'Chess — SAE501

Bras robotisé à 6 servomoteurs piloté depuis une interface web : il joue aux échecs et traduit chaque coup en morse.

## Contenu

| Dossier | Rôle |
|---|---|
| `interface/` | Interface web : réglage des 6 servos, vue 3D du bras (three.js), partie d'échecs, mode apprentissage des cases |
| `servo_test/servo_test.ino` | Programme Arduino Uno qui pilote les servos via le port série (115200 bauds) |
| `Resume_MorseNChess.txt` | Résumé du projet et câblage |

## Utilisation

1. Téléverser `servo_test/servo_test.ino` sur l'Arduino Uno.
2. Ouvrir `interface/index.html` dans Chrome ou Edge (Web Serial), puis **Connecter**.
3. Sans bras branché, l'interface fonctionne en **simulation** : les curseurs et la démo font bouger le bras en 3D.

L'interface vérifie à la connexion que la version du programme Arduino (`VERSION`) correspond à celle attendue (`VERSION_ARDUINO`).

### Commandes série

| Commande | Effet |
|---|---|
| `3 45` | servo 3 à 45° (servos numérotés 1 à 6) |
| `s 3` | balayage du servo 3 autour du repos |
| `r` | tous les servos au repos |
| `?` | angles actuels |
| `v` | version du programme |
| `!` | arrêt d'urgence |

### Vue 3D

Glisser : orbite · Maj + glisser : déplacer · Ctrl + glisser ou molette : zoom. Console : `²` ou `Ctrl + J`.

## Licence

MIT
