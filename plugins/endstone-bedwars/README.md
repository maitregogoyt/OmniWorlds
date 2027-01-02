# BedWars

Huit équipes de trois joueurs, chacune sur son île avec un lit. Tant que le lit est debout, l'équipe réapparaît. La dernière équipe en vie gagne.

| | |
| --- | --- |
| Version | 0.12.0 |
| Endstone | API 0.11 |
| Mode | `trio` (8 équipes de 3) |
| Joueurs | 2 à 24 |
| Durée | 30 minutes maximum, puis égalité |

- [Installation](#installation)
- [Déroulement d'une partie](#déroulement-dune-partie)
- [Boutique](#boutique)
- [Commandes](#commandes)
- [Créer une arène](#créer-une-arène)
- [Lancer une partie](#lancer-une-partie)
- [Réglages et fichiers](#réglages-et-fichiers)
- [Problèmes fréquents](#problèmes-fréquents)

## Installation

1. Télécharge le `.whl` de la dernière release BedWars sur la [page des releases](https://github.com/maitregogoyt/OmniWorlds/releases), puis mets-le dans le dossier `plugins/` du serveur.
2. Redémarre le serveur.

Le plugin dépend de `bedrock-protocol-packets-ng` 0.0.11, qui sert à afficher la boutique sous forme de coffre. Si le coffre ne peut pas s'ouvrir, la boutique s'affiche sous forme de menu.

### Mise à jour automatique

À chaque démarrage, le plugin regarde s'il y a une version plus récente dans les [releases](https://github.com/maitregogoyt/OmniWorlds/releases). Si oui, il la télécharge et l'indique dans la console. **Redémarre le serveur** pour l'installer. Sans connexion à GitHub, le plugin garde sa version et fonctionne normalement.

Les versions marquées **Pre-release** sont en test : elles ne s'installent jamais toutes seules. Pour en essayer une, remplace le `.whl` à la main.

#### Revenir à la version précédente

L'ancien `.whl` est gardé dans `plugins/bedwars/previous/`. Toutes les versions restent aussi sur la page des releases.

1. Arrête le serveur.
2. Crée un fichier vide nommé `no-update` dans `plugins/bedwars/`, sinon la nouvelle version serait téléchargée à nouveau.
3. Dans `plugins/`, remplace le `.whl` par l'ancien, puis démarre le serveur.

Supprime `no-update` pour réactiver les mises à jour automatiques.

## Déroulement d'une partie

1. Les joueurs sont téléportés sur leur île avec une épée en bois et une armure en cuir. Ils sont bloqués sur place pendant le décompte.
2. Au « GO ! », la forge de l'île produit du fer et de l'or. Les générateurs de la map produisent des diamants et des émeraudes.
3. Les joueurs achètent des blocs et de l'équipement, puis vont détruire les lits adverses.
4. Quand il ne reste qu'une équipe, elle gagne. Les joueurs reviennent au lobby et l'arène se remet à neuf.

La barre en haut de l'écran montre le temps restant. Elle devient rouge pour les 2 dernières minutes.

Au-dessus de chaque joueur s'affichent son équipe, sa vie et son pseudo. La vie est verte à partir de 16, jaune à partir de 11, orange à partir de 6, puis rouge.

### Mort et réapparition

- **Lit debout** : réapparition après environ 5 secondes.
- **Lit détruit** : la mort est définitive, le joueur devient spectateur.
- On garde son armure achetée et ses cisailles. Les autres objets sont perdus.
- Tomber sous l'arène compte comme une mort.
- Quitter la partie est définitif : on ne peut pas y revenir.

### Ressources

| Ressource | Source | Rythme de base |
| --- | --- | --- |
| Fer | Forge de l'île | 1 par seconde |
| Or | Forge de l'île | 1 toutes les 6 secondes |
| Diamant | Générateurs `diamond` | 1 toutes les 30 secondes |
| Émeraude | Générateurs `emerald` | 1 toutes les 60 secondes |

Les générateurs de diamants et d'émeraudes s'améliorent pendant la partie. Un bloc flottant au-dessus de chacun montre son niveau et le temps avant le prochain objet.

| Temps de jeu | Diamants | Émeraudes |
| --- | --- | --- |
| Début | Niveau 1 : toutes les 30 s | Niveau 1 : toutes les 60 s |
| 10 minutes | Niveau 2 : toutes les 20 s | |
| 15 minutes | | Niveau 2 : toutes les 40 s |
| 20 minutes | Niveau 3 : toutes les 15 s | Niveau 3 : toutes les 30 s |

### Règles

- On ne peut casser que les blocs posés par les joueurs, et les lits adverses.
- On ne peut rien poser à moins de 2,5 blocs d'un spawn, d'une boutique, d'une forge ou d'un générateur.
- Les dégâts directs entre coéquipiers sont désactivés.
- Le lit d'une équipe sans joueur est retiré au début de la partie.
- L'ender chest personnel est mis de côté pendant la partie, puis rendu.

### Objets spéciaux

- **TNT** : s'allume dès qu'elle est posée.
- **Boule de feu** : clic droit pour la lancer. Elle explose, blesse et repousse les joueurs. Tape une boule de feu ennemie en plein vol (clic gauche) pour la renvoyer là où tu regardes.
- Chacun a un délai de 3 secondes entre deux utilisations.
- Leurs explosions détruisent seulement la laine, la terre cuite, les planches et la pierre de l'End posées par les joueurs. L'obsidienne résiste.

## Boutique

Chaque île a deux villageois :

- **Boutique** vend les blocs, armes, armures et outils. On peut aussi l'ouvrir avec `/shopbedwars`, à moins de 6 blocs.
- **Améliorations** vend les améliorations d'équipe, dont la forge.

| Catégorie | Article | Prix |
| --- | --- | --- |
| Blocs | Laine x16 | 4 fer |
| | Terre cuite x16 | 12 fer |
| | Pierre de l'End x12 | 24 fer |
| | Planches x16 | 4 or |
| | Obsidienne x4 | 4 émeraudes |
| Armes | Épée en pierre | 10 fer |
| | Épée en fer | 7 or |
| | Épée en diamant | 4 émeraudes |
| | Arc | 12 or |
| | Flèches x6 | 2 or |
| Armures | Mailles | 30 fer |
| | Fer | 12 or |
| | Diamant | 6 émeraudes |
| Outils et divers | Cisailles | 20 fer |
| | Pioche en fer | 10 fer |
| | Hache en fer | 10 fer |
| | Pomme dorée | 3 or |
| | Perle de l'Ender | 4 émeraudes |
| | TNT | 4 or |
| | Boule de feu | 40 fer |

Une armure achetée remplace les jambières et les bottes. Le casque et le plastron restent en cuir, à la couleur de l'équipe.

### Améliorations d'équipe

Elles s'achètent auprès du villageois **Améliorations**, se paient en diamants et profitent à toute l'équipe.

| Amélioration | Prix par niveau | Effet |
| --- | --- | --- |
| Épées tranchantes | 8 | Tranchant I sur les épées |
| Armure renforcée | 5, 10, 20 | Protection I à III |
| Mineur rapide | 4, 6 | Célérité I puis II |
| Forge améliorée | 4, 8, 12, 16 | Voir ci-dessous |
| Soin de base | 3 | Rend un demi-cœur toutes les 2 secondes à moins de 12 blocs du spawn |

| Niveau de forge | Production |
| :---: | --- |
| 1 | x1,5 |
| 2 | x2 |
| 3 | x2, plus 1 diamant par minute |
| 4 | x3, plus 1 diamant et 1 émeraude par minute |

## Commandes

| Commande | Effet | Accès | Console |
| --- | --- | --- | :---: |
| `/shopbedwars` | Ouvre la boutique pendant une partie | tous | non |
| `/p1bedwars` | Enregistre le coin 1 à ta position | OP | non |
| `/p2bedwars` | Enregistre le coin 2 à ta position | OP | non |
| `/savearenabedwars trio` | Enregistre la zone entre les deux coins comme modèle | OP | non |
| `/setbedwars trio <point> [équipe]` | Place un point du modèle à ta position | OP | non |
| `/clearbedwars trio` | Efface **tous** les points du modèle | OP | oui |
| `/placearenabedwars trio <nom>` | Place une copie jouable du modèle | OP | oui |
| `/cutarenabedwars <nom>` | Supprime une arène et **efface ses blocs** | OP | oui |
| `/listarenasbedwars` | Liste les arènes et ce qui manque au modèle | OP | oui |
| `/clearshopsbedwars` | Supprime les PNJ restés sur la map, hors partie | OP | oui |

| Permission | Donne accès à | Par défaut |
| --- | --- | --- |
| `bedwars.command.shop` | `/shopbedwars` | tous |
| `bedwars.command.admin` | Toutes les autres commandes | OP |

## Créer une arène

Le principe : tu construis la map **une fois**, tu l'enregistres comme **modèle**, puis tu en places autant de copies que tu veux.

Avant de commencer, la map doit contenir les 8 îles avec **un vrai lit posé sur chacune**. Ne pose pas de villageois : le plugin les fait apparaître.

### 1. Délimiter la map

Place-toi dans un coin de la map, puis dans le coin opposé :

```text
/p1bedwars
/p2bedwars
```

Le bas de la zone est aussi la **limite du vide** : un joueur qui passe dessous meurt. Descends l'un des coins sous les îles. Monte l'autre assez haut, car on ne peut pas construire en dehors de la zone.

### 2. Enregistrer le modèle

```text
/savearenabedwars trio
```

Attends le message `Template saved` avant de continuer.

### 3. Placer les points de chaque équipe

Mets-toi à l'endroit voulu. La direction de ton regard est enregistrée aussi. Exemple pour l'équipe rouge :

```text
/setbedwars trio spawn red
/setbedwars trio bed red
/setbedwars trio shop red
/setbedwars trio upgrade red
/setbedwars trio forge red
```

| Point | Où se placer | Obligatoire |
| --- | --- | :---: |
| `spawn` | Là où l'équipe apparaît | oui |
| `bed` | Sur le lit ou juste à côté (1 bloc maximum) | oui |
| `shop` | Là où sera le villageois de la boutique | oui |
| `forge` | Là où tombent le fer et l'or | oui |
| `upgrade` | Là où sera le villageois des améliorations (forge, protection...) | oui |

**Arène créée avant la 0.7.0 ?** Si elle n'a pas de point `upgrade`, elle reste jouable et garde les améliorations dans la boutique. Pour avoir les deux villageois, place le point `upgrade` des 8 équipes, puis supprime l'arène avec `/cutarenabedwars` et replace-la.

Recommence pour **les 8 équipes** :

| Nom | `red` | `blue` | `green` | `yellow` | `cyan` | `white` | `pink` | `gray` |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Équipe | Rouge | Bleue | Verte | Jaune | Cyan | Blanche | Rose | Grise |

Si tu te trompes, refais simplement la commande : le nouveau point remplace l'ancien.

### 4. Placer les générateurs

Il en faut au moins un de chaque type. Chaque commande en **ajoute** un :

```text
/setbedwars trio diamond
/setbedwars trio emerald
```

Un générateur ne peut pas être retiré seul : `/clearbedwars trio` efface tous les points, équipes comprises.

### 5. Vérifier

```text
/listarenasbedwars
```

La ligne `Template trio` doit afficher `OK`. Sinon, elle indique ce qui manque.

### 6. Placer l'arène

```text
/placearenabedwars trio map1
```

- **En jeu** : ta position devient le coin le plus bas de l'arène, qui s'étend vers +X, +Y et +Z. Place-toi dans une zone vide, car les blocs présents sont remplacés.
- **Depuis la console** : l'arène se place toute seule, loin de la map, à partir de X -200000.

Le nom accepte `a-z`, `0-9` et `_`, 24 caractères maximum. L'arène est prête au message `Arena 'map1' ready`.

### Modifier une map

Refais `/p1bedwars`, `/p2bedwars` et `/savearenabedwars trio`. Les points sont conservés. Supprime ensuite les arènes déjà placées avec `/cutarenabedwars`, puis replace-les.

## Lancer une partie

Ce plugin n'a **pas de commande pour lancer une partie**. C'est un plugin nommé `matchmaking` qui s'en charge. Il n'est pas dans ce dépôt.

| Fonction | Rôle |
| --- | --- |
| `mm_list_arenas()` | Renvoie les arènes : `{"id": nom, "free": vrai/faux}` |
| `mm_start_game(joueurs, arène)` | Lance la partie, renvoie `True` si c'est réussi |
| `mm_remove_player(joueur)` | Retire un joueur de sa partie |

Avec 24 joueurs, les équipes sont remplies trois par trois dans l'ordre de la liste. Avec moins de joueurs, ils sont répartis un par un sur les équipes.

À la fin, le plugin appelle `handle_bedwars_match_end(arène)` sur `matchmaking`. Il exécute ensuite `/leave` pour chaque joueur de la partie, pour le sortir de la file d'attente. Si un plugin `omnirank` est présent, l'affichage des rangs est suspendu pendant la partie.

## Réglages et fichiers

Il n'y a pas de fichier de configuration. Les réglages sont dans le code :

| Réglage | Fichier |
| --- | --- |
| Lobby (`-24.52, 37, 85.61`), durée, réapparition, rythme des générateurs | `game.py` |
| Articles et prix | `shop.py` |
| Améliorations | `upgrades.py` |
| TNT et boule de feu | `items.py` |

Fichiers créés dans le dossier de données du plugin :

| Fichier | Contenu |
| --- | --- |
| `template/trio.json` | Modèle : taille et points |
| `arenas.json` | Arènes placées |
| `enderchests/` | Ender chests mis de côté. **Ne le supprime pas** |

Les blocs du modèle sont enregistrés dans le monde, sous forme de structures. Copier seulement les fichiers JSON vers un autre monde ne suffit donc pas.

## Problèmes fréquents

| Message ou problème | Solution |
| --- | --- |
| `Template incomplete` | Place les points indiqués |
| `some points are outside the p1/p2 box` | Un point est hors de la zone : agrandis-la ou déplace le point |
| `This would overlap another arena` | Éloigne-toi des autres arènes |
| `This arena is busy` | Une partie ou une remise à neuf est en cours |
| `Cannot restore '...'` dans la console | Le modèle a changé de taille : supprime l'arène et replace-la |
| Un lit ne se casse pas | Le point `bed` est trop loin du lit |
| Des villageois restent après un crash | `/clearshopsbedwars` |

## Licence

Usage gratuit et non commercial, avec mention de l'auteur. Voir [LICENSE](LICENSE). La bibliothèque `inventoryui` est de Shock95, sous [licence MIT](src/endstone_bedwars/inventoryui/LICENSE).
