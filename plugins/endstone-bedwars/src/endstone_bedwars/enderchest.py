import json
import os
import traceback
from pathlib import Path

from endstone import nbt
from endstone.inventory import ItemStack

SCALARS = ("ByteTag", "ShortTag", "IntTag", "LongTag", "FloatTag", "DoubleTag", "StringTag")
ARRAYS = ("ByteArrayTag", "IntArrayTag")


def encode(tag):
    kind = type(tag).__name__
    if kind in SCALARS:
        return [kind, tag.value]
    if kind in ARRAYS:
        return [kind, list(tag)]
    if kind == "ListTag":
        return [kind, [encode(child) for child in tag]]
    if kind == "CompoundTag":
        return [kind, {key: encode(value) for key, value in tag.items()}]
    raise TypeError(f"Unsupported tag: {kind}")


def decode(data):
    kind, value = data
    if kind == "ListTag":
        return nbt.ListTag([decode(child) for child in value])
    if kind == "CompoundTag":
        return nbt.CompoundTag({key: decode(child) for key, child in value.items()})
    if kind not in SCALARS + ARRAYS:
        raise TypeError(f"Unsupported tag: {kind}")
    return getattr(nbt, kind)(value)


def pack(slot, item):
    tag = item.nbt
    saved = encode(tag)
    if decode(json.loads(json.dumps(saved))) != tag:
        raise ValueError(f"Item in slot {slot} cannot be saved safely")
    return {"slot": slot, "type": item.type.id, "amount": item.amount, "data": item.data, "nbt": saved}


def unpack(entry):
    item = ItemStack(entry["type"], entry["amount"], entry["data"])
    tag = decode(entry["nbt"])
    if len(tag):
        item.nbt = tag
    return item


class EnderChests:
    def __init__(self, plugin):
        self.plugin = plugin
        self.dir = Path(plugin.data_folder) / "enderchests"
        self.dir.mkdir(parents=True, exist_ok=True)

    def path(self, player):
        return self.dir / f"{player.unique_id}.json"

    def stash(self, player):
        try:
            path = self.path(player)
            if path.exists() and not self.restore(player):
                return
            chest = player.ender_chest
            items = []
            for slot in range(chest.size):
                item = chest.get_item(slot)
                if item is not None and item.type.id != "minecraft:air":
                    items.append(pack(slot, item))
            temporary = path.with_suffix(".tmp")
            with open(temporary, "w", encoding="utf-8") as file:
                json.dump({"player": player.name, "items": items}, file)
                file.flush()
                os.fsync(file.fileno())
            os.replace(temporary, path)
            chest.clear()
        except Exception:
            self.plugin.logger.error(f"Ender chest of {player.name} left untouched:\n{traceback.format_exc()}")

    def restore(self, player):
        path = self.path(player)
        if not path.exists():
            return True
        try:
            with open(path, "r", encoding="utf-8") as file:
                entries = json.load(file)["items"]
            items = [(entry["slot"], unpack(entry)) for entry in entries]
            chest = player.ender_chest
            chest.clear()
            for slot, item in items:
                chest.set_item(slot, item)
            os.replace(path, path.with_suffix(".bak"))
            return True
        except Exception:
            self.plugin.logger.error(f"Ender chest of {player.name} not restored, kept in {path}:\n{traceback.format_exc()}")
            return False
