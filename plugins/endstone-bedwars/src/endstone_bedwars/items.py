import math
import time
from dataclasses import dataclass

from endstone.inventory import ItemStack
from endstone.level import Location
from endstone.util import Vector

TNT = "minecraft:tnt"
FIREBALL = "minecraft:fire_charge"
COOLDOWN = 3.0
FIREBALL_STEP = 0.45
FIREBALL_STEPS_PER_TICK = 2
FIREBALL_LIFETIME = 80
FIREBALL_RADIUS = 2.5
FIREBALL_DAMAGE_RADIUS = 4.0
FIREBALL_DAMAGE = 4
FIREBALL_REACH = 4.5
FIREBALL_HIT_RADIUS = 1.2
SWING_SECONDS = 0.25
TNT_MAX_DAMAGE = 8
PUSH_HORIZONTAL = 1.1
PUSH_VERTICAL = 0.9


def breakable(block_type):
    return block_type.endswith(("_wool", "_terracotta")) or block_type in ("minecraft:oak_planks", "minecraft:end_stone")


def look(loc):
    yaw, pitch = math.radians(loc.yaw), math.radians(loc.pitch)
    return (-math.sin(yaw) * math.cos(pitch), -math.sin(pitch), math.cos(yaw) * math.cos(pitch))


@dataclass
class Fireball:
    match: object
    owner: str
    team: str
    position: list
    direction: tuple
    actor_id: object
    tag: str
    age: int = 0


