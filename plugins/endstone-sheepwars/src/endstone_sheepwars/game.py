import math
import random
import time
from dataclasses import dataclass, field

from endstone import GameMode, Player
from endstone.boss import BarColor, BarStyle
from endstone.command import Command, CommandSender
from endstone.event import (
    ActorDamageEvent,
    ActorExplodeEvent,
    ActorKnockbackEvent,
    ActorSpawnEvent,
    BlockBreakEvent,
    BlockPlaceEvent,
    PlayerDeathEvent,
    PlayerDropItemEvent,
    PlayerInteractActorEvent,
    PlayerInteractEvent,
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

from . import updater
from .arenas import AREA, ARENA_COMMANDS, ARENA_PERMISSIONS, MODES, PERMISSION, SHEEP_TAG, TEAMS, ArenaManager
from .kit import WEAPONS, equip, strip, take_one
from .magic import MagicWool
from .sheep import KINDS, Flock

LOBBY_WORLD = "Overworld"
LOBBY_COORDS = (-24.52, 37.00, 85.61)
LOBBY_TAG = "SheepWarsLobby01"
MATCHMAKING_PLUGIN_NAME = "matchmaking"
MATCHMAKING_END_CALLBACK = "handle_sheepwars_match_end"
MATCHMAKING_LEAVE_COMMAND = "leave"
PLAYER_TAG = "sheepwars"
COUNTDOWN_SECONDS = 5
MATCH_SECONDS = 10 * 60
SUDDEN_DEATH_SECONDS = 2 * 60
SHEEP_SECONDS = 15
SUDDEN_DEATH_SHEEP_SECONDS = 7
ARROWS_PER_SHEEP = 1
END_DELAY_TICKS = 120
BLAME_SECONDS = 10
TEAM_NAMES = {"red": "§cRouge", "blue": "§9Bleue"}
TEAM_TAGS = {"red": "§4[RED]", "blue": "§9[BLUE]"}
TEAM_COLORS = {"red": "§c", "blue": "§9"}


@dataclass
class PlayerState:
    match: "Match"
    team: str
    slot: int
    previous_mode: object
    previous_tag: str
    previous_exp: tuple
    alive: bool = True
    kills: int = 0
    last_sheep: str = ""
    last_attacker: str = ""
    attacked_at: float = 0.0


@dataclass(eq=False)
class Match:
    name: str
    arena: dict
    players: dict = field(default_factory=dict)
    areas: list = field(default_factory=list)
    kills: dict = field(default_factory=dict)
    elapsed: int = -COUNTDOWN_SECONDS - 1
    next_sheep: int = 1
    ended: bool = False
    bar: object = None
    magic: object = None
    magic_left: int = 0
    winner: object = None

    @property
    def remaining(self):
        return MATCH_SECONDS - max(self.elapsed, 0)

    @property
    def sheep_period(self):
        return SUDDEN_DEATH_SHEEP_SECONDS if self.remaining <= SUDDEN_DEATH_SECONDS else SHEEP_SECONDS


def cancel(event):
    event.is_cancelled = True


def name_tag(team, name, health):
    """Name shown above a player. The health color goes from green to red."""
    hp = max(0, math.ceil(health))
    color = "§a" if hp >= 16 else "§e" if hp >= 11 else "§6" if hp >= 6 else "§c"
    return f"{TEAM_TAGS[team]} | {color}{hp} \u2764\n§f{name}"


class SheepWarsPlugin(Plugin):
    api_version = "0.11"

    commands = {
        **ARENA_COMMANDS,
        "startsheepwars": {
            "description": "Start a SheepWars match with the players of the lobby",
            "usages": ["/startsheepwars <name: str>"],
            "permissions": [PERMISSION],
        },
        "stopsheepwars": {
            "description": "Stop a SheepWars match",
            "usages": ["/stopsheepwars <name: str>"],
            "permissions": [PERMISSION],
        },
        "hidesheepwars": {
            "description": "Set how deep the HidingSheep is buried",
            "usages": ["/hidesheepwars <depth: float>"],
            "permissions": [PERMISSION],
        },
        "givesheepwars": {
            "description": "Get every sheep during a match",
            "usages": ["/givesheepwars"],
            "permissions": [PERMISSION],
        },
    }

    permissions = {**ARENA_PERMISSIONS}

    def on_enable(self):
        self.matches = {}
        self.states = {}
        self.step = 0
        self.flock = Flock(self)
        self.magic = MagicWool(self)
        self.arenas = ArenaManager(self)
        self.arenas.can_remove = lambda name: name not in self.matches
        self.register_events(self)
        self.server.scheduler.run_task(self, self.tick, delay=20, period=20)
        self.server.scheduler.run_task(self, self.fast_tick, delay=1, period=1)
        self.server.scheduler.run_task(self, self.restore_dirty_arenas, delay=40)
        updater.start(self)

    def on_disable(self):
        for match in list(self.matches.values()):
            match.ended = True
            self.flock.clear(match)
            for name in list(match.players):
                self.release(name)
            if match.bar is not None:
                match.bar.remove_all()

    def restore_dirty_arenas(self):
        for name, arena in self.arenas.all().items():
            if arena.get("dirty"):
                size = arena["size"]
                areas = [f"swgame_{name}_{x}_{z}" for x in range(0, size[0], AREA) for z in range(0, size[2], AREA)]
                self.arenas.close_areas(areas, arena["dimension"], quiet=True)
                self.arenas.restore(name)

    def on_command(self, sender: CommandSender, command: Command, args: list[str]) -> bool:
        if command.name == "startsheepwars":
            self.command_start(sender, args[0].lower() if args else "")
            return True
        if command.name == "stopsheepwars":
            match = self.matches.get(args[0].lower() if args else "")
            if match is None or match.ended:
                sender.send_message("§cAucune partie en cours sur cette arène.")
            else:
                self.finish(match, None)
                sender.send_message(f"§aPartie arrêtée sur {match.name}.")
            return True
        if command.name == "hidesheepwars":
            try:
                depth = max(0.0, min(2.0, float(args[0])))
            except (IndexError, ValueError):
                sender.send_message("§cExemple : /hidesheepwars 1.24")
                return True
            self.arenas.data["hide_depth"] = depth
            self.arenas.save()
            self.flock.bury(depth)
            sender.send_message(f"§aProfondeur du HidingSheep : §f{depth}")
            return True
        if command.name == "givesheepwars":
            state = self.states.get(sender.name) if isinstance(sender, Player) else None
            if state is None or not state.alive:
                sender.send_message("§cDisponible uniquement en partie.")
            else:
                for kind in KINDS.values():
                    sender.inventory.add_item(self.flock.item(kind))
            return True
        return self.arenas.handle(sender, command.name, args)

    def command_start(self, sender, name):
        free = {arena["id"] for arena in self.mm_list_arenas() if arena["free"]}
        if name not in free:
            sender.send_message(f"§cArène indisponible. Libres : §f{', '.join(sorted(free)) or 'aucune'}")
            return
        players = [p.name for p in self.server.online_players
                   if LOBBY_TAG in p.scoreboard_tags and p.name not in self.states and not p.is_dead]
        random.shuffle(players)
        players = players[: MODES[self.arenas.get(name)["mode"]] * len(TEAMS)]
        if len(players) < 2:
            sender.send_message(f"§cIl faut au moins 2 joueurs avec le tag §f{LOBBY_TAG}§c.")
        elif self.mm_start_game(players, name):
            sender.send_message(f"§aPartie lancée sur {name} avec {len(players)} joueurs.")
        else:
            sender.send_message("§cLancement impossible (voir la console).")

    def free(self, name, arena):
        return self.arenas.complete(arena) and bool(arena.get("ready")) and not arena.get("dirty") and name not in self.matches

    def mm_list_arenas(self) -> list[dict]:
        return [{"id": name, "free": self.free(name, arena)} for name, arena in self.arenas.all().items()]

    def mm_start_game(self, players: list[str], arena_id: str) -> bool:
        arena = self.arenas.get(arena_id)
        if arena is None or not self.free(arena_id, arena):
            self.logger.warning(f"Unknown or busy SheepWars arena: {arena_id}")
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

    def start(self, name, arena, players):
        match = Match(name, arena)
        self.matches[name] = match
        arena["dirty"] = True
        self.arenas.save()
        match.areas = self.arenas.open_areas(f"swgame_{name}", arena["origin"], arena["size"], arena["dimension"])
        match.bar = self.server.create_boss_bar("§l§fSHEEP§dWARS", BarColor.PINK, BarStyle.SOLID)
        size = MODES[arena["mode"]]
        full = len(players) == size * len(TEAMS)
        slots = {team: 0 for team in TEAMS}
        for index, player in enumerate(players):
            team = TEAMS[index // size if full else index % len(TEAMS)]
            state = PlayerState(match, team, slots[team], player.game_mode, player.name_tag, (player.exp_level, player.exp_progress))
            slots[team] += 1
            match.players[player.name] = state
            self.states[player.name] = state
            player.add_scoreboard_tag(PLAYER_TAG)
            match.bar.add_player(player)
            self.spawn(player, state)
            player.send_message(f"§fTu es dans l'équipe {TEAM_NAMES[team]}")
            player.send_message("§7Clic droit : lancer en cloche. Clic gauche : tir tendu.")
        self.broadcast(match, "§bLa partie va commencer ! §fTu reçois des §emoutons spéciaux §fà lancer sur l'équipe adverse. "
                              f"Élimine tous ses joueurs en moins de §e{MATCH_SECONDS // 60} minutes §fpour gagner. "
                              "À la fin du temps, l'équipe avec le plus de joueurs en vie gagne !")
        self.update_hud(match)

    def spawn_point(self, state):
        spawns = state.match.arena["points"]["teams"][state.team]
        return spawns[state.slot % len(spawns)]

    def spawn(self, player, state):
        x, y, z, yaw = self.spawn_point(state)
        dimension = self.dimension(state.match.arena["dimension"])
        player.game_mode = GameMode.SURVIVAL
        player.teleport(Location(dimension, x, y, z, yaw=yaw, pitch=0.0))
        player.health = player.max_health
        strip(player)
        equip(player, state.team)
        self.update_name(player, state)

    def sound(self, player, name, pitch=1.0):
        player.play_sound(player.location, name, 1.0, pitch)

    def sound_at(self, match, position, name, pitch=1.0):
        where = Location(self.dimension(match.arena["dimension"]), *position)
        for player, _ in self.online(match):
            player.play_sound(where, name, 1.0, pitch)

    def show(self, match, particle, position):
        where = Location(self.dimension(match.arena["dimension"]), *position)
        for player, _ in self.online(match):
            player.spawn_particle(particle, where)

    def effect(self, match, name, effect, seconds, amplifier=0):
        self.arenas.command(match.arena["dimension"], f'effect "{name}" {effect} {seconds} {amplifier} true', quiet=True)

    @staticmethod
    def team_name(team):
        return TEAM_NAMES[team]

    def blame(self, state, attacker):
        state.last_attacker = attacker
        state.attacked_at = time.monotonic()

    def die(self, player, state, cause="est mort"):
        if not state.alive:
            return
        match = state.match
        state.alive = False
        self.sound(player, "note.bass", 0.5)
        recent = time.monotonic() - state.attacked_at < BLAME_SECONDS
        killer = state.last_attacker if recent and state.last_attacker != player.name else ""
        where = player.location
        self.show(match, "minecraft:totem_particle", (where.x, where.y + 1, where.z))
        if killer:
            match.kills[killer] = match.kills.get(killer, 0) + 1
            killer_state = match.players.get(killer)
            if killer_state is not None:
                killer_state.kills += 1
                killer_player = self.server.get_player(killer)
                if killer_player is not None:
                    self.sound(killer_player, "random.levelup")
                    killer_player.send_popup(f"§a+1 élimination §7({killer_state.kills})")
        color = TEAM_COLORS[state.team]
        self.broadcast(match, f"{color}{player.name} §7{cause}{f' à cause de §f{killer}' if killer else ''}")
        if not player.is_dead:
            self.spectate(player, state)
        player.send_title("§cÉliminé", "§7Tu regardes la fin de la partie", 5, 50, 10)
        self.update_hud(match)
        self.check_winner(match)

    def spectate(self, player, state):
        points = state.match.arena["points"]["spectator"]
        x, y, z, yaw = points[0] if points else self.spawn_point(state)
        dimension = self.dimension(state.match.arena["dimension"])
        strip(player)
        self.arenas.command(state.match.arena["dimension"], f'effect "{player.name}" clear', quiet=True)
        player.health = player.max_health
        player.exp_level = 0
        player.exp_progress = 0.0
        player.game_mode = GameMode.SPECTATOR
        player.teleport(Location(dimension, x, y if points else y + 15, z, yaw=yaw, pitch=45.0))

    def fast_tick(self):
        self.step += 1
        self.flock.tick()
        self.magic.tick(self.step)

    def tick(self):
        for match in list(self.matches.values()):
            if match.ended:
                self.celebrate(match)
                continue
            match.elapsed += 1
            if match.elapsed <= 0:
                self.countdown(match)
                continue
            if match.remaining == SUDDEN_DEATH_SECONDS:
                self.sudden_death(match)
            self.drop_sheep(match)
            self.magic.second(match)
            self.update_hud(match)
            if match.elapsed >= MATCH_SECONDS:
                self.finish(match, self.leader(match))

    def countdown(self, match):
        left = -match.elapsed
        colors = {5: "§a", 4: "§a", 3: "§e", 2: "§6", 1: "§c"}
        for player, _ in self.online(match):
            if left == 0:
                player.send_title("§aGO !", "§7Élimine l'équipe adverse", 0, 25, 10)
                self.sound(player, "note.pling", 2.0)
                self.sound(player, "mob.sheep.say")
            else:
                player.send_title(f"{colors.get(left, '§e')}{left}", "§l§fSHEEP§dWARS", 0, 20, 5)
                self.sound(player, "note.hat")

    def sudden_death(self, match):
        match.bar.color = BarColor.RED
        match.next_sheep = min(match.next_sheep, 1)
        for player, _ in self.online(match):
            player.send_title("§4§lMORT SUBITE", "§7Les moutons arrivent deux fois plus vite", 5, 50, 10)
            self.sound(player, "mob.enderdragon.growl")

    def drop_sheep(self, match):
        match.next_sheep -= 1
        if match.next_sheep <= 0:
            match.next_sheep = match.sheep_period
            for player, state in list(self.online(match)):
                if state.alive and not player.is_dead:
                    self.give_sheep(player, state)
                    player.inventory.add_item(ItemStack("minecraft:arrow", ARROWS_PER_SHEEP))
        for player, state in self.online(match):
            if state.alive:
                player.exp_level = match.next_sheep
                player.exp_progress = max(0.0, min(1.0, 1 - match.next_sheep / match.sheep_period))

    def give_sheep(self, player, state):
        kind = self.flock.pick(state.last_sheep) if state.last_sheep else KINDS["boom"]
        state.last_sheep = kind.key
        if player.inventory.add_item(self.flock.item(kind)):
            player.send_popup("§cInventaire plein, mouton perdu")
            return
        player.send_popup(f"§f+1 §l{kind.name}")
        self.sound(player, "random.pop", 1.2)

    def alive(self, match, team):
        return sum(1 for s in match.players.values() if s.alive and s.team == team)

    def update_hud(self, match):
        minutes, seconds = divmod(max(match.remaining, 0), 60)
        color = "§c" if match.remaining <= SUDDEN_DEATH_SECONDS else "§f"
        match.bar.title = f"§c§lROUGE {self.alive(match, 'red')} §r§8| {color}{minutes:02d}:{seconds:02d} §8| §9§l{self.alive(match, 'blue')} BLEU"
        match.bar.progress = max(0.0, min(1.0, match.remaining / MATCH_SECONDS))
        for player, state in self.online(match):
            if state.alive:
                self.update_name(player, state)

    def update_name(self, player, state):
        tag = name_tag(state.team, player.name, player.health)
        if player.name_tag != tag:
            player.name_tag = tag

    def leader(self, match):
        scores = {}
        for team in TEAMS:
            members = [(p, s) for p, s in self.online(match) if s.alive and s.team == team]
            scores[team] = (len(members), sum(p.health for p, _ in members))
        if scores["red"] == scores["blue"]:
            return None
        return max(scores, key=lambda team: scores[team])

    def check_winner(self, match):
        if match.ended:
            return
        standing = {s.team for s in match.players.values() if s.alive}
        if len(standing) <= 1:
            self.finish(match, next(iter(standing), None))

    def finish(self, match, winner):
        match.ended = True
        self.flock.clear(match)
        self.magic.vanish(match)
        title = f"Victoire {TEAM_NAMES[winner]}" if winner else "§7Égalité"
        match.winner = winner
        if match.bar is not None:
            match.bar.title = title
            match.bar.progress = 1.0
        ranking = sorted(match.kills.items(), key=lambda entry: -entry[1])[:3]
        for player, state in self.online(match):
            player.send_title(title, f"§7Éliminations : §f{state.kills}", 5, 80, 10)
            self.sound(player, "random.levelup" if state.team == winner else "note.bass")
            player.send_message("§8§m                                        ")
            player.send_message(f"  §l§fSHEEP§dWARS §r§8- {title}")
            for place, (name, kills) in enumerate(ranking, 1):
                player.send_message(f"  §e#{place} §f{name} §7- {kills} élimination{'s' if kills > 1 else ''}")
            player.send_message("§8§m                                        ")
        self.later(END_DELAY_TICKS, lambda: self.cleanup(match))

    def celebrate(self, match):
        for player, state in list(self.online(match)):
            if state.alive and state.team == match.winner:
                loc = player.location
                self.show(match, "minecraft:totem_particle", (loc.x, loc.y + 1.5, loc.z))
                self.sound(player, "firework.blast", random.uniform(0.8, 1.3))

    def cleanup(self, match):
        if self.matches.get(match.name) is not match:
            return
        names = list(match.players)
        for name in names:
            self.release(name)
        if match.bar is not None:
            match.bar.remove_all()
        self.matches.pop(match.name, None)
        self.arenas.close_areas(match.areas, match.arena["dimension"])
        self.arenas.restore(match.name)
        self.notify_matchmaking(match.name)
        self.leave_queue(names)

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
        if player is None:
            return
        if state.match.bar is not None:
            state.match.bar.remove_player(player)
        player.name_tag = state.previous_tag
        if player.is_dead:
            return
        self.send_to_lobby(player, state.previous_mode, state.previous_exp)

    def send_to_lobby(self, player, mode, exp=(0, 0.0)):
        player.game_mode = mode
        strip(player)
        self.arenas.command("overworld", f'effect "{player.name}" clear', quiet=True)
        player.exp_level, player.exp_progress = exp
        player.health = player.max_health
        dimension = self.dimension(LOBBY_WORLD)
        x, y, z = LOBBY_COORDS
        player.teleport(Location(dimension, x, y, z))
        player.remove_scoreboard_tag(PLAYER_TAG)

    def actors(self):
        """Live actors by id.

        Never keep an Actor between two ticks: once the game removes it, any use of it,
        even is_valid, crashes the server. Keep its id and look it up here instead.
        """
        return {actor.id: actor for actor in self.server.level.actors}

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

    def inside(self, match, pos):
        o, s = match.arena["origin"], match.arena["size"]
        return all(o[i] <= pos[i] < o[i] + s[i] for i in range(3))

    @event_handler
    def on_block_place(self, event: BlockPlaceEvent):
        if event.player.name in self.states:
            cancel(event)

    @event_handler
    def on_block_break(self, event: BlockBreakEvent):
        if event.player.name in self.states:
            cancel(event)

    @event_handler
    def on_actor_damage(self, event: ActorDamageEvent):
        victim = event.actor
        if not isinstance(victim, Player):
            if SHEEP_TAG in victim.scoreboard_tags:
                cancel(event)
            return
        state = self.states.get(victim.name)
        if state is None:
            return
        if not state.alive or state.match.ended or state.match.elapsed < 0:
            cancel(event)
            return
        attacker = event.damage_source.actor
        other = self.states.get(attacker.name) if isinstance(attacker, Player) else None
        if other is not None and other is not state:
            if other.match is not state.match or other.team == state.team or not other.alive:
                cancel(event)
                return
            self.blame(state, attacker.name)

    @event_handler
    def on_actor_knockback(self, event: ActorKnockbackEvent):
        if not isinstance(event.actor, Player):
            if SHEEP_TAG in event.actor.scoreboard_tags:
                cancel(event)
            return
        vector = self.flock.push(event.actor.name)
        if vector is not None:
            event.knockback = vector

    @event_handler
    def on_actor_explode(self, event: ActorExplodeEvent):
        if SHEEP_TAG in event.actor.scoreboard_tags:
            cancel(event)

    @event_handler
    def on_actor_spawn(self, event: ActorSpawnEvent):
        if self.matches and event.actor.type == "minecraft:arrow":
            self.magic.track(event.actor)

    @event_handler
    def on_player_interact(self, event: PlayerInteractEvent):
        player = event.player
        state = self.states.get(player.name)
        if state is None:
            return
        action = event.action
        left = action in (PlayerInteractEvent.Action.LEFT_CLICK_AIR, PlayerInteractEvent.Action.LEFT_CLICK_BLOCK)
        kind = self.flock.kind_of(event.item.type.id) if event.item is not None else None
        if kind is not None:
            cancel(event)
        if not state.alive or state.match.ended or state.match.elapsed < 0:
            return
        if left and event.has_block and state.match.magic is not None:
            block = event.block
            if (block.x, block.y, block.z) == state.match.magic:
                self.magic.claim(state.match, player.name)
                return
        if kind is not None and self.flock.throw(player, state, kind, left):
            name, item_type = player.name, event.item.type.id
            self.later(1, lambda: self.consume(name, item_type))

    def consume(self, name, item_type):
        player = self.server.get_player(name)
        if player is not None and name in self.states:
            take_one(player, item_type)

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
        if state is None or not state.alive:
            return
        if state.match.elapsed < 0 and not state.match.ended:
            self.freeze(event, state.match)
            return
        if event.to_location.y >= state.match.arena["origin"][1]:
            return
        if state.match.ended:
            x, y, z, yaw = (state.match.arena["points"]["spectator"] or [self.spawn_point(state)])[0]
            player.teleport(Location(self.dimension(state.match.arena["dimension"]), x, y, z, yaw=yaw))
            return
        self.die(player, state, "est tombé dans le vide")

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
            if PLAYER_TAG in player.scoreboard_tags:
                self.send_to_lobby(player, GameMode.ADVENTURE)
        elif not state.alive:
            self.spectate(player, state)

    @event_handler
    def on_player_join(self, event: PlayerJoinEvent):
        name = event.player.name
        self.later(20, lambda: self.after_respawn(name))

    @event_handler
    def on_player_quit(self, event: PlayerQuitEvent):
        player = event.player
        state = self.states.pop(player.name, None)
        if state is None:
            return
        match = state.match
        match.players.pop(player.name, None)
        if match.bar is not None:
            match.bar.remove_player(player)
        self.broadcast(match, f"{TEAM_COLORS[state.team]}{player.name} §7a quitté la partie.")
        self.check_winner(match)

    @event_handler
    def on_drop(self, event: PlayerDropItemEvent):
        state = self.states.get(event.player.name)
        if state is not None and event.item.type.id in WEAPONS:
            cancel(event)

    @event_handler
    def on_pickup(self, event: PlayerPickupItemEvent):
        state = self.states.get(event.player.name)
        if state is not None and not state.alive:
            cancel(event)

    @event_handler
    def on_interact_actor(self, event: PlayerInteractActorEvent):
        if SHEEP_TAG in event.actor.scoreboard_tags:
            cancel(event)
