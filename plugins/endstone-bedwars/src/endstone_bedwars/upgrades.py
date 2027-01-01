import math

from .shop import DIAMOND, count, take

UPGRADES = {
    "sharpness": ("Épées tranchantes", "iron_sword", (8,), "Tranchant sur les épées de l'équipe"),
    "protection": ("Armure renforcée", "iron_chestplate", (5, 10, 20), "Protection sur l'armure de l'équipe"),
    "haste": ("Mineur rapide", "golden_pickaxe", (4, 6), "Célérité pour l'équipe"),
    "forge": ("Forge améliorée", "furnace", (4, 8, 12, 16), "Plus de ressources, diamants au niveau 3, émeraudes au niveau 4"),
    "heal": ("Soin de base", "beacon", (3,), "Régénère près de ton île"),
}
FORGE_RATES = (1.0, 1.5, 2.0, 2.0, 3.0)
FORGE_GEMS = (("minecraft:diamond", 3), ("minecraft:emerald", 4))
FORGE_GEM_INTERVAL = 60
HEAL_RADIUS = 12
ARMOR_SLOTS = ("helmet", "chestplate", "leggings", "boots")


def level(state, key):
    return state.match.upgrades.get(state.team, {}).get(key, 0)


def enchant(item, name, wanted):
    if item is None or wanted <= 0:
        return False
    meta = item.item_meta
    if meta.get_enchant_level(name) >= wanted:
        return False
    meta.add_enchant(name, wanted, True)
    item.set_item_meta(meta)
    return True


def apply_gear(player, state):
    inventory = player.inventory
    sharpness = level(state, "sharpness")
    if sharpness:
        for slot in range(inventory.size):
            item = inventory.get_item(slot)
            if item is not None and item.type.id.endswith("_sword") and enchant(item, "minecraft:sharpness", sharpness):
                inventory.set_item(slot, item)
    protection = level(state, "protection")
    if protection:
        for slot in ARMOR_SLOTS:
            item = getattr(inventory, slot)
            if enchant(item, "minecraft:protection", protection):
                setattr(inventory, slot, item)


def apply_haste(plugin, player, state):
    haste = level(state, "haste")
    if haste:
        plugin.arenas.command(state.match.arena["dimension"], f'effect "{player.name}" haste 100000 {haste - 1} true', quiet=True)


def heal(player, state):
    if not level(state, "heal") or state.match.elapsed % 2:
        return
    spawn = state.match.arena["points"]["teams"][state.team]["spawn"]
    loc = player.location
    if math.dist((loc.x, loc.y, loc.z), spawn[:3]) <= HEAL_RADIUS and player.health < player.max_health:
        player.health = min(player.max_health, player.health + 1)


def offers(state):
    for key, (label, icon_type, costs, description) in UPGRADES.items():
        current = level(state, key)
        price = costs[current] if current < len(costs) else None
        yield key, label, icon_type, current, len(costs), price, description


def purchase(plugin, player, state, key):
    label, _, costs, _ = UPGRADES[key]
    current = level(state, key)
    if current >= len(costs):
        plugin.shop.refuse(player, "Amélioration déjà au maximum.")
        return False
    price = costs[current]
    currency, currency_name = DIAMOND
    owned = count(player, currency)
    if owned < price:
        plugin.shop.refuse(player, f"Il te faut {price} {currency_name} (tu en as {owned}).")
        return False
    take(player, currency, price)
    state.match.upgrades.setdefault(state.team, {})[key] = current + 1
    for other, other_state in plugin.online(state.match):
        if other_state.team != state.team:
            continue
        other.send_message(f"§a{player.name} a acheté : {label} ({current + 1}/{len(costs)})")
        plugin.sound(other, "random.levelup")
        if other_state.alive:
            apply_gear(other, other_state)
            if key == "haste":
                apply_haste(plugin, other, other_state)
    return True