class Items:
    def __init__(self, plugin):
        self.plugin = plugin
        self.cooldowns = {}
        self.fireballs = []
        self.pushes = {}
        self.swings = {}
        self.counter = 0

    def ready(self, player, item):
        key = (player.name, item)
        now = time.monotonic()
        remaining = self.cooldowns.get(key, 0) - now
        if remaining > 0:
            player.send_popup(f"§cAttends {math.ceil(remaining)}s")
            return False
        self.cooldowns[key] = now + COOLDOWN
        return True

    def consume(self, name, item_type):
        player = self.plugin.server.get_player(name)
        if player is None:
            return
        inventory = player.inventory
        item = inventory.item_in_main_hand
        if item is None or item.type.id != item_type:
            return
        if item.amount <= 1:
            inventory.item_in_main_hand = None
        else:
            inventory.item_in_main_hand = ItemStack(item_type, item.amount - 1)

    def place_tnt(self, player, state, position):
        if not self.ready(player, TNT):
            return
        name = player.name
        x, y, z = position
        self.plugin.later(1, lambda: self.consume(name, TNT))
        self.plugin.later(1, lambda: self.plugin.arenas.command(
            state.match.arena["dimension"], f"summon tnt {x + 0.5} {y} {z + 0.5}"))
        player.play_sound(player.location, "random.fuse", 1.0, 1.0)

    def throw_fireball(self, player, state):
        if not self.ready(player, FIREBALL):
            return
        name = player.name
        self.plugin.later(1, lambda: self.consume(name, FIREBALL))
        loc = player.location
        direction = look(loc)
        position = [loc.x + direction[0], loc.y + 1.5 + direction[1], loc.z + direction[2]]
        self.counter += 1
        tag = f"bw_fireball_{self.counter}"
        dimension = self.plugin.dimension(state.match.arena["dimension"])
        try:
            actor = dimension.spawn_actor(Location(dimension, *position), "minecraft:fireball")
            actor.add_scoreboard_tag(tag)
            actor_id = actor.id
        except Exception as error:
            actor_id = None
            self.plugin.logger.warning(f"Could not spawn a fireball: {error}")
        self.fireballs.append(Fireball(state.match, name, state.team, position, direction, actor_id, tag))
        player.play_sound(loc, "mob.ghast.fireball", 1.0, 1.0)

    def tick(self):
        if not self.fireballs:
            return
        actors = self.plugin.actors()
        for ball in list(self.fireballs):
            if ball.match.ended:
                self.remove(ball)
                continue
            self.deflect(ball)
            ball.age += 1
            dimension = self.plugin.dimension(ball.match.arena["dimension"])
            hit = ball.age > FIREBALL_LIFETIME
            for _ in range(FIREBALL_STEPS_PER_TICK):
                if hit:
                    break
                ball.position = [ball.position[i] + ball.direction[i] * FIREBALL_STEP for i in range(3)]
                cell = [math.floor(v) for v in ball.position]
                if not self.plugin.inside(ball.match, cell):
                    self.remove(ball)
                    break
                hit = dimension.get_block_at(*cell).type != "minecraft:air" or self.touches_enemy(ball)
            if ball not in self.fireballs:
                continue
            actor = actors.get(ball.actor_id)
            if actor is not None:
                actor.teleport(Location(dimension, *ball.position))
            else:
                ball.actor_id = None
            if hit:
                self.explode(ball, dimension)

    def swing(self, name):
        if self.fireballs:
            self.swings[name] = time.monotonic()

    def deflect(self, ball):
        """Send the fireball where an enemy looks, if they just punched towards it."""
        for player, state in self.plugin.online(ball.match):
            if not state.alive or state.team == ball.team:
                continue
            if time.monotonic() - self.swings.get(player.name, -math.inf) > SWING_SECONDS:
                continue
            loc = player.location
            aim = look(loc)
            offset = [ball.position[0] - loc.x, ball.position[1] - loc.y - 1.62, ball.position[2] - loc.z]
            ahead = sum(offset[i] * aim[i] for i in range(3))
            aside = math.dist(offset, [v * ahead for v in aim])
            if not 0 < ahead <= FIREBALL_REACH or aside > FIREBALL_HIT_RADIUS:
                continue
            del self.swings[player.name]
            ball.owner, ball.team, ball.direction, ball.age = player.name, state.team, aim, 0
            for listener, _ in self.plugin.online(ball.match):
                listener.play_sound(loc, "mob.ghast.fireball", 1.0, 1.4)
            return

    def touches_enemy(self, ball):
        for player, state in self.plugin.online(ball.match):
            if state.alive and state.team != ball.team:
                loc = player.location
                if math.dist(ball.position, (loc.x, loc.y + 1, loc.z)) < 1.3:
                    return True
        return False

    def explode(self, ball, dimension):
        match = ball.match
        center = ball.position
        for position in list(match.placed):
            if math.dist(center, [v + 0.5 for v in position]) <= FIREBALL_RADIUS:
                block = dimension.get_block_at(*position)
                if breakable(block.type):
                    block.set_type("minecraft:air", False)
                    match.placed.discard(position)
        where = Location(dimension, *center)
        for player, state in list(self.plugin.online(match)):
            player.spawn_particle("minecraft:huge_explosion_emitter", where)
            player.play_sound(where, "random.explode", 1.0, 1.0)
            if not state.alive:
                continue
            loc = player.location
            offset = (loc.x - center[0], loc.y + 1 - center[1], loc.z - center[2])
            distance = math.sqrt(sum(v * v for v in offset))
            if distance > FIREBALL_DAMAGE_RADIUS:
                continue
            falloff = 1 - distance / (FIREBALL_DAMAGE_RADIUS * 2)
            flat = math.hypot(offset[0], offset[2])
            scale = PUSH_HORIZONTAL * falloff / flat if flat > 0.3 else 0.0
            self.pushes[player.name] = (Vector(offset[0] * scale, PUSH_VERTICAL * falloff, offset[2] * scale), time.monotonic())
            if player.name != ball.owner and state.team != ball.team:
                state.last_attacker = ball.owner
            cause = f"entity_attack entity @e[tag={ball.tag},c=1]" if ball.actor_id is not None else "entity_explosion"
            self.plugin.arenas.command(match.arena["dimension"], f'damage "{player.name}" {FIREBALL_DAMAGE} {cause}', quiet=True)
        self.remove(ball)

    def push(self, name):
        vector, when = self.pushes.pop(name, (None, 0))
        return vector if time.monotonic() - when < 0.5 else None

    def remove(self, ball):
        if ball in self.fireballs:
            self.fireballs.remove(ball)
        actor = self.plugin.actors().get(ball.actor_id)
        if actor is not None:
            actor.remove()
