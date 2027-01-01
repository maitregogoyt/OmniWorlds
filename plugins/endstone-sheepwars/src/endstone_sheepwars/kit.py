from endstone.inventory import ItemStack
from endstone.nbt import IntTag

TEAM_COLORS = {"red": 0xFF993333, "blue": 0xFF3333CC}
WEAPONS = ("minecraft:stone_sword", "minecraft:bow")
CONSUMABLES = (("minecraft:golden_apple", 2), ("minecraft:arrow", 8))
ARMOR = {
    "helmet": "minecraft:leather_helmet",
    "chestplate": "minecraft:leather_chestplate",
    "leggings": "minecraft:leather_leggings",
    "boots": "minecraft:leather_boots",
}


def unbreakable(item):
    meta = item.item_meta
    meta.is_unbreakable = True
    item.set_item_meta(meta)
    return item


def leather(item_type, team):
    item = unbreakable(ItemStack(item_type, 1))
    nbt = item.nbt
    nbt["customColor"] = IntTag(TEAM_COLORS[team] - 0x100000000)
    item.nbt = nbt
    return item


def equip(player, team):
    inventory = player.inventory
    for slot, item_type in ARMOR.items():
        setattr(inventory, slot, leather(item_type, team))
    for item_type in WEAPONS:
        inventory.add_item(unbreakable(ItemStack(item_type, 1)))
    for item_type, amount in CONSUMABLES:
        inventory.add_item(ItemStack(item_type, amount))


def strip(player):
    inventory = player.inventory
    inventory.clear()
    for slot in ARMOR:
        setattr(inventory, slot, None)


def take_one(player, item_type):
    inventory = player.inventory
    held = inventory.item_in_main_hand
    if held is not None and held.type.id == item_type:
        if held.amount <= 1:
            inventory.item_in_main_hand = None
        else:
            held.amount = held.amount - 1
            inventory.item_in_main_hand = held
        return
    for slot in range(inventory.size):
        item = inventory.get_item(slot)
        if item is None or item.type.id != item_type:
            continue
        if item.amount <= 1:
            inventory.clear(slot)
        else:
            item.amount = item.amount - 1
            inventory.set_item(slot, item)
        return
