<div align="center">

# MorseN'Chess

**Un bras robotisé qui joue aux échecs à partir de coups tapés en morse**

SAE501 · BUT R&T · IUT de La Réunion

[![Python](https://img.shields.io/badge/Python-3-3776AB?logo=python&logoColor=white)](https://www.python.org)
[![JavaScript](https://img.shields.io/badge/JavaScript-F7DF1E?logo=javascript&logoColor=black)](https://developer.mozilla.org/docs/Web/JavaScript)
[![HTML5](https://img.shields.io/badge/HTML5-E34F26?logo=html5&logoColor=white)](https://developer.mozilla.org/docs/Web/HTML)
[![Dobot Magician](https://img.shields.io/badge/Dobot-Magician-1E90FF)](https://www.dobot-robots.com)
[![Raspberry Pi](https://img.shields.io/badge/Raspberry%20Pi-A22846?logo=raspberrypi&logoColor=white)](https://www.raspberrypi.com)
[![Arduino](https://img.shields.io/badge/Arduino-Uno-00878F?logo=arduino&logoColor=white)](https://www.arduino.cc)
[![three.js](https://img.shields.io/badge/three.js-000000?logo=threedotjs&logoColor=white)](https://threejs.org)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow)](LICENSE)

[Fonctionnement](#fonctionnement) · [Version Dobot](#version-dobot-magician) · [Ancienne version](#ancienne-version-bras-à-6-servos) · [Fichiers](#fichiers)

</div>

<p align="center">
  <img src="docs/pilotage.png" alt="Page de pilotage du Dobot : position de l'outil, déplacements, vue de dessus de l'échiquier et calibrage" width="900">
</p>

---

## Fonctionnement

```
Bouton morse ──► Raspberry Pi (décodage, vérification du coup, écran) ──USB──► Dobot Magician
```

- Le joueur tape son coup en **morse** (ex. `E2E4`).
- Le coup est vérifié avec les **règles complètes des échecs** (chess.js).
- Le **Dobot Magician** déplace la pièce avec sa pince pneumatique. Les prises, le roque et la prise en passant sont gérés.

## Application de jeu (écran de la Raspberry Pi)

Programme dans [`application/`](application) : l'application du stand, à l'écran tactile 7". Le visiteur tape ses coups en morse, joue contre un autre visiteur ou contre le robot (4 niveaux), et le Dobot déplace les pièces à chaque coup. Elle tourne en mode kiosque : seul un encadrant peut la quitter. Voir [`application/README.md`](application/README.md).

## Version Dobot Magician

Programme dans [`dobot/`](dobot) : un serveur Python et une page web locale.

1. Brancher le Dobot en USB et l'allumer.
2. Double-cliquer sur `dobot/LANCER.bat`. Il installe `pyserial` si besoin, lance `serveur.py` et ouvre http://localhost:8000.
3. Choisir le port du Dobot (ou **Simulation** sans matériel), cliquer sur **Connecter**, puis sur **Origine (Home)**.
4. Onglet **Pilotage** : calibrer avec l'outil au centre de deux coins opposés, **A1 et H8** (ou H1 et A8). Les deux autres coins sont calculés (le plateau est carré), puis les 64 cases. Régler ensuite la défausse, la hauteur de prise et la hauteur sûre. Le calibrage est enregistré dans `dobot/calibration.json`.
5. Onglet **Échecs** : jouer un coup, puis **Jouer ce coup avec le Dobot**. Le mode test envoie le bras au-dessus de la case cliquée.

### Pilotage

| Commande | Effet |
|---|---|
| Flèches | déplacer l'outil en X / Y (pas de 1 à 100 mm) |
| `Z` / `S` (ou Page préc. / suiv.) | monter / descendre |
| `V` | ouvrir / fermer la pince |
| **Y aller** | envoie l'outil sur un coin calibré ou sur la défausse |

- **Le bras suit la souris** : sur la vue de dessus, le bras suit le pointeur à vitesse réduite. Clic gauche = descendre, clic droit = monter, molette = pince.
- **Je me tiens** : oriente la vue de dessus selon la place de l'opérateur (derrière, devant, à gauche ou à droite du Dobot).
- **Trajets sûrs** : pour « Y aller », les positions et les coups, le bras monte d'abord à la hauteur sûre, se déplace, puis redescend. Les longs déplacements se font en mouvement articulaire pour ne pas frôler la base.

### Plateau

Le plus grand plateau atteignable, mesuré sur le vrai bras avec la pince, fait **17,6 cm de côté (cases de 22 mm)** :

- bord des cases côté robot à **14,5 cm** de l'axe du Dobot, bord éloigné à 32,2 cm ;
- centré sur l'axe du bras (8,8 cm de chaque côté) ;
- centres des coins : A1 (156,5 ; 77), H1 (156,5 ; −77), A8 (310,5 ; 77), H8 (310,5 ; −77), en mm.

Ce placement a été vérifié sur le bras aux 4 coins, à la hauteur de prise (Z = −40) et à la hauteur sûre (Z = +20). Seul le centre des cases compte : le cadre du plateau peut dépasser, s'il ne touche pas le socle.

**Limites mesurées** (bras arrière J2 : 0° = vertical ; avant-bras J3 : 0° = horizontal) :

| Limite | Butée réelle | Utilisée par le programme |
|---|---|---|
| J2 min (bras replié vers l'arrière) | −5° | −4° |
| J2 max (bras penché en avant) | ≈ 85° | 82° |
| J3 max (avant-bras vers le bas, près de la base) | ≈ 87° | 85° |
| Ouverture J3 − J2 (loin et bas) | ≈ −55° | −50° |

Toucher une butée bloque le Dobot : il refuse ensuite tout mouvement. Il faut alors l'éteindre, le rallumer et refaire **Origine (Home)**.

**Sécurité :** bouton **ARRÊT** ou touche `Échap`. Un coup n'est lancé que si toutes ses cases sont à portée du Dobot (environ 120 à 335 mm de son axe, selon la hauteur). Les cases hors de portée apparaissent en rouge. Chaque mouvement est vérifié avant envoi par rapport aux limites des articulations, mesurées sur le vrai bras et plus prudentes que la documentation. Si le Dobot refuse une commande, ses alarmes sont effacées pour qu'il ne reste pas bloqué.

## Ancienne version (bras à 6 servos)

Conservée dans [`interface-V0/`](interface-V0) et [`servo_test/`](servo_test). C'est une interface web (Web Serial, vue 3D three.js) qui pilote un Arduino Uno.

1. Téléverser `servo_test/servo_test.ino` sur l'Arduino Uno.
2. Ouvrir `interface-V0/index.html` dans Chrome ou Edge, puis cliquer sur **Connecter**. Sans bras, l'interface fonctionne en simulation 3D.

| Commande série | Effet |
|---|---|
| `3 45` | servo 3 à 45° (servos numérotés 1 à 6) |
| `r` | tous les servos au repos |
| `?` | angles actuels |
| `v` | version du programme |
| `!` | arrêt d'urgence |

## Fichiers

| Fichier | Rôle |
|---|---|
| `dobot/dobot.py` | Communication USB avec le Dobot (protocole série officiel) et Dobot simulé |
| `dobot/serveur.py` | Serveur web local : API de pilotage, calibrage, exécution des coups |
| `dobot/web/` | Page web : pilotage, vue de dessus, calibrage, partie d'échecs |
| `dobot/LANCER.bat` | Lancement en double-clic |
| `application/` | Application de jeu de l'écran tactile : saisie en morse, robot adversaire, mode kiosque, pilotage du Dobot ([détails](application/README.md)) |
| `interface-V0/` | Ancienne interface : réglage des 6 servos, vue 3D, échecs |
| `servo_test/servo_test.ino` | Programme Arduino des 6 servos (115200 bauds) |
| `CONTEXTE.md` | Où en est le projet |
| `docs/` | Captures d'écran du README |

## Licence

MIT
