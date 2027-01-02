from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple, Union
import json
import math
import time

from endstone.boss import BarColor, BarStyle
from endstone.command import Command, CommandSender, CommandSenderWrapper
from endstone.event import (
    event_handler,
    ActorDamageEvent,
    BlockBreakEvent,
    BlockPlaceEvent,
    PlayerDeathEvent,
    PlayerInteractEvent,
    PlayerJoinEvent,
    PlayerMoveEvent,
    PlayerQuitEvent,
    PlayerRespawnEvent,
)
from endstone.form import ModalForm, Slider
from endstone.inventory import ItemStack
from endstone.level import Dimension, Location
from endstone.nbt import CompoundTag, IntTag
from endstone.plugin import Plugin

from . import updater
from .arenas import MODES, ArenaManager, make_arena_commands

RED_TERRACOTTA = "minecraft:red_terracotta"
BLUE_TERRACOTTA = "minecraft:blue_terracotta"
WHITE_CONCRETE = "minecraft:white_concrete"
TEAM_TERRACOTTAS = {RED_TERRACOTTA, BLUE_TERRACOTTA}
PLACEABLE_TYPES = {RED_TERRACOTTA, BLUE_TERRACOTTA, WHITE_CONCRETE}
MAX_POINTS = 5
NON_SCORING_HOLES = {"none", "void"}
ARENA_LEAVE_MARGIN = 10
_ARENA_COMMANDS, _ARENA_PERMISSIONS = make_arena_commands("bridge")

DEFAULT_BLOCKS_PER_LIFE = 128
DEFAULT_GOLDEN_APPLES = 5
DEFAULT_ARROWS = 5

KIT_SETTINGS_FILENAME = "kit_settings.json"
ACTIVE_MATCHES_STATE_FILENAME = "active_matches_state.json"
PENDING_INVENTORY_RESET_FILENAME = "pending_inventory_reset.json"

KIT_SLOT_SWORD = 0
KIT_SLOT_APPLE = 1
KIT_SLOT_BLOCKS_A = 2
KIT_SLOT_BOW = 3
KIT_SLOT_BLOCKS_B = 4
KIT_SLOT_PICKAXE = 5
KIT_SLOT_ARROWS = 8
MAX_STACK_SIZE = 64

SPAWN_WORLD = "Overworld"
SPAWN_COORDS = (-24.52, 37.00, 85.61)
SPAWN_PROXIMITY_RADIUS = 15.0

YAW_EAST = 270.0
YAW_WEST = 90.0

TEAM_CHAT_COLOR = {"red": "\u00a7c", "blue": "\u00a79"}
DEFAULT_CHAT_COLOR = "\u00a77"

TEAM_TITLE_COLOR = {"Red": "\u00a74", "Blue": "\u00a71"}
TITLE_FADE_IN = 5
TITLE_STAY = 30
TITLE_FADE_OUT = 5

TEAM_TAG_LABEL = {"red": "\u00a74[RED]", "blue": "\u00a79[BLUE]"}

HP_COLOR_TIER_1 = "\u00a7a"
HP_COLOR_TIER_2 = "\u00a7e"
HP_COLOR_TIER_3 = "\u00a76"
HP_COLOR_TIER_4 = "\u00a7c"
HP_THRESHOLD_TIER_1 = 16
HP_THRESHOLD_TIER_2 = 11
HP_THRESHOLD_TIER_3 = 6
HEART_SYMBOL = "\u2764"

COMBAT_LOG_WINDOW_SECONDS = 5.0

POST_RESPAWN_INVULN_SECONDS = 2
EFFECT_AMPLIFIER = 255

VOID_DEDUP_TICKS = 10

VOID_FALL_DAMAGE = 1000

GOAL_SOUND = "note.bell"

MATCH_DURATION_SECONDS = 600
TIME_REMINDER_INTERVAL_SECONDS = 120
LAST_SECONDS = 120

NAME_TAG_UPDATE_PERIOD_TICKS = 10

RECONNECT_WAIT_SECONDS = 120
RECONNECT_CHECK_PERIOD_TICKS = 20

RECO_WATCH_DURATION_SECONDS = 20.0
RECO_MAP_LEAVE_RADIUS = 40.0
RECO_TP_1_TICKS = 60
RECO_TP_2_TICKS = 120
RECO_TP_3_TICKS = 160
RECO_TP_4_TICKS = 200
RECO_RECOVERY_PERIOD_TICKS = 20
RECO_RECOVERY_TP_DELAYS = (60, 120, 160, 200)

MATCHMAKING_PLUGIN_NAME = "matchmaking"
MATCHMAKING_END_CALLBACK = "handle_bridge_match_end"
MATCHMAKING_LEAVE_COMMAND = "leave"

RANK_PLUGIN_NAME = "omnirank"
RANK_LOOKUP_METHOD = "get_player_rank_tag"
RANK_SUSPEND_METHOD = "suspend_rank_display"
RANK_RESTORE_METHOD = "restore_rank_display"

RECO_MODES_2V2_3V3 = {"Duo", "Trio"}

PENDING_RESPAWN_TEAM: Dict[str, str] = {}


def _to_signed_32(value: int) -> int:
    value &= 0xFFFFFFFF
    if value >= 0x80000000:
        value -= 0x100000000
    return value


RED_ARMOR_COLOR = _to_signed_32(0xFF993333)
BLUE_ARMOR_COLOR = _to_signed_32(0xFF3333CC)

@dataclass
class BridgeMatch:
    lobby_name: str
    world: str
    red_spawns: tuple
    blue_spawns: tuple
    red_yaw: float
    blue_yaw: float
    origin: tuple
    size: tuple
    goals: dict
    red_players: Set[str] = field(default_factory=set)
    blue_players: Set[str] = field(default_factory=set)
    red_score: int = 0
    blue_score: int = 0
    started: bool = False
    frozen: bool = False
    ended: bool = False
    freeze_task: Optional[object] = None
    block_history: Dict[Tuple[int, int, int], str] = field(default_factory=dict)
    pending_hole_fall: Dict[str, str] = field(default_factory=dict)
    match_tag: Optional[str] = None
    player_spawn_index: Dict[str, int] = field(default_factory=dict)
    start_time: float = 0.0
    timer_task: Optional[object] = None
    last_reminder_elapsed: int = 0
    name_tag_task: Optional[object] = None
    mode: str = "Duel"
    disconnected_players: Dict[str, float] = field(default_factory=dict)
    reco_task: Optional[object] = None
    zone_preloaded: bool = False
    reco_watch_until: Dict[str, float] = field(default_factory=dict)
    reco_recovery_task: Optional[object] = None
    bar: Optional[object] = None



