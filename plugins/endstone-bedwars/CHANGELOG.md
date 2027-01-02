# Nouveautés de BedWars

## 0.12.0

- Nouveau nom au-dessus des joueurs : équipe et vie sur la première ligne, pseudo en dessous. La couleur de la vie va du vert au rouge.
- Un message explique le but du jeu au début de la partie.
- Le texte au-dessus des générateurs devient « Diamant | Niveau 1 », avec le timer en dessous.

## 0.11.1

- Corrige la mise à jour automatique, qui échouait avec « rate limit exceeded » chez certains hébergeurs.

## 0.11.0

- Le timer au-dessus des générateurs de diamants et d'émeraudes est porté par un bloc flottant, car le jeu cachait l'ancien texte.
- Les générateurs s'améliorent : diamants niveau 2 à 10 minutes, émeraudes niveau 2 à 15 minutes, les deux au niveau 3 à 20 minutes.
- Une partie dure 30 minutes maximum, au lieu de 40.
- Armure renforcée : 3 niveaux maximum.
- Forge : diamants au niveau 3, émeraudes en plus au niveau 4.

## 0.10.0

- Les boules de feu ennemies peuvent être renvoyées : tape-les en plein vol, elles partent là où tu regardes.

## 0.9.1

- À la fin d'une partie, les joueurs quittent automatiquement la file d'attente (`/leave`).

## 0.9.0

- Les objets restés au sol sont supprimés pendant le décompte. Le fer et l'or ne tombent qu'après le « GO ! ».
- Les joueurs sont bloqués sur leur spawn pendant le décompte.
- Une barre en haut de l'écran affiche le temps restant.

## 0.8.1

- La mise à jour automatique garde la version précédente dans `plugins/bedwars/previous/`.
- Un fichier `no-update` dans `plugins/bedwars/` désactive la mise à jour automatique, pour pouvoir revenir en arrière.

## 0.8.0

- Mise à jour automatique : au démarrage, le plugin télécharge la dernière version depuis GitHub. Elle s'installe au redémarrage suivant.
- Ajout de la licence OmniWorlds : usage gratuit et non commercial, avec mention de l'auteur.

Installe cette version à la main en remplaçant l'ancien `.whl`. Les suivantes arriveront toutes seules.

## 0.7.2

- Corrige la mort des joueurs au début de la partie : leur ancienne position au lobby était prise pour une chute dans le vide.
- Un joueur qui tombe pendant le décompte est ramené à son spawn au lieu de mourir.

Pour mettre à jour depuis la 0.7.0 ou la 0.7.1, remplace le `.whl` et redémarre le serveur. Les arènes ne changent pas.

## 0.7.1

- Corrige un crash du serveur (SIGSEGV) quand un villageois, un hologramme ou une boule de feu disparaissait pendant une partie.
- La console signale maintenant quand un villageois ou un hologramme disparaît.

Pour mettre à jour depuis la 0.7.0, remplace le `.whl` et redémarre le serveur. Les arènes ne changent pas.

## 0.7.0

### Nouveautés

- Les améliorations d'équipe (forge, protection, épées, célérité, soin) ont leur propre villageois : **Améliorations**.
- Le villageois **Boutique** ne vend plus que les blocs, armes, armures et outils.
- Le point `upgrade` est maintenant obligatoire pour placer une nouvelle arène.

### Mise à jour

1. Supprime l'ancien `.whl` de BedWars du dossier `plugins/`, mets le nouveau à la place et redémarre le serveur.
2. Sur la map modèle, place le villageois des améliorations de chaque équipe : `/setbedwars trio upgrade red`, puis `blue`, `green`, `yellow`, `cyan`, `white`, `pink` et `gray`.
3. Supprime chaque arène avec `/cutarenabedwars <nom>`, puis replace-la avec `/placearenabedwars trio <nom>`.

Une arène déjà placée sans point `upgrade` reste jouable et garde les améliorations dans la boutique.
