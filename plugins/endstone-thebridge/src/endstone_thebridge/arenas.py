import json
import math
import os
import re
from pathlib import Path

from endstone import Player

TILE = 64
FILL_TILE = 32
NAME_RE = re.compile(r"^[a-z0-9_]{1,24}$")
MODES = {"duel": 1, "duo": 2, "trio": 3}  # joueurs par équipe
TEAMS = ("red", "blue")


def make_arena_commands(game):
    g = game.lower()
    perm = f"{g}.command.admin"
    specs = {
        "p1": ("set corner 1", ""),
        "p2": ("set corner 2", ""),
        "savearena": ("save the template of a mode", " <mode: str>"),
        "addspawn": ("add a team spawn", " <mode: str> <team: str>"),
        "setgoal": ("set a team goal hole from p1/p2", " <mode: str> <team: str>"),
        "clearspawns": ("clear the spawns of a mode", " <mode: str>"),
        "placearena": ("place an arena", " <mode: str> <name: str>"),
        "cutarena": ("remove an arena", " <name: str>"),
        "listarenas": ("list arenas", ""),
    }
    commands = {
        f"{action}{g}": {
            "description": f"{game}: {text}",
            "usages": [f"/{action}{g}{args}"],
            "permissions": [perm],
        }
        for action, (text, args) in specs.items()
    }
    permissions = {perm: {"description": f"{game} arena administration", "default": "op"}}
    return commands, permissions


