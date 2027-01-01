import traceback

from endstone.form import ActionForm
from endstone.inventory import ItemStack
from endstone.nbt import IntTag

IRON = ("minecraft:iron_ingot", "fer")
GOLD = ("minecraft:gold_ingot", "or")
DIAMOND = ("minecraft:diamond", "diamant(s)")
EMERALD = ("minecraft:emerald", "émeraude(s)")

TEAM_COLORS = {
    "red": 0xFF993333,
    "blue": 0xFF3333CC,
    "green": 0xFF33AA33,
    "yellow": 0xFFE5E533,
    "cyan": 0xFF169C9C,
    "white": 0xFFF9FFFE,
    "pink": 0xFFF38BAA,
    "gray": 0xFF474F52,
}

ARMOR_TIERS = ("leather", "chainmail", "iron", "diamond")

CATEGORIES = {
    "Blocs": [
        ("Laine x16", "{team}_wool", 16, 4, IRON),
        ("Terre cuite x16", "{team}_terracotta", 16, 12, IRON),
        ("Pierre de l'End x12", "end_stone", 12, 24, IRON),
        ("Planches x16", "oak_planks", 16, 4, GOLD),
        ("Obsidienne x4", "obsidian", 4, 4, EMERALD),
    ],
    "Armes": [
        ("Épée en pierre", "stone_sword", 1, 10, IRON),
        ("Épée en fer", "iron_sword", 1, 7, GOLD),
        ("Épée en diamant", "diamond_sword", 1, 4, EMERALD),
        ("Arc", "bow", 1, 12, GOLD),
        ("Flèches x6", "arrow", 6, 2, GOLD),
    ],
    "Armures": [
        ("Armure en mailles", "armor:chainmail", 1, 30, IRON),
        ("Armure en fer", "armor:iron", 1, 12, GOLD),
        ("Armure en diamant", "armor:diamond", 1, 6, EMERALD),
    ],
    "Outils et divers": [
        ("Cisailles", "shears", 1, 20, IRON),
        ("Pioche en fer", "iron_pickaxe", 1, 10, IRON),
        ("Hache en fer", "iron_axe", 1, 10, IRON),
        ("Pomme dorée", "golden_apple", 1, 3, GOLD),
        ("Perle de l'Ender", "ender_pearl", 1, 4, EMERALD),
        ("TNT", "tnt", 1, 4, GOLD),
        ("Boule de feu", "fire_charge", 1, 40, IRON),
    ],
}


TABS = {"Blocs": "{team}_wool", "Armes": "iron_sword", "Armures": "iron_boots", "Outils et divers": "golden_apple"}
FIRST_ITEM_SLOT = 10
UPGRADE_TAB = "Améliorations"
UPGRADE_SLOT = 8


def chest_library():
    try:
        from . import inventoryui
    except ImportError:
        return None
    return inventoryui


def has_upgrade_npc(state):
    """Arenas placed before 0.7.0 may not have one: their shop keeps the upgrades."""
    return bool(state.match.arena["points"]["teams"][state.team].get("upgrade"))


def icon(item_type, amount, name, lore):
    item = ItemStack(f"minecraft:{item_type}", amount)
    meta = item.item_meta
    meta.display_name = name
    meta.lore = lore
    item.set_item_meta(meta)
    return item


def item_id(item):
    return item.type.id


def count(player, currency):
    inventory = player.inventory
    total = 0
    for slot in range(inventory.size):
        item = inventory.get_item(slot)
        if item is not None and item_id(item) == currency:
            total += item.amount
    return total


def take(player, currency, amount):
    inventory = player.inventory
    for slot in range(inventory.size):
        if amount <= 0:
            return
        item = inventory.get_item(slot)
        if item is None or item_id(item) != currency:
            continue
        used = min(amount, item.amount)
        amount -= used
        if used == item.amount:
            inventory.clear(slot)
        else:
            item.amount = item.amount - used
            inventory.set_item(slot, item)


