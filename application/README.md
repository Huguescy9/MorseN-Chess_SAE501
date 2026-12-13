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
- **Visiteur parti** : après 60 s sans toucher l'écran, l'application demande « Tu es toujours là ? », puis revient au menu au bout de 20 s.

Les durées se règlent au début du script de `index.html` : `GAP` (fin de lettre), `INACTIF` et `SURSIS`.

## Fichiers

| Fichier | Rôle |
|---|---|
| `index.html` | L'application (HTML/JS, un seul fichier), écran 800×480 |
| `assets/` | Photo du menu (CC0, sans attribution), police Playfair Display |
| `pi/serveur.py` | Serveur local : sert l'application et pilote le Dobot (`/api/...`) |
| `pi/dobot.py` | Communication USB avec le Dobot, d'après `dobot/dobot.py`, adaptée à Python 3.4 |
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

Ne pas lancer en même temps `dobot/LANCER.bat` : un seul programme à la fois peut utiliser le port USB du Dobot.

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
| `A1`, `H1`, `A8`, `H8` | (156,5 ; 77) … (310,5 ; −77) | Centres des coins, en mm. Plateau de 17,6 cm, cases de 22 mm. |
| `z_prise` | −25 | Hauteur où la pince attrape la pièce |
| `z_haut` | 30 | Hauteur de passage au-dessus des pièces. Maximum 33, à cause des cases D1 et E1 près de la base. |
| `defausse` | (171 ; 121) | Première place de la défausse. 16 places, en rangées de 4 (`defausse_par_rangee`). |
| `vitesse` | 40 | Vitesse du bras, en % |

Les hauteurs se changent aussi sans redémarrer, avec `POST /api/reglages {"z_prise": -25, "z_haut": 30}`. Le bras ne joue pas tant qu'il n'a pas été recalé depuis sa mise en route.