class BridgePlugin(Plugin):
    api_version = "0.11"

    commands = {
        "bridgevoid": {
            "description": "Handles a player falling into a Bridge hole.",
            "usages": [
                "/bridgevoid <hole: string> <player: string>"
            ],
            "permissions": ["bridge.command.void"],
        },
        "bridgekitedit": {
            "description": "Opens a menu to edit the shared Bridge kit quantities.",
            "usages": ["/bridgekitedit"],
            "permissions": ["bridge.command.kitedit"],
        },
        **_ARENA_COMMANDS,
    }

    permissions = {
        "bridge.command.void": {
            "description": "Allows /bridgevoid.",
            "default": "op",
        },
        "bridge.command.kitedit": {
            "description": "Allows editing the shared Bridge kit.",
            "default": "op",
        },
        **_ARENA_PERMISSIONS,
    }

    def on_enable(self):
        self._silent_sender = None
        self.pending_crash_cleanup: Set[str] = set(self.load_pending_inventory_reset())
        self.arena_manager = ArenaManager(self, "bridge")
        self.arena_manager.can_remove = lambda name: not self.is_lobby_running(name)
        self.recover_from_crash()

        self.active_matches: Dict[str, BridgeMatch] = {}
        self.player_to_match: Dict[str, str] = {}
        self.player_to_team: Dict[str, str] = {}
        self.frozen_players: Set[str] = set()
        self.pending_void_respawns: Set[str] = set()
        self.pending_reconnect_clear: Set[str] = set()
        self.last_attacker: Dict[str, Tuple[str, float]] = {}
        self.invulnerable_until: Dict[str, float] = {}
        self.kit_blocks = DEFAULT_BLOCKS_PER_LIFE
        self.kit_golden_apples = DEFAULT_GOLDEN_APPLES
        self.kit_arrows = DEFAULT_ARROWS
        self.load_kit_settings()
        self.register_events(self)
        self.reco_recovery_task = self.server.scheduler.run_task(
            self,
            self.check_reco_recovery,
                delay=RECO_RECOVERY_PERIOD_TICKS,
                period=RECO_RECOVERY_PERIOD_TICKS,
)
        self.logger.info("TheBridge enabled.")
        updater.start(self)

    def get_active_state_path(self):
        return self.data_folder / ACTIVE_MATCHES_STATE_FILENAME

    def get_pending_inventory_path(self):
        return self.data_folder / PENDING_INVENTORY_RESET_FILENAME

    def load_pending_inventory_reset(self) -> list:
        path = self.get_pending_inventory_path()
        try:
            if path.exists():
                with open(path, "r", encoding="utf-8") as f:
                    return json.load(f)
        except (json.JSONDecodeError, OSError) as error:
            self.logger.warning(f"Could not read {PENDING_INVENTORY_RESET_FILENAME}: {error}")
        return []

    def save_pending_inventory_reset(self, names: list):
        path = self.get_pending_inventory_path()
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(names, f, ensure_ascii=False, indent=2)
        except OSError as error:
            self.logger.warning(f"Could not write {PENDING_INVENTORY_RESET_FILENAME}: {error}")

    def mark_pending_inventory_reset(self, player_name: str):
        self.pending_crash_cleanup.add(player_name)
        names = self.load_pending_inventory_reset()
        if player_name not in names:
            names.append(player_name)
            self.save_pending_inventory_reset(names)

    def clear_pending_inventory_reset(self, player_name: str):
        names = self.load_pending_inventory_reset()
        if player_name in names:
            names.remove(player_name)
            self.save_pending_inventory_reset(names)

    def load_active_matches_state(self) -> dict:
        path = self.get_active_state_path()
        try:
            if path.exists():
                with open(path, "r", encoding="utf-8") as f:
                    return json.load(f)
        except (json.JSONDecodeError, OSError) as error:
            self.logger.warning(f"Could not read {ACTIVE_MATCHES_STATE_FILENAME}: {error}")
        return {}

    def save_active_matches_state(self):
        path = self.get_active_state_path()
        state = {}
        for lobby_name, match in self.active_matches.items():
            if match.ended:
                continue
            state[lobby_name] = {
                "players": sorted(match.red_players | match.blue_players),
                "match_tag": match.match_tag,
                "world": match.world,
            }
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(state, f, ensure_ascii=False, indent=2)
        except OSError as error:
            self.logger.warning(f"Could not write {ACTIVE_MATCHES_STATE_FILENAME}: {error}")

    def recover_from_crash(self):
        state = self.load_active_matches_state()
        if not state:
            return

        self.logger.warning(
            f"[Thebridge] {len(state)} match(es) were still active on last shutdown "
            f"(likely a crash). Resetting affected maps and players."
        )

        for lobby_name, data in state.items():
            arena = self.arena_manager.arenas().get(lobby_name)
            if arena is not None:
                areas = [f"bridgepreload{lobby_name}_{x}" for x in range(0, arena["size"][0], 128)]
                self.arena_manager.close_areas(areas, arena["dimension"])

            self.arena_manager.reload(lobby_name)

            match_tag = data.get("match_tag")
            for player_name in data.get("players", []):
                self.pending_crash_cleanup.add(player_name)
                self.dispatch_silent_command(f'tag "{player_name}" remove {lobby_name}')
                if match_tag:
                    self.dispatch_silent_command(f'tag "{player_name}" remove {match_tag}')

        try:
            self.get_active_state_path().unlink(missing_ok=True)
        except OSError as error:
            self.logger.warning(f"Could not clear {ACTIVE_MATCHES_STATE_FILENAME}: {error}")

    def team_is_fully_offline(self, match: BridgeMatch, team: str) -> bool:
        roster = match.red_players if team == "red" else match.blue_players
        if not roster:
            return False
        return all(self.server.get_player(name) is None for name in roster)

    def check_team_forfeit(self, lobby_name: str) -> bool:
        match = self.active_matches.get(lobby_name)
        if match is None or match.ended or match.mode not in RECO_MODES_2V2_3V3:
            return False

        for team, roster in (("red", match.red_players), ("blue", match.blue_players)):
            if roster and self.team_is_fully_offline(match, team):
                any_name = next(iter(roster))
                self.send_match_message(
                    lobby_name,
                    f"\u00a7cAll players from team {team.capitalize()} are disconnected. \u00a76Forfeit!",
                )
                self.end_match_by_forfeit(lobby_name, any_name)
                return True
        return False

    def check_reco_recovery(self):
        now = time.monotonic()

        for lobby_name, match in list(self.active_matches.items()):
            if match.ended or match.mode not in RECO_MODES_2V2_3V3:
                continue

            if self.check_team_forfeit(lobby_name):
                continue

            for player_name in list(match.red_players | match.blue_players):
                player = self.server.get_player(player_name)

                if player is None:
                    if player_name not in match.disconnected_players:
                        match.disconnected_players[player_name] = now
                    continue

                if player_name not in match.disconnected_players:
                    continue

                disconnected_at = match.disconnected_players[player_name]
                if now - disconnected_at > RECONNECT_WAIT_SECONDS:
                    continue

                team = self.player_to_team.get(player_name)
                if team is None:
                    if player_name in match.red_players:
                        team = "red"
                    elif player_name in match.blue_players:
                        team = "blue"
                    else:
                        continue
                    self.player_to_team[player_name] = team

                match.disconnected_players.pop(player_name, None)
                match.reco_watch_until[player_name] = now + RECO_WATCH_DURATION_SECONDS
                self.start_reco_recovery(lobby_name, match, player_name, team)

    def start_reco_recovery(self, lobby_name: str, match: BridgeMatch, player_name: str, team: str):
        def recover():
            if self.player_to_match.get(player_name) != lobby_name:
                return

            player = self.server.get_player(player_name)
            current_match = self.active_matches.get(lobby_name)

            if player is None:
                return

            if current_match is None or current_match.ended:
                return

            coords = self.get_player_spawn(current_match, player_name, team)
            yaw = current_match.red_yaw if team == "red" else current_match.blue_yaw
            world = self.get_dimension_safe(current_match.world)

            if world is None:
                return

            try:
                player.teleport(
                    Location(
                        world,
                        coords[0],
                        coords[1],
                        coords[2],
                        yaw=yaw,
                        pitch=0.0,
                    )
                )
            except Exception as error:
                self.logger.warning(
                    f"[Reco] Recovery TP failed for {player_name}: {error}"
                )
                return

            self.give_kit(player, team)

            try:
                player.health = player.max_health
            except Exception:
                pass

            self.set_player_spawnpoint(
                player,
                coords[0],
                coords[1],
                coords[2],
            )

            self.apply_post_respawn_protection(player)
            self.logger.info(
                f"[Reco] Recovery TP executed for {player_name} in {lobby_name}."
            )

        player = self.server.get_player(player_name)
        if player is not None:
            player.send_message(
                "§aYou reconnected in time! You are back in the match."
            )

        for delay in RECO_RECOVERY_TP_DELAYS:
            self.server.scheduler.run_task(
                self,
                recover,
                delay=delay,
                period=0,
            )

    def recover_reconnected_player(
        self,
        lobby_name: str,
        match: BridgeMatch,
        player,
        player_name: str,
        team: str,
    ):
        player.send_message(
            "§aReconnexion détectée. "
            "§7Retour dans la partie en cours..."
        )

        self.send_match_message(
            lobby_name,
            f"§a{player_name} has reconnected and is back in the match!"
        )

        def tp_match():
            current_player = self.server.get_player(player_name)
            current_match = self.active_matches.get(lobby_name)

            if current_player is None:
                return

            if current_match is None or current_match.ended:
                return

            coords = self.get_player_spawn(
                current_match,
                player_name,
                team,
            )

            x, y, z = coords
            yaw = (
                current_match.red_yaw
                if team == "red"
                else current_match.blue_yaw
            )

            world = self.get_dimension_safe(current_match.world)

            if world is None:
                return

            try:
                current_player.teleport(
                    Location(
                        world,
                        x,
                        y,
                        z,
                        yaw=yaw,
                        pitch=0.0,
                    )
            )
            except Exception as error:
                self.logger.warning(
                    f"[Reco] Recovery TP failed for {player_name}: {error}"
                )
                return

            self.give_kit(current_player, team)

            try:
                current_player.health = current_player.max_health
            except Exception:
                pass

            self.set_player_spawnpoint(
                current_player,
                x,
                y,
                z,
            )

            self.apply_post_respawn_protection(current_player)
            self.logger.info(
                f"[Reco] Recovery TP executed for {player_name} in {lobby_name}."
            )

        player.send_message(
            "§aYou reconnected in time! You are back in the match."
        )

        self.send_match_message(
            lobby_name,
            f"§a{player_name} has reconnected and is back in the match!"
        )

        for delay in (60, 120, 160, 200):
            self.server.scheduler.run_task(
                self,
                tp_match,
                delay=delay,
                period=0,
            )

    def on_disable(self):
        if getattr(self, "reco_recovery_task", None) is not None:
            try:
                self.reco_recovery_task.cancel()
            except Exception:
                pass
            self.reco_recovery_task = None

        for lobby_name in list(self.active_matches.keys()):
            try:
                self.end_match(lobby_name, "None", "server_shutdown")
            except Exception as error:
                self.logger.warning(f"Could not cleanly end match {lobby_name} on disable: {error}")

        try:
            self.server.scheduler.cancel_tasks(self)
        except Exception:
            pass

        self.active_matches.clear()
        self.player_to_match.clear()
        self.player_to_team.clear()
        self.frozen_players.clear()
        self.pending_void_respawns.clear()
        self.last_attacker.clear()
        self.invulnerable_until.clear()

    # ------------------------------------------------------------------
    # Matchmaking-facing API
    # ------------------------------------------------------------------

    def get_plugin_api(self):
        return self

    def is_lobby_running(self, lobby_name: str) -> bool:
        match = self.active_matches.get(lobby_name)
        return match is not None and not match.ended

    def get_active_match_info(self, lobby_name: str) -> Optional[dict]:
        match = self.active_matches.get(lobby_name)
        if match is None:
            return None
        return {
            "lobby_name": match.lobby_name,
            "started": match.started,
            "ended": match.ended,
            "frozen": match.frozen,
            "red_players": sorted(match.red_players),
            "blue_players": sorted(match.blue_players),
            "red_score": match.red_score,
            "blue_score": match.blue_score,
        }

    def mm_list_arenas(self) -> List[dict]:
        return [
            {"id": name, "free": not self.is_lobby_running(name)}
            for name in self.arena_manager.arenas()
        ]

    def mm_start_game(self, players: List[str], arena_id: str) -> bool:
        arena = self.arena_manager.arenas().get(arena_id)
        if arena is None or arena_id in self.active_matches:
            self.logger.warning(f"Unknown or busy Bridge arena: {arena_id}")
            return False

        expected = MODES[arena["mode"]] * 2
        if len(players) != expected or len(set(players)) != len(players):
            self.logger.warning(
                f"Cannot start {arena_id}: expected {expected} different players, got {players}."
            )
            return False

        for name in players:
            if self.server.get_player(name) is None or name in self.player_to_match:
                self.logger.warning(f"Cannot start {arena_id}: {name} is offline or already in a match.")
                return False

        return self.start_match(arena_id, list(players))

    def mm_remove_player(self, player: str) -> None:
        lobby_name = self.player_to_match.get(player)
        match = self.active_matches.get(lobby_name) if lobby_name else None
        if match is None or match.ended:
            return

        # Retirer le joueur de toutes les données de la partie.
        match.red_players.discard(player)
        match.blue_players.discard(player)
        match.disconnected_players.pop(player, None)
        match.reco_watch_until.pop(player, None)
        match.pending_hole_fall.pop(player, None)
        self.player_to_match.pop(player, None)
        self.player_to_team.pop(player, None)
        self.frozen_players.discard(player)
        self.pending_void_respawns.discard(player)
        self.last_attacker.pop(player, None)
        self.invulnerable_until.pop(player, None)
        PENDING_RESPAWN_TEAM.pop(player, None)

        # Remettre le joueur au spawn, ou le faire à sa prochaine connexion.
        online = self.server.get_player(player)
        if online is not None:
            match.bar.remove_player(online)
        if online is None:
            self.mark_pending_inventory_reset(player)
        else:
            self.clear_match_tag(match, {player})
            self.reset_player_for_lobby(online)
        self.restore_player_rank(player)
        self.save_active_matches_state()

        self.send_match_message(lobby_name, f"\u00a7e{player} \u00a7cleft the match.")

        if not match.red_players:
            self.end_match(lobby_name, "Blue", "player_removed")
        elif not match.blue_players:
            self.end_match(lobby_name, "Red", "player_removed")
        else:
            self.check_team_forfeit(lobby_name)

    def leave_queue(self, names):
        """Run the matchmaking plugin's /leave for the players of a finished match."""
        if self.server.plugin_manager.get_plugin(MATCHMAKING_PLUGIN_NAME) is None:
            return
        for name in names:
            player = self.server.get_player(name)
            if player is None or name in self.player_to_match:
                continue
            try:
                player.perform_command(MATCHMAKING_LEAVE_COMMAND)
            except Exception as error:
                self.logger.warning(f"Could not remove {name} from the queue: {error}")

    def notify_matchmaking_match_end(self, lobby_name: str):
        try:
            plugin_manager = self.server.plugin_manager
            matchmaking = plugin_manager.get_plugin(MATCHMAKING_PLUGIN_NAME)
        except Exception as error:
            self.logger.warning(f"Could not look up matchmaking plugin: {error}")
            return

        if matchmaking is None:
            return

        callback = getattr(matchmaking, MATCHMAKING_END_CALLBACK, None)
        if callback is None:
            return

        try:
            callback(lobby_name)
        except Exception as error:
            self.logger.warning(f"Matchmaking callback {MATCHMAKING_END_CALLBACK} failed for {lobby_name}: {error}")

    # ------------------------------------------------------------------
    # Rank plugin integration: suspend the player's rank tag while a
    # Bridge match is running, and restore it once the match ends.
    # ------------------------------------------------------------------

    def _get_rank_plugin(self):
        try:
            return self.server.plugin_manager.get_plugin(RANK_PLUGIN_NAME)
        except Exception as error:
            self.logger.warning(f"Could not look up rank plugin: {error}")
            return None

    def get_player_rank_tag(self, player_name: str) -> str:
        rank_plugin = self._get_rank_plugin()
        if rank_plugin is None:
            return ""
        lookup = getattr(rank_plugin, RANK_LOOKUP_METHOD, None)
        if lookup is None:
            return ""
        try:
            tag = lookup(player_name)
            return tag if isinstance(tag, str) else ""
        except Exception as error:
            self.logger.warning(f"Rank lookup failed for {player_name}: {error}")
            return ""

    def suspend_player_rank(self, player_name: str):
        rank_plugin = self._get_rank_plugin()
        if rank_plugin is None:
            return
        suspend = getattr(rank_plugin, RANK_SUSPEND_METHOD, None)
        if suspend is None:
            return
        try:
            suspend(player_name)
        except Exception as error:
            self.logger.warning(f"Could not suspend rank for {player_name}: {error}")

    def restore_player_rank(self, player_name: str):
        if player_name in self.player_to_match:
            return

        rank_plugin = self._get_rank_plugin()
        if rank_plugin is None:
            return

        restore = getattr(rank_plugin, RANK_RESTORE_METHOD, None)
        if restore is None:
            return

        try:
            restore(player_name)
        except Exception as error:
            self.logger.warning(
                f"Could not restore rank for {player_name}: {error}"
            )

    # ------------------------------------------------------------------
    # Silent command dispatch (keeps console clean without touching
    # the sendcommandfeedback gamerule)
    # ------------------------------------------------------------------

    def _on_silent_output(self, _message):
        pass

    def get_silent_sender(self) -> CommandSenderWrapper:
        if self._silent_sender is None:
            self._silent_sender = CommandSenderWrapper(
                self.server.command_sender,
                on_message=self._on_silent_output,
                on_error=self._on_silent_output,
            )
        return self._silent_sender

    def dispatch_silent_command(self, command: str):
        try:
            self.server.dispatch_command(self.get_silent_sender(), command)
        except Exception as error:
            self.logger.warning(f"Could not dispatch silent command '{command}': {error}")

    # ------------------------------------------------------------------
    # Kit settings persistence
    # ------------------------------------------------------------------

    def get_kit_settings_path(self):
        return self.data_folder / KIT_SETTINGS_FILENAME

    def load_kit_settings(self):
        path = self.get_kit_settings_path()
        if not path.exists():
            return
        try:
            with open(path, "r", encoding="utf-8") as file:
                data = json.load(file)
            self.kit_blocks = int(data.get("blocks", self.kit_blocks))
            self.kit_golden_apples = int(data.get("golden_apples", self.kit_golden_apples))
            self.kit_arrows = int(data.get("arrows", self.kit_arrows))
        except Exception as error:
            self.logger.warning(f"Could not load kit settings: {error}")

    def save_kit_settings(self):
        path = self.get_kit_settings_path()
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "w", encoding="utf-8") as file:
                json.dump(
                    {
                        "blocks": self.kit_blocks,
                        "golden_apples": self.kit_golden_apples,
                        "arrows": self.kit_arrows,
                    },
                    file,
                )
        except Exception as error:
            self.logger.warning(f"Could not save kit settings: {error}")

    def get_dimension_safe(self, world_name: str):
        level = self.server.level
        try:
            dimension = level.get_dimension(world_name)
            if dimension is not None:
                return dimension
        except Exception:
            pass

        target = world_name.lower()
        for dimension in level.dimensions:
            if dimension.name.lower() == target:
                return dimension

        type_map = {
            "overworld": Dimension.Type.OVERWORLD,
            "nether": Dimension.Type.NETHER,
            "end": Dimension.Type.THE_END,
            "the_end": Dimension.Type.THE_END,
        }
        wanted_type = type_map.get(target)
        if wanted_type is not None:
            for dimension in level.dimensions:
                if dimension.type == wanted_type:
                    return dimension
        return None

    def resolve_target_players(self, sender: CommandSender, args: List[str], index: int) -> List:
        if len(args) <= index:
            return []

        target = args[index]
        online = self.server.online_players

        if target == "@a":
            return list(online)

        if target in ("@s", "@p"):
            if getattr(sender, "name", None) != "Server":
                return [sender]
            return []

        for player in online:
            if player.name.lower() == target.lower():
                return [player]

        player = self.server.get_player(target)
        return [player] if player is not None else []

    def open_kit_edit_menu(self, player):
        form = ModalForm(
            title="Bridge Kit Editor",
            controls=[
                Slider(
                    label="Blocks per life",
                    min=1,
                    max=256,
                    step=1,
                    default_value=self.kit_blocks,
                ),
                Slider(
                    label="Golden apples",
                    min=0,
                    max=16,
                    step=1,
                    default_value=self.kit_golden_apples,
                ),
                Slider(
                    label="Arrows",
                    min=0,
                    max=64,
                    step=1,
                    default_value=self.kit_arrows,
                ),
            ],
            submit_button="Save",
            on_submit=self.on_kit_edit_submit,
        )
        try:
            player.send_form(form)
        except Exception as error:
            self.logger.warning(f"Could not open kit edit menu for {player.name}: {error}")

    def on_kit_edit_submit(self, player, json_data: str):
        try:
            values = json.loads(json_data)
            blocks, apples, arrows = values
            self.kit_blocks = int(blocks)
            self.kit_golden_apples = int(apples)
            self.kit_arrows = int(arrows)
            self.save_kit_settings()
            player.send_message(
                f"\u00a7aBridge kit updated: \u00a7f{self.kit_blocks} blocks, "
                f"{self.kit_golden_apples} golden apples, {self.kit_arrows} arrows. "
                f"\u00a77This applies to every mode and map, and is now saved permanently."
            )
        except Exception as error:
            self.logger.warning(f"Could not apply kit edit submitted by {getattr(player, 'name', '?')}: {error}")

    def get_lobby_number(self, lobby_name: str) -> str:
        digits = "".join(ch for ch in lobby_name if ch.isdigit())
        return digits[-2:].zfill(2) if digits else "01"

    def get_match_tag_for(self, lobby_name: str) -> str:
        arena = self.arena_manager.arenas().get(lobby_name)
        mode = arena["mode"].capitalize() if arena else "Duel"
        return f"Bridge{mode}{self.get_lobby_number(lobby_name)}"

    def apply_match_tags(self, match: BridgeMatch, player_names: Set[str]):
        for name in player_names:
            player = self.server.get_player(name)
            if player is None:
                continue
            try:
                player.remove_scoreboard_tag(match.lobby_name)
            except Exception as error:
                self.logger.warning(f"Could not remove tag {match.lobby_name} from {name}: {error}")
            try:
                player.add_scoreboard_tag(match.match_tag)
            except Exception as error:
                self.logger.warning(f"Could not add tag {match.match_tag} to {name}: {error}")

    def clear_match_tag(self, match: BridgeMatch, player_names: Set[str]):
        if match.match_tag is None:
            return
        for name in player_names:
            player = self.server.get_player(name)
            if player is None:
                continue
            try:
                player.remove_scoreboard_tag(match.match_tag)
            except Exception as error:
                self.logger.warning(f"Could not remove tag {match.match_tag} from {name}: {error}")

    def preload_match_zone(self, match: BridgeMatch):
        if match.zone_preloaded:
            return
        match.zone_preloaded = True

        self.arena_manager.open_areas(
            f"bridgepreload{match.lobby_name}", match.origin, match.size, match.world
        )

    def unload_match_zone(self, match: BridgeMatch):
        if not match.zone_preloaded:
            return
        areas = [f"bridgepreload{match.lobby_name}_{x}" for x in range(0, match.size[0], 128)]
        self.arena_manager.close_areas(areas, match.world)
        match.zone_preloaded = False

    def start_match(self, lobby_name: str, player_names: List[str]) -> bool:
        if lobby_name in self.active_matches:
            self.logger.warning(f"Lobby {lobby_name} already has a match running.")
            return False

        arena = self.arena_manager.arenas().get(lobby_name)
        if arena is None:
            self.logger.warning(f"Unknown Bridge arena: {lobby_name}")
            return False

        players = []
        for name in player_names:
            player = self.server.get_player(name)
            if player is not None:
                players.append(player)

        if len(players) < 2:
            self.logger.warning(f"Cannot start {lobby_name}: fewer than two players.")
            return False

        spawns = arena["spawns"]
        match = BridgeMatch(
            lobby_name=lobby_name,
            world=arena["dimension"],
            red_spawns=tuple(tuple(p[:3]) for p in spawns["red"]),
            blue_spawns=tuple(tuple(p[:3]) for p in spawns["blue"]),
            red_yaw=spawns["red"][0][3],
            blue_yaw=spawns["blue"][0][3],
            origin=tuple(arena["origin"]),
            size=tuple(arena["size"]),
            goals=arena["goals"],
            mode=arena["mode"].capitalize(),
        )

        red_index = 0
        blue_index = 0
        for index, player in enumerate(players):
            if index % 2 == 0:
                match.red_players.add(player.name)
                self.player_to_team[player.name] = "red"
                match.player_spawn_index[player.name] = red_index
                red_index += 1
            else:
                match.blue_players.add(player.name)
                self.player_to_team[player.name] = "blue"
                match.player_spawn_index[player.name] = blue_index
                blue_index += 1
            self.player_to_match[player.name] = lobby_name
            self.suspend_player_rank(player.name)

        match.match_tag = self.get_match_tag_for(lobby_name)
        match.start_time = time.monotonic()

        self.active_matches[lobby_name] = match
        match.started = True

        self.save_active_matches_state()

        self.preload_match_zone(match)

        all_names = match.red_players | match.blue_players
        self.apply_match_tags(match, all_names)

        max_points = MAX_POINTS
        self.send_match_message(
            lobby_name,
            f"\u00a7bThe game is about to begin. \u00a7fFirst team to reach \u00a7e{max_points} points "
            f"\u00a7fin under \u00a7e10 minutes \u00a7fwins!",
        )

        self.reset_players_to_team_spawns(lobby_name, set_spawnpoint=True)
        self.freeze_match(lobby_name, 3)
        match.bar = self.server.create_boss_bar("", BarColor.BLUE, BarStyle.SOLID)
        self.update_bar(match)
        self.start_match_timer(lobby_name)
        self.start_name_tag_updates(lobby_name)
        return True

    def end_match(self, lobby_name: str, winner: str, reason: str):
        match = self.active_matches.get(lobby_name)
        if match is None or match.ended:
            return

        match.ended = True
        self.stop_match_timer(match)
        self.stop_name_tag_updates(match)
        self.stop_reco_watch(match)
        self.unfreeze_match(lobby_name)
        self.send_match_message(lobby_name, f"\u00a76Game over \u00a77- \u00a7fWinner: \u00a7e{winner}")

        title_color = TEAM_TITLE_COLOR.get(winner)
        if title_color is not None:
            for player in self.get_match_players(lobby_name):
                try:
                    player.send_title(
                        f"{title_color}{winner.upper()} TEAM",
                        "\u00a7gWINNER",
                        TITLE_FADE_IN,
                        TITLE_STAY,
                        TITLE_FADE_OUT,
                    )
                except Exception as error:
                    self.logger.warning(f"Could not show win title to {player.name}: {error}")

        for player in self.get_match_players(lobby_name):
            self.reset_player_for_lobby(player)

        for name in match.red_players | match.blue_players:
            if self.server.get_player(name) is None:
                self.mark_pending_inventory_reset(name)

        self.clear_match_tag(match, match.red_players | match.blue_players)
        self.restore_map_blocks(match)
        self.unload_match_zone(match)
        self.clear_match_data(match)
        self.notify_matchmaking_match_end(lobby_name)
        self.leave_queue(match.red_players | match.blue_players)

    def end_match_by_forfeit(self, lobby_name: str, left_player_name: str):
        match = self.active_matches.get(lobby_name)
        if match is None or match.ended:
            return

        left_team = self.player_to_team.get(left_player_name)
        winner = "Blue" if left_team == "red" else "Red"
        self.pending_reconnect_clear.add(left_player_name)

        match.ended = True
        self.stop_match_timer(match)
        self.stop_name_tag_updates(match)
        self.stop_reco_watch(match)
        self.unfreeze_match(lobby_name)
        self.send_match_message(
            lobby_name,
            f"\u00a7e{left_player_name}\u00a7c left the game. \u00a76Victory by forfeit: \u00a7f{winner}\u00a76!",
        )

        title_color = TEAM_TITLE_COLOR.get(winner)
        if title_color is not None:
            for player in self.get_match_players(lobby_name):
                if player.name == left_player_name:
                    continue
                try:
                    player.send_title(
                        f"{title_color}{winner.upper()} TEAM",
                        "\u00a7gWINNER",
                        TITLE_FADE_IN,
                        TITLE_STAY,
                        TITLE_FADE_OUT,
                    )
                except Exception as error:
                    self.logger.warning(f"Could not show win title to {player.name}: {error}")

        for player in self.get_match_players(lobby_name):
            if player.name == left_player_name:
                continue
            self.reset_player_for_lobby(player)

        for name in match.red_players | match.blue_players:
            if self.server.get_player(name) is None:
                self.mark_pending_inventory_reset(name)

        self.clear_match_tag(match, match.red_players | match.blue_players)
        self.restore_map_blocks(match)
        self.unload_match_zone(match)
        self.clear_match_data(match)
        self.notify_matchmaking_match_end(lobby_name)
        self.leave_queue(match.red_players | match.blue_players)

    def clear_match_data(self, match: BridgeMatch):
        for name in list(match.red_players | match.blue_players):
            self.player_to_match.pop(name, None)
            self.player_to_team.pop(name, None)
            self.frozen_players.discard(name)
            self.pending_void_respawns.discard(name)
            self.last_attacker.pop(name, None)
            self.invulnerable_until.pop(name, None)
            self.clear_name_tag(name)
            self.restore_player_rank(name)
            PENDING_RESPAWN_TEAM.pop(name, None)

        match.bar.remove_all()
        match.reco_watch_until.clear()
        self.active_matches.pop(match.lobby_name, None)
        self.save_active_matches_state()

    def update_bar(self, match: BridgeMatch):
        elapsed = round(time.monotonic() - match.start_time)
        remaining = max(0, MATCH_DURATION_SECONDS - elapsed)
        minutes, seconds = divmod(remaining, 60)
        last = remaining <= LAST_SECONDS
        match.bar.title = (
            f"\u00a7c\u00a7lROUGE {match.red_score} \u00a7r\u00a78| {'§c' if last else '§f'}{minutes:02d}:{seconds:02d} "
            f"\u00a78| \u00a79\u00a7l{match.blue_score} BLEU"
        )
        match.bar.color = BarColor.RED if last else BarColor.BLUE
        match.bar.progress = remaining / MATCH_DURATION_SECONDS

        # Ajoute les joueurs au début, puis ceux qui se reconnectent.
        shown = {player.name for player in match.bar.players}
        for player in self.get_match_players(match.lobby_name):
            if player.name not in shown:
                match.bar.add_player(player)

    def start_match_timer(self, lobby_name: str):
        match = self.active_matches.get(lobby_name)
        if match is None or match.ended:
            return

        def tick():
            self.check_match_timer(lobby_name)

        match.timer_task = self.server.scheduler.run_task(self, tick, delay=20, period=20)

    def stop_match_timer(self, match: BridgeMatch):
        if match.timer_task is not None:
            try:
                match.timer_task.cancel()
            except Exception:
                pass
            match.timer_task = None

    def check_match_timer(self, lobby_name: str):
        match = self.active_matches.get(lobby_name)
        if match is None or match.ended:
            return

        self.update_bar(match)
        elapsed = round(time.monotonic() - match.start_time)
        remaining = MATCH_DURATION_SECONDS - elapsed

        if remaining <= 0:
            self.end_match_by_time_limit(lobby_name)
            return

        if (
            elapsed > 0
            and elapsed % TIME_REMINDER_INTERVAL_SECONDS == 0
            and elapsed != match.last_reminder_elapsed
        ):
            match.last_reminder_elapsed = elapsed
            remaining_minutes = remaining // 60
            remaining_seconds = remaining % 60
            self.send_match_message(
                lobby_name,
                f"\u00a73{remaining_minutes}:{remaining_seconds:02d} remaining",
            )

    def end_match_by_time_limit(self, lobby_name: str):
        match = self.active_matches.get(lobby_name)
        if match is None or match.ended:
            return

        if match.red_score > match.blue_score:
            self.end_match(lobby_name, "Red", "time_limit")
        elif match.blue_score > match.red_score:
            self.end_match(lobby_name, "Blue", "time_limit")
        else:
            self.end_match(lobby_name, "Draw", "time_limit")

    def handle_bridge_void(self, player_name: str, hole: str) -> bool:
        lobby_name = self.player_to_match.get(player_name)
        if lobby_name is None:
            return True

        match = self.active_matches.get(lobby_name)
        if match is None or match.ended:
            return True

        player = self.server.get_player(player_name)
        if player is None or player_name in self.pending_void_respawns:
            return True

        team = self.player_to_team.get(player_name)
        if team is None:
            return True

        self.pending_void_respawns.add(player_name)
        self._process_bridge_void(lobby_name, match, player, player_name, team, hole)

        def release_lock():
            self.pending_void_respawns.discard(player_name)

        self.server.scheduler.run_task(self, release_lock, delay=VOID_DEDUP_TICKS, period=0)
        return True

    def _process_bridge_void(self, lobby_name: str, match: BridgeMatch, player, player_name: str, team: str, hole: str):
        is_neutral_fall = hole in NON_SCORING_HOLES
        is_own_hole = hole == team

        recent_attacker_name = self.get_recent_attacker(player_name)
        if recent_attacker_name is not None and not is_own_hole:
            attacker_team = self.player_to_team.get(recent_attacker_name)
            self.announce_void_kill(lobby_name, recent_attacker_name, attacker_team, player_name, team)
            self.last_attacker.pop(player_name, None)

        PENDING_RESPAWN_TEAM[player_name] = team
        self.kill_player_instantly(player)
        self.regive_blocks(player, team)

        if is_neutral_fall or is_own_hole:
            return

        if not match.frozen:
            self.register_hole_fall(lobby_name, player_name, team)

    def kill_player_instantly(self, player):
        try:
            player.health = 0
        except Exception as error:
            self.logger.warning(f"Could not kill {player.name}: {error}")

    def register_hole_fall(self, lobby_name: str, player_name: str, scoring_team: str):
        match = self.active_matches.get(lobby_name)
        if match is None or match.ended or match.frozen:
            return

        match.pending_hole_fall[player_name] = scoring_team
        other = [name for name in match.pending_hole_fall if name != player_name]
        if other:
            self.send_match_message(lobby_name, "\u00a7eTIE! No point scored.")
            match.pending_hole_fall.clear()
            return

        def resolve_score():
            if player_name not in match.pending_hole_fall:
                return
            match.pending_hole_fall.pop(player_name, None)
            self.handle_goal(lobby_name, scoring_team, player_name)

        self.server.scheduler.run_task(self, resolve_score, delay=1, period=0)

    def handle_goal(self, lobby_name: str, scoring_team: str, scorer_name: str):
        match = self.active_matches.get(lobby_name)
        if match is None or match.ended or match.frozen:
            return

        if scoring_team == "red":
            match.red_score += 1
            team_name = "Red"
        else:
            match.blue_score += 1
            team_name = "Blue"

        self.update_bar(match)
        self.send_match_message(
            lobby_name,
            f"\u00a76GOAL! \u00a7e{scorer_name} \u00a77scores for team \u00a7f{team_name} "
            f"\u00a77(\u00a7c{match.red_score} \u00a77- \u00a79{match.blue_score}\u00a77)",
        )

        scorer = self.server.get_player(scorer_name)
        if scorer is not None:
            try:
                self.clear_and_give_golden_apples(scorer, self.kit_golden_apples)
            except Exception as error:
                self.logger.warning(f"Could not give golden apples to {scorer_name}: {error}")

        for player in self.get_match_players(lobby_name):
            try:
                player.play_sound(player.location, GOAL_SOUND, 1.0, 1.0)
            except Exception as error:
                self.logger.warning(f"Could not play goal sound for {player.name}: {error}")

        max_points = MAX_POINTS
        if match.red_score >= max_points:
            self.end_match(lobby_name, "Red", "score_limit")
            return
        if match.blue_score >= max_points:
            self.end_match(lobby_name, "Blue", "score_limit")
            return

        self.reset_players_to_team_spawns(lobby_name, set_spawnpoint=False)
        self.freeze_match(lobby_name, 3)

    def announce_kill(self, lobby_name: str, killer_name: str, killer_team: Optional[str], victim_name: str, victim_team: Optional[str]):
        killer_color = TEAM_CHAT_COLOR.get(killer_team, DEFAULT_CHAT_COLOR)
        victim_color = TEAM_CHAT_COLOR.get(victim_team, DEFAULT_CHAT_COLOR)
        self.send_match_message(
            lobby_name,
            f"{killer_color}{killer_name} \u00a77killed {victim_color}{victim_name}\u00a77.",
        )

    def announce_void_kill(self, lobby_name: str, killer_name: str, killer_team: Optional[str], victim_name: str, victim_team: Optional[str]):
        killer_color = TEAM_CHAT_COLOR.get(killer_team, DEFAULT_CHAT_COLOR)
        victim_color = TEAM_CHAT_COLOR.get(victim_team, DEFAULT_CHAT_COLOR)
        self.send_match_message(
            lobby_name,
            f"{killer_color}{killer_name} \u00a77killed {victim_color}{victim_name} \u00a77by knocking them off the bridge.",
        )

    def get_recent_attacker(self, victim_name: str) -> Optional[str]:
        entry = self.last_attacker.get(victim_name)
        if entry is None:
            return None
        attacker_name, hit_time = entry
        if time.monotonic() - hit_time <= COMBAT_LOG_WINDOW_SECONDS:
            return attacker_name
        return None

    def is_invulnerable(self, player_name: str) -> bool:
        until = self.invulnerable_until.get(player_name)
        return until is not None and time.monotonic() < until

    def set_invulnerable(self, player_name: str, seconds: float):
        self.invulnerable_until[player_name] = time.monotonic() + seconds

    @event_handler
    def on_actor_damage(self, event: ActorDamageEvent):
        victim = event.actor
        victim_name = getattr(victim, "name", None)
        if victim_name is None or victim_name not in self.player_to_match:
            return

        try:
            source = event.damage_source
            attacker = source.actor if source is not None else None
        except Exception:
            attacker = None

        attacker_name = getattr(attacker, "name", None)

        if self.is_invulnerable(victim_name):
            self.cancel_event(event)
            return

        if attacker_name and attacker_name in self.player_to_match:
            victim_team = self.player_to_team.get(victim_name)
            attacker_team = self.player_to_team.get(attacker_name)
            if (
                victim_team is not None
                and attacker_team is not None
                and victim_team == attacker_team
                and self.player_to_match.get(attacker_name) == self.player_to_match.get(victim_name)
            ):
                self.cancel_event(event)
                return

        if attacker_name and attacker_name != victim_name and attacker_name in self.player_to_match:
            self.last_attacker[victim_name] = (attacker_name, time.monotonic())

    def apply_post_respawn_protection(self, player):
        self.set_invulnerable(player.name, POST_RESPAWN_INVULN_SECONDS)
        self.dispatch_silent_command(
            f'effect "{player.name}" regeneration {POST_RESPAWN_INVULN_SECONDS} {EFFECT_AMPLIFIER} true'
        )

    def on_command(self, sender: CommandSender, command: Command, args: List[str]) -> bool:
        name = command.name.lower()
        if name == "bridgevoid":
            return self.handle_bridge_void_command(sender, args)
        if name == "bridgekitedit":
            return self.handle_bridge_kitedit_command(sender, args)
        if name.endswith("bridge"):
            return self.arena_manager.handle(sender, command, args)
        return False

    def handle_bridge_void_command(self, sender: CommandSender, args: List[str]) -> bool:
        if len(args) < 2:
            sender.send_message("\u00a7cUsage: /bridgevoid <red|blue|none|void> <player>")
            return True

        hole = args[0].lower()
        targets = self.resolve_target_players(sender, args, 1)
        if not targets:
            sender.send_message(f"\u00a7cPlayer not found: {args[1]}")
            return True

        for player in targets:
            self.handle_bridge_void(player.name, hole)
        return True

    def handle_bridge_kitedit_command(self, sender: CommandSender, args: List[str]) -> bool:
        if not hasattr(sender, "name") or not getattr(sender, "is_op", False):
            sender.send_message("\u00a7cThis command is reserved for OPs.")
            return True
        self.open_kit_edit_menu(sender)
        return True

    @event_handler
    def on_player_death(self, event: PlayerDeathEvent):
        name = event.player.name
        lobby = self.player_to_match.get(name)
        if lobby is None:
            return

        team = self.player_to_team.get(name)
        if team is not None:
            self.regive_blocks(event.player, team)
            PENDING_RESPAWN_TEAM[name] = team

        killer = None
        try:
            source = event.damage_source
            if source is not None:
                killer = source.actor
        except Exception:
            killer = None

        event.death_message = None

        if killer is not None and getattr(killer, "name", None) and killer.name != name:
            killer_team = self.player_to_team.get(killer.name)
            self.announce_kill(lobby, killer.name, killer_team, name, team)
            self.last_attacker.pop(name, None)

    @event_handler
    def on_player_respawn(self, event: PlayerRespawnEvent):
        player = event.player
        name = player.name
        lobby = self.player_to_match.get(name)
        ended_while_dead = name in self.pending_crash_cleanup
        if ended_while_dead:
            self.pending_crash_cleanup.discard(name)
            self.clear_pending_inventory_reset(name)
        if lobby is None:
            PENDING_RESPAWN_TEAM.pop(name, None)
            if ended_while_dead:
                self.server.scheduler.run_task(self, lambda: self.finish_lobby_return(name), delay=1, period=0)
            return

        team = PENDING_RESPAWN_TEAM.pop(name, None)
        if team is None:
            team = self.player_to_team.get(name)
        if team is None:
            return

        def do_respawn():
            fresh_player = self.server.get_player(name)
            if fresh_player is None:
                return
            self.teleport_player_to_own_spawn(fresh_player, team, set_spawnpoint=False)
            self.apply_post_respawn_protection(fresh_player)
            try:
                fresh_player.health = fresh_player.max_health
            except Exception:
                pass

        try:
            self.server.scheduler.run_task(self, do_respawn, delay=1, period=0)
        except Exception as error:
            self.logger.warning(f"Could not schedule respawn for {name}: {error}")

    @event_handler
    def on_player_quit(self, event: PlayerQuitEvent):
        player_name = event.player.name
        lobby_name = self.player_to_match.get(player_name)

        if lobby_name is None:
            return

        match = self.active_matches.get(lobby_name)
        if match is None or match.ended:
            return

        match.bar.remove_player(event.player)

        if match.mode in {"Duo", "Trio"}:
            match.disconnected_players[player_name] = time.monotonic()

            self.send_match_message(
                lobby_name,
                f"§e{player_name} §cdisconnected. "
                f"§7Reconnect within §f2 minutes§7.",
            )

            self.server.scheduler.run_task(
                self,
                lambda: self.check_team_forfeit(lobby_name),
                delay=1,
                period=0,
            )

            if match.reco_task is None:
                match.reco_task = self.server.scheduler.run_task(
                    self,
                    lambda: self.check_reco_wait(lobby_name),
                    delay=20,
                    period=20,
                )
            return

        self.end_match_by_forfeit(lobby_name, player_name)

    @event_handler
    def on_player_join(self, event: PlayerJoinEvent):
        player = event.player

        if player.name in self.pending_crash_cleanup:
            self.pending_crash_cleanup.discard(player.name)
            self.clear_pending_inventory_reset(player.name)
            self.reset_player_for_lobby(player)
            self.restore_player_rank(player.name)
            player.send_message(
                "\u00a7eYour previous Bridge match ended while you were offline. "
                "\u00a77You have been reset."
            )

        lobby_name = self.player_to_match.get(player.name)
        if lobby_name is None:
            return

        match = self.active_matches.get(lobby_name)
        if match is None or match.ended:
            return

        if player.name not in match.disconnected_players:
            return

        match.disconnected_players.pop(player.name, None)

        team = self.player_to_team.get(player.name)
        if team is None:
            if player.name in match.red_players:
                team = "red"
            elif player.name in match.blue_players:
                team = "blue"
            else:
                return
            self.player_to_team[player.name] = team

        match.reco_watch_until[player.name] = time.monotonic() + 20.0

        player.send_message(
            "§aYou reconnected in time! You are back in the match."
        )

        def delayed_reco_tp():
            if self.player_to_match.get(player.name) != lobby_name:
                return

            fresh_player = self.server.get_player(player.name)
            if fresh_player is None:
                return

            current_match = self.active_matches.get(lobby_name)
            if current_match is None or current_match.ended:
                return

            coords = self.get_player_spawn(current_match, player.name, team)
            yaw = current_match.red_yaw if team == "red" else current_match.blue_yaw

            self.teleport_player_to_spawn(
                fresh_player,
                current_match.world,
                coords,
                yaw,
                set_spawnpoint=False,
            )

            self.give_kit(fresh_player, team)
            self.apply_post_respawn_protection(fresh_player)

            try:
                fresh_player.health = fresh_player.max_health
            except Exception:
                pass

            self.set_player_spawnpoint(
                fresh_player,
                coords[0],
                coords[1],
                coords[2],
            )

        for delay in (
            RECO_TP_1_TICKS,
            RECO_TP_2_TICKS,
            RECO_TP_3_TICKS,
            RECO_TP_4_TICKS,
        ):
            self.server.scheduler.run_task(
                self,
                delayed_reco_tp,
                delay=delay,
                period=0,
            )

    def reconnect_player_into_match(self, lobby_name: str, match: BridgeMatch, player):
        player_name = player.name
        match.disconnected_players.pop(player_name, None)
        team = self.player_to_team.get(player_name)

        try:
            player.send_message(
                "\u00a7aYou reconnected in time! \u00a77You have been placed back into the match."
            )
        except Exception as error:
            self.logger.warning(f"Could not message reconnecting player {player_name}: {error}")

        self.send_match_message(lobby_name, f"\u00a7a{player_name} reconnected!")

        if team is None:
            self.logger.warning(f"[Reco] No team recorded for {player_name}; checking match rosters directly.")
            if player_name in match.red_players:
                team = "red"
            elif player_name in match.blue_players:
                team = "blue"
            else:
                self.logger.warning(f"[Reco] {player_name} is not on any roster for {lobby_name}; forcing red.")
                team = "red"
                match.red_players.add(player_name)
            self.player_to_team[player_name] = team

        self.logger.info(f"[Reco] Reinserting {player_name} into team '{team}' for lobby {lobby_name}.")

        match.reco_watch_until[player_name] = time.monotonic() + RECO_WATCH_DURATION_SECONDS

        def initial_tp():
            fresh_player = self.server.get_player(player_name)
            if fresh_player is None:
                return
            ok = self.force_teleport_player(fresh_player, match, player_name, team)
            self.logger.info(f"[Reco] Initial TP for {player_name}: success={ok}")
            self.give_kit(fresh_player, team)
            self.apply_post_respawn_protection(fresh_player)
            try:
                fresh_player.health = fresh_player.max_health
            except Exception:
                pass
            coords = self.get_player_spawn(match, player_name, team)
            self.set_player_spawnpoint(fresh_player, coords[0], coords[1], coords[2])

        self.server.scheduler.run_task(self, initial_tp, delay=5, period=0)

    def force_teleport_player(self, player, match: BridgeMatch, player_name: str, team: str) -> bool:
        coords = self.get_player_spawn(match, player_name, team)
        world = self.get_dimension_safe(match.world)
        if world is None:
            self.logger.warning(f"[Reco] World '{match.world}' not found while teleporting {player_name}.")
            return False

        yaw = match.red_yaw if team == "red" else match.blue_yaw
        x, y, z = coords
        location = Location(world, x, y, z, yaw=yaw, pitch=0.0)
        try:
            player.teleport(location)
            return True
        except Exception as error:
            self.logger.warning(f"[Reco] Could not teleport {player_name} to spawn: {error}")
            return False

    def is_reco_watch_active(self, player_name: str) -> Optional[Tuple[str, BridgeMatch, str]]:
        lobby_name = self.player_to_match.get(player_name)
        if lobby_name is None:
            return None
        match = self.active_matches.get(lobby_name)
        if match is None or match.ended:
            return None
        watch_until = match.reco_watch_until.get(player_name)
        if watch_until is None:
            return None
        if time.monotonic() > watch_until:
            match.reco_watch_until.pop(player_name, None)
            return None
        team = self.player_to_team.get(player_name)
        if team is None:
            if player_name in match.red_players:
                team = "red"
            elif player_name in match.blue_players:
                team = "blue"
            else:
                return None
        return lobby_name, match, team

    def distance_between(self, pos_a: tuple, pos_b: tuple) -> float:
        dx = pos_a[0] - pos_b[0]
        dy = pos_a[1] - pos_b[1]
        dz = pos_a[2] - pos_b[2]
        return (dx * dx + dy * dy + dz * dz) ** 0.5

    def check_holes(self, event, player_name: str):
        lobby_name = self.player_to_match.get(player_name)
        match = self.active_matches.get(lobby_name) if lobby_name else None
        if match is None or match.ended or match.frozen:
            return
        try:
            loc = event.to_location
            pos = (math.floor(loc.x), math.floor(loc.y), math.floor(loc.z))
        except Exception:
            return
        for team, (low, high) in match.goals.items():
            if all(low[i] <= pos[i] <= high[i] for i in range(3)):
                self.handle_bridge_void(player_name, team)
                return
        if pos[1] < match.origin[1]:
            self.handle_bridge_void(player_name, "void")

    @event_handler
    def on_player_move(self, event: PlayerMoveEvent):
        player = event.player
        player_name = player.name

        if player_name in self.frozen_players:
            self.cancel_event(event)
            return

        self.check_holes(event, player_name)

        watch = self.is_reco_watch_active(player_name)
        if watch is None:
            return

        lobby_name, match, team = watch

        try:
            to_loc = event.to_location
            current_pos = (to_loc.x, to_loc.y, to_loc.z)
        except Exception:
            return

        is_near_lobby_spawn = self.distance_between(current_pos, SPAWN_COORDS) <= SPAWN_PROXIMITY_RADIUS

        is_far_from_match = any(
            not (match.origin[i] - ARENA_LEAVE_MARGIN <= current_pos[i]
                 <= match.origin[i] + match.size[i] + ARENA_LEAVE_MARGIN)
            for i in (0, 2)
        )

        if is_near_lobby_spawn or is_far_from_match:
            self.logger.info(
                f"[Reco] Detected {player_name} outside the match area (near_lobby={is_near_lobby_spawn}, "
                f"far_from_match={is_far_from_match}); forcing TP back."
            )

            def rescue_tp():
                if self.player_to_match.get(player_name) != lobby_name:
                    return

                fresh_player = self.server.get_player(player_name)
                if fresh_player is None:
                    return
                ok = self.force_teleport_player(fresh_player, match, player_name, team)
                self.give_kit(fresh_player, team)
                self.apply_post_respawn_protection(fresh_player)
                try:
                    fresh_player.health = fresh_player.max_health
                except Exception:
                    pass
                coords = self.get_player_spawn(match, player_name, team)
                self.set_player_spawnpoint(fresh_player, coords[0], coords[1], coords[2])
                self.logger.info(f"[Reco] Rescue TP for {player_name}: success={ok}")

            self.server.scheduler.run_task(self, rescue_tp, delay=1, period=0)

    def start_reco_wait(self, lobby_name: str, player_name: str):
        match = self.active_matches.get(lobby_name)
        if match is None or match.ended:
            return

        match.disconnected_players[player_name] = time.monotonic()
        self.send_match_message(
            lobby_name,
            f"\u00a7e{player_name} \u00a7cdisconnected. \u00a77They have \u00a7f2 minutes \u00a77to come back "
            f"\u00a77before the game continues without them (no way back after that).",
        )

        if match.reco_task is None:
            def tick():
                self.check_reco_wait(lobby_name)

            match.reco_task = self.server.scheduler.run_task(
                self, tick, delay=RECONNECT_CHECK_PERIOD_TICKS, period=RECONNECT_CHECK_PERIOD_TICKS
            )

    def check_reco_wait(self, lobby_name: str):
        match = self.active_matches.get(lobby_name)

        if match is None or match.ended:
            return

        if self.check_team_forfeit(lobby_name):
            return

        now = time.monotonic()

        for player_name, disconnect_time in list(
            match.disconnected_players.items()
        ):
            if self.server.get_player(player_name) is not None:
                match.disconnected_players.pop(player_name, None)
                continue

            if now - disconnect_time < RECONNECT_WAIT_SECONDS:
                continue

            match.disconnected_players.pop(player_name, None)

            self.send_match_message(
                lobby_name,
                f"§e{player_name} §cdid not reconnect in time. "
                f"§7The game continues without them.",
            )

            self.player_to_match.pop(player_name, None)
            self.player_to_team.pop(player_name, None)
            self.restore_player_rank(player_name)
            match.red_players.discard(player_name)
            match.blue_players.discard(player_name)
            self.save_active_matches_state()

        if not match.disconnected_players and match.reco_task is not None:
            try:
                match.reco_task.cancel()
            except Exception:
                pass
            match.reco_task = None

        if not match.red_players:
            self.end_match(lobby_name, "Blue", "forfeit_reco")
        elif not match.blue_players:
            self.end_match(lobby_name, "Red", "forfeit_reco")

    def stop_reco_watch(self, match: BridgeMatch):
        if match.reco_task is not None:
            try:
                match.reco_task.cancel()
            except Exception:
                pass
            match.reco_task = None
        match.disconnected_players.clear()

    @event_handler
    def on_block_break(self, event: BlockBreakEvent):
        name = event.player.name
        if name in self.frozen_players:
            self.cancel_event(event)
            return

        lobby = self.player_to_match.get(name)
        match = self.active_matches.get(lobby) if lobby else None
        if match is None or match.ended:
            return

        block = event.block
        block_type = str(block.type)

        if block_type in PLACEABLE_TYPES:
            pos = (block.x, block.y, block.z)
            if pos not in match.block_history:
                match.block_history[pos] = block_type
        elif block_type not in ("minecraft:air", "None", ""):
            self.cancel_event(event)

    @event_handler
    def on_block_place(self, event: BlockPlaceEvent):
        name = event.player.name
        if name in self.frozen_players:
            self.cancel_event(event)
            return

        lobby = self.player_to_match.get(name)
        match = self.active_matches.get(lobby) if lobby else None
        if match is None or match.ended:
            return

        block = getattr(event, "block_placed", None) or getattr(event, "block", None)
        if block is None:
            return

        x, y, z = block.x, block.y, block.z
        block_type = str(block.type)

        if block_type not in (None, "minecraft:air", "None", "") and block_type not in PLACEABLE_TYPES:
            self.cancel_event(event)
            return

        world_name = match.world

        def confirm_and_record():
            world = self.get_dimension_safe(world_name)
            if world is None:
                return
            try:
                real_block = world.get_block_at(x, y, z)
                real_type = str(real_block.type)
            except Exception:
                return

            if real_type in PLACEABLE_TYPES:
                pos = (x, y, z)
                if pos not in match.block_history:
                    match.block_history[pos] = "minecraft:air"

        self.server.scheduler.run_task(self, confirm_and_record, delay=1, period=0)

    @event_handler
    def on_player_interact(self, event: PlayerInteractEvent):
        if event.player.name in self.frozen_players:
            self.cancel_event(event)

    def cancel_event(self, event):
        try:
            event.is_cancelled = True
        except Exception:
            try:
                event.cancel()
            except Exception:
                pass

    def freeze_match(self, lobby_name: str, seconds: int):
        match = self.active_matches.get(lobby_name)
        if match is None or match.ended:
            return

        if match.freeze_task is not None:
            try:
                match.freeze_task.cancel()
            except Exception:
                pass
            match.freeze_task = None

        match.frozen = True
        for player in self.get_match_players(lobby_name):
            self.frozen_players.add(player.name)
        self.show_countdown_tick(lobby_name, seconds)

    def show_countdown_tick(self, lobby_name: str, remaining: int):
        match = self.active_matches.get(lobby_name)
        if match is None or match.ended or not match.frozen:
            return

        if remaining > 0:
            for player in self.get_match_players(lobby_name):
                team = self.player_to_team.get(player.name)
                self.lock_player_facing(player, team, match)
                player.send_title(f"\u00a7f{remaining}", "", 0, 25, 5)
                try:
                    player.send_action_bar(f"\u00a7e{remaining}")
                except Exception:
                    pass

            def next_tick():
                self.show_countdown_tick(lobby_name, remaining - 1)

            match.freeze_task = self.server.scheduler.run_task(
                self,
                next_tick,
                delay=20,
                period=0,
            )
            return

        match.freeze_task = None
        for player in self.get_match_players(lobby_name):
            self.frozen_players.discard(player.name)
        self.unfreeze_match(lobby_name)
        self.reset_players_to_team_spawns(lobby_name, set_spawnpoint=False)

        for player in self.get_match_players(lobby_name):
            team = self.player_to_team.get(player.name)
            self.give_kit(player, team)
            player.send_title("\u00a7aGO!", "", 0, 15, 5)
            try:
                player.send_action_bar("\u00a7aGO!")
            except Exception:
                pass
            self.frozen_players.discard(player.name)

        self.send_match_message(lobby_name, "\u00a7aGO!")

    def lock_player_facing(self, player, team: Optional[str], match: BridgeMatch):
        if team is None:
            return
        try:
            loc = player.location
            yaw = match.red_yaw if team == "red" else match.blue_yaw
            new_loc = Location(loc.dimension, loc.x, loc.y, loc.z, yaw=yaw, pitch=0.0)
            player.teleport(new_loc)
        except Exception as error:
            self.logger.warning(f"Could not lock facing direction for {player.name}: {error}")

    def unfreeze_match(self, lobby_name: str):
        match = self.active_matches.get(lobby_name)
        if match is None:
            return
        if match.freeze_task is not None:
            try:
                match.freeze_task.cancel()
            except Exception:
                pass
            match.freeze_task = None
        match.frozen = False
        for name in match.red_players | match.blue_players:
            self.frozen_players.discard(name)

    def get_player_spawn(self, match: BridgeMatch, player_name: str, team: str) -> tuple:
        spawns = match.red_spawns if team == "red" else match.blue_spawns
        index = match.player_spawn_index.get(player_name, 0)
        if index >= len(spawns):
            index = 0
        return spawns[index]

    def teleport_player_to_own_spawn(self, player, team: str, set_spawnpoint: bool = False):
        match = self.active_matches.get(self.player_to_match.get(player.name))
        if match is None:
            return
        coords = self.get_player_spawn(match, player.name, team)
        yaw = match.red_yaw if team == "red" else match.blue_yaw
        self.teleport_player_to_spawn(player, match.world, coords, yaw, set_spawnpoint)

    def reset_players_to_team_spawns(self, lobby_name: str, set_spawnpoint: bool = False):
        match = self.active_matches.get(lobby_name)
        if match is None:
            return

        for name in match.red_players:
            player = self.server.get_player(name)
            if player is not None:
                coords = self.get_player_spawn(match, name, "red")
                self.teleport_player_to_spawn(player, match.world, coords, match.red_yaw, set_spawnpoint)

        for name in match.blue_players:
            player = self.server.get_player(name)
            if player is not None:
                coords = self.get_player_spawn(match, name, "blue")
                self.teleport_player_to_spawn(player, match.world, coords, match.blue_yaw, set_spawnpoint)

    def teleport_player_to_spawn(
        self,
        player,
        world_name: str,
        coords: tuple,
        yaw: float = 0.0,
        set_spawnpoint: bool = False,
    ):
        world = self.get_dimension_safe(world_name)
        if world is None:
            self.logger.warning(f"World not found: {world_name}")
            return

        x, y, z = coords
        location = Location(world, x, y, z, yaw=yaw, pitch=0.0)
        try:
            player.teleport(location)
        except Exception as error:
            self.logger.warning(f"Could not teleport {player.name} to spawn: {error}")

        if set_spawnpoint:
            self.set_player_spawnpoint(player, x, y, z)

    def set_player_spawnpoint(self, player, x: float, y: float, z: float):
        ix, iy, iz = int(round(x)), int(round(y)), int(round(z))
        command = f'spawnpoint "{player.name}" {ix} {iy} {iz}'
        try:
            self.server.dispatch_command(self.server.command_sender, command)
        except Exception as error:
            self.logger.warning(f"Could not set spawnpoint for {player.name}: {error}")

    def make_colored_leather(self, item_type: str, color: int) -> ItemStack:
        item = ItemStack(item_type, 1)
        try:
            nbt = item.nbt
            nbt["customColor"] = IntTag(color)
            item.nbt = nbt
        except Exception as error:
            self.logger.warning(f"Could not dye {item_type}: {error}")
        return item

    def split_block_stacks(self, total: int) -> Tuple[int, int]:
        half = total // 2
        remainder = total - half
        part_a = min(half, MAX_STACK_SIZE)
        part_b = min(remainder, MAX_STACK_SIZE)
        return part_a, part_b

    def give_kit(self, player, team: Optional[str]):
        try:
            player.inventory.clear()
        except Exception:
            pass
        try:
            player.inventory.helmet = None
            player.inventory.chestplate = None
            player.inventory.leggings = None
            player.inventory.boots = None
        except Exception:
            pass

        block_type = RED_TERRACOTTA if team == "red" else BLUE_TERRACOTTA
        armor_color = RED_ARMOR_COLOR if team == "red" else BLUE_ARMOR_COLOR
        blocks_a, blocks_b = self.split_block_stacks(self.kit_blocks)

        slot_items = [
            (KIT_SLOT_SWORD, "minecraft:stone_sword", 1),
            (KIT_SLOT_APPLE, "minecraft:golden_apple", self.kit_golden_apples),
            (KIT_SLOT_BLOCKS_A, block_type, blocks_a),
            (KIT_SLOT_BOW, "minecraft:bow", 1),
            (KIT_SLOT_BLOCKS_B, block_type, blocks_b),
            (KIT_SLOT_PICKAXE, "minecraft:stone_pickaxe", 1),
            (KIT_SLOT_ARROWS, "minecraft:arrow", self.kit_arrows),
        ]

        for slot, item_type, amount in slot_items:
            if amount <= 0:
                continue
            try:
                player.inventory.set_item(slot, ItemStack(item_type, amount))
            except Exception as error:
                self.logger.warning(f"Could not place {item_type} in slot {slot} for {player.name}: {error}")

        try:
            player.inventory.helmet = self.make_colored_leather("minecraft:leather_helmet", armor_color)
            player.inventory.chestplate = self.make_colored_leather("minecraft:leather_chestplate", armor_color)
            player.inventory.leggings = self.make_colored_leather("minecraft:leather_leggings", armor_color)
            player.inventory.boots = self.make_colored_leather("minecraft:leather_boots", armor_color)
        except Exception as error:
            self.logger.warning(f"Could not give armor to {player.name}: {error}")

    def clear_and_give_golden_apples(self, player, amount: int):
        try:
            player.inventory.set_item(KIT_SLOT_APPLE, None)
        except Exception as error:
            self.logger.warning(f"Could not clear golden apples from {player.name}: {error}")

        if amount > 0:
            try:
                player.inventory.set_item(KIT_SLOT_APPLE, ItemStack("minecraft:golden_apple", amount))
            except Exception as error:
                self.logger.warning(f"Could not give golden apples to {player.name}: {error}")

    def regive_blocks(self, player, team: Optional[str]):
        block_type = RED_TERRACOTTA if team == "red" else BLUE_TERRACOTTA
        blocks_a, blocks_b = self.split_block_stacks(self.kit_blocks)

        try:
            player.inventory.set_item(KIT_SLOT_BLOCKS_A, None)
            player.inventory.set_item(KIT_SLOT_BLOCKS_B, None)
        except Exception as error:
            self.logger.warning(f"Could not clear blocks from {player.name}: {error}")

        try:
            if blocks_a > 0:
                player.inventory.set_item(KIT_SLOT_BLOCKS_A, ItemStack(block_type, blocks_a))
            if blocks_b > 0:
                player.inventory.set_item(KIT_SLOT_BLOCKS_B, ItemStack(block_type, blocks_b))
        except Exception as error:
            self.logger.warning(f"Could not give blocks back to {player.name}: {error}")

    def restore_map_blocks(self, match: BridgeMatch):
        if not match.block_history:
            return

        world = self.get_dimension_safe(match.world)
        if world is None:
            return

        for (x, y, z), block_type in match.block_history.items():
            try:
                world.get_block_at(x, y, z).set_type(block_type)
            except Exception as error:
                self.logger.warning(f"Could not restore block ({x}, {y}, {z}): {error}")
        match.block_history.clear()

    def reset_player_for_lobby(self, player):
        try:
            player.inventory.clear()
        except Exception:
            pass
        try:
            player.inventory.helmet = None
            player.inventory.chestplate = None
            player.inventory.leggings = None
            player.inventory.boots = None
        except Exception:
            pass

        self.clear_name_tag(player.name)

        if player.is_dead or player.health <= 0:
            # Soigner un joueur mort bloque son écran de mort : on attend sa réapparition,
            # ou sa prochaine connexion s'il quitte avant.
            self.mark_pending_inventory_reset(player.name)
            return
        self.send_player_to_lobby(player)

    def finish_lobby_return(self, name: str):
        player = self.server.get_player(name)
        if player is not None and name not in self.player_to_match:
            self.send_player_to_lobby(player)

    def send_player_to_lobby(self, player):
        player.health = player.max_health

        world = self.get_dimension_safe(SPAWN_WORLD)
        if world is None:
            return
        x, y, z = SPAWN_COORDS
        location = Location(world, x, y, z, yaw=0.0, pitch=0.0)
        try:
            player.teleport(location)
        except Exception as error:
            self.logger.warning(f"Could not teleport {player.name} to spawn: {error}")
            return

        self.set_player_spawnpoint(player, x, y, z)

    def get_match_players(self, lobby_name: str):
        match = self.active_matches.get(lobby_name)
        if match is None:
            return []
        result = []
        for name in match.red_players | match.blue_players:
            player = self.server.get_player(name)
            if player is not None:
                result.append(player)
        return result

    def send_match_message(self, lobby_name: str, message: str):
        for player in self.get_match_players(lobby_name):
            player.send_message(message)

    def start_name_tag_updates(self, lobby_name: str):
        match = self.active_matches.get(lobby_name)
        if match is None or match.ended:
            return

        def tick():
            self.refresh_name_tags(lobby_name)

        self.refresh_name_tags(lobby_name)
        match.name_tag_task = self.server.scheduler.run_task(
            self, tick, delay=NAME_TAG_UPDATE_PERIOD_TICKS, period=NAME_TAG_UPDATE_PERIOD_TICKS
        )

    def stop_name_tag_updates(self, match: BridgeMatch):
        if match.name_tag_task is not None:
            try:
                match.name_tag_task.cancel()
            except Exception:
                pass
            match.name_tag_task = None

    def refresh_name_tags(self, lobby_name: str):
        match = self.active_matches.get(lobby_name)
        if match is None or match.ended:
            return

        for player in self.get_match_players(lobby_name):
            team = self.player_to_team.get(player.name)
            self.update_name_tag(player, team)

    def get_hp_color(self, hp: int) -> str:
        if hp >= HP_THRESHOLD_TIER_1:
            return HP_COLOR_TIER_1
        if hp >= HP_THRESHOLD_TIER_2:
            return HP_COLOR_TIER_2
        if hp >= HP_THRESHOLD_TIER_3:
            return HP_COLOR_TIER_3
        return HP_COLOR_TIER_4

    def update_name_tag(self, player, team: Optional[str]):
        label = TEAM_TAG_LABEL.get(team, "")
        try:
            hp = max(0, math.ceil(player.health))
        except Exception:
            hp = 0
        hp_color = self.get_hp_color(hp)
        try:
            player.name_tag = f"{label} | {hp_color}{hp} {HEART_SYMBOL}\n\u00a7f{player.name}"
            player.is_name_tag_visible = True
            player.is_name_tag_always_visible = True
        except Exception as error:
            self.logger.warning(f"Could not update name tag for {player.name}: {error}")

    def clear_name_tag(self, player_name: str):
        player = self.server.get_player(player_name)
        if player is None:
            return
        try:
            player.name_tag = ""
        except Exception as error:
            self.logger.warning(f"Could not clear name tag for {player.name}: {error}")