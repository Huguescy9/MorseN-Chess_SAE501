# MorseN'Chess (SAE501) : où en est le projet

*Point au 15 décembre 2026*

## En bref
- **On a changé de bras : on utilise maintenant un Dobot Magician.** Le bras à 6 servos et l'Arduino sont abandonnés.
- **Tout est dans `application/`** : le jeu en morse de l'écran tactile et une page de réglages du bras (pilotage, calibrage, coups d'essai), sur un seul serveur. L'ancien dossier `dobot/` a été retiré le 15 décembre 2026.
- **Calibrage fait sur le vrai plateau** le 15 décembre 2026 (voir `application/README.md`).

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

## Le programme

Voir [`application/README.md`](application/README.md). Lancer : brancher le Dobot en USB, l'allumer **bras levé**, double-cliquer sur `application/LANCER_PC.bat`. Réglages du bras : menu, cadenas, code encadrant, **Réglages du bras**, puis **Recaler (Origine)** une fois après chaque allumage.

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
