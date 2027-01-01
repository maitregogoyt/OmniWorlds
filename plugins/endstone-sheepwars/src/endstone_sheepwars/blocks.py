import math
from functools import lru_cache

AIR = "minecraft:air"
UNBREAKABLE = {
    "minecraft:bedrock", "minecraft:barrier", "minecraft:border_block", "minecraft:obsidian",
    "minecraft:crying_obsidian", "minecraft:end_portal_frame", "minecraft:end_portal", "minecraft:end_gateway",
    "minecraft:command_block", "minecraft:chain_command_block", "minecraft:repeating_command_block",
    "minecraft:structure_block", "minecraft:jigsaw", "minecraft:allow", "minecraft:deny",
}
PASSABLE = {
    "air", "cave_air", "void_air", "structure_void", "water", "flowing_water", "lava", "flowing_lava",
    "short_grass", "tall_grass", "fern", "large_fern", "deadbush", "vine", "twisting_vines", "weeping_vines",
    "torch", "soul_torch", "redstone_torch", "unlit_redstone_torch", "redstone_wire", "lever", "trip_wire",
    "tripwire_hook", "rail", "golden_rail", "detector_rail", "activator_rail", "snow_layer", "fire", "soul_fire",
    "seagrass", "kelp", "dandelion", "poppy", "blue_orchid", "allium", "azure_bluet", "red_tulip", "orange_tulip",
    "white_tulip", "pink_tulip", "oxeye_daisy", "cornflower", "lily_of_the_valley", "wither_rose", "torchflower",
    "sunflower", "lilac", "rose_bush", "peony", "wheat", "carrots", "potatoes", "beetroot", "glow_lichen",
    "red_mushroom", "brown_mushroom", "crimson_fungus", "warped_fungus", "crimson_roots", "warped_roots",
    "nether_sprouts", "hanging_roots", "spore_blossom", "pink_petals", "wildflowers", "leaf_litter", "frame",
    "glow_frame", "reeds", "sweet_berry_bush", "bush", "firefly_bush", "short_dry_grass", "tall_dry_grass",
}
PASSABLE_ENDINGS = ("_carpet", "_sapling", "_button", "_pressure_plate", "_sign", "_banner", "_coral_fan")


@lru_cache(maxsize=None)
def solid(block_type):
    name = block_type.split(":", 1)[-1]
    if name in PASSABLE or name.startswith("light_block"):
        return False
    return not name.endswith(PASSABLE_ENDINGS)


def cell(position):
    return tuple(math.floor(v) for v in position)


def sphere(radius):
    reach = math.ceil(radius)
    for dx in range(-reach, reach + 1):
        for dy in range(-reach, reach + 1):
            for dz in range(-reach, reach + 1):
                distance = math.sqrt(dx * dx + dy * dy + dz * dz)
                if distance <= radius:
                    yield dx, dy, dz, distance


def disc(radius):
    reach = math.ceil(radius)
    for dx in range(-reach, reach + 1):
        for dz in range(-reach, reach + 1):
            if math.hypot(dx, dz) <= radius + 0.3:
                yield dx, dz
