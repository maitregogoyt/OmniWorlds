# SheepWars

Deux équipes de cinq s'affrontent à coups de moutons explosifs, aveuglants ou soigneurs. Chaque joueur n'a qu'une vie, et la map se détruit au fil de la partie.

| | |
| --- | --- |
| Version | 2.4.0 |
| Endstone | API 0.11 |
| Mode | `classic` (2 équipes de 5) |
| Joueurs | 2 à 10 |
| Durée | 10 minutes maximum, dont 2 de mort subite |

- [Installation](#installation)
- [Déroulement d'une partie](#déroulement-dune-partie)
- [Les moutons](#les-moutons)
- [Laine magique](#laine-magique)
- [Commandes](#commandes)
- [Créer une arène](#créer-une-arène)
- [Lancer une partie](#lancer-une-partie)
- [Réglages et fichiers](#réglages-et-fichiers)
- [Problèmes fréquents](#problèmes-fréquents)

## Installation

1. Télécharge le `.whl` de la dernière release SheepWars sur la [page des releases](https://github.com/maitregogoyt/OmniWorlds/releases), puis mets-le dans le dossier `plugins/` du serveur.
2. Redémarre le serveur.

Les moutons personnalisés (`omniworlds:boom_sheep`, `omniworlds:boom_sheep_item`, etc.) viennent d'un addon qui n'est pas dans ce dépôt. Sans lui, le plugin fonctionne quand même : il utilise des moutons normaux et de la laine de couleur.

### Mise à jour automatique

À chaque démarrage, le plugin regarde s'il y a une version plus récente dans les [releases](https://github.com/maitregogoyt/OmniWorlds/releases). Si oui, il la télécharge et l'indique dans la console. **Redémarre le serveur** pour l'installer. Sans connexion à GitHub, le plugin garde sa version et fonctionne normalement.

Les versions marquées **Pre-release** sont en test : elles ne s'installent jamais toutes seules. Pour en essayer une, remplace le `.whl` à la main.

#### Revenir à la version précédente

L'ancien `.whl` est gardé dans `plugins/sheepwars/previous/`. Toutes les versions restent aussi sur la page des releases.

1. Arrête le serveur.
2. Crée un fichier vide nommé `no-update` dans `plugins/sheepwars/`, sinon la nouvelle version serait téléchargée à nouveau.
3. Dans `plugins/`, remplace le `.whl` par l'ancien, puis démarre le serveur.

Supprime `no-update` pour réactiver les mises à jour automatiques.

## Déroulement d'une partie

1. Les joueurs sont téléportés à leur spawn et restent bloqués pendant un décompte de 5 secondes.
2. Chacun reçoit un mouton et une flèche **toutes les 15 secondes**. Le premier est toujours un BoomSheep, les suivants sont tirés au hasard.
3. Un joueur mort ou tombé dans le vide est éliminé et devient spectateur.
4. Pendant les 2 dernières minutes, c'est la **mort subite** : les moutons arrivent toutes les 7 secondes.
5. La dernière équipe en vie gagne. Au temps, c'est celle qui a le plus de survivants, puis le plus de vie au total. Sinon, c'est une égalité.

La barre en haut de l'écran montre les joueurs en vie et le temps restant. La barre d'expérience montre le temps avant le prochain mouton.

Au-dessus de chaque joueur s'affichent son équipe, sa vie et son pseudo. La vie est verte à partir de 16, jaune à partir de 11, orange à partir de 6, puis rouge.

### Kit de départ

| Objet | Quantité |
| --- | --- |
| Épée en pierre et arc (incassables) | 1 de chaque |
| Flèches | 8 |
| Pommes dorées | 2 |
| Armure en cuir de la couleur de l'équipe (incassable) | complète |

### Règles

- On ne peut ni poser ni casser de blocs à la main. Seuls les moutons modifient la map.
- La bedrock, l'obsidienne et les barrières résistent aux moutons.
- Les coups et les flèches entre coéquipiers sont désactivés.
- Les explosions de tes moutons te blessent aussi, toi et ton équipe, mais deux fois moins.
- Quitter la partie est définitif : on ne peut pas y revenir.

## Les moutons

**Clic droit** : lancer en cloche. **Clic gauche** : tir tendu. Il y a 1 seconde de délai entre deux lancers.

| Mouton | Effet | Poids |
| --- | --- | :---: |
| BoomSheep | Explose à l'impact | 30 |
| BlinderSheep | Aveugle tous les joueurs à moins de 5 blocs, pendant 10 secondes | 14 |
| BuilderSheep | Crée une plateforme de laine à l'impact | 14 |
| CuraSheep | Soigne ton équipe à moins de 5 blocs, pendant 12 secondes | 11 |
| ThiefSheep | Vole les blocs de la zone touchée et les ramène là où tu l'as lancé | 10 |
| MultiSheep | Explose, puis projette deux petites bombes | 10 |
| HidingSheep | S'enterre et explose au passage d'un joueur, **toi compris**. Disparaît après 2 minutes | 8 |
| LoveSheep | Attire trois fois vers lui tous les joueurs à moins de 9 blocs | 8 |
| BigBombSheep | Énorme explosion, 5 secondes après s'être posé | 5 |

Plus le poids est élevé, plus le mouton est fréquent. On ne reçoit jamais deux fois de suite le même.

## Laine magique

Un bloc de laine qui change de couleur apparaît à chaque minute de jeu, et reste 25 secondes. Le premier joueur qui le touche avec une flèche, ou qui le frappe, donne un bonus au hasard à toute son équipe :

- un mouton supplémentaire ;
- 3 cœurs de soin ;
- Vitesse II pendant 15 secondes ;
- Résistance I pendant 15 secondes.

Elle n'apparaît que si l'arène a au moins un point `magic`.

## Commandes

Toutes les commandes sont réservées aux OP (permission `sheepwars.command.admin`).

### Parties

| Commande | Effet | Console |
| --- | --- | :---: |
| `/startsheepwars <arène>` | Lance une partie avec les joueurs du lobby | oui |
| `/stopsheepwars <arène>` | Arrête une partie, sur une égalité | oui |
| `/givesheepwars` | Te donne un mouton de chaque type, en partie | non |
| `/hidesheepwars <0 à 2>` | Règle la profondeur d'enfouissement du HidingSheep (1.24 par défaut) | oui |

### Arènes

| Commande | Effet | Console |
| --- | --- | :---: |
| `/p1sheepwars` | Enregistre le coin 1 à ta position | non |
| `/p2sheepwars` | Enregistre le coin 2 à ta position | non |
| `/savearenasheepwars classic` | Enregistre la zone entre les deux coins comme modèle | non |
| `/setsheepwars classic <point> [équipe]` | Place un point du modèle à ta position | non |
| `/clearsheepwars classic` | Efface **tous** les points du modèle | oui |
| `/placearenasheepwars classic <nom>` | Place une copie jouable du modèle | oui |
| `/cutarenasheepwars <nom>` | Supprime une arène et **efface ses blocs** | oui |
| `/listarenassheepwars` | Liste les arènes et ce qui manque au modèle | oui |
| `/importsheepwars classic` | Recrée le modèle depuis la première map SheepWars | oui |

`/importsheepwars` utilise des coordonnées fixes (autour de X -10100, Z -9950). Il ne sert que dans le monde où se trouve la map d'origine, et **remplace le modèle actuel**.

## Créer une arène

Le principe : tu construis la map **une fois**, tu l'enregistres comme **modèle**, puis tu en places autant de copies que tu veux.

### 1. Délimiter la map

Place-toi dans un coin de la map, puis dans le coin opposé :

```text
/p1sheepwars
/p2sheepwars
```

Le bas de la zone est aussi la **limite du vide** : un joueur qui passe dessous est éliminé. Descends l'un des coins sous la map. Laisse de la marge sur les côtés, car un mouton qui sort de la zone disparaît.

### 2. Enregistrer le modèle

```text
/savearenasheepwars classic
```

Attends le message `Template saved` avant de continuer.

### 3. Placer les spawns

Mets-toi à l'endroit voulu, en regardant dans la bonne direction. Chaque commande **ajoute** un spawn :

```text
/setsheepwars classic spawn red
/setsheepwars classic spawn blue
```

Il en faut au moins un par équipe. Mets-en 5 pour que chaque joueur ait le sien.

### 4. Placer les points facultatifs

```text
/setsheepwars classic spectator
/setsheepwars classic magic
```

| Point | Rôle | Nombre |
| --- | --- | --- |
| `spectator` | Là où vont les joueurs éliminés. Sans lui, ils sont placés 15 blocs au-dessus de leur spawn | 1 |
| `magic` | Là où apparaît la laine magique. L'emplacement doit être vide | autant que tu veux |

Un spawn ou un point `magic` ne peut pas être retiré seul : `/clearsheepwars classic` efface tous les points.

### 5. Vérifier

```text
/listarenassheepwars
```

La ligne `Template classic` doit afficher `OK`. Sinon, elle indique ce qui manque.

### 6. Placer l'arène

```text
/placearenasheepwars classic map1
```

- **En jeu** : ta position devient le coin le plus bas de l'arène, qui s'étend vers +X, +Y et +Z. Place-toi dans une zone vide, car les blocs présents sont remplacés.
- **Depuis la console** : l'arène se place toute seule, loin de la map, à partir de X -200000, Z 50000.

Le nom accepte `a-z`, `0-9` et `_`, 24 caractères maximum. L'arène est prête au message `Arena 'map1' ready`.

### Modifier une map

Refais `/p1sheepwars`, `/p2sheepwars` et `/savearenasheepwars classic`. Les points sont conservés. Supprime ensuite les arènes déjà placées avec `/cutarenasheepwars`, puis replace-les.

## Lancer une partie

### À la main

Donne le tag du lobby à chaque joueur, puis lance la partie :

```text
/tag @a add SheepWarsLobby01
/startsheepwars map1
```

Il faut au moins 2 joueurs avec ce tag. S'il y en a plus de 10, 10 sont choisis au hasard.

### Avec un plugin de matchmaking

Un plugin nommé `matchmaking`, qui n'est pas dans ce dépôt, peut aussi gérer les parties :

| Fonction | Rôle |
| --- | --- |
| `mm_list_arenas()` | Renvoie les arènes : `{"id": nom, "free": vrai/faux}` |
| `mm_start_game(joueurs, arène)` | Lance la partie, renvoie `True` si c'est réussi |
| `mm_remove_player(joueur)` | Retire un joueur de sa partie |

À la fin, le plugin appelle `handle_sheepwars_match_end(arène)` sur `matchmaking`. Il exécute ensuite `/leave` pour chaque joueur de la partie, pour le sortir de la file d'attente.

## Réglages et fichiers

Seule la profondeur du HidingSheep se règle en jeu. Les autres réglages sont dans le code :

| Réglage | Fichier |
| --- | --- |
| Lobby (`-24.52, 37, 85.61`), tag du lobby, durée, rythme des moutons | `game.py` |
| Effets, dégâts et fréquence des moutons | `sheep.py` |
| Kit de départ | `kit.py` |
| Laine magique | `magic.py` |

Fichiers créés dans le dossier de données du plugin :

| Fichier | Contenu |
| --- | --- |
| `template/classic.json` | Modèle : taille et points |
| `arenas.json` | Arènes placées et profondeur du HidingSheep |

Les blocs du modèle sont enregistrés dans le monde, sous forme de structures. Copier seulement les fichiers JSON vers un autre monde ne suffit donc pas.

## Problèmes fréquents

| Message ou problème | Solution |
| --- | --- |
| `Template incomplete` | Place les points indiqués |
| `some points are outside the p1/p2 box` | Un point est hors de la zone : agrandis-la ou déplace le point |
| `This would overlap another arena` | Éloigne-toi des autres arènes |
| `This arena is busy` | Une partie ou une remise à neuf est en cours |
| `Arène indisponible` | Vérifie le nom, ou attends la remise à neuf de l'arène |
| `Il faut au moins 2 joueurs avec le tag` | Ajoute le tag `SheepWarsLobby01` aux joueurs |
| `Item ... not found` dans la console | L'addon des moutons n'est pas installé |

## Licence

Usage gratuit et non commercial, avec mention de l'auteur. Voir [LICENSE](LICENSE).
