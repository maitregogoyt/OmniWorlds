import json
import math
import os
import re
from pathlib import Path

from endstone import Player

TILE = 64
AREA = 128
FILL_TILE = 32
NAME_RE = re.compile(r"^[a-z0-9_]{1,24}$")
MODES = {"trio": 3}
TEAMS = ("red", "blue", "green", "yellow", "cyan", "white", "pink", "gray")
TEAM_POINTS = ("spawn", "bed", "shop", "upgrade", "forge")
MAP_POINTS = ("diamond", "emerald")
PERMISSION = "bedwars.command.admin"

ARENA_PERMISSIONS = {PERMISSION: {"description": "BedWars arena administration", "default": "op"}}


def _command(description, usage):
    return {"description": description, "usages": [usage], "permissions": [PERMISSION]}


ARENA_COMMANDS = {
    "p1bedwars": _command("Set corner 1", "/p1bedwars"),
    "p2bedwars": _command("Set corner 2", "/p2bedwars"),
    "savearenabedwars": _command("Save the template", "/savearenabedwars <mode: str>"),
    "setbedwars": _command("Set a template point", "/setbedwars <mode: str> <point: str> [team: str]"),
    "clearbedwars": _command("Clear template points", "/clearbedwars <mode: str>"),
    "placearenabedwars": _command("Place an arena", "/placearenabedwars <mode: str> <name: str>"),
    "cutarenabedwars": _command("Remove an arena", "/cutarenabedwars <name: str>"),
    "listarenasbedwars": _command("List arenas", "/listarenasbedwars"),
    "clearshopsbedwars": _command("Remove leftover shop villagers", "/clearshopsbedwars"),
}


def _shift(point, delta):
    return [point[0] + delta[0], point[1] + delta[1], point[2] + delta[2]] + list(point[3:])


def _move_points(points, delta):
    return {
        "teams": {team: {k: _shift(v, delta) for k, v in data.items()} for team, data in points["teams"].items()},
        "diamond": [_shift(p, delta) for p in points["diamond"]],
        "emerald": [_shift(p, delta) for p in points["emerald"]],
    }


def _empty_points():
    return {"teams": {team: {} for team in TEAMS}, "diamond": [], "emerald": []}


