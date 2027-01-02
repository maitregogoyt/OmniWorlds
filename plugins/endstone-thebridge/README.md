# TheBridge

Deux équipes, rouge et bleue, s'affrontent de part et d'autre d'un pont. Pour marquer, il faut sauter dans le trou de l'équipe adverse.

| | |
| --- | --- |
| Version | 0.4.0 |
| Endstone | API 0.11 |
| Modes | `duel` (1v1), `duo` (2v2), `trio` (3v3) |
| Durée | 10 minutes maximum |
| Victoire | Première équipe à 5 points |

- [Installation](#installation)
- [Déroulement d'une partie](#déroulement-dune-partie)
- [Commandes](#commandes)
- [Créer une arène](#créer-une-arène)
- [Lancer une partie](#lancer-une-partie)
- [Réglages et fichiers](#réglages-et-fichiers)
- [Problèmes fréquents](#problèmes-fréquents)

## Installation

1. Télécharge le `.whl` de la dernière release TheBridge sur la [page des releases](https://github.com/maitregogoyt/OmniWorlds/releases), puis mets-le dans le dossier `plugins/` du serveur.
2. Redémarre le serveur.
3. Active la conservation de l'inventaire :

```text
/gamerule keepinventory true
```

Cette règle est importante : à la réapparition, le plugin ne redonne que les blocs. Sans elle, un joueur mort perd son épée, son arc et son armure jusqu'au prochain but.

### Mise à jour automatique

À chaque démarrage, le plugin regarde s'il y a une version plus récente dans les [releases](https://github.com/maitregogoyt/OmniWorlds/releases). Si oui, il la télécharge et l'indique dans la console. **Redémarre le serveur** pour l'installer. Sans connexion à GitHub, le plugin garde sa version et fonctionne normalement.

Les versions marquées **Pre-release** sont en test : elles ne s'installent jamais toutes seules. Pour en essayer une, remplace le `.whl` à la main.

#### Revenir à la version précédente

L'ancien `.whl` est gardé dans `plugins/thebridge/previous/`. Toutes les versions restent aussi sur la page des releases.

1. Arrête le serveur.
2. Crée un fichier vide nommé `no-update` dans `plugins/thebridge/`, sinon la nouvelle version serait téléchargée à nouveau.
3. Dans `plugins/`, remplace le `.whl` par l'ancien, puis démarre le serveur.

Supprime `no-update` pour réactiver les mises à jour automatiques.

## Déroulement d'une partie

1. Les joueurs sont téléportés à leur spawn et bloqués pendant un décompte de 3 secondes.
2. Chacun reçoit son kit, puis la partie commence.
3. Un joueur qui entre dans le **trou adverse** marque 1 point. Tout le monde revient à son spawn, avec un nouveau décompte et un kit complet.
4. La partie s'arrête à 5 points ou au bout de 10 minutes. Au temps, l'équipe qui a le plus de points gagne ; à score égal, c'est un match nul.

La barre en haut de l'écran montre le score des deux équipes et le temps restant. Elle devient rouge pour les 2 dernières minutes.

Au-dessus de chaque joueur s'affichent son équipe, sa vie et son pseudo. La vie est verte à partir de 16, jaune à partir de 11, orange à partir de 6, puis rouge.

### Kit de départ

| Objet | Quantité |
| --- | --- |
| Épée en pierre, arc, pioche en pierre | 1 de chaque |
| Terre cuite de la couleur de l'équipe | 128 |
| Pommes dorées | 5 |
| Flèches | 5 |
| Armure en cuir de la couleur de l'équipe | complète |

### Règles

- Tomber dans son propre trou ou dans le vide tue, sans donner de point.
- Si deux joueurs tombent dans un trou adverse au même instant, aucun point n'est compté.
- Les dégâts entre coéquipiers sont désactivés.
- Un joueur est invulnérable 2 secondes après sa réapparition.
- On ne peut poser et casser que la terre cuite rouge, la terre cuite bleue et le béton blanc. Le reste de la map est protégé.
- Les blocs posés ou cassés sont remis en place à la fin de la partie.

### Déconnexions

- **Duel** : quitter la partie donne la victoire à l'adversaire.
- **Duo et trio** : le joueur a 2 minutes pour revenir. Après ce délai, la partie continue sans lui. Si toute une équipe est déconnectée, elle perd aussitôt.

## Commandes

Toutes les commandes sont réservées aux OP.

| Commande | Effet | Console |
| --- | --- | :---: |
| `/p1bridge` | Enregistre le coin 1 à ta position | non |
| `/p2bridge` | Enregistre le coin 2 à ta position | non |
| `/savearenabridge <mode>` | Enregistre la zone entre les deux coins comme modèle du mode | non |
| `/addspawnbridge <mode> <red\|blue>` | Ajoute un spawn d'équipe à ta position | non |
| `/setgoalbridge <mode> <red\|blue>` | Définit le trou d'une équipe entre les deux coins | non |
| `/clearspawnsbridge <mode>` | Efface tous les spawns du mode | oui |
| `/placearenabridge <mode> <nom>` | Place une copie jouable du modèle | oui |
| `/cutarenabridge <nom>` | Supprime une arène et **efface ses blocs** | oui |
| `/listarenasbridge` | Liste les arènes et ce qui manque aux modèles | oui |
| `/bridgekitedit` | Ouvre le menu de réglage du kit | non |
| `/bridgevoid <red\|blue\|none\|void> <joueur>` | Simule une chute dans un trou | oui |

`/bridgevoid` ne sert que pour des command blocks ou des tests : les trous sont détectés automatiquement.

| Permission | Donne accès à |
| --- | --- |
| `bridge.command.admin` | Commandes d'arène |
| `bridge.command.kitedit` | `/bridgekitedit` (il faut aussi être OP) |
| `bridge.command.void` | `/bridgevoid` |

## Créer une arène

Le principe : tu construis la map **une fois**, tu l'enregistres comme **modèle**, puis tu en places autant de copies que tu veux. Il y a un modèle par mode. L'exemple utilise `duel`.

### 1. Délimiter la map

Place-toi dans un coin de la map, puis dans le coin opposé :

```text
/p1bridge
/p2bridge
```

Le bas de la zone est aussi la **limite du vide** : un joueur qui passe dessous meurt. Descends donc l'un des coins quelques blocs sous la map et sous les trous, et monte l'autre au-dessus du point le plus haut.

### 2. Enregistrer le modèle

```text
/savearenabridge duel
```

Attends le message `Template 'duel' saved` avant de continuer.

### 3. Ajouter les spawns

Mets-toi à l'endroit voulu, en regardant dans la bonne direction, puis :

```text
/addspawnbridge duel red
/addspawnbridge duel blue
```

Il faut exactement un spawn par joueur : 1 par équipe en `duel`, 2 en `duo`, 3 en `trio`. Toute l'équipe regarde dans la direction de son premier spawn.

### 4. Définir les trous

Pour chaque trou, sélectionne ses deux coins opposés avec `/p1bridge` et `/p2bridge`, puis :

```text
/setgoalbridge duel red
```

Recommence sur l'autre trou avec `blue`. **Le trou `red` est celui que l'équipe rouge défend** : ce sont les bleus qui y marquent.

Donne plusieurs blocs de hauteur à la sélection, pour qu'un joueur qui tombe vite soit bien détecté.

### 5. Vérifier

```text
/listarenasbridge
```

La ligne du mode doit afficher `OK`. Sinon, elle indique ce qui manque.

### 6. Placer l'arène

```text
/placearenabridge duel duel1
```

- **En jeu** : ta position devient le coin le plus bas de l'arène, qui s'étend vers +X, +Y et +Z. Place-toi dans une zone vide, car les blocs présents sont remplacés.
- **Depuis la console** : l'arène se place toute seule, loin de la map, à partir de X -100000.

Le nom accepte `a-z`, `0-9` et `_`, 24 caractères maximum. L'arène est prête au message `Arena 'duel1' ready`.

### Modifier une map

Refais `/p1bridge`, `/p2bridge` et `/savearenabridge`. Les spawns et les trous sont conservés. Les arènes déjà placées ne changent pas : supprime-les avec `/cutarenabridge`, puis replace-les.

## Lancer une partie

Ce plugin n'a **pas de commande pour lancer une partie**. C'est un plugin nommé `matchmaking` qui s'en charge. Il n'est pas dans ce dépôt.

| Fonction | Rôle |
| --- | --- |
| `mm_list_arenas()` | Renvoie les arènes : `{"id": nom, "free": vrai/faux}` |
| `mm_start_game(joueurs, arène)` | Lance la partie, renvoie `True` si c'est réussi |
| `mm_remove_player(joueur)` | Retire un joueur de sa partie |

Il faut le nombre exact de joueurs : 2, 4 ou 6 selon le mode. Ils sont répartis en alternance : rouge, bleu, rouge, bleu...

À la fin, le plugin appelle `handle_bridge_match_end(arène)` sur `matchmaking`. Il exécute ensuite `/leave` pour chaque joueur de la partie, pour le sortir de la file d'attente. Si un plugin `omnirank` est présent, l'affichage des rangs est suspendu pendant la partie.

## Réglages et fichiers

- **Kit** : `/bridgekitedit` règle les blocs, les pommes et les flèches pour tous les modes. Le curseur des blocs monte à 256, mais le kit n'en donne jamais plus de 128.
- **Retour au lobby** : les joueurs reviennent en `-24.52, 37, 85.61` dans l'Overworld. Cette position est écrite dans le code (`SPAWN_COORDS` dans `thebridge.py`).
- **Points et durée** : `MAX_POINTS` et `MATCH_DURATION_SECONDS`, dans le même fichier.

Fichiers créés dans le dossier de données du plugin :

| Fichier | Contenu |
| --- | --- |
| `template/<mode>.json` | Modèle : taille, spawns et trous |
| `arenas.json` | Arènes placées |
| `kit_settings.json` | Réglages du kit |

Les blocs des modèles sont enregistrés dans le monde, sous forme de structures. Copier seulement les fichiers JSON vers un autre monde ne suffit donc pas.

## Problèmes fréquents

| Message ou problème | Solution |
| --- | --- |
| `Template '...' incomplete` | Ajoute les spawns ou les trous indiqués |
| `All red spawns are set` | Refais-les après `/clearspawnsbridge <mode>` |
| `This would overlap another arena` | Éloigne-toi des autres arènes |
| `A match is running in this arena` | Attends la fin de la partie |
| Les joueurs meurent au mauvais endroit | Le bas de la zone est trop haut : refais l'étape 1 |
| Les joueurs réapparaissent sans épée | Active `keepinventory` |

## Licence

Usage gratuit et non commercial, avec mention de l'auteur. Voir [LICENSE](LICENSE).
