import math
import random

from .blocks import AIR, cell

COLORS = ("red", "orange", "yellow", "lime", "light_blue", "purple", "magenta")
PERIOD = 60
LIFETIME = 25
HEAL = 6


class MagicWool:
    def __init__(self, plugin):
        self.plugin = plugin
        self.arrows = {}

    def second(self, match):
        points = match.arena["points"]["magic"]
        if not points:
            return
        if match.magic is not None:
            match.magic_left -= 1
            if match.magic_left <= 0:
                self.vanish(match)
                self.plugin.broadcast(match, "§7La laine magique a disparu.")
        elif match.elapsed % PERIOD == 0:
            self.appear(match, random.choice(points))

    def appear(self, match, point):
        spot = cell(point[:3])
        block = self.plugin.dimension(match.arena["dimension"]).get_block_at(*spot)
        if block.type != AIR:
            return
        match.magic = spot
        match.magic_left = LIFETIME
        self.paint(match, 0)
        self.plugin.broadcast(match, "§d§lLaine magique ! §r§7Touche-la avec une flèche pour un bonus d'équipe.")
        for player, _ in self.plugin.online(match):
            self.plugin.sound(player, "beacon.activate", 1.3)

    def paint(self, match, step):
        block = self.plugin.dimension(match.arena["dimension"]).get_block_at(*match.magic)
        block.set_type(f"minecraft:{COLORS[step % len(COLORS)]}_wool", False)

    def vanish(self, match):
        if match.magic is None:
            return
        block = self.plugin.dimension(match.arena["dimension"]).get_block_at(*match.magic)
        if block.type.endswith("_wool"):
            block.set_type(AIR, False)
        match.magic = None

    def track(self, arrow):
        loc = arrow.location
        nearest, best = None, 3.0
        for match in self.plugin.matches.values():
            if match.magic is None:
                continue
            for player, state in self.plugin.online(match):
                eye = player.location
                distance = math.dist((loc.x, loc.y, loc.z), (eye.x, eye.y + 1.5, eye.z))
                if state.alive and distance < best:
                    nearest, best = (match, player.name), distance
        if nearest is not None:
            self.arrows[arrow.id] = nearest

    def tick(self, step):
        for match in list(self.plugin.matches.values()):
            if match.magic is None or match.ended:
                continue
            block = self.plugin.dimension(match.arena["dimension"]).get_block_at(*match.magic)
            if not block.type.endswith("_wool"):
                match.magic = None
                self.plugin.broadcast(match, "§7La laine magique a été détruite.")
                continue
            if step % 8 == 0:
                self.paint(match, step // 8)
                x, y, z = match.magic
                self.plugin.show(match, "minecraft:endrod", (x + 0.5 + random.uniform(-0.9, 0.9), y + random.uniform(0, 1.2), z + 0.5 + random.uniform(-0.9, 0.9)))
        if not self.arrows:
            return
        actors = self.plugin.actors()
        for key, (match, name) in list(self.arrows.items()):
            arrow = actors.get(key)
            if match.magic is None or arrow is None:
                self.arrows.pop(key, None)
                continue
            loc = arrow.location
            center = [v + 0.5 for v in match.magic]
            if max(abs(loc.x - center[0]), abs(loc.y - center[1]), abs(loc.z - center[2])) < 0.85:
                self.arrows.pop(key, None)
                arrow.remove()
                self.claim(match, name)

    def claim(self, match, name):
        state = match.players.get(name)
        if match.magic is None or state is None or not state.alive or match.ended:
            return
        center = [v + 0.5 for v in match.magic]
        self.vanish(match)
        self.plugin.show(match, "minecraft:totem_particle", center)
        self.plugin.sound_at(match, center, "random.levelup", 1.2)
        bonus, apply = random.choice((
            ("§bMoutons bonus", self.give_sheep),
            ("§aSoin", self.heal),
            ("§eVitesse", lambda m, p, s: self.plugin.effect(m, p.name, "speed", 15, 1)),
            ("§9Résistance", lambda m, p, s: self.plugin.effect(m, p.name, "resistance", 15, 0)),
        ))
        self.plugin.broadcast(match, f"§f{name} §7a touché la laine magique : {bonus} §7pour l'équipe {self.plugin.team_name(state.team)}")
        for player, other in list(self.plugin.online(match)):
            if other.alive and not player.is_dead and other.team == state.team:
                apply(match, player, other)
                player.send_title("", bonus, 0, 30, 10)

    def give_sheep(self, match, player, state):
        self.plugin.give_sheep(player, state)

    @staticmethod
    def heal(match, player, state):
        player.health = min(player.max_health, player.health + HEAL)
