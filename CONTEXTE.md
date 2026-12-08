# MorseN'Chess (SAE501) : où en est le projet

*Point au 4 décembre 2026*

## En bref
- **On a changé de bras : on utilise maintenant un Dobot Magician.** Le bras à 6 servos et l'Arduino sont abandonnés.
- **Un programme de pilotage du Dobot est prêt** (dossier `dobot/`) : une page web pour déplacer le bras, calibrer l'échiquier et jouer des coups d'échecs.
- **Il n'a été testé qu'en simulation.** Le premier essai sur le vrai Dobot reste à faire.

## Le projet (rappel)
Un bras robotisé joue aux échecs à partir d'un coup tapé en morse. C'est pour la Fête de la Science et les JPO de l'IUT de La Réunion (référents : M. Cominelli et M. Faucon).

Chaîne prévue :
```
Bouton morse ──► Raspberry Pi (décodage morse, vérification du coup, écran) ──USB──► Dobot Magician
```

## Le nouveau bras
- **Dobot Magician**, modèle DT-MG-4R005-02E, alimenté en 12 V / 7 A. C'est du matériel de l'université.
- **Outil : la pince pneumatique.** La pompe du Dobot aspire pour fermer la pince et souffle pour l'ouvrir.
- Le Dobot a son propre contrôleur et se pilote en **coordonnées X, Y, Z (mm)**. On n'a plus besoin de gérer des servos, des angles ou une alimentation externe.
- **L'Arduino ne sert plus.** Pour le morse, le bouton se branche directement sur une broche GPIO de la Raspberry Pi.

Le logiciel du constructeur (DobotStudio / DobotLab) peut servir pour des essais, mais il ne sait ni lire le morse ni vérifier un coup d'échecs. D'où notre propre programme.

## Le programme `dobot/`

| Fichier | Rôle |
|---|---|
| `dobot.py` | Communication USB avec le Dobot (protocole série officiel), plus un **Dobot simulé** pour tester sans matériel |
| `serveur.py` | Petit serveur web local qui reçoit les ordres de la page et pilote le Dobot |
| `web/` | La page web : pilotage, calibrage, partie d'échecs |
| `LANCER.bat` | Lancement en double-clic (installe `pyserial` si besoin et ouvre la page) |

**Lancer le programme :** brancher le Dobot en USB, l'allumer, double-cliquer sur `dobot/LANCER.bat`. La page s'ouvre sur http://localhost:8000. Ensuite : choisir le port, **Connecter**, puis **Origine (Home)**. Le Dobot se recale pendant environ 20 s, à refaire après chaque allumage. Sans le Dobot, choisir **Simulation**.

**Onglet Pilotage**
- Déplacement avec des boutons ou le clavier : flèches pour X/Y, Page ↑/↓ pour Z, touche V pour la pince.
- Vue de dessus avec la portée du Dobot ; les cases hors de portée apparaissent en rouge.
- Calibrage : on amène la pince au centre de **A1, H1 et A8**, et les 61 autres cases sont calculées. On enregistre aussi la défausse (où poser les pièces prises), la hauteur de prise et la hauteur sûre. Le tout est stocké dans `dobot/calibration.json`.

**Onglet Échecs**
- Plateau avec les règles complètes (bibliothèque chess.js) et le coup affiché en morse.
- **Jouer ce coup avec le Dobot** enchaîne : monter, aller à la case de départ, descendre, fermer la pince, monter, aller à l'arrivée, descendre, ouvrir. Les prises, le roque et la prise en passant sont gérés.
- **Mode test** : on clique une case et le bras va se placer au-dessus. Ça sert à vérifier le calibrage.

**Sécurité**
- Bouton **ARRÊT** ou touche Échap.
- Un coup n'est lancé que si toutes ses cases sont atteignables.
- La pompe est coupée après chaque ouverture de la pince.

## Contraintes matérielles à connaître
1. **Portée du Dobot :** il n'atteint qu'entre environ **12 et 31,5 cm** de son axe. La valeur minimale est une estimation, à mesurer sur le vrai bras.
2. **Le plateau actuel est trop grand :** ses cases font 3,1 cm, soit une zone de jeu de 25 cm, et les coins du fond sont hors de portée. **Il faudra imprimer un plateau plus petit**, avec des cases d'environ 2 à 2,5 cm. La taille exacte sera choisie après la mesure de la portée minimale.
3. **La pince s'ouvre d'un coup à environ 2,7 cm.** Sur de petites cases, ses doigts peuvent toucher les pièces voisines. Les parades :
   - orienter la pince pour qu'elle s'ouvre **en diagonale** (les voisines en diagonale sont plus loin) ;
   - concevoir des pièces avec une **tête saisissable** (un cou étroit et une tête d'environ 1 cm) **à la même hauteur pour toutes**.

## Prochaines étapes
1. **Premier essai sur le vrai Dobot**, à vitesse basse, en gardant la main près de l'arrêt.
2. **Mesurer la portée minimale** : approcher la pince au plus près de la base, à hauteur de plateau, et noter le X le plus petit.
3. Choisir la taille des cases, puis **imprimer le plateau et les pièces** en tenant compte de la pince.
4. Calibrer l'échiquier et jouer de vrais coups.
5. **Raspberry Pi :** installer le programme, brancher le bouton morse et écrire le décodage.

## Questions ouvertes
- Où en est la Raspberry Pi (système installé, écran 3,5" fonctionnel) ?
- Portée minimale réelle du Dobot ?

## L'ancien travail (conservé)
- `interface-V0/` : l'interface web de l'ancien bras (réglage des servos, vue 3D, échecs). Elle sert de base visuelle à la nouvelle.
- `servo_test/servo_test.ino` : le programme Arduino des 6 servos. Il n'est plus utilisé.
- Dépôt GitHub : https://github.com/Huguescy9/MorseN-Chess_SAE501
