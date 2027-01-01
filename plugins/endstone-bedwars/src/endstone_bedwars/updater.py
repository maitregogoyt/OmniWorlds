"""Mise à jour automatique depuis les releases GitHub d'OmniWorlds.

Ce fichier est identique dans tous les plugins : le nom du plugin vient du paquet.
Le dépôt contient plusieurs plugins, donc on cherche les tags "<plugin>-v<version>"
au lieu de la release "latest", qui peut être celle d'un autre jeu.
Les pré-releases sont ignorées.

Idée d'origine : l'updater d'Endstone-Quake, par AronPrd (ObiDev Studios).
"""
import hashlib
import json
import os
import re
import threading
import urllib.request
from importlib.metadata import version
from pathlib import Path

REPO = "maitregogoyt/OmniWorlds"
PACKAGE = __package__
PLUGIN = PACKAGE[len("endstone_"):]
TAG_RE = re.compile(rf"{re.escape(PLUGIN)}-v(\d+)\.(\d+)\.(\d+)")
DISABLED = "no-update"
PREVIOUS = "previous"
AQUA = "\033[36m"
RESET = "\033[0m"


def start(plugin):
    """Cherche une mise à jour sans bloquer le serveur. Elle s'applique au redémarrage."""
    data_folder = Path(plugin.data_folder).resolve()
    threading.Thread(target=run, args=(data_folder,), daemon=True).start()


def run(data_folder):
    try:
        say(check(data_folder, version(PACKAGE)))
    except Exception as error:
        say(f"Mise à jour impossible : {error}")


def say(message):
    print(f"{AQUA}[OmniWorlds] [{PLUGIN}] {message}{RESET}", flush=True)


def fetch(url, timeout):
    request = urllib.request.Request(url, headers={"User-Agent": "endstone-plugin-updater"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def newest(releases):
    found = []
    for release in releases:
        match = TAG_RE.fullmatch(release["tag_name"])
        if match and not release["draft"] and not release["prerelease"]:
            found.append((tuple(int(part) for part in match.groups()), release))
    return max(found, key=lambda entry: entry[0], default=None)


def keep_previous(backup, wheels):
    """Garde seulement la version remplacée, hors de plugins/ pour qu'Endstone ne la charge pas."""
    if not wheels:
        return
    backup.mkdir(parents=True, exist_ok=True)
    for older in backup.glob(f"{PACKAGE}-*.whl"):
        older.unlink()
    for wheel in wheels:
        os.replace(wheel, backup / wheel.name)


def check(data_folder, current):
    if (data_folder / DISABLED).exists():
        return f"Mise à jour automatique désactivée (v{current})"

    folder = data_folder.parent
    releases = json.loads(fetch(f"https://api.github.com/repos/{REPO}/releases?per_page=100", 15))
    latest = newest(releases)
    if latest is None or latest[0] <= tuple(int(part) for part in current.split(".")):
        return f"À jour (v{current})"

    new = ".".join(str(part) for part in latest[0])
    name = f"{PACKAGE}-{new}-py3-none-any.whl"
    target = folder / name
    if target.exists():
        return f"La v{new} est déjà téléchargée : redémarre le serveur"
    asset = next((a for a in latest[1]["assets"] if a["name"] == name), None)
    if asset is None:
        return f"La v{new} existe, mais son fichier .whl est introuvable"

    data = fetch(asset["browser_download_url"], 60)
    if asset.get("digest") != f"sha256:{hashlib.sha256(data).hexdigest()}":
        return f"Le fichier de la v{new} est abîmé, il n'a pas été installé"

    temporary = folder / f"{name}.download"
    temporary.write_bytes(data)
    os.replace(temporary, target)
    keep_previous(data_folder / PREVIOUS, [old for old in folder.glob(f"{PACKAGE}-*.whl") if old != target])
    return f"v{new} téléchargée (v{current} actuellement) : redémarre le serveur"
