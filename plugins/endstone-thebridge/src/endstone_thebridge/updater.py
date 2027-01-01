"""Mise à jour automatique depuis les releases GitHub d'OmniWorlds.

Ce fichier est identique dans tous les plugins : le nom du plugin vient du paquet.
Le fichier STABLE du plugin, sur GitHub, donne la dernière version validée et l'empreinte
de son .whl. Les pré-releases n'y sont pas. On évite l'API de GitHub : elle est limitée à
60 demandes par heure et par adresse IP, souvent partagée chez les hébergeurs.

Idée d'origine : l'updater d'Endstone-Quake, par AronPrd (ObiDev Studios).
"""
import hashlib
import os
import re
import threading
import urllib.request
from importlib.metadata import version
from pathlib import Path

REPO = "maitregogoyt/OmniWorlds"
PACKAGE = __package__
PLUGIN = PACKAGE[len("endstone_"):]
STABLE_RE = re.compile(r"(\d+\.\d+\.\d+) ([0-9a-f]{64})")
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


def numbers(text):
    return tuple(int(part) for part in text.split("."))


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
    stable = fetch(f"https://raw.githubusercontent.com/{REPO}/main/plugins/endstone-{PLUGIN}/STABLE", 15).decode()
    match = STABLE_RE.fullmatch(stable.strip())
    if match is None:
        return "Mise à jour impossible : version stable illisible"
    new, digest = match.groups()
    if numbers(new) <= numbers(current):
        return f"À jour (v{current})"

    name = f"{PACKAGE}-{new}-py3-none-any.whl"
    target = folder / name
    if target.exists():
        return f"La v{new} est déjà téléchargée : redémarre le serveur"

    data = fetch(f"https://github.com/{REPO}/releases/download/{PLUGIN}-v{new}/{name}", 60)
    if hashlib.sha256(data).hexdigest() != digest:
        return f"Le fichier de la v{new} est abîmé, il n'a pas été installé"

    temporary = folder / f"{name}.download"
    temporary.write_bytes(data)
    os.replace(temporary, target)
    keep_previous(data_folder / PREVIOUS, [old for old in folder.glob(f"{PACKAGE}-*.whl") if old != target])
    return f"v{new} téléchargée (v{current} actuellement) : redémarre le serveur"
