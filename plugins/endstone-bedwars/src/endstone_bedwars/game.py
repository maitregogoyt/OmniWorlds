import math
from dataclasses import dataclass, field

from endstone import GameMode, Player
from endstone.boss import BarColor, BarStyle
from endstone.command import Command, CommandSender
from endstone.event import (
    ActorDamageEvent,
    ActorExplodeEvent,
    ActorKnockbackEvent,
    BlockBreakEvent,
    BlockPlaceEvent,
    PacketReceiveEvent,
    PlayerDeathEvent,
    PlayerDropItemEvent,
    PlayerInteractEvent,
    PlayerInteractActorEvent,
    PlayerJoinEvent,
    PlayerMoveEvent,
    PlayerPickupItemEvent,
    PlayerQuitEvent,
    PlayerRespawnEvent,
    event_handler,
)
from endstone.inventory import ItemStack
from endstone.level import Location
from endstone.plugin import Plugin

from . import updater, upgrades
from .arenas import AREA, ARENA_COMMANDS, ARENA_PERMISSIONS, MAP_POINTS, MODES, TEAMS, ArenaManager
from .enderchest import EnderChests
from .items import FIREBALL, TNT, TNT_MAX_DAMAGE, Items, breakable
from .shop import Shop, chest_library, equip

LOBBY_WORLD = "Overworld"
LOBBY_COORDS = (-24.52, 37.00, 85.61)
MATCHMAKING_PLUGIN_NAME = "matchmaking"
MATCHMAKING_END_CALLBACK = "handle_bedwars_match_end"
MATCHMAKING_LEAVE_COMMAND = "leave"
PLAYER_TAG = "bedwars"
RESPAWN_SECONDS = 5
COUNTDOWN_SECONDS = 5
ANIMATE_PACKET = 44
MATCH_SECONDS = 30 * 60
LAST_SECONDS = 2 * 60
END_DELAY_TICKS = 100
PROTECTED_RADIUS = 2.5
HOLOGRAM_HEIGHT = 2.0
HOLOGRAM_DISTANCE = 40
HOLOGRAM_PICKUP_DELAY = 1_000_000
NAME_TAG_PERIOD_TICKS = 10
RANK_PLUGIN_NAME = "omnirank"
GENERATOR_BLOCKS = {"diamond": "minecraft:diamond_block", "emerald": "minecraft:emerald_block"}
GENERATOR_NAMES = {"diamond": "§bDiamant", "emerald": "§aÉmeraude"}
FORGE = (("minecraft:iron_ingot", 1), ("minecraft:gold_ingot", 6))
# Seconds between two drops, for each generator level.
MAP_GENERATORS = {"diamond": ("minecraft:diamond", (30, 20, 15)), "emerald": ("minecraft:emerald", (60, 40, 30))}
# Match time at which the generators reach levels 2 and 3.
GENERATOR_LEVEL_TIMES = {"diamond": (10 * 60, 20 * 60), "emerald": (15 * 60, 20 * 60)}
TEAM_TAGS = {"red": "§4[RED]", "blue": "§9[BLUE]", "green": "§a[GREEN]", "yellow": "§e[YELLOW]",
             "cyan": "§3[CYAN]", "white": "§f[WHITE]", "pink": "§d[PINK]", "gray": "§8[GRAY]"}
TEAM_NAMES = {"red": "§cRouge", "blue": "§9Bleue", "green": "§aVerte", "yellow": "§eJaune",
              "cyan": "§3Cyan", "white": "§fBlanche", "pink": "§dRose", "gray": "§8Grise"}


@dataclass
class PlayerState:
    match: "Match"
    team: str
    previous_mode: object
    armor: str = "leather"
    tools: set = field(default_factory=set)
    alive: bool = True
    respawn_in: int = 0
    arrived: bool = False
    last_attacker: str = ""
    previous_tag: str = ""


@dataclass
class Hologram:
    kind: str
    spot: tuple
    actor_id: int | None = None
    missing: int = 0


@dataclass
class Match:
    name: str
    arena: dict
    players: dict = field(default_factory=dict)
    beds: set = field(default_factory=set)
    placed: set = field(default_factory=set)
    villagers: list = field(default_factory=list)
    holograms: list = field(default_factory=list)
    lost: set = field(default_factory=set)
    upgrades: dict = field(default_factory=dict)
    forge: dict = field(default_factory=dict)
    tagged: set = field(default_factory=set)
    areas: list = field(default_factory=list)
    elapsed: int = -COUNTDOWN_SECONDS
    ended: bool = False
    bar: object = None


def cancel(event):
    event.is_cancelled = True


def name_tag(team, name, health):
    """Name shown above a player. The health color goes from green to red."""
    hp = max(0, math.ceil(health))
    color = "§a" if hp >= 16 else "§e" if hp >= 11 else "§6" if hp >= 6 else "§c"
    return f"{TEAM_TAGS[team]} | {color}{hp} \u2764\n§f{name}"


class BedWarsPlugin(Plugin):
    api_version = "0.11"

    commands = {
        **ARENA_COMMANDS,
        "shopbedwars": {
            "description": "Open the BedWars shop",
            "usages": ["/shopbedwars"],
            "permissions": ["bedwars.command.shop"],
        },
    }

    permissions = {
        **ARENA_PERMISSIONS,
        "bedwars.command.shop": {"description": "Open the BedWars shop", "default": True},
    }

    def on_enable(self):
        self.matches = {}
        self.states = {}
        self.shop = Shop(self)
        self.items = Items(self)
        self.ender_chests = EnderChests(self)
        self.arenas = ArenaManager(self)
        self.arenas.can_remove = lambda name: name not in self.matches
        self.register_events(self)
        library = chest_library()
        if library is None:
            self.logger.warning("Chest shop unavailable, using the form shop.")
        else:
            self.register_events(library.EventListener(self))
        self.server.scheduler.run_task(self, self.tick, delay=20, period=20)
        self.server.scheduler.run_task(self, self.freeze_villagers, delay=1, period=1)
        self.server.scheduler.run_task(self, self.items.tick, delay=1, period=1)
        self.server.scheduler.run_task(self, self.restore_dirty_arenas, delay=40)
        self.server.scheduler.run_task(self, self.update_name_tags, delay=NAME_TAG_PERIOD_TICKS, period=NAME_TAG_PERIOD_TICKS)
        updater.start(self)

    def on_disable(self):
        for match in list(self.matches.values()):
            self.remove_villagers(match)
            for name in list(match.players):
                self.release(name)
            match.bar.remove_all()

    def restore_dirty_arenas(self):
        for name, arena in self.arenas.all().items():
            if arena.get("dirty"):
                size = arena["size"]
                areas = [f"bwgame_{name}_{x}_{z}" for x in range(0, size[0], AREA) for z in range(0, size[2], AREA)]
                self.arenas.close_areas(areas, arena["dimension"])
                self.arenas.restore(name)

    def on_command(self, sender: CommandSender, command: Command, args: list[str]) -> bool:
        if command.name == "shopbedwars":
            if not isinstance(sender, Player) or self.can_shop(sender) is None:
                sender.send_message("§cLa boutique n'est disponible qu'en partie.")
                return True
            state = self.states[sender.name]
            shop = state.match.arena["points"]["teams"][state.team]["shop"]
            if self.distance(sender.location, shop) > 6:
                sender.send_message("§cRapproche-toi de la boutique de ton équipe.")
                return True
            self.shop.open(sender)
            return True
        if command.name == "clearshopsbedwars":
            if self.matches:
                sender.send_message("§cAttends la fin des parties en cours.")
            else:
                sender.send_message(f"§a{self.arenas.remove_shops()} PNJ supprimé(s).")
            return True
        return self.arenas.handle(sender, command.name, args)

    def mm_list_arenas(self) -> list[dict]:
        return [
            {"id": name, "free": self.arenas.complete(arena) and bool(arena.get("ready")) and not arena.get("dirty") and name not in self.matches}
            for name, arena in self.arenas.all().items()
        ]

    def mm_start_game(self, players: list[str], arena_id: str) -> bool:
        arena = self.arenas.get(arena_id)
        if arena is None or not self.arenas.complete(arena) or not arena.get("ready") or arena.get("dirty") or arena_id in self.matches:
            self.logger.warning(f"Unknown or busy BedWars arena: {arena_id}")
            return False
        size = MODES[arena["mode"]]
        if not 2 <= len(players) <= size * len(TEAMS) or len(set(players)) != len(players):
            self.logger.warning(f"Cannot start {arena_id}: invalid player list {players}")
            return False
        online = [self.server.get_player(name) for name in players]
        if any(p is None or p.is_dead or p.name in self.states for p in online):
            self.logger.warning(f"Cannot start {arena_id}: a player is offline, dead or already playing")
            return False
        self.start(arena_id, arena, online)
        return True

    def mm_remove_player(self, player: str) -> None:
        state = self.states.get(player)
        if state is None:
            return
        match = state.match
        self.release(player)
        self.check_winner(match)

    def trace(self, step):
        self.logger.info(f"[start] {step}")

    def start(self, name, arena, players):
        self.trace(f"arena {name}, {len(players)} players")
        match = Match(name, arena)
        self.matches[name] = match
        arena["dirty"] = True
        self.arenas.save()
        self.trace("1 ticking areas")
        match.areas = self.arenas.open_areas(f"bwgame_{name}", arena["origin"], arena["size"], arena["dimension"])
        match.bar = self.server.create_boss_bar("", BarColor.YELLOW, BarStyle.SOLID)
        self.update_bar(match)
        full = len(players) == MODES[arena["mode"]] * len(TEAMS)
        for index, player in enumerate(players):
            team = TEAMS[index // MODES[arena["mode"]] if full else index % len(TEAMS)]
            state = PlayerState(match, team, player.game_mode, previous_tag=player.name_tag)
            match.players[player.name] = state
            self.states[player.name] = state
            match.beds.add(team)
            player.add_scoreboard_tag(PLAYER_TAG)
            match.bar.add_player(player)
            self.trace(f"2 rank {player.name}")
            self.rank_call("suspend_rank_display", player.name)
            self.trace(f"3 ender chest {player.name}")
            self.ender_chests.stash(player)
            self.spawn(player, state)
            player.send_message(f"§fTu es dans l'équipe {TEAM_NAMES[team]}")
        self.broadcast(match, "§bLa partie va commencer ! §fProtège ton §elit§f : tant qu'il est debout, tu réapparais. "
                              "Détruis ceux des autres équipes : la §edernière équipe en vie §fgagne. "
                              f"Tu as §e{MATCH_SECONDS // 60} minutes§f !")
        self.later(40, lambda: self.spawn_villagers(match))
        for team in TEAMS:
            if team not in match.beds:
                self.later(40, lambda t=team: self.destroy_bed_blocks(match, t))

    def actors(self):
        """Live actors by id.

        Never keep an Actor between two ticks: once the game removes it, any use of it,
        even is_valid, crashes the server. Keep its id and look it up here instead.
        """
        return {actor.id: actor for actor in self.server.level.actors}

    def spawn_villagers(self, match):
        if match.ended:
            return
        dimension = self.dimension(match.arena["dimension"])
        o, size = match.arena["origin"], match.arena["size"]
        area = f"x={o[0]},y={o[1]},z={o[2]},dx={size[0]},dy={size[1]},dz={size[2]}"
        self.trace("8 remove old npcs")
        self.arenas.remove_shops(match.arena)
        for team in TEAMS:
            self.trace(f"9 shop npc {team}")
            x, y, z, yaw = match.arena["points"]["teams"][team]["shop"]
            villager = dimension.spawn_actor(Location(dimension, x, y, z, yaw=yaw), "minecraft:villager_v2")
            villager.name_tag = "§eBoutique"
            villager.add_scoreboard_tag("bedwars_shop")
            match.villagers.append((villager.id, (x, y, z, yaw)))
            point = match.arena["points"]["teams"][team].get("upgrade")
            if point:
                x, y, z, yaw = point
                npc = dimension.spawn_actor(Location(dimension, x, y, z, yaw=yaw), "minecraft:villager_v2")
                npc.name_tag = "§bAméliorations"
                npc.add_scoreboard_tag("bedwars_shop")
                npc.add_scoreboard_tag("bedwars_upgrade")
                match.villagers.append((npc.id, (x, y, z, yaw)))
        self.trace("10 holograms")
        match.holograms = [Hologram(kind, (x, y + HOLOGRAM_HEIGHT, z))
                           for kind in MAP_POINTS for x, y, z, *_ in match.arena["points"][kind]]
        self.trace("11 npc effects")
        self.arenas.command(match.arena["dimension"], f"effect @e[tag=bedwars_shop,{area}] slowness 100000 255 true")
        self.trace("12 npcs done")

    def generator_level(self, match, kind):
        """Level of the diamond or emerald generators, from 0 to 2."""
        return sum(match.elapsed >= start for start in GENERATOR_LEVEL_TIMES[kind])

    def next_drop(self, match, kind):
        """Seconds before the next drop, 0 when it is now. A new level always starts with a drop."""
        level = self.generator_level(match, kind)
        starts = (0, *GENERATOR_LEVEL_TIMES[kind], math.inf)
        interval = MAP_GENERATORS[kind][1][level]
        waited = match.elapsed - starts[level]
        if waited == 0 and level == 0:
            return interval
        return min(-waited % interval, starts[level + 1] - match.elapsed)

    def update_holograms(self, match):
        """Show a floating block with a countdown above each generator.

        An invisible mob does not work: the game hides its name too.
        """
        actors = self.actors()
        dimension = self.dimension(match.arena["dimension"])
        watchers = [player.location for player, _ in self.online(match)]
        for hologram in match.holograms:
            holder = actors.get(hologram.actor_id)
            if holder is None:
                x, _, z = hologram.spot
                if not any(math.hypot(loc.x - x, loc.z - z) <= HOLOGRAM_DISTANCE for loc in watchers):
                    continue
                # Give a block that was unloaded the time to come back before replacing it.
                hologram.missing += 1
                if hologram.actor_id is not None and hologram.missing < 3:
                    continue
                holder = dimension.drop_item(Location(dimension, *hologram.spot), ItemStack(GENERATOR_BLOCKS[hologram.kind], 1))
                holder.pickup_delay = HOLOGRAM_PICKUP_DELAY
                holder.is_unlimited_lifetime = True
                holder.add_scoreboard_tag("bedwars_shop")
                holder.is_name_tag_visible = True
                holder.is_name_tag_always_visible = True
                hologram.actor_id = holder.id
            hologram.missing = 0
            level = self.generator_level(match, hologram.kind)
            remaining = self.next_drop(match, hologram.kind)
            when = f"dans §e{remaining}s" if remaining else "§emaintenant !"
            holder.name_tag = f"{GENERATOR_NAMES[hologram.kind]} §7| §eNiveau {level + 1}\n§f{when}"

    def announce_generators(self, match):
        kinds = [kind for kind in MAP_POINTS if match.elapsed in GENERATOR_LEVEL_TIMES[kind]]
        for kind in kinds:
            self.broadcast(match, f"§fGénérateurs {GENERATOR_NAMES[kind]}§f : §eniveau {self.generator_level(match, kind) + 1}§f !")
        if kinds:
            for player, _ in self.online(match):
                self.sound(player, "random.levelup")

    def update_bar(self, match):
        remaining = MATCH_SECONDS - max(match.elapsed, 0)
        minutes, seconds = divmod(remaining, 60)
        last = remaining <= LAST_SECONDS
        match.bar.title = f"{'§c' if last else '§f'}{minutes:02d}:{seconds:02d}"
        match.bar.color = BarColor.RED if last else BarColor.YELLOW
        match.bar.progress = remaining / MATCH_SECONDS

    def clear_items(self, match):
        """Remove the items left on the ground before the match starts."""
        for actor in self.actors().values():
            if actor.type == "minecraft:item" and "bedwars_shop" not in actor.scoreboard_tags:
                where = actor.location
                if self.inside(match, (where.x, where.y, where.z)):
                    actor.remove()

    def update_name_tags(self):
        for match in list(self.matches.values()):
            if match.ended:
                continue
            for player, state in self.online(match):
                first = player.name not in match.tagged
                if first:
                    match.tagged.add(player.name)
                    self.trace(f"13 name tag {player.name}")
                player.name_tag = name_tag(state.team, player.name, player.health)
                player.is_name_tag_visible = True
                player.is_name_tag_always_visible = True
                if first:
                    self.trace(f"14 name tag done {player.name}")

    def rank_call(self, method, name):
        callback = getattr(self.server.plugin_manager.get_plugin(RANK_PLUGIN_NAME), method, None)
        if callback is None:
            return
        try:
            callback(name)
        except Exception as error:
            self.logger.warning(f"Rank plugin call {method} failed for {name}: {error}")

    def to_spawn(self, player, state):
        arena = state.match.arena
        x, y, z, yaw = arena["points"]["teams"][state.team]["spawn"]
        state.arrived = False
        player.teleport(Location(self.dimension(arena["dimension"]), x, y, z, yaw=yaw, pitch=0.0))

    def spawn(self, player, state):
        state.alive = True
        state.respawn_in = 0
        state.last_attacker = ""
        self.trace(f"4 game mode {player.name}")
        player.game_mode = GameMode.SURVIVAL
        self.trace(f"5 teleport {player.name}")
        self.to_spawn(player, state)
        player.health = player.max_health
        self.trace(f"6 inventory {player.name}")
        player.inventory.clear()
        equip(player, state.team, state.armor)
        player.inventory.add_item(ItemStack("minecraft:wooden_sword", 1))
        for tool in sorted(state.tools):
            player.inventory.add_item(ItemStack(tool, 1))
        upgrades.apply_gear(player, state)
        upgrades.apply_haste(self, player, state)
        self.trace(f"7 spawn done {player.name}")

    def sound(self, player, name, pitch=1.0):
        player.play_sound(player.location, name, 1.0, pitch)

    def die(self, player, state):
        if not state.alive:
            return
        match = state.match
        state.alive = False
        self.shop.close(player)
        self.sound(player, "note.bass", 0.5)
        killer_player = self.server.get_player(state.last_attacker) if state.last_attacker else None
        final = state.team not in match.beds
        if killer_player is not None:
            self.sound(killer_player, "random.levelup" if final else "random.orb")
        killer = f" §7par §f{state.last_attacker}" if state.last_attacker else ""
        self.broadcast(match, f"§f{player.name} §7est mort{killer}{' §cÉLIMINATION FINALE' if final else ''}")
        state.respawn_in = 0 if final else RESPAWN_SECONDS
        if not player.is_dead:
            self.spectate(player, state)
        if final:
            player.send_title("§cÉliminé", "§7Ton lit est détruit")
            self.check_winner(match)

    def spectate(self, player, state):
        x, y, z, yaw = state.match.arena["points"]["teams"][state.team]["spawn"]
        dimension = self.dimension(state.match.arena["dimension"])
        player.inventory.clear()
        player.inventory.helmet = None
        player.inventory.chestplate = None
        player.inventory.leggings = None
        player.inventory.boots = None
        player.health = player.max_health
        player.game_mode = GameMode.SPECTATOR
        player.teleport(Location(dimension, x, y + 15, z, yaw=yaw, pitch=45.0))
        self.arenas.command(state.match.arena["dimension"], f'effect "{player.name}" blindness 2 0 true')

    def tick(self):
        for match in list(self.matches.values()):
            if match.ended:
                continue
            match.elapsed += 1
            self.update_bar(match)
            if match.elapsed <= 0:
                self.clear_items(match)
                text = "§aGO !" if match.elapsed == 0 else f"§e{-match.elapsed}"
                for player, _ in self.online(match):
                    player.send_title(text, "", 0, 20, 5)
                    self.sound(player, "note.pling" if match.elapsed == 0 else "note.hat")
                continue
            if match.elapsed == 1:
                self.trace("15 game running")
            self.announce_generators(match)
            self.generate(match)
            self.update_holograms(match)
            for player, state in self.online(match):
                self.tick_player(match, player, state)
            if match.elapsed >= MATCH_SECONDS:
                self.finish(match, None)

    def tick_player(self, match, player, state):
        if state.alive:
            upgrades.apply_gear(player, state)
            upgrades.heal(player, state)
        if not state.alive and state.respawn_in > 0:
            if state.respawn_in > 1:
                state.respawn_in -= 1
                player.send_popup(f"§eRéapparition dans {state.respawn_in}s")
            elif not player.is_dead:
                self.spawn(player, state)

    def generate(self, match):
        points = match.arena["points"]
        dimension = self.dimension(match.arena["dimension"])
        for team in {s.team for s in match.players.values() if s.alive or s.respawn_in > 0}:
            forge = match.upgrades.get(team, {}).get("forge", 0)
            for item, interval in FORGE:
                key = (team, item)
                match.forge[key] = match.forge.get(key, 0.0) + upgrades.FORGE_RATES[forge] / interval
                while match.forge[key] >= 0.999:
                    match.forge[key] -= 1
                    self.drop(dimension, points["teams"][team]["forge"], item)
            if match.elapsed % upgrades.FORGE_GEM_INTERVAL == 0:
                for item, needed in upgrades.FORGE_GEMS:
                    if forge >= needed:
                        self.drop(dimension, points["teams"][team]["forge"], item)
        for kind in MAP_POINTS:
            if self.next_drop(match, kind) == 0:
                item = MAP_GENERATORS[kind][0]
                for point in points[kind]:
                    self.drop(dimension, point, item)

    def drop(self, dimension, point, item):
        x, y, z, *_ = point
        dimension.drop_item(Location(dimension, x, y + 0.5, z), ItemStack(item, 1))

    def keep_villagers(self, match):
        dimension = self.dimension(match.arena["dimension"])
        actors = self.actors()
        for actor_id, (x, y, z, yaw) in match.villagers:
            villager = actors.get(actor_id)
            if villager is not None:
                villager.teleport(Location(dimension, x, y, z, yaw=yaw))
            elif actor_id not in match.lost:
                match.lost.add(actor_id)
                self.logger.warning(f"A shop NPC of '{match.name}' disappeared near {x:.0f} {y:.0f} {z:.0f}")
        for hologram in match.holograms:
            holder = actors.get(hologram.actor_id)
            if holder is not None:
                holder.teleport(Location(dimension, *hologram.spot))

    def freeze_villagers(self):
        for match in list(self.matches.values()):
            if match.villagers:
                self.keep_villagers(match)

    def check_winner(self, match):
        if match.ended:
            return
        standing = {s.team for s in match.players.values() if s.alive or s.respawn_in > 0}
        if len(standing) <= 1:
            self.finish(match, next(iter(standing), None))

    def finish(self, match, winner):
        match.ended = True
        title = f"Victoire {TEAM_NAMES[winner]}" if winner else "§7Égalité"
        for player, _ in self.online(match):
            self.shop.close(player)
            player.send_title(title, "", 5, 60, 10)
            self.sound(player, "random.levelup")
        self.later(END_DELAY_TICKS, lambda: self.cleanup(match))

    def cleanup(self, match):
        names = list(match.players)
        for name in names:
            self.release(name)
        match.bar.remove_all()
        self.remove_villagers(match)
        arena = match.arena
        o, s = arena["origin"], arena["size"]
        self.arenas.command(arena["dimension"], f"kill @e[type=item,x={o[0]},y={o[1]},z={o[2]},dx={s[0]},dy={s[1]},dz={s[2]}]", quiet=True)
        self.matches.pop(match.name, None)
        self.arenas.remove_shops(arena if self.matches else None)
        self.arenas.close_areas(match.areas, arena["dimension"])
        self.arenas.restore(match.name)
        self.notify_matchmaking(match.name)
        self.leave_queue(names)

    def remove_villagers(self, match):
        actors = self.actors()
        for actor_id in [npc[0] for npc in match.villagers] + [hologram.actor_id for hologram in match.holograms]:
            villager = actors.get(actor_id)
            if villager is not None:
                villager.remove()
        match.villagers.clear()
        match.holograms.clear()

    def leave_queue(self, names):
        """Run the matchmaking plugin's /leave for the players of a finished match."""
        if self.server.plugin_manager.get_plugin(MATCHMAKING_PLUGIN_NAME) is None:
            return
        for name in names:
            player = self.server.get_player(name)
            if player is None or name in self.states:
                continue
            try:
                player.perform_command(MATCHMAKING_LEAVE_COMMAND)
            except Exception as error:
                self.logger.warning(f"Could not remove {name} from the queue: {error}")

    def notify_matchmaking(self, name):
        matchmaking = self.server.plugin_manager.get_plugin(MATCHMAKING_PLUGIN_NAME)
        callback = getattr(matchmaking, MATCHMAKING_END_CALLBACK, None)
        if callback is None:
            return
        try:
            callback(name)
        except Exception as error:
            self.logger.warning(f"Matchmaking callback failed for {name}: {error}")

    def release(self, name):
        state = self.states.pop(name, None)
        if state is None:
            return
        state.match.players.pop(name, None)
        player = self.server.get_player(name)
        if player is not None:
            state.match.bar.remove_player(player)
            self.ender_chests.restore(player)
        if player is not None and not player.is_dead:
            if state.match.upgrades.get(state.team, {}).get("haste"):
                self.arenas.command(state.match.arena["dimension"], f'effect "{name}" haste 0', quiet=True)
            self.send_to_lobby(player, state.previous_mode, state.previous_tag)
        self.rank_call("restore_rank_display", name)

    def send_to_lobby(self, player, mode, name_tag=""):
        player.game_mode = mode
        player.name_tag = name_tag or player.name
        player.inventory.clear()
        player.inventory.helmet = None
        player.inventory.chestplate = None
        player.inventory.leggings = None
        player.inventory.boots = None
        player.health = player.max_health
        dimension = self.dimension(LOBBY_WORLD)
        x, y, z = LOBBY_COORDS
        player.teleport(Location(dimension, x, y, z))
        player.remove_scoreboard_tag(PLAYER_TAG)

    def can_shop(self, player):
        state = self.states.get(player.name)
        if state is None or not state.alive or state.match.ended or state.match.elapsed < 0:
            return None
        return state

    def online(self, match):
        for name, state in list(match.players.items()):
            player = self.server.get_player(name)
            if player is not None:
                yield player, state

    def broadcast(self, match, message):
        for player, _ in self.online(match):
            player.send_message(message)

    def dimension(self, name):
        wanted = name.lower().replace("_", "").replace(" ", "")
        for dimension in self.server.level.dimensions:
            if dimension.name.lower().replace("_", "").replace(" ", "") == wanted:
                return dimension
        return self.server.level.dimensions[0]

    def later(self, ticks, fn):
        self.server.scheduler.run_task(self, fn, delay=ticks)

    @staticmethod
    def distance(location, point):
        return math.dist((location.x, location.y, location.z), point[:3])

    def bed_positions(self, match, team):
        x, y, z = (math.floor(v) for v in match.arena["points"]["teams"][team]["bed"][:3])
        return {(x + dx, y + dy, z + dz) for dx in (-1, 0, 1) for dz in (-1, 0, 1) for dy in (-1, 0)}

    def destroy_bed_blocks(self, match, team):
        dimension = self.dimension(match.arena["dimension"])
        for position in self.bed_positions(match, team):
            block = dimension.get_block_at(*position)
            if block.type.endswith(":bed"):
                block.set_type("minecraft:air", False)

    def inside(self, match, pos):
        o, s = match.arena["origin"], match.arena["size"]
        return all(o[i] <= pos[i] < o[i] + s[i] for i in range(3))

    @event_handler
    def on_block_place(self, event: BlockPlaceEvent):
        state = self.states.get(event.player.name)
        if state is None:
            return
        match = state.match
        block = event.block_placed_state
        pos = (block.x, block.y, block.z)
        points = match.arena["points"]
        protected = [p for data in points["teams"].values() for k, p in data.items() if k != "bed"]
        protected += points["diamond"] + points["emerald"]
        near = any(math.dist((pos[0] + 0.5, pos[1], pos[2] + 0.5), p[:3]) < PROTECTED_RADIUS for p in protected)
        if match.ended or match.elapsed < 0 or not self.inside(match, pos) or near:
            cancel(event)
            return
        if block.type == TNT:
            cancel(event)
            if state.alive:
                self.items.place_tnt(event.player, state, pos)
            return
        match.placed.add(pos)

    @event_handler
    def on_block_break(self, event: BlockBreakEvent):
        state = self.states.get(event.player.name)
        if state is None:
            return
        match = state.match
        block = event.block
        pos = (block.x, block.y, block.z)
        if match.ended or match.elapsed < 0:
            cancel(event)
            return
        if block.type.endswith(":bed"):
            cancel(event)
            for team in TEAMS:
                if pos in self.bed_positions(match, team):
                    self.break_bed(match, team, event.player, state)
            return
        if pos in match.placed:
            match.placed.discard(pos)
        else:
            cancel(event)

    def break_bed(self, match, team, player, state):
        if team not in match.beds:
            return
        if team == state.team:
            player.send_message("§cTu ne peux pas casser ton propre lit.")
            return
        match.beds.discard(team)
        self.later(1, lambda: self.destroy_bed_blocks(match, team))
        self.broadcast(match, f"§fLe lit de l'équipe {TEAM_NAMES[team]} §fa été détruit par {player.name} !")
        for other, other_state in self.online(match):
            if other_state.team == team:
                other.send_title("§cLit détruit", "§7Tu ne réapparaîtras plus")
                self.sound(other, "mob.wither.death")
            else:
                self.sound(other, "mob.enderdragon.growl")

    @event_handler
    def on_actor_damage(self, event: ActorDamageEvent):
        victim = event.actor
        if "bedwars_shop" in victim.scoreboard_tags:
            cancel(event)
            return
        state = self.states.get(victim.name) if isinstance(victim, Player) else None
        if state is None:
            return
        if not state.alive or state.match.ended or state.match.elapsed < 0:
            cancel(event)
            return
        if "explosion" in event.damage_source.type:
            event.damage = min(event.damage, TNT_MAX_DAMAGE)
        attacker = event.damage_source.actor
        other = self.states.get(attacker.name) if isinstance(attacker, Player) else None
        if other is not None:
            if other.match is state.match and other.team == state.team:
                cancel(event)
                return
            state.last_attacker = attacker.name

    @event_handler
    def on_actor_knockback(self, event: ActorKnockbackEvent):
        if "bedwars_shop" in event.actor.scoreboard_tags:
            cancel(event)
            return
        if isinstance(event.actor, Player):
            vector = self.items.push(event.actor.name)
            if vector is not None:
                event.knockback = vector

    @event_handler
    def on_player_interact(self, event: PlayerInteractEvent):
        state = self.states.get(event.player.name)
        if state is None:
            return
        if event.action in (PlayerInteractEvent.Action.LEFT_CLICK_AIR, PlayerInteractEvent.Action.LEFT_CLICK_BLOCK):
            self.items.swing(event.player.name)
            return
        if event.item is None or event.item.type.id != FIREBALL:
            return
        if event.action not in (PlayerInteractEvent.Action.RIGHT_CLICK_AIR, PlayerInteractEvent.Action.RIGHT_CLICK_BLOCK):
            return
        cancel(event)
        if state.alive and not state.match.ended and state.match.elapsed >= 0:
            self.items.throw_fireball(event.player, state)

    @event_handler
    def on_packet_receive(self, event: PacketReceiveEvent):
        # Punching an entity that is not a mob, like a fireball, has no event of its own.
        if event.packet_id == ANIMATE_PACKET and self.items.fireballs and event.player is not None:
            self.items.swing(event.player.name)

    @event_handler
    def on_actor_explode(self, event: ActorExplodeEvent):
        location = event.location
        position = (location.x, location.y, location.z)
        for match in self.matches.values():
            if not self.inside(match, position):
                continue
            blocks = [b for b in event.block_list if (b.x, b.y, b.z) in match.placed and breakable(b.type)]
            for block in blocks:
                match.placed.discard((block.x, block.y, block.z))
            event.block_list = blocks
            return

    def freeze(self, event, match):
        """Hold players in place during the countdown. They can still look around."""
        old, new = event.from_location, event.to_location
        old, new = (old.x, old.y, old.z), (new.x, new.y, new.z)
        if self.inside(match, old) and math.dist(old, new) > 0.01:
            cancel(event)

    @event_handler
    def on_player_move(self, event: PlayerMoveEvent):
        player = event.player
        state = self.states.get(player.name)
        if state is None or not state.alive or state.match.ended:
            return
        if state.match.elapsed < 0:
            self.freeze(event, state.match)
            return
        to = event.to_location
        if not state.arrived:
            # Until the client has handled the teleport, it still reports its old position.
            state.arrived = self.inside(state.match, (to.x, to.y, to.z))
        elif to.y < state.match.arena["origin"][1]:
            self.die(player, state)

    @event_handler
    def on_player_death(self, event: PlayerDeathEvent):
        player = event.player
        state = self.states.get(player.name)
        if state is None:
            return
        event.death_message = None
        if not state.match.ended:
            self.die(player, state)

    @event_handler
    def on_player_respawn(self, event: PlayerRespawnEvent):
        name = event.player.name
        self.later(5, lambda: self.after_respawn(name))

    def after_respawn(self, name):
        player = self.server.get_player(name)
        if player is None:
            return
        state = self.states.get(name)
        if state is None:
            self.ender_chests.restore(player)
            if PLAYER_TAG in player.scoreboard_tags:
                self.send_to_lobby(player, GameMode.SURVIVAL)
                self.rank_call("restore_rank_display", name)
        elif not state.alive:
            self.spectate(player, state)

    @event_handler
    def on_player_join(self, event: PlayerJoinEvent):
        name = event.player.name
        self.later(20, lambda: self.after_respawn(name))

    @event_handler
    def on_player_quit(self, event: PlayerQuitEvent):
        player = event.player
        state = self.states.get(player.name)
        if state is None:
            return
        match = state.match
        self.shop.menus.pop(player.name, None)
        self.states.pop(player.name)
        match.players.pop(player.name, None)
        match.bar.remove_player(player)
        self.rank_call("restore_rank_display", player.name)
        self.broadcast(match, f"§f{player.name} §7a quitté la partie.")
        self.check_winner(match)

    @event_handler
    def on_drop(self, event: PlayerDropItemEvent):
        state = self.states.get(event.player.name)
        if state is not None and ("sword" in event.item.type.id or event.item.type.id == "minecraft:shears"):
            cancel(event)

    @event_handler
    def on_pickup(self, event: PlayerPickupItemEvent):
        state = self.states.get(event.player.name)
        if state is not None and (not state.alive or state.match.elapsed < 0):
            cancel(event)

    @event_handler
    def on_interact_actor(self, event: PlayerInteractActorEvent):
        if "bedwars_shop" not in event.actor.scoreboard_tags:
            return
        cancel(event)
        player = event.player
        tags = event.actor.scoreboard_tags
        if self.can_shop(player) is not None:
            upgrade = "bedwars_upgrade" in tags
            self.later(1, lambda: self.shop.open(player, upgrade))