class ArenaManager:
    def __init__(self, plugin, game, spacing=1000, base=(-100000, 0)):
        self.plugin = plugin
        self.game = game.lower()
        self.dir = Path(plugin.data_folder)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.template_dir = self.dir / "template"
        self.arenas_file = self.dir / "arenas.json"
        self.template_dir.mkdir(parents=True, exist_ok=True)
        self.selection = {}
        self.on_arena_added = []
        self.on_arena_removed = []
        self.can_remove = None
        self.templates = {m: self._read(self.template_dir / f"{m}.json", None) for m in MODES}
        self.data = self._read(self.arenas_file, {"base": list(base), "spacing": spacing, "arenas": {}})
        for a in self.data["arenas"].values():
            a["ready"] = True

    def arenas(self):
        return {n: a for n, a in self.data["arenas"].items() if a.get("ready")}

    @staticmethod
    def _read(path, default):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return default

    @staticmethod
    def _write(path, data):
        tmp = str(path) + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        os.replace(tmp, path)

    def _save_arenas(self):
        self._write(self.arenas_file, self.data)

    def _save_template(self, mode):
        self._write(self.template_dir / f"{mode}.json", self.templates[mode])

    def _cmd(self, command):
        server = self.plugin.server
        ok = server.dispatch_command(server.command_sender, command)
        if not ok:
            self.plugin.logger.warning(f"[{self.game}] command failed: {command}")
        return ok

    def _dim(self, player):
        try:
            return str(player.location.dimension.name).lower()
        except Exception:
            return "overworld"

    def _dim_cmd(self, dimension, command):
        return self._cmd(f"execute in {dimension} run {command}")

    def _later(self, ticks, fn):
        self.plugin.server.scheduler.run_task(self.plugin, fn, delay=ticks)

    def _tiles(self, size):
        for ox in range(0, size[0], TILE):
            for oy in range(0, size[1], TILE):
                for oz in range(0, size[2], TILE):
                    yield (ox, oy, oz,
                           min(TILE, size[0] - ox), min(TILE, size[1] - oy), min(TILE, size[2] - oz))

    def _sname(self, mode, i):
        return f"mystructure:{self.game}_{mode}_{i}"

    def _area(self, name, x0, z0, x1, z1, dimension="overworld"):
        self._dim_cmd(dimension, f"tickingarea add {x0} 0 {z0} {x1} 0 {z1} {name} true")

    def open_areas(self, prefix, origin, size, dimension):
        areas = []
        for sx in range(0, size[0], 128):
            w = min(128, size[0] - sx)
            area = f"{prefix}_{sx}"
            self._area(area, origin[0] + sx, origin[2], origin[0] + sx + w - 1, origin[2] + size[2] - 1, dimension)
            areas.append(area)
        return areas

    def close_areas(self, areas, dimension):
        for area in areas:
            self._dim_cmd(dimension, f"tickingarea remove {area}")

    def _load_structures(self, mode, origin, size, dimension):
        for i, (ox, oy, oz, *_r) in enumerate(self._tiles(size)):
            self._dim_cmd(dimension, f"structure load {self._sname(mode, i)} {origin[0] + ox} {origin[1] + oy} {origin[2] + oz}")

    def reload(self, name):
        """Recolle le modèle sur une arène (utilisé après un crash)."""
        arena = self.data["arenas"].get(name)
        if arena is None:
            return
        template = self.templates.get(arena["mode"])
        if not template or template["size"] != arena["size"]:
            self.plugin.logger.warning(f"[{self.game}] Cannot restore '{name}': template changed. Cut and place it again.")
            return
        dimension = arena["dimension"]
        areas = self.open_areas(f"{self.game}_{name}_reload", arena["origin"], arena["size"], dimension)
        arena["ready"] = False

        def load():
            self._load_structures(arena["mode"], arena["origin"], arena["size"], dimension)

        def finish():
            self.close_areas(areas, dimension)
            arena["ready"] = True

        self._later(60, load)
        self._later(160, finish)

    def handle(self, sender, command, args):
        action = command.name[: -len(self.game)]
        player = sender if isinstance(sender, Player) else None
        if action in ("p1", "p2", "addspawn", "setgoal", "savearena") and player is None:
            sender.send_message("Player-only command.")
            return True
        fn = getattr(self, "_do_" + action, None)
        if fn is None:
            return False
        fn(sender, args)
        return True

    @staticmethod
    def _block(player):
        loc = player.location
        return (math.floor(loc.x), math.floor(loc.y), math.floor(loc.z))

    def _do_p1(self, player, args):
        self.selection.setdefault(player.name, {})["p1"] = self._block(player)
        player.send_message(f"Point 1: {self._block(player)}")

    def _do_p2(self, player, args):
        self.selection.setdefault(player.name, {})["p2"] = self._block(player)
        player.send_message(f"Point 2: {self._block(player)}")

    def _mode(self, sender, args):
        mode = args[0].lower() if args else ""
        if mode not in MODES:
            sender.send_message("Mode must be duel, duo or trio.")
            return None
        return mode

    def _missing(self, mode):
        template = self.templates.get(mode)
        if not template:
            return ["template (/savearena)"]
        missing = []
        for team in TEAMS:
            have = len(template["spawns"][team])
            if have != MODES[mode]:
                missing.append(f"{team} spawns {have}/{MODES[mode]}")
            if team not in template["goals"]:
                missing.append(f"{team} goal")
        return missing

    def _do_savearena(self, player, args):
        mode = self._mode(player, args)
        if mode is None:
            return
        sel = self.selection.get(player.name, {})
        if "p1" not in sel or "p2" not in sel:
            player.send_message(f"Set /p1{self.game} and /p2{self.game} first.")
            return
        a, b = sel["p1"], sel["p2"]
        mn = [min(a[i], b[i]) for i in range(3)]
        size = [abs(a[i] - b[i]) + 1 for i in range(3)]
        dimension = self._dim(player)
        areas = self.open_areas(f"{self.game}_save", mn, size, dimension)

        def save():
            spawns = {team: [] for team in TEAMS}
            goals = {}
            old = self.templates.get(mode)
            if old:
                # Les spawns et les trous restent au même endroit dans le monde.
                d = [old["min"][i] - mn[i] for i in range(3)]
                for team in TEAMS:
                    spawns[team] = [[s[0] + d[0], s[1] + d[1], s[2] + d[2], s[3]] for s in old["spawns"][team]]
                goals = {t: [[c[i] + d[i] for i in range(3)] for c in box] for t, box in old["goals"].items()}
                for i, _ in enumerate(self._tiles(old["size"])):
                    self._dim_cmd(dimension, f"structure delete {self._sname(mode, i)}")
            for i, (ox, oy, oz, tx, ty, tz) in enumerate(self._tiles(size)):
                x, y, z = mn[0] + ox, mn[1] + oy, mn[2] + oz
                self._dim_cmd(dimension, f"structure save {self._sname(mode, i)} {x} {y} {z} {x + tx - 1} {y + ty - 1} {z + tz - 1} disk")
            self.templates[mode] = {"min": mn, "size": size, "spawns": spawns, "goals": goals, "dimension": dimension}
            self._save_template(mode)
            player.send_message(f"Template '{mode}' saved: {size[0]}x{size[1]}x{size[2]}.")

        self._later(60, save)
        self._later(180, lambda: self.close_areas(areas, dimension))
        player.send_message("Saving the template...")

    def _team_template(self, player, args):
        mode = self._mode(player, args)
        if mode is None:
            return None
        team = args[1].lower() if len(args) > 1 else ""
        if team not in TEAMS:
            player.send_message("Team must be red or blue.")
            return None
        if not self.templates.get(mode):
            player.send_message(f"Save the template with /savearena{self.game} {mode} first.")
            return None
        return mode, team, self.templates[mode]

    def _do_addspawn(self, player, args):
        found = self._team_template(player, args)
        if found is None:
            return
        mode, team, template = found
        if len(template["spawns"][team]) >= MODES[mode]:
            player.send_message(f"All {team} spawns are set. Use /clearspawns{self.game} {mode} to redo them.")
            return
        loc, mn = player.location, template["min"]
        rel = [round(loc.x - mn[0], 2), round(loc.y - mn[1], 2), round(loc.z - mn[2], 2), round(loc.yaw, 1)]
        template["spawns"][team].append(rel)
        self._save_template(mode)
        player.send_message(f"{team} spawn {len(template['spawns'][team])}/{MODES[mode]} added.")

    def _do_setgoal(self, player, args):
        found = self._team_template(player, args)
        if found is None:
            return
        mode, team, template = found
        sel = self.selection.get(player.name, {})
        if "p1" not in sel or "p2" not in sel:
            player.send_message(f"Set /p1{self.game} and /p2{self.game} on the hole first.")
            return
        a, b, mn = sel["p1"], sel["p2"], template["min"]
        template["goals"][team] = [
            [min(a[i], b[i]) - mn[i] for i in range(3)],
            [max(a[i], b[i]) - mn[i] for i in range(3)],
        ]
        self._save_template(mode)
        player.send_message(f"{team} goal saved for {mode}.")

    def _do_clearspawns(self, sender, args):
        mode = self._mode(sender, args)
        if mode is None or not self.templates.get(mode):
            return
        self.templates[mode]["spawns"] = {team: [] for team in TEAMS}
        self._save_template(mode)
        sender.send_message(f"Spawns cleared for {mode}.")

    def _do_listarenas(self, sender, args):
        for mode in MODES:
            missing = self._missing(mode)
            sender.send_message(f"Template {mode}: {'OK' if not missing else 'missing ' + ', '.join(missing)}")
        for n, a in self.data["arenas"].items():
            sender.send_message(f"- {n} ({a['mode']}): origin {a['origin']}")

    def _overlaps(self, origin, size, dimension):
        for other in self.data["arenas"].values():
            if other["dimension"] != dimension:
                continue
            o, s = other["origin"], other["size"]
            if all(origin[i] < o[i] + s[i] and o[i] < origin[i] + size[i] for i in range(3)):
                return True
        return False

    def _do_placearena(self, sender, args):
        mode = self._mode(sender, args)
        if mode is None:
            return
        name = args[1].lower() if len(args) > 1 else ""
        if not NAME_RE.match(name):
            sender.send_message("Invalid name (a-z, 0-9, _).")
            return
        if name in self.data["arenas"]:
            sender.send_message("That name already exists.")
            return
        missing = self._missing(mode)
        if missing:
            sender.send_message(f"Template '{mode}' incomplete: {', '.join(missing)}.")
            return
        template = self.templates[mode]
        size, mn = template["size"], template["min"]
        spacing = self.data["spacing"]
        if size[0] + 32 > spacing:
            sender.send_message("Template is too wide for the configured spacing.")
            return
        dimension = template.get("dimension", "overworld")
        if isinstance(sender, Player):
            # La position du joueur devient le coin minimum (X, Y, Z) de l'arène.
            origin = list(self._block(sender))
            dimension = self._dim(sender)
        else:
            bx, bz = self.data["base"]
            slot = 0
            while self._overlaps([bx + slot * spacing, mn[1], bz], size, dimension):
                slot += 1
            origin = [bx + slot * spacing, mn[1], bz]
        if self._overlaps(origin, size, dimension):
            sender.send_message("This would overlap another arena.")
            return
        spawns = {
            team: [[origin[0] + s[0], origin[1] + s[1], origin[2] + s[2], s[3]] for s in template["spawns"][team]]
            for team in TEAMS
        }
        goals = {t: [[origin[i] + c[i] for i in range(3)] for c in box] for t, box in template["goals"].items()}
        arena = {"mode": mode, "origin": origin, "size": size, "spawns": spawns, "goals": goals,
                 "dimension": dimension, "ready": False}
        self.data["arenas"][name] = arena
        self._save_arenas()
        areas = self.open_areas(f"{self.game}_{name}", origin, size, dimension)

        def load():
            self._load_structures(mode, origin, size, dimension)

        def finish():
            self.close_areas(areas, dimension)
            arena["ready"] = True
            for cb in self.on_arena_added:
                cb(name, arena)
            sender.send_message(f"Arena '{name}' ready.")

        self._later(60, load)
        self._later(160, finish)
        sender.send_message(f"Placing '{name}'...")

    def _do_cutarena(self, sender, args):
        name = args[0].lower() if args else ""
        arena = self.data["arenas"].get(name)
        if arena is None:
            sender.send_message("Unknown arena.")
            return
        if self.can_remove and not self.can_remove(name):
            sender.send_message("A match is running in this arena.")
            return
        for cb in self.on_arena_removed:
            cb(name, arena)
        del self.data["arenas"][name]
        self._save_arenas()
        o, s = arena["origin"], arena["size"]
        dimension = arena.get("dimension", "overworld")
        areas = []
        for sx in range(0, s[0], 128):
            w = min(128, s[0] - sx)
            area = f"{self.game}_{name}_cut_{sx}"
            self._area(area, o[0] + sx, o[2], o[0] + sx + w - 1, o[2] + s[2] - 1, dimension)
            areas.append(area)

        def clear():
            for x in range(0, s[0], FILL_TILE):
                for y in range(0, s[1], FILL_TILE):
                    for z in range(0, s[2], FILL_TILE):
                        x1, y1, z1 = o[0] + x, o[1] + y, o[2] + z
                        x2 = o[0] + min(x + FILL_TILE, s[0]) - 1
                        y2 = o[1] + min(y + FILL_TILE, s[1]) - 1
                        z2 = o[2] + min(z + FILL_TILE, s[2]) - 1
                        self._dim_cmd(dimension, f"fill {x1} {y1} {z1} {x2} {y2} {z2} air")

        def cleanup():
            for area in areas:
                self._dim_cmd(dimension, f"tickingarea remove {area}")

        self._later(60, clear)
        self._later(200, cleanup)
        sender.send_message(f"Arena '{name}' removed.")