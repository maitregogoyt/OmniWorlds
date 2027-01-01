import math
import random
import time
from dataclasses import dataclass, field

from endstone.inventory import ItemStack, ItemType
from endstone.level import Location
from endstone.util import Vector

from .arenas import SHEEP_TAG
from .blocks import AIR, UNBREAKABLE, cell, disc, solid, sphere

THROW_COOLDOWN = 1.0
ARC_SPEED = 1.35
ARC_LIFT = 0.22
STRAIGHT_SPEED = 1.6
GRAVITY = 0.045
MAX_FALL = 1.8
MAX_AGE = 240
STEP = 0.4
HALF_WIDTH = 0.4
FRIENDLY_DAMAGE = 0.5
PUSH_HORIZONTAL = 1.5
PUSH_VERTICAL = 0.85
HIDE_DEPTH = 1.24
HEAD_ANIMATION = "animation.enderman.scary_face_v1.0"
HEAD_PERIOD = 20
IMPACT = ("boom", "builder", "thief")

BOOM = {"radius": 3.2, "damage": 9}
GIANT = {"radius": 6.5, "damage": 16}
CLUSTER = {"radius": 2.3, "damage": 6}
SMALL = {"radius": 1.9, "damage": 4}
MINE = {"radius": 2.6, "damage": 7}

BLIND_RADIUS = 5.0
BLIND_TICKS = 200
HEAL_RADIUS = 5.0
HEAL_TICKS = 240
HEAL_PERIOD = 20
HEAL_AMOUNT = 1
MINE_TICKS = 2400
MINE_REACH = 1.1
STEAL_RADIUS = 3.0
PLATFORM_RADIUS = 3
LOVE_RADIUS = 9.0
LOVE_PULSES = 3
LOVE_PERIOD = 14
LOVE_DAMAGE = 1


@dataclass(frozen=True)
class Kind:
    key: str
    name: str
    lore: str
    entities: tuple
    items: tuple
    wool: str
    weight: int
    fuse: int
    trail: str

    @property
    def color(self):
        return self.name[:2]


def _kind(key, name, lore, wool, weight, fuse, trail, *aliases):
    names = (key, *aliases)
    return Kind(
        key, name, lore,
        tuple(f"omniworlds:{n}_sheep" for n in names) + ("minecraft:sheep",),
        tuple(f"omniworlds:{n}_sheep_item" for n in names) + (f"minecraft:{wool}_wool",),
        wool, weight, fuse, trail,
    )


KINDS = {k.key: k for k in (
    _kind("boom", "§cBoomSheep", "Explose à l'impact", "red", 30, 0, "minecraft:basic_flame_particle"),
    _kind("blinder", "§8BlinderSheep", "Crée une zone d'aveuglement", "gray", 14, 15, "minecraft:basic_smoke_particle"),
    _kind("thief", "§6ThiefSheep", "Vole la zone et la ramène chez toi", "brown", 10, 0, "minecraft:endrod"),
    _kind("builder", "§eBuilderSheep", "Déploie une plateforme", "yellow", 14, 0, "minecraft:villager_happy"),
    _kind("cura", "§aCuraSheep", "Soigne ton équipe autour de lui", "lime", 11, 10, "minecraft:villager_happy"),
    _kind("big_bomb", "§4BigBombSheep", "Une énorme explosion", "black", 5, 100, "minecraft:basic_smoke_particle"),
    _kind("multi", "§7MultiSheep", "Projette deux autres petites bombes", "light_gray", 10, 20, "minecraft:basic_flame_particle"),
    _kind("hiding", "§5HidingSheep", "Se cache dans le sol et piège les joueurs", "purple", 8, 25, "minecraft:endrod"),
    _kind("rose", "§dLoveSheep", "Attire les joueurs autour de lui", "pink", 8, 20, "minecraft:heart_particle", "love"),
)}


@dataclass(eq=False)
class Sheep:
    match: object
    kind: Kind
    owner: str
    team: str
    origin: tuple
    position: list
    velocity: list
    gravity: float
    yaw: float
    tag: str
    actor_id: int = 0
    small: bool = False
    age: int = 0
    timer: int = 0
    flying: bool = True
    landed: bool = False
    active: bool = False
    triggered: bool = False
    sink: float = 0.0
    label: str = ""
    spot: tuple = (0, 0, 0)
    inside: set = field(default_factory=set)


class Flock:
    def __init__(self, plugin):
        self.plugin = plugin
        self.flock = []
        self.pushes = {}
        self.cooldowns = {}
        self.item_ids = {}
        self.missing = set()
        self.counter = 0

    def item_id(self, kind):
        if kind.key not in self.item_ids:
            self.item_ids[kind.key] = next((i for i in kind.items if self.exists(i)), kind.items[-1])
            if self.item_ids[kind.key] == kind.items[-1]:
                self.plugin.logger.warning(f"Item {kind.items[0]} not found, using {kind.items[-1]}")
        return self.item_ids[kind.key]

    @staticmethod
    def exists(item_type):
        try:
            return ItemType.get(item_type) is not None
        except Exception:
            return False

    def item(self, kind, amount=1):
        item = ItemStack(self.item_id(kind), amount)
        meta = item.item_meta
        meta.display_name = f"§l{kind.name}"
        meta.lore = [f"§7{kind.lore}", "§eClic droit §7: en cloche", "§eClic gauche §7: tir tendu"]
        item.set_item_meta(meta)
        return item

    def kind_of(self, item_type):
        return next((k for k in KINDS.values() if item_type in k.items), None)

    def pick(self, previous=None):
        kinds = [k for k in KINDS.values() if k.key != previous]
        return random.choices(kinds, weights=[k.weight for k in kinds])[0]

    def ready(self, player):
        now = time.monotonic()
        last = self.cooldowns.get(player.name, -THROW_COOLDOWN)
        if now - last < THROW_COOLDOWN:
            if now - last > 0.3:
                player.send_popup("§cAttends un instant...")
            return False
        self.cooldowns[player.name] = now
        return True

    def throw(self, player, state, kind, straight):
        if not self.ready(player):
            return False
        loc = player.location
        yaw, pitch = math.radians(loc.yaw), math.radians(loc.pitch)
        aim = (-math.sin(yaw) * math.cos(pitch), -math.sin(pitch), math.cos(yaw) * math.cos(pitch))
        speed = STRAIGHT_SPEED if straight else ARC_SPEED
        velocity = [v * speed for v in aim]
        if not straight:
            velocity[1] += ARC_LIFT
        dimension = self.plugin.dimension(state.match.arena["dimension"])
        position = [loc.x + aim[0], loc.y + 0.9, loc.z + aim[2]]
        if self.contact(dimension, position) is not None:
            position = [loc.x, loc.y + 0.2, loc.z]
        sheep = self.launch(state.match, kind, player.name, state.team, position, velocity, 0.0 if straight else GRAVITY, loc.yaw, False, cell((loc.x, loc.y, loc.z)))
        if sheep is None:
            return False
        self.plugin.sound_at(state.match, position, "mob.sheep.say", random.uniform(0.9, 1.2))
        self.plugin.sound_at(state.match, position, "random.bow", 0.7)
        return True

    def launch(self, match, kind, owner, team, position, velocity, gravity, yaw, small, origin):
        self.counter += 1
        tag = f"sw_sheep_{self.counter}"
        dimension = self.plugin.dimension(match.arena["dimension"])
        actor = None
        for entity in kind.entities:
            try:
                actor = dimension.spawn_actor(Location(dimension, *position, yaw=yaw), entity)
            except Exception:
                actor = None
            if actor is not None:
                if entity == kind.entities[-1] and kind.key not in self.missing:
                    self.missing.add(kind.key)
                    self.plugin.logger.warning(f"Entity {kind.entities[0]} not found, using {entity}")
                break
        if actor is None:
            self.plugin.logger.warning(f"Could not spawn {kind.entities[0]}")
            return None
        actor.add_scoreboard_tag(SHEEP_TAG)
        actor.add_scoreboard_tag(tag)
        sheep = Sheep(match, kind, owner, team, origin, list(position), list(velocity), gravity, yaw, tag, actor.id, small)
        self.rename(sheep, kind.name, actor)
        self.flock.append(sheep)
        return sheep

    def rename(self, sheep, label, actor=None):
        if label == sheep.label:
            return
        sheep.label = label
        actor = actor or self.plugin.actor(sheep.actor_id)
        if actor is None:
            return
        try:
            actor.name_tag = label
            actor.is_name_tag_visible = bool(label)
            actor.is_name_tag_always_visible = bool(label)
        except Exception:
            pass

    def tick(self):
        actors = self.plugin.actors(s.actor_id for s in self.flock)
        for sheep in list(self.flock):
            if sheep not in self.flock:
                continue
            if sheep.match.ended:
                self.remove(sheep)
                continue
            actor = actors.get(sheep.actor_id)
            if actor is None:
                self.plugin.logger.warning(f"{sheep.kind.key} sheep entity disappeared")
                self.remove(sheep)
                continue
            try:
                self.advance(sheep, actor)
            except Exception as error:
                self.plugin.logger.warning(f"{sheep.kind.key} sheep failed: {error!r}")
                self.remove(sheep)

    def advance(self, sheep, actor):
        dimension = self.plugin.dimension(sheep.match.arena["dimension"])
        sheep.age += 1
        if sheep.flying:
            self.fly(sheep, dimension)
        else:
            self.stand(sheep, dimension)
        if sheep in self.flock:
            x, y, z = sheep.position
            actor.teleport(Location(dimension, x, y - sheep.sink, z, yaw=sheep.yaw))

    @staticmethod
    def contact(dimension, position):
        x, y, z = position
        for height in (0.2, 1.0):
            spot = cell((x, y + height, z))
            if solid(dimension.get_block_at(*spot).type):
                return spot
        return None

    def fly(self, sheep, dimension):
        match, position, velocity = sheep.match, sheep.position, sheep.velocity
        impact = sheep.kind.key in IMPACT
        enemies = [p.location for p, s in self.plugin.online(match) if s.alive and s.team != sheep.team]
        velocity[1] = max(velocity[1] - sheep.gravity, -MAX_FALL)
        steps = max(1, math.ceil(max(abs(v) for v in velocity) / STEP))
        for _ in range(steps):
            for axis in (0, 2):
                delta = velocity[axis] / steps
                if delta == 0:
                    continue
                probe = list(position)
                probe[axis] += delta + math.copysign(HALF_WIDTH, delta)
                spot = self.contact(dimension, probe)
                if spot is not None:
                    if impact:
                        self.burst(sheep, spot)
                        return
                    self.stall(sheep)
                    break
                position[axis] += delta
            delta = velocity[1] / steps
            below = cell((position[0], position[1] + delta, position[2]))
            if delta <= 0 and solid(dimension.get_block_at(*below).type):
                position[1] = below[1] + 1.0
                if impact:
                    self.burst(sheep, below)
                else:
                    self.land(sheep)
                return
            top = cell((position[0], position[1] + delta + 1.2, position[2]))
            if delta > 0 and solid(dimension.get_block_at(*top).type):
                if impact:
                    self.burst(sheep, top)
                    return
                velocity[1] = 0.0
                sheep.gravity = GRAVITY
            else:
                position[1] += delta
            if self.touches(position, enemies):
                if impact:
                    self.burst(sheep, cell((position[0], position[1] - 0.5, position[2])))
                    return
                self.stall(sheep)
        if self.lost(sheep):
            self.remove(sheep)
            return
        if sheep.age % 2 == 0:
            self.plugin.show(match, sheep.kind.trail, (position[0], position[1] + 0.5, position[2]))

    @staticmethod
    def stall(sheep):
        sheep.velocity[0] = 0.0
        sheep.velocity[2] = 0.0
        sheep.gravity = GRAVITY

    def lost(self, sheep):
        o, s = sheep.match.arena["origin"], sheep.match.arena["size"]
        x, y, z = sheep.position
        inside = o[0] <= x < o[0] + s[0] and o[2] <= z < o[2] + s[2] and y >= o[1]
        return not inside or sheep.age > MAX_AGE and not sheep.landed

    @staticmethod
    def touches(position, enemies):
        x, y, z = position
        return any(math.hypot(loc.x - x, loc.z - z) < 0.9 and -1.2 < loc.y - y < 1.3 for loc in enemies)

    def burst(self, sheep, spot):
        sheep.landed = True
        sheep.spot = spot
        if sheep.kind.key != "boom":
            self.plugin.show(sheep.match, "minecraft:huge_explosion_emitter", sheep.position)
            self.plugin.sound_at(sheep.match, sheep.position, "random.explode", 1.5)
        getattr(self, "do_" + sheep.kind.key)(sheep)

    def land(self, sheep):
        sheep.flying = False
        sheep.velocity[:] = [0.0, 0.0, 0.0]
        if not sheep.landed:
            sheep.landed = True
            sheep.timer = 6 if sheep.small else sheep.kind.fuse
            self.plugin.sound_at(sheep.match, sheep.position, "random.fuse" if sheep.kind.key in ("big_bomb", "multi") else "mob.sheep.say")
        if sheep.kind.key == "hiding":
            sheep.sink = self.plugin.arenas.data.get("hide_depth", HIDE_DEPTH)
            self.rename(sheep, "")
            self.raise_head(sheep)
            self.plugin.sound_at(sheep.match, sheep.position, "dig.grass", 0.6)

    def stand(self, sheep, dimension):
        x, y, z = sheep.position
        if not sheep.triggered and not solid(dimension.get_block_at(*cell((x, y - 0.5, z))).type):
            sheep.flying = True
            sheep.gravity = GRAVITY
            sheep.sink = 0.0
            return
        sheep.timer -= 1
        if sheep.kind.key == "hiding" and sheep.timer % HEAD_PERIOD == 0:
            self.raise_head(sheep)
        if sheep.triggered:
            self.explode(sheep, **MINE)
        elif sheep.active:
            getattr(self, "keep_" + sheep.kind.key)(sheep)
        elif sheep.timer <= 0:
            getattr(self, "do_" + sheep.kind.key)(sheep)
        else:
            self.burn(sheep)

    def bury(self, depth):
        for sheep in self.flock:
            if sheep.kind.key == "hiding" and sheep.landed and not sheep.flying:
                sheep.sink = depth

    def raise_head(self, sheep):
        dimension = sheep.match.arena["dimension"]
        play = f"playanimation @e[tag={sheep.tag}] {HEAD_ANIMATION}"
        if not self.plugin.arenas.command(dimension, f'{play} default 0 "0" sheepwars_head', quiet=True):
            self.plugin.arenas.command(dimension, play, quiet=True)

    def burn(self, sheep):
        kind, center = sheep.kind, (sheep.position[0], sheep.position[1] + 1.2, sheep.position[2])
        if kind.key == "hiding":
            return
        if sheep.timer % 5 == 0:
            self.rename(sheep, f"{kind.name} §f{sheep.timer / 20:.1f}s")
            self.plugin.show(sheep.match, kind.trail, center)
        if kind.key == "big_bomb" and sheep.timer % 20 == 0:
            self.plugin.sound_at(sheep.match, center, "note.pling", 0.6 + (kind.fuse - sheep.timer) / 80)
            self.plugin.show(sheep.match, "minecraft:lava_particle", center)

    def do_boom(self, sheep):
        self.explode(sheep, **BOOM)

    def do_big_bomb(self, sheep):
        self.plugin.sound_at(sheep.match, sheep.position, "mob.wither.break_block", 0.6)
        self.explode(sheep, **GIANT)

    def do_multi(self, sheep):
        if sheep.small:
            self.explode(sheep, **SMALL)
            return
        match, position = sheep.match, [sheep.position[0], sheep.position[1] + 0.6, sheep.position[2]]
        self.explode(sheep, **CLUSTER)
        angle = random.uniform(0, 2 * math.pi)
        for turn in (0, math.pi):
            side = angle + turn + random.uniform(-0.4, 0.4)
            velocity = [math.cos(side) * 0.3, 0.55, math.sin(side) * 0.3]
            self.launch(match, sheep.kind, sheep.owner, sheep.team, position, velocity, GRAVITY, math.degrees(side), True, sheep.origin)

    def do_hiding(self, sheep):
        sheep.active = True
        sheep.timer = MINE_TICKS

    def keep_hiding(self, sheep):
        if sheep.timer <= 0:
            self.remove(sheep)
            return
        x, y, z = sheep.position
        for player, state in self.plugin.online(sheep.match):
            loc = player.location
            if state.alive and math.hypot(loc.x - x, loc.z - z) < MINE_REACH and -0.6 < loc.y - y < 0.8:
                self.explode(sheep, **MINE)
                return

    def do_blinder(self, sheep):
        sheep.active = True
        sheep.timer = BLIND_TICKS
        self.rename(sheep, sheep.kind.name)
        self.plugin.sound_at(sheep.match, sheep.position, "mob.elderguardian.curse", 1.2)

    def keep_blinder(self, sheep):
        match = sheep.match
        if sheep.timer <= 0:
            self.finish_zone(sheep)
            return
        if sheep.timer % 4 == 0:
            inside = {p.name for p, s in self.plugin.online(match) if s.alive and self.gap(p, sheep) <= BLIND_RADIUS}
            for name in inside:
                if name not in sheep.inside or sheep.timer % 20 == 0:
                    self.plugin.effect(match, name, "blindness", 4)
            left = sheep.inside - inside
            sheep.inside = inside
            self.unblind(match, left)
        if sheep.timer % 10 == 0:
            self.ring(sheep, BLIND_RADIUS, "minecraft:basic_smoke_particle", 20)
            self.cloud(sheep, BLIND_RADIUS, "minecraft:basic_smoke_particle", 10)

    def unblind(self, match, names):
        for name in names:
            if not any(s.match is match and name in s.inside for s in self.flock):
                self.plugin.effect(match, name, "blindness", 0)

    def finish_zone(self, sheep):
        self.plugin.show(sheep.match, "minecraft:large_explosion", sheep.position)
        self.plugin.sound_at(sheep.match, sheep.position, "random.pop")
        self.remove(sheep)

    def do_cura(self, sheep):
        sheep.active = True
        sheep.timer = HEAL_TICKS
        self.rename(sheep, sheep.kind.name)
        self.plugin.sound_at(sheep.match, sheep.position, "beacon.activate", 1.4)

    def keep_cura(self, sheep):
        if sheep.timer <= 0:
            self.finish_zone(sheep)
            return
        if sheep.timer % 10 == 0:
            self.ring(sheep, HEAL_RADIUS, "minecraft:villager_happy", 16)
        if sheep.timer % HEAL_PERIOD:
            return
        for player, state in self.plugin.online(sheep.match):
            if not state.alive or player.is_dead or state.team != sheep.team or self.gap(player, sheep) > HEAL_RADIUS:
                continue
            if player.health < player.max_health:
                player.health = min(player.max_health, player.health + HEAL_AMOUNT)
                loc = player.location
                self.plugin.show(sheep.match, "minecraft:heart_particle", (loc.x, loc.y + 2.1, loc.z))
                self.plugin.sound(player, "random.orb", 1.6)

    def do_rose(self, sheep):
        sheep.active = True
        sheep.timer = LOVE_PULSES * LOVE_PERIOD
        self.rename(sheep, sheep.kind.name)
        self.pull(sheep)

    def keep_rose(self, sheep):
        if sheep.timer <= 0:
            self.finish_zone(sheep)
        elif sheep.timer % LOVE_PERIOD == 0:
            self.pull(sheep)

    def pull(self, sheep):
        match, (x, y, z) = sheep.match, sheep.position
        self.ring(sheep, LOVE_RADIUS * sheep.timer / (LOVE_PULSES * LOVE_PERIOD), "minecraft:heart_particle", 24)
        self.plugin.show(match, "minecraft:large_explosion", (x, y + 0.7, z))
        self.plugin.sound_at(match, sheep.position, "mob.endermen.portal", 0.6)
        for player, state in list(self.plugin.online(match)):
            distance = self.gap(player, sheep)
            if not state.alive or not 1.0 < distance <= LOVE_RADIUS:
                continue
            loc = player.location
            strength = min(1.5, 0.35 + distance * 0.16)
            flat = max(math.hypot(x - loc.x, z - loc.z), 0.1)
            lift = 0.32 + max(0.0, min(0.5, (y - loc.y) * 0.12))
            self.hit(sheep, player, state, LOVE_DAMAGE, Vector((x - loc.x) / flat * strength, lift, (z - loc.z) / flat * strength))

    def do_builder(self, sheep):
        match = sheep.match
        dimension = self.plugin.dimension(match.arena["dimension"])
        cx, cy, cz = cell((sheep.position[0], sheep.position[1] + 0.01, sheep.position[2]))
        spots = [(cx + dx, cz + dz) for dx, dz in disc(PLATFORM_RADIUS)]
        level = cy - 1
        if sum(not solid(dimension.get_block_at(x, level, z).type) for x, z in spots) * 3 < len(spots):
            level = cy
        for x, z in spots:
            if self.plugin.inside(match, (x, level, z)):
                block = dimension.get_block_at(x, level, z)
                if not solid(block.type):
                    block.set_type(f"minecraft:{sheep.team}_wool", False)
        self.lift(match, dimension)
        center = (cx + 0.5, level + 1.2, cz + 0.5)
        self.plugin.show(match, "minecraft:totem_particle", center)
        self.plugin.sound_at(match, center, "random.levelup", 1.5)
        self.plugin.sound_at(match, center, "dig.cloth", 0.8)
        self.remove(sheep)

    def do_thief(self, sheep):
        match = sheep.match
        dimension = self.plugin.dimension(match.arena["dimension"])
        cx, cy, cz = sheep.spot
        ox, oy, oz = sheep.origin
        loot = []
        for dx, dy, dz, _ in sphere(STEAL_RADIUS):
            spot = (cx + dx, cy + dy, cz + dz)
            if not self.plugin.inside(match, spot):
                continue
            block = dimension.get_block_at(*spot)
            if block.type != AIR and block.type not in UNBREAKABLE:
                loot.append((dx, dy, dz, block.data, spot))
        for *_, spot in loot:
            dimension.get_block_at(*spot).set_type(AIR, False)
        bottom = min((dy for _, dy, *_ in loot), default=0)
        for dx, dy, dz, data, _ in loot:
            spot = (ox + dx, oy + dy - bottom, oz + dz)
            if self.plugin.inside(match, spot):
                block = dimension.get_block_at(*spot)
                if not solid(block.type):
                    block.set_data(data, False)
        self.lift(match, dimension)
        for point in ((cx + 0.5, cy + 1.5, cz + 0.5), (ox + 0.5, oy + 1.5, oz + 0.5)):
            self.plugin.show(match, "minecraft:large_explosion", point)
            self.plugin.show(match, "minecraft:portal_reverse_particle", point)
            self.plugin.sound_at(match, point, "mob.endermen.portal")
        self.remove(sheep)

    def lift(self, match, dimension):
        for player, state in self.plugin.online(match):
            if not state.alive:
                continue
            loc = player.location
            x, y, z = cell((loc.x, loc.y + 0.01, loc.z))
            if not solid(dimension.get_block_at(x, y, z).type) and not solid(dimension.get_block_at(x, y + 1, z).type):
                continue
            for up in range(1, 16):
                if not solid(dimension.get_block_at(x, y + up, z).type) and not solid(dimension.get_block_at(x, y + up + 1, z).type):
                    player.teleport(Location(dimension, loc.x, y + up, loc.z, yaw=loc.yaw, pitch=loc.pitch))
                    break

    def explode(self, sheep, radius, damage):
        match = sheep.match
        dimension = self.plugin.dimension(match.arena["dimension"])
        center = (sheep.position[0], sheep.position[1] + 0.5, sheep.position[2])
        cx, cy, cz = cell(center)
        for dx, dy, dz, distance in sphere(radius):
            if distance > radius * 0.8 and random.random() < 0.35:
                continue
            spot = (cx + dx, cy + dy, cz + dz)
            if self.plugin.inside(match, spot):
                block = dimension.get_block_at(*spot)
                if block.type != AIR and block.type not in UNBREAKABLE:
                    block.set_type(AIR, False)
        self.plugin.show(match, "minecraft:huge_explosion_emitter", center)
        for _ in range(int(radius * 2)):
            spread = [v + random.uniform(-radius, radius) * 0.6 for v in center]
            self.plugin.show(match, "minecraft:large_explosion", spread)
        self.plugin.sound_at(match, center, "random.explode", 1.3 - radius / 12)
        reach = radius + 1.5
        for player, state in list(self.plugin.online(match)):
            if not state.alive:
                continue
            loc = player.location
            offset = (loc.x - center[0], loc.y + 0.9 - center[1], loc.z - center[2])
            distance = math.sqrt(sum(v * v for v in offset))
            if distance > reach:
                continue
            power = 1 - distance / (reach * 1.6)
            flat = math.hypot(offset[0], offset[2])
            scale = PUSH_HORIZONTAL * power / flat if flat > 0.3 else 0.0
            self.hit(sheep, player, state, damage * power, Vector(offset[0] * scale, PUSH_VERTICAL * power, offset[2] * scale))
        for other in self.flock:
            if other is not sheep and other.match is match and other.kind.key == "hiding" and other.landed:
                if math.dist(other.position, center) <= radius + 0.5:
                    other.triggered = True
        self.remove(sheep)

    def hit(self, sheep, player, state, amount, vector):
        if state.team == sheep.team:
            amount *= FRIENDLY_DAMAGE
        else:
            self.plugin.blame(state, sheep.owner)
        amount = max(1, round(amount))
        self.pushes[player.name] = (vector, time.monotonic())
        name, dimension = player.name, sheep.match.arena["dimension"]
        if not self.plugin.arenas.command(dimension, f'damage "{name}" {amount} entity_attack entity @e[tag={sheep.tag},c=1]', quiet=True):
            self.plugin.arenas.command(dimension, f'damage "{name}" {amount} entity_explosion', quiet=True)

    def push(self, name):
        vector, when = self.pushes.pop(name, (None, 0))
        return vector if time.monotonic() - when < 0.5 else None

    @staticmethod
    def gap(player, sheep):
        loc = player.location
        return math.dist((loc.x, loc.y, loc.z), sheep.position)

    def ring(self, sheep, radius, particle, count):
        x, y, z = sheep.position
        shift = random.random()
        for index in range(count):
            angle = 2 * math.pi * (index + shift) / count
            self.plugin.show(sheep.match, particle, (x + math.cos(angle) * radius, y + 0.3, z + math.sin(angle) * radius))

    def cloud(self, sheep, radius, particle, count):
        x, y, z = sheep.position
        for _ in range(count):
            angle, away = random.uniform(0, 2 * math.pi), radius * math.sqrt(random.random())
            self.plugin.show(sheep.match, particle, (x + math.cos(angle) * away, y + random.uniform(0.2, 2.5), z + math.sin(angle) * away))

    def clear(self, match):
        for sheep in [s for s in self.flock if s.match is match]:
            self.remove(sheep)

    def remove(self, sheep):
        if sheep not in self.flock:
            return
        self.flock.remove(sheep)
        inside, sheep.inside = sheep.inside, set()
        self.unblind(sheep.match, inside)
        actor = self.plugin.actor(sheep.actor_id)
        if actor is None:
            return
        try:
            actor.remove()
        except Exception as error:
            self.plugin.logger.warning(f"Could not remove a sheep: {error}")
