# Nouveautés de SheepWars

## 2.4.0

- Nouveau nom au-dessus des joueurs : équipe et vie sur la première ligne, pseudo en dessous. La couleur de la vie va du vert au rouge.
- Un message explique le but du jeu au début de la partie.

## 2.3.2

- Corrige la mise à jour automatique, qui échouait avec « rate limit exceeded » chez certains hébergeurs.

## 2.3.1

- À la fin d'une partie, les joueurs quittent automatiquement la file d'attente (`/leave`).

## 2.3.0

- Les joueurs sont bloqués sur leur spawn pendant le décompte.

## 2.2.1

- La mise à jour automatique garde la version précédente dans `plugins/sheepwars/previous/`.
- Un fichier `no-update` dans `plugins/sheepwars/` désactive la mise à jour automatique, pour pouvoir revenir en arrière.

## 2.2.0

- Mise à jour automatique : au démarrage, le plugin télécharge la dernière version depuis GitHub. Elle s'installe au redémarrage suivant.
- Ajout de la licence OmniWorlds : usage gratuit et non commercial, avec mention de l'auteur.

Installe cette version à la main en remplaçant l'ancien `.whl`. Les suivantes arriveront toutes seules.

## 2.1.1

- Corrige un risque de crash du serveur (SIGSEGV) quand un mouton ou une flèche disparaissait pendant une partie.

Pour mettre à jour, remplace le `.whl` et redémarre le serveur. Les arènes ne changent pas.
