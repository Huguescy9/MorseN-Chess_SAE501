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

[Fonctionnement](#fonctionnement) · [Le jeu](#le-jeu-en-morse) · [Régler le bras](#régler-le-bras) · [Ancienne version](#ancienne-version-bras-à-6-servos) · [Fichiers](#fichiers)

</div>

<p align="center">
  <img src="docs/app-partie.png" alt="Partie en cours : le cavalier G1 est choisi, le joueur tape en morse sa case d'arrivée sur l'arbre morse" width="800">
</p>

---

## Fonctionnement

```
Bouton morse ──► Raspberry Pi (décodage, vérification du coup, écran) ──USB──► Dobot Magician
```

- Le joueur tape son coup en **morse** (ex. `E2E4`).
- Le coup est vérifié avec les **règles complètes des échecs** (chess.js).
- Le **Dobot Magician** déplace la pièce avec sa pince pneumatique. Les prises, le roque et la prise en passant sont gérés.

## Le jeu en morse

L'application du stand tourne sur l'écran tactile 7" de la Raspberry Pi, en mode kiosque. Programme dans [`application/`](application), détails dans [`application/README.md`](application/README.md).

<p align="center">
  <img src="docs/app-menu.png" alt="Menu : choix de l'adversaire, du niveau du robot, de la couleur et du mode de saisie" width="420">
  <img src="docs/app-partie.png" alt="Partie : plateau à gauche, arbre morse et zone d'appui à droite" width="420">
</p>

- **Menu** : jouer à deux, ou contre le robot (4 niveaux), avec les Blancs ou les Noirs.
- **Saisie en morse** : on appuie sur la grande zone en bas à droite. Appui court = point, appui long = trait. L'arbre morse s'allume à chaque appui et montre les lettres encore possibles, en vert.
- **Deux modes** : **Rapide** (on touche la pièce sur l'écran, puis on tape la case d'arrivée, ex. `F3`) ou **Complet** (tout le coup en morse, ex. `E2E4`).
- **Aide** : une courte démonstration au premier coup, rejouable avec le bouton « Aide ». Un coup impossible est refusé et expliqué.
- **Le bras joue chaque coup**, celui du joueur comme celui du robot : prise vers la défausse, roque, prise en passant. Un bouton **STOP** reste affiché pendant le mouvement.
- **Mode encadrant** (cadenas + code) : recaler le bras, ouvrir les réglages, quitter l'application.
- **Sur le réseau** : avec `LANCER_PC.bat`, d'autres PC peuvent ouvrir `http://IP-du-PC:8080` et jouer la même partie.

## Régler le bras

Tout passe par [`application/`](application) : un seul serveur sert le jeu et une page de réglages, avec une seule connexion au Dobot.

<p align="center">
  <img src="docs/pilotage.png" alt="Page de réglages du Dobot : position de l'outil, déplacements, vue de dessus de l'échiquier et calibrage" width="800">
</p>

1. Brancher le Dobot en USB et l'allumer, **bras levé** (voir plus bas).
2. Double-cliquer sur `application/LANCER_PC.bat`. Il installe `pyserial` si besoin, lance le serveur et ouvre http://127.0.0.1:8080. Le Dobot est détecté tout seul.
3. Dans le menu : cadenas, code encadrant, puis **Réglages du bras**. Cliquer sur **Recaler (Origine)**, à faire une fois après chaque allumage.
4. Onglet **Pilotage** : amener la pince au centre d'une case et « Enregistrer cette case ». Deux cases opposées suffisent (A1 et H8) ; d'autres servent de contrôle, avec l'écart affiché pour chacune. Le plateau passe au plus près de toutes les mesures. Régler ensuite la défausse, la hauteur de prise et la hauteur sûre. Le calibrage est enregistré dans `application/pi/calibration.json`.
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

Le plateau fait **17,6 cm de côté (cases de 22 mm)**. Position mesurée avec la pince et une pièce, sur le plateau en taille réelle :

- bord des cases côté robot à environ **13,8 cm** de l'axe du Dobot ;
- centres des coins : A1 (151,5 ; 79), H1 (148 ; −73,4), A8 (303,9 ; 75,5), H8 (300,4 ; −76,9) ; plateau tourné de 1,3° dans le sens horaire, en mm ;
- hauteur de prise : **Z = −8** (le bras ne descend pas plus bas pendant un coup) ; hauteur de passage : Z = 30.

Les pièces font 33 mm de haut : la hauteur de passage doit dépasser la hauteur de prise d'au moins 36 mm. Au-dessus de C1, D1, E1 et F1, trop près de la base, le bras finit de monter en s'écartant de quelques mm vers l'avant. Seul le centre des cases compte : le cadre du plateau peut dépasser, s'il ne touche pas le socle.

**Limites mesurées** (bras arrière J2 : 0° = vertical ; avant-bras J3 : 0° = horizontal) :

| Limite | Butée réelle | Utilisée par le programme |
|---|---|---|
| J2 min (bras replié vers l'arrière) | −5° | −4° |
| J2 max (bras penché en avant) | ≈ 85° | 82° |
| J3 max (avant-bras vers le bas, près de la base) | ≈ 87° | 85° |
| Ouverture J3 − J2 (loin et bas) | ≈ −55° | −50° |

Toucher une butée bloque le Dobot : il refuse ensuite tout mouvement. Il faut alors l'éteindre, le rallumer et refaire **Recaler (Origine)**.

**Allumage :** allumer le Dobot avec le bras **levé et écarté de la base**. Le programme fait monter le bras à la verticale avant chaque recalage, mais si le bras est collé à la base il ne peut pas monter, et en tournant il peut taper le socle.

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
| `application/` | Application de jeu de l'écran tactile et page de réglages du bras : saisie en morse, robot adversaire, mode kiosque, pilotage du Dobot ([détails](application/README.md)) |
| `interface-V0/` | Ancienne interface : réglage des 6 servos, vue 3D, échecs |
| `servo_test/servo_test.ino` | Programme Arduino des 6 servos (115200 bauds) |
| `CONTEXTE.md` | Où en est le projet |
| `docs/` | Captures d'écran du README |

## Licence

MIT
