# Nouveautés de BedWars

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
