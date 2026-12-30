# OmniWorlds

Projet central pour organiser les plugins Minecraft Bedrock développés avec [Endstone](https://github.com/EndstoneMC/endstone).

Chaque plugin possède son propre dossier dans `plugins/`, avec le préfixe `OmniWorlds-`. Les dossiers sont des espaces de départ : le code et la configuration de chaque plugin pourront y être ajoutés séparément.

## Plugins

| Dossier | Rôle prévu |
| --- | --- |
| [`OmniWorlds-Core`](plugins/OmniWorlds-Core/) | Fonctions partagées entre les plugins OmniWorlds |
| [`OmniWorlds-MiniGame`](plugins/OmniWorlds-MiniGame/) | Jeux et gestion des parties |
| [`OmniWorlds-Lobby`](plugins/OmniWorlds-Lobby/) | Lobby, accueil et navigation |
| [`OmniWorlds-Economy`](plugins/OmniWorlds-Economy/) | Économie et monnaie en jeu |

## Organisation

```text
plugins/
├── OmniWorlds-Core/
├── OmniWorlds-MiniGame/
├── OmniWorlds-Lobby/
└── OmniWorlds-Economy/
```

Chaque plugin pourra suivre une structure indépendante inspirée du projet de référence, par exemple avec son propre `pyproject.toml`, son paquet Python dans `src/` et sa documentation.
