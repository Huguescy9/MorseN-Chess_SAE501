# Application MorseN'Chess (écran tactile de la Raspberry Pi)

Application de jeu pour le stand : le visiteur joue aux échecs sur l'écran tactile 7" en tapant ses coups en morse, et le **Dobot Magician** déplace les pièces sur le vrai plateau.

## Ce que fait l'application

- **Saisie en morse** sur l'écran : touche courte = point, touche longue = trait. L'arbre morse s'allume au fur et à mesure. Les lettres possibles sont en vert, et un anneau se vide autour d'une lettre avant qu'elle soit validée.
- **Aide** : une démonstration courte montre comment lire l'arbre au premier coup de chaque visiteur. Le bouton « Aide » la rejoue.
- **Deux modes de saisie** :
  - **Rapide** : on touche la pièce sur l'écran, puis on tape la case d'arrivée en morse ;
  - **Complète en morse** : on tape tout le coup, par exemple `E2E4`.
- **Règles complètes des échecs** : échec, mat, pat, roque, prise en passant, promotion. Un coup impossible est refusé et expliqué.
- **Deux façons de jouer** : joueur contre joueur, ou joueur contre le robot. Le robot a 4 niveaux (Débutant, Facile, Moyen, Difficile).
- **Le bras joue chaque coup**, celui du visiteur comme celui du robot. Il retire d'abord la pièce prise et la pose dans la défausse, puis déplace la pièce jouée, puis la tour en cas de roque. Le coup n'est validé à l'écran qu'une fois le mouvement terminé.
- **Mode kiosque** : l'application est en plein écran et se relance seule si elle se ferme. Les visiteurs ont accès au jeu et aux options. Quitter l'application et recaler le bras demandent le code encadrant : cadenas, puis code à 4 chiffres. Le code se change dans `CODE_ENCADRANT`, dans `index.html`.

## Avec le vrai bras

- **Avant chaque partie**, l'écran demande de remettre les 32 pièces en place et de vider la défausse. Le bras ne peut pas voir le plateau : cette étape compte.
- **Pendant un mouvement**, un bouton **STOP** est affiché, sans code. Il coupe le mouvement par le logiciel et dépend du câble USB. En cas de doute, un encadrant doit éteindre le bras.
- **En cas de panne**, le visiteur est invité à appeler un encadrant. Après le code, l'encadrant peut recaler le bras, ouvrir la pince, réessayer, jouer le coup à la main ou finir sans le bras.
- **Bras débranché pendant une partie** : le coup est bloqué, il n'est jamais joué à l'écran seulement. Un bras branché en cours de partie sert à la partie suivante.
- **Visiteur parti** : désactivé pour l'instant. Avec `INACTIF = 60`, l'application demande « Tu es toujours là ? » après 60 s sans toucher l'écran, puis revient au menu au bout de 20 s.

Les durées se règlent au début du script de `index.html` : `GAP` (fin de lettre), `INACTIF` et `SURSIS`. `INACTIF = 0` désactive le retour automatique au menu (réglage actuel).

## Fichiers

| Fichier | Rôle |
|---|---|
| `index.html` | L'application (HTML/JS, un seul fichier), écran 800×480 |
| `assets/` | Photo du menu (CC0, sans attribution), police Playfair Display |
| `reglages/` | Page de réglages du bras, pour les encadrants, sur PC |
| `pi/serveur.py` | Serveur local : sert l'application et la page de réglages, pilote le Dobot (`/api/...`) |
| `pi/dobot.py` | Communication USB avec le Dobot, adaptée à Python 3.4 |
| `pi/calibration.json` | Position du plateau (cases de 22 mm), hauteurs de prise et de passage, défausse |
| `pi/lancer.sh` | Lancement en mode kiosque sur la Pi : serveur et Chromium relancés en boucle |
| `pi/test_trajets.py` | Vérifie en simulation que tous les trajets sont atteignables et sûrs |
| `build_pi.py` | Produit `dist_pi/index.html`, compatible avec le Chromium 56 de la Pi |
| `LANCER_PC.bat` | Lancement sur un PC Windows, pour tester avec le bras branché en USB |

## Tester sur un PC avec le bras

1. Brancher le Dobot en USB et l'allumer. Sous Windows, le pilote **CP210x** de Silicon Labs doit être installé.
2. Double-cliquer sur `LANCER_PC.bat`. Il installe `pyserial` si besoin, lance le serveur et ouvre http://127.0.0.1:8080/index.html.
3. Le bras est détecté automatiquement en quelques secondes.
4. Toucher **Jouer**. Si le bras n'est pas recalé, l'application propose de le faire (code encadrant).
5. Remettre les pièces en place, puis toucher **C'est prêt**.

### Régler et tester le bras