class ArenaManager:
    def __init__(self, plugin, spacing=1000, base=(-200000, 0)):
        self.plugin = plugin
        self.dir = Path(plugin.data_folder)
        self.template_dir = self.dir / "template"
        self.template_dir.mkdir(parents=True, exist_ok=True)
        self.arenas_file = self.dir / "arenas.json"
        self.selection = {}
        self.can_remove = lambda name: True
        self.templates = {m: self._read(self.template_dir / f"{m}.json", None) for m in MODES}
        self.data = self._read(self.arenas_file, {"base": list(base), "spacing": spacing, "arenas": {}})
        for arena in self.data["arenas"].values():
            arena["ready"] = True
        for template in self.templates.values():
            if template:
                for team in TEAMS:
                    template["points"]["teams"].setdefault(team, {})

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

    def get(self, name):
        return self.data["arenas"].get(name)

    def complete(self, arena):
        return all(team in arena["points"]["teams"] for team in TEAMS)

    def all(self):
        return dict(self.data["arenas"])

    def save(self):
        self._write(self.arenas_file, self.data)

    def command(self, dimension, command, quiet=False):
        server = self.plugin.server
        if not server.dispatch_command(server.command_sender, f"execute in {dimension} run {command}") and not quiet:
            self.plugin.logger.warning(f"[bedwars] command failed: {command}")

    def later(self, ticks, fn):
        self.plugin.server.scheduler.run_task(self.plugin, fn, delay=ticks)

    @staticmethod
    def _tiles(size):
        for ox in range(0, size[0], TILE):
            for oy in range(0, size[1], TILE):
                for oz in range(0, size[2], TILE):
                    yield ox, oy, oz, min(TILE, size[0] - ox), min(TILE, size[1] - oy), min(TILE, size[2] - oz)

    @staticmethod
    def _sname(mode, i):
        return f"mystructure:bedwars_{mode}_{i}"

    def open_areas(self, prefix, origin, size, dimension):
        areas = []
        for sx in range(0, size[0], AREA):
            for sz in range(0, size[2], AREA):
                area = f"{prefix}_{sx}_{sz}"
                x1 = origin[0] + min(sx + AREA, size[0]) - 1
                z1 = origin[2] + min(sz + AREA, size[2]) - 1
                self.command(dimension, f"tickingarea add {origin[0] + sx} 0 {origin[2] + sz} {x1} 0 {z1} {area} true")
                areas.append(area)
        return areas

    def close_areas(self, areas, dimension):
        for area in areas:
            self.command(dimension, f"tickingarea remove {area}")

    def _load(self, mode, origin, size, dimension):
        for i, (ox, oy, oz, *_) in enumerate(self._tiles(size)):
            self.command(dimension, f"structure load {self._sname(mode, i)} {origin[0] + ox} {origin[1] + oy} {origin[2] + oz} 0_degrees none false")

    def remove_shops(self, arena=None):
        removed = 0
        for actor in list(self.plugin.server.level.actors):
            if "bedwars_shop" not in actor.scoreboard_tags:
                continue
            if arena is not None:
                loc, o, size = actor.location, arena["origin"], arena["size"]
                if not all(o[i] <= v < o[i] + size[i] for i, v in enumerate((loc.x, loc.y, loc.z))):
                    continue
            actor.remove()
            removed += 1
        return removed

    def restore(self, name, done=None):
        arena = self.get(name)
        if arena is None:
            return
        template = self.templates.get(arena["mode"])
        if not template or template["size"] != arena["size"]:
            self.plugin.logger.warning(f"[bedwars] Cannot restore '{name}': cut it and place it again.")
            return
        dimension = arena["dimension"]
        arena["ready"] = False
        areas = self.open_areas(f"bwreset_{name}", arena["origin"], arena["size"], dimension)

        def finish():
            self.remove_shops(arena)
            self.close_areas(areas, dimension)
            arena["ready"] = True
            arena["dirty"] = False
            self.save()
            if done:
                done()

        self.later(60, lambda: self._load(arena["mode"], arena["origin"], arena["size"], dimension))
        self.later(160, finish)

    def missing(self, mode):
        template = self.templates.get(mode)
        if not template:
            return ["template (/savearenabedwars trio)"]
        points = template["points"]
        missing = [f"{team} {point}" for team in TEAMS for point in TEAM_POINTS if point not in points["teams"][team]]
        missing += [f"{point} generator" for point in MAP_POINTS if not points[point]]
        size = template["size"]
        every = [p for data in points["teams"].values() for p in data.values()]
        every += points["diamond"] + points["emerald"]
        if any(not all(0 <= p[i] < size[i] for i in range(3)) for p in every):
            missing.append("some points are outside the p1/p2 box")
        return missing

    def handle(self, sender, name, args):
        action = name[: -len("bedwars")]
        if action in ("p1", "p2", "savearena", "set") and not isinstance(sender, Player):
            sender.send_message("Player-only command.")
            return True
        getattr(self, "_do_" + action)(sender, [a.lower() for a in args])
        return True

    @staticmethod
    def _block(player):
        loc = player.location
        return [math.floor(loc.x), math.floor(loc.y), math.floor(loc.z)]

    @staticmethod
    def _dimension(player):
        return str(player.location.dimension.name).lower().replace(" ", "_")

    def _mode(self, sender, args):
        mode = args[0] if args else ""
        if mode not in MODES:
            sender.send_message("Mode must be: trio")
            return None
        return mode

    def _do_p1(self, player, args):
        self.selection.setdefault(player.name, {})["p1"] = self._block(player)
        player.send_message(f"Point 1: {self._block(player)}")

    def _do_p2(self, player, args):
        self.selection.setdefault(player.name, {})["p2"] = self._block(player)
        player.send_message(f"Point 2: {self._block(player)}")

    def _do_savearena(self, player, args):
        mode = self._mode(player, args)
        if mode is None:
            return
        sel = self.selection.get(player.name, {})
        if "p1" not in sel or "p2" not in sel:
            player.send_message("Set /p1bedwars and /p2bedwars first.")
            return
        mn = [min(sel["p1"][i], sel["p2"][i]) for i in range(3)]
        size = [abs(sel["p1"][i] - sel["p2"][i]) + 1 for i in range(3)]
        dimension = self._dimension(player)
        areas = self.open_areas("bwsave", mn, size, dimension)

        def save():
            old = self.templates.get(mode)
            points = _empty_points()
            if old:
                points = _move_points(old["points"], [old["min"][i] - mn[i] for i in range(3)])
                for i, _ in enumerate(self._tiles(old["size"])):
                    self.command(dimension, f"structure delete {self._sname(mode, i)}")
            for i, (ox, oy, oz, tx, ty, tz) in enumerate(self._tiles(size)):
                x, y, z = mn[0] + ox, mn[1] + oy, mn[2] + oz
                self.command(dimension, f"structure save {self._sname(mode, i)} {x} {y} {z} {x + tx - 1} {y + ty - 1} {z + tz - 1} disk")
            self.templates[mode] = {"min": mn, "size": size, "points": points, "dimension": dimension}
            self._write(self.template_dir / f"{mode}.json", self.templates[mode])
            player.send_message(f"Template saved: {size[0]}x{size[1]}x{size[2]}")

        self.later(60, save)
        self.later(180, lambda: self.close_areas(areas, dimension))
        player.send_message("Saving the template...")

    def _do_set(self, player, args):
        mode = self._mode(player, args)
        if mode is None:
            return
        template = self.templates.get(mode)
        if not template:
            player.send_message("Save the template first.")
            return
        point = args[1] if len(args) > 1 else ""
        loc, mn = player.location, template["min"]
        rel = [round(loc.x - mn[0], 2), round(loc.y - mn[1], 2), round(loc.z - mn[2], 2), round(loc.yaw, 1)]
        if point in MAP_POINTS:
            template["points"][point].append(rel)
            player.send_message(f"{point} generator #{len(template['points'][point])} added.")
        elif point in TEAM_POINTS:
            team = args[2] if len(args) > 2 else ""
            if team not in TEAMS:
                player.send_message(f"Team must be one of: {', '.join(TEAMS)}")
                return
            template["points"]["teams"][team][point] = rel
            player.send_message(f"{team} {point} saved.")
        else:
            player.send_message("Point must be spawn, bed, shop, upgrade, forge, diamond or emerald.")
            return
        self._write(self.template_dir / f"{mode}.json", template)

    def _do_clear(self, sender, args):
        mode = self._mode(sender, args)
        if mode is None or not self.templates.get(mode):
            return
        self.templates[mode]["points"] = _empty_points()
        self._write(self.template_dir / f"{mode}.json", self.templates[mode])
        sender.send_message("Template points cleared.")

    def _do_listarenas(self, sender, args):
        for mode in MODES:
            missing = self.missing(mode)
            sender.send_message(f"Template {mode}: {'OK' if not missing else 'missing ' + ', '.join(missing)}")
        for name, arena in self.data["arenas"].items():
            sender.send_message(f"- {name} ({arena['mode']}): origin {arena['origin']}")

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
        name = args[1] if len(args) > 1 else ""
        if not NAME_RE.match(name) or name in self.data["arenas"]:
            sender.send_message("Invalid or already used name (a-z, 0-9, _).")
            return
        missing = self.missing(mode)
        if missing:
            sender.send_message(f"Template incomplete: {', '.join(missing)}")
            return
        template = self.templates[mode]
        size = template["size"]
        dimension = template["dimension"]
        if isinstance(sender, Player):
            origin = self._block(sender)
            dimension = self._dimension(sender)
        else:
            bx, bz = self.data["base"]
            slot = 0
            while self._overlaps([bx + slot * self.data["spacing"], template["min"][1], bz], size, dimension):
                slot += 1
            origin = [bx + slot * self.data["spacing"], template["min"][1], bz]
        if self._overlaps(origin, size, dimension):
            sender.send_message("This would overlap another arena.")
            return
        arena = {"mode": mode, "origin": origin, "size": size, "dimension": dimension,
                 "points": _move_points(template["points"], origin), "ready": False, "dirty": False}
        self.data["arenas"][name] = arena
        self.save()
        sender.send_message(f"Placing '{name}'...")
        player_name = sender.name if isinstance(sender, Player) else None

        def ready():
            server = self.plugin.server
            target = server.get_player(player_name) if player_name else server.command_sender
            if target is not None:
                target.send_message(f"Arena '{name}' ready.")

        self.restore(name, ready)

    def _do_cutarena(self, sender, args):
        name = args[0] if args else ""
        arena = self.get(name)
        if arena is None:
            sender.send_message("Unknown arena.")
            return
        if not arena.get("ready") or not self.can_remove(name):
            sender.send_message("This arena is busy.")
            return
        del self.data["arenas"][name]
        self.save()
        o, s, dimension = arena["origin"], arena["size"], arena["dimension"]
        areas = self.open_areas(f"bwcut_{name}", o, s, dimension)

        def clear():
            for x in range(0, s[0], FILL_TILE):
                for y in range(0, s[1], FILL_TILE):
                    for z in range(0, s[2], FILL_TILE):
                        a = [o[0] + x, o[1] + y, o[2] + z]
                        b = [o[i] + min(v + FILL_TILE, s[i]) - 1 for i, v in enumerate((x, y, z))]
                        self.command(dimension, f"fill {a[0]} {a[1]} {a[2]} {b[0]} {b[1]} {b[2]} air")

        self.later(60, clear)
        self.later(200, lambda: self.close_areas(areas, dimension))
        sender.send_message(f"Arena '{name}' removed.")
