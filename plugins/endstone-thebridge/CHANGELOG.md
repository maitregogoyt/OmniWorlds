# Nouveautés de TheBridge

## 0.4.0

- Nouveau nom au-dessus des joueurs : équipe et vie sur la première ligne, pseudo en dessous. La couleur de la vie va du vert au rouge.

## 0.3.3

- Corrige la mise à jour automatique, qui échouait avec « rate limit exceeded » chez certains hébergeurs.

## 0.3.2

- À la fin d'une partie, les joueurs quittent automatiquement la file d'attente (`/leave`).

## 0.3.1

- Corrige les joueurs bloqués, comme dans un menu, quand la partie se terminait pendant leur mort. Cela touchait surtout celui qui marquait le dernier point.

## 0.3.0

- Une barre en haut de l'écran affiche le score des deux équipes et le temps restant.

## 0.2.1

- La mise à jour automatique garde la version précédente dans `plugins/thebridge/previous/`.
- Un fichier `no-update` dans `plugins/thebridge/` désactive la mise à jour automatique, pour pouvoir revenir en arrière.

## 0.2.0

- Mise à jour automatique : au démarrage, le plugin télécharge la dernière version depuis GitHub. Elle s'installe au redémarrage suivant.
- Ajout de la licence OmniWorlds : usage gratuit et non commercial, avec mention de l'auteur.

Installe cette version à la main en remplaçant l'ancien `.whl`. Les suivantes arriveront toutes seules.