Dans le menu du jeu : cadenas, code encadrant, puis **Réglages du bras**, en bas. La page permet de déplacer le bras, d'enregistrer les positions et d'essayer des coups. Elle passe par la même connexion que le jeu, donc rien n'est à débrancher ni à relancer.

- **Recaler (Origine)** : grand trajet jusqu'à la butée du Dobot. Nécessaire après l'allumage du bras, après une reconnexion, ou s'il a forcé.
- **Position de repos** : remonte et revient devant la base, sans recalage.
- **Calibrer le plateau** : amener la pince au centre de n'importe quelle case (avec une pièce), écrire la case (ou la toucher en « Mode test »), puis « Enregistrer cette case ». Le plateau est recalculé pour passer au plus près de toutes les cases mesurées ; l'écart de chacune est affiché, en rouge au-delà de 2 mm. Mesurer des cases éloignées (A1, H8, B8, G1…).
- Les positions sont enregistrées dans `pi/calibration.json`, le même fichier que le jeu. Il faut ensuite le copier sur la Raspberry Pi, où cette page n'est pas disponible.
- **Orientation de la pince** : ses doigts s'ouvrent en **diagonale des cases** (r = 20), là où les pièces voisines sont le plus loin. L'angle r est absolu, il reste le même partout sur le plateau. Il est repris de la dernière case enregistrée : garder r = 20 en calibrant. Le moteur de rotation se branche sur **GP3**, sur l'avant-bras (dernière prise, à côté du trou rond).
- Après des essais, remettre les pièces en place avant de relancer une partie.

Un seul programme à la fois peut utiliser le port USB du Dobot : fermer DobotStudio avant de lancer.

## Piloter le bras en Wi-Fi

Il faut le module Dobot marqué **Wireless-2** (le Wireless-1 est en Bluetooth). Il se branche sur « Communication Interface », **bras éteint**.

1. Relier le bras en USB, puis dans **Réglages du bras**, carte **Module Wi-Fi** : entrer le réseau (2,4 GHz) et le mot de passe, **Enregistrer dans le module**, et attendre l'adresse. C'est à faire une seule fois par réseau.
2. Éteindre le bras, **débrancher l'USB**, rallumer. Tant que l'USB est relié, le bras ne répond pas en Wi-Fi.
3. L'application se connecte seule à la dernière adresse connue, gardée dans `pi/wifi.json` (à copier sur la Raspberry Pi, non versionné). Si l'adresse a changé, l'entrer dans la carte et toucher **Se connecter en Wi-Fi**.

La liaison utilise le protocole Dobot en UDP, port 8899. Un message perdu est renvoyé. **Le bouton STOP passe par le Wi-Fi** : si le réseau tombe, il n'arrive pas au bras, qui finit son geste en cours puis s'arrête. Garder l'interrupteur du Dobot à portée de main.

## Installer sur la Raspberry Pi

La Pi du projet est une Pi 2 sous Raspbian Jessie, avec Python 3.4 et Chromium 56.

```sh
python build_pi.py        # sur le PC : produit dist_pi/index.html
```

Copier dans `/home/pi/morsechess/` :
- `dist_pi/index.html` ;
- le dossier `assets/` ;
- le contenu de `pi/`.

Ajouter `@/home/pi/morsechess/lancer.sh` à la fin de `~/.config/lxsession/LXDE-pi/autostart`. Au démarrage, l'application s'ouvre alors en plein écran.

## Réglages du bras (`pi/calibration.json`)

| Clé | Valeur actuelle | Rôle |
|---|---|---|
| `A1`, `H1`, `A8`, `H8` | (151,5 ; 79), (148 ; −73,4), (303,9 ; 75,5), (300,4 ; −76,9) | Centres des coins, en mm, mesurés avec la pince sur le vrai plateau (17,6 cm, cases de 22 mm). |
| `z_prise` | −8 | Hauteur où la pince attrape la pièce, mesurée sur le vrai plateau. Le bras ne descend pas plus bas pendant un coup. |
| `z_haut` | 30 | Hauteur de passage. Elle doit dépasser `z_prise` d'au moins 36 mm (pièces de 33 mm + 3 mm), sinon le coup est refusé. Au-dessus de C1, D1, E1 et F1, le bras ne peut pas monter aussi haut : il finit de monter en s'écartant de quelques mm vers l'avant. |
| `defausse` | (175 ; 120) | Centre du **bac** où tombent les pièces prises (`defausse_bac`). Le bras les lâche d'en haut, à `defausse_z` (60), en décalant un peu chaque pièce. Bac conseillé : 10 × 10 cm, bords de 4 cm au plus. En décochant l'option, les pièces sont posées une à une en rangées de 4 (16 places). |
| `vitesse` | 40 | Vitesse du bras, en % |

Les hauteurs se changent aussi sans redémarrer, avec `POST /api/reglages {"z_prise": -8, "z_haut": 30}`. Le bras ne joue pas tant qu'il n'a pas été recalé depuis sa mise en route.