def leather(item_type, team):
    item = ItemStack(item_type, 1)
    color = TEAM_COLORS[team]
    nbt = item.nbt
    nbt["customColor"] = IntTag(color - 0x100000000)
    item.nbt = nbt
    return item


def equip(player, team, tier):
    inventory = player.inventory
    inventory.helmet = leather("minecraft:leather_helmet", team)
    inventory.chestplate = leather("minecraft:leather_chestplate", team)
    if tier == "leather":
        inventory.leggings = leather("minecraft:leather_leggings", team)
        inventory.boots = leather("minecraft:leather_boots", team)
    else:
        inventory.leggings = ItemStack(f"minecraft:{tier}_leggings", 1)
        inventory.boots = ItemStack(f"minecraft:{tier}_boots", 1)


class Shop:
    def __init__(self, plugin):
        self.plugin = plugin
        self.menus = {}

    def open(self, player, upgrade=False):
        state = self.plugin.can_shop(player)
        if state is None:
            return
        library = chest_library()
        if library is not None:
            try:
                self.open_chest(library, player, state, upgrade)
                return
            except Exception:
                self.plugin.logger.error(f"Chest shop failed:\n{traceback.format_exc()}")
        if upgrade:
            self.open_upgrade_form(player)
        else:
            self.open_form(player)

    def close(self, player):
        menu = self.menus.pop(player.name, None)
        if menu is not None:
            try:
                menu.close(player)
            except Exception:
                self.plugin.logger.warning(traceback.format_exc())

    def open_chest(self, library, player, state, upgrade=False):
        menu = library.Menu(library.MenuType.CHEST, UPGRADE_TAB if upgrade else "Boutique")
        view = {"category": UPGRADE_TAB if upgrade else next(iter(TABS)), "upgrade": upgrade}
        name = player.name

        def on_click(transaction):
            slot = transaction.slot
            self.plugin.later(1, lambda: self.click(name, menu, view, slot))
            return transaction.discard()

        self.fill(menu, view, state)
        menu.set_listener(on_click)
        menu.send_to(player)
        self.menus[name] = menu

    def fill(self, menu, view, state):
        from . import upgrades

        category = view["category"]
        menu.inventory.clear()
        if not view["upgrade"]:
            self.fill_tabs(menu, category, state)
        if category == UPGRADE_TAB:
            for offset, (key, label, item_type, current, maximum, price, description) in enumerate(upgrades.offers(state)):
                cost = "§aMaximum" if price is None else f"§7Prix : §b{price} diamant(s)"
                lore = [f"§7{description}", f"§7Niveau : §f{current}/{maximum}", cost]
                menu.inventory.set_item(FIRST_ITEM_SLOT + offset, icon(item_type, 1, f"§e{label}", lore))
            return
        for offset, (label, what, amount, price, currency) in enumerate(CATEGORIES[category]):
            item_type = f"{what.split(':')[1]}_boots" if what.startswith("armor:") else what.format(team=state.team)
            lore = [f"§7Prix : §f{price} {currency[1]}"]
            menu.inventory.set_item(FIRST_ITEM_SLOT + offset, icon(item_type, amount, f"§e{label}", lore))

    def fill_tabs(self, menu, category, state):
        for slot, (tab, item_type) in enumerate(TABS.items()):
            color = "§a" if tab == category else "§f"
            menu.inventory.set_item(slot, icon(item_type.format(team=state.team), 1, f"{color}{tab}", []))
        if not has_upgrade_npc(state):
            color = "§a" if category == UPGRADE_TAB else "§b"
            menu.inventory.set_item(UPGRADE_SLOT, icon("anvil", 1, f"{color}{UPGRADE_TAB} d'équipe", []))

    def click(self, name, menu, view, slot):
        from . import upgrades

        player = self.plugin.server.get_player(name)
        if player is None:
            return
        state = self.plugin.can_shop(player)
        if state is None:
            return
        if not view["upgrade"] and 0 <= slot < len(TABS):
            view["category"] = list(TABS)[slot]
            self.fill(menu, view, state)
            return
        if not view["upgrade"] and slot == UPGRADE_SLOT and not has_upgrade_npc(state):
            view["category"] = UPGRADE_TAB
            self.fill(menu, view, state)
            return
        if view["category"] == UPGRADE_TAB:
            keys = list(upgrades.UPGRADES)
            index = slot - FIRST_ITEM_SLOT
            if 0 <= index < len(keys) and upgrades.purchase(self.plugin, player, state, keys[index]):
                self.fill(menu, view, state)
            return
        entries = CATEGORIES[view["category"]]
        index = slot - FIRST_ITEM_SLOT
        if 0 <= index < len(entries):
            self.purchase(player, entries[index])

    def open_form(self, player):
        state = self.plugin.can_shop(player)
        if state is None:
            return
        form = ActionForm(title="Boutique")
        for category in CATEGORIES:
            form.add_button(category, on_click=lambda p, c=category: self.open_category(p, c))
        if not has_upgrade_npc(state):
            form.add_button(f"{UPGRADE_TAB} d'équipe", on_click=self.open_upgrade_form)
        player.send_form(form)

    def open_upgrade_form(self, player):
        from . import upgrades

        state = self.plugin.can_shop(player)
        if state is None:
            return
        form = ActionForm(title=f"{UPGRADE_TAB} d'équipe")
        for key, label, _, current, maximum, price, _ in upgrades.offers(state):
            cost = "Maximum" if price is None else f"{price} diamant(s)"
            form.add_button(f"{label} {current}/{maximum}\n{cost}", on_click=lambda p, k=key: self.buy_upgrade(p, k))
        if not has_upgrade_npc(state):
            form.add_button("Retour", on_click=self.open_form)
        player.send_form(form)

    def buy_upgrade(self, player, key):
        from . import upgrades

        state = self.plugin.can_shop(player)
        if state is None:
            return
        upgrades.purchase(self.plugin, player, state, key)
        self.open_upgrade_form(player)

    def open_category(self, player, category):
        if self.plugin.can_shop(player) is None:
            return
        form = ActionForm(title=category)
        for entry in CATEGORIES[category]:
            label, _, _, price, currency = entry
            form.add_button(f"{label}\n{price} {currency[1]}", on_click=lambda p, e=entry, c=category: self.buy(p, e, c))
        form.add_button("Retour", on_click=self.open_form)
        player.send_form(form)

    def buy(self, player, entry, category):
        self.purchase(player, entry)
        self.open_category(player, category)

    def purchase(self, player, entry):
        try:
            self._purchase(player, entry)
        except Exception:
            self.plugin.logger.error(f"Purchase failed for {player.name}:\n{traceback.format_exc()}")
            player.send_message("§cErreur pendant l'achat (voir la console).")

    def refuse(self, player, message):
        player.send_message(f"§c{message}")
        self.plugin.sound(player, "note.bass")

    def _purchase(self, player, entry):
        from . import upgrades

        state = self.plugin.can_shop(player)
        if state is None:
            self.refuse(player, "Achat impossible pour le moment.")
            return
        label, what, amount, price, (currency, currency_name) = entry
        owned = count(player, currency)
        if owned < price:
            self.refuse(player, f"Il te faut {price} {currency_name} (tu en as {owned}).")
            return
        if what.startswith("armor:"):
            tier = what.split(":")[1]
            if ARMOR_TIERS.index(tier) <= ARMOR_TIERS.index(state.armor):
                self.refuse(player, "Tu as déjà cette armure ou mieux.")
                return
            take(player, currency, price)
            state.armor = tier
            equip(player, state.team, tier)
        else:
            if player.inventory.first_empty == -1:
                self.refuse(player, "Inventaire plein.")
                return
            take(player, currency, price)
            item = f"minecraft:{what.format(team=state.team)}"
            player.inventory.add_item(ItemStack(item, amount))
            if what == "shears":
                state.tools.add(item)
        upgrades.apply_gear(player, state)
        player.send_message(f"§aAcheté : {label}")
        self.plugin.sound(player, "random.orb")
