# OmniWorlds

Mini-jeux Minecraft Bedrock développés avec [Endstone](https://github.com/EndstoneMC/endstone).

## Plugins

Chaque page explique le jeu, les commandes et la création d'une arène.

| Jeu | Version | Équipes | Principe |
| --- | --- | --- | --- |
| [TheBridge](plugins/endstone-thebridge/README.md) | 0.4.0 | 1v1, 2v2, 3v3 | Traverser le pont et sauter dans le trou adverse |
| [BedWars](plugins/endstone-bedwars/README.md) | 0.12.0 | 8 équipes de 3 | Détruire les lits et éliminer les autres équipes |
| [SheepWars](plugins/endstone-sheepwars/README.md) | 2.4.0 | 2 équipes de 5 | S'affronter à coups de moutons |

## Organisation

Chaque plugin a son propre dossier dans `plugins/` :

| Élément | Contenu |
| --- | --- |
| `README.md` | Documentation du jeu |
| `src/` | Code du plugin |
| `dist/` | Fichier `.whl` à installer sur le serveur |
| `STABLE` | Dernière version validée, celle que les serveurs installent, avec l'empreinte SHA-256 de son `.whl` |
| `LICENSE` | Conditions d'utilisation |
| `pyproject.toml` | Configuration du paquet Python |
| `build.bat` | Recompile le plugin sous Windows |

## Versions

1. Chaque nouvelle version sort d'abord en **pré-release**. Elle sert aux tests et ne s'installe jamais toute seule.
2. Une fois validée, elle devient une **release**. Les serveurs l'installent automatiquement.
3. Les anciennes versions restent disponibles sur la [page des releases](https://github.com/maitregogoyt/OmniWorlds/releases).
