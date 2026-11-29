"""Migrate pre-1.21 map logic so it runs on 1.21.1 (task copies only; originals untouched).

Two breaking changes hit community maps:
  * 1.21 renamed datapack folders (functions -> function, advancements -> advancement, ...);
    old packs show as enabled but none of their functions/advancements load.
  * 1.20.5 replaced item NBT ({Count:1b,tag:{...}}) with data components, so commands such
    as `give @s stone_sword{Unbreakable:1b}` or `nbt={Inventory:[{tag:...}]}` fail to parse.

This module rewrites datapacks on disk and converts command text (functions and, via
host commands after load, command blocks). Conversions cover the common item tags;
anything unknown is kept as custom_data. Standard library only.
"""
import io
import json
import re
import zipfile
from pathlib import Path

PACK_FORMAT = 48  # 1.21 / 1.21.1

FOLDER_RENAMES = {
    "functions": "function", "advancements": "advancement", "recipes": "recipe",
    "loot_tables": "loot_table", "predicates": "predicate", "item_modifiers": "item_modifier",
    "structures": "structure",
}
TAG_RENAMES = {
    "functions": "function", "blocks": "block", "items": "item", "entity_types": "entity_type",
    "fluids": "fluid", "game_events": "game_event",
}


# ---------------------------------------------------------------- SNBT

class Num:
    """SNBT number with its type suffix kept (b, s, l, f, d or '' for int/double)."""

    def __init__(self, text):
        self.text = text

    @property
    def value(self):
        body = self.text.rstrip("bBsSlLfFdD")
        return float(body) if any(c in body for c in ".eE") else int(body)

    def __repr__(self):
        return self.text


class Raw:
    """A bare word (unquoted string, boolean)."""

    def __init__(self, text):
        self.text = text

    def __repr__(self):
        return self.text


class TypedArray(list):
    def __init__(self, kind, items):
        super().__init__(items)
        self.kind = kind


_NUMBER = re.compile(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?[bBsSlLfFdD]?$")


class SNBTError(ValueError):
    pass


class _Parser:
    def __init__(self, text, pos=0):
        self.s, self.i = text, pos

    def ws(self):
        while self.i < len(self.s) and self.s[self.i] in " \t\n\r":
            self.i += 1

    def peek(self):
        self.ws()
        return self.s[self.i] if self.i < len(self.s) else ""

    def expect(self, ch):
        if self.peek() != ch:
            raise SNBTError(f"expected {ch!r} at {self.i}")
        self.i += 1

    def value(self):
        ch = self.peek()
        if ch == "{":
            return self.compound()
        if ch == "[":
            return self.list()
        if ch in "\"'":
            return self.quoted()
        return self.word()

    def quoted(self):
        quote = self.s[self.i]
        self.i += 1
        out = []
        while self.i < len(self.s):
            ch = self.s[self.i]
            if ch == "\\":
                out.append(self.s[self.i + 1])
                self.i += 2
                continue
            if ch == quote:
                self.i += 1
                return "".join(out)
            out.append(ch)
            self.i += 1
        raise SNBTError("unterminated string")

    def word(self):
        start = self.i
        while self.i < len(self.s) and (self.s[self.i].isalnum() or self.s[self.i] in "._+-:"):
            self.i += 1
        text = self.s[start:self.i]
        if not text:
            raise SNBTError(f"unexpected {self.s[self.i:self.i + 10]!r} at {self.i}")
        return Num(text) if _NUMBER.match(text) else Raw(text)

    def key(self):
        if self.peek() in "\"'":
            return self.quoted()
        start = self.i
        while self.i < len(self.s) and (self.s[self.i].isalnum() or self.s[self.i] in "._+-"):
            self.i += 1
        if start == self.i:
            raise SNBTError(f"bad key at {self.i}")
        return self.s[start:self.i]

    def compound(self):
        self.expect("{")
        out = {}
        if self.peek() == "}":
            self.i += 1
            return out
        while True:
            key = self.key()
            self.expect(":")
            out[key] = self.value()
            ch = self.peek()
            self.i += 1
            if ch == "}":
                return out
            if ch != ",":
                raise SNBTError(f"expected , or }} at {self.i - 1}")

    def list(self):
        self.expect("[")
        if self.s[self.i:self.i + 2] in ("B;", "I;", "L;"):
            kind = self.s[self.i]
            self.i += 2
            items = []
            while self.peek() != "]":
                items.append(self.word())
                if self.peek() == ",":
                    self.i += 1
            self.i += 1
            return TypedArray(kind, items)
        out = []
        if self.peek() == "]":
            self.i += 1
            return out
        while True:
            out.append(self.value())
            ch = self.peek()
            self.i += 1
            if ch == "]":
                return out
            if ch != ",":
                raise SNBTError(f"expected , or ] at {self.i - 1}")


def parse_snbt(text, pos=0):
    """Parse one SNBT value starting at pos; return (value, end_index)."""
    parser = _Parser(text, pos)
    value = parser.value()
    return value, parser.i


def _quote(text):
    if re.fullmatch(r"[A-Za-z0-9._+-]+", text) and not _NUMBER.match(text):
        return text
    if '"' in text and "'" not in text:
        return "'" + text.replace("\\", "\\\\") + "'"
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def dump_snbt(value):
    if isinstance(value, dict):
        return "{" + ",".join(f"{_quote(k)}:{dump_snbt(v)}" for k, v in value.items()) + "}"
    if isinstance(value, TypedArray):
        return f"[{value.kind};" + ",".join(dump_snbt(v) for v in value) + "]"
    if isinstance(value, list):
        return "[" + ",".join(dump_snbt(v) for v in value) + "]"
    if isinstance(value, (Num, Raw)):
        return value.text
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    return _quote(str(value))


# ---------------------------------------------------------------- items: NBT tag -> components

def _num(value):
    return value.value if isinstance(value, Num) else value


def _ns(name):
    name = name.text if isinstance(name, Raw) else str(name)
    return name if ":" in name else f"minecraft:{name}"


def tag_to_components(tag):
    """Map a pre-1.20.5 item `tag` compound to 1.20.5+ components (keys without namespace)."""
    tag = dict(tag)
    comps, custom = {}, {}
    display = tag.pop("display", None)
    if isinstance(display, dict):
        if "Name" in display:
            comps["custom_name"] = display["Name"]
        if "Lore" in display:
            comps["lore"] = display["Lore"]
        if "color" in display:
            comps["dyed_color"] = {"rgb": display["color"]}
    for old, new in (("Enchantments", "enchantments"), ("StoredEnchantments", "stored_enchantments")):
        if old in tag:
            levels = {}
            for entry in tag.pop(old) or []:
                if isinstance(entry, dict) and "id" in entry:
                    levels[_ns(entry["id"])] = Num(str(int(_num(entry.get("lvl", Num("1"))))))
            comps[new] = {"levels": levels}
    if "Unbreakable" in tag:
        if _num(tag.pop("Unbreakable")):
            comps["unbreakable"] = {}
    if "Damage" in tag:
        comps["damage"] = Num(str(int(_num(tag.pop("Damage")))))
    if "CustomModelData" in tag:
        comps["custom_model_data"] = Num(str(int(_num(tag.pop("CustomModelData")))))
    if "RepairCost" in tag:
        comps["repair_cost"] = Num(str(int(_num(tag.pop("RepairCost")))))
    potion = {}
    if "Potion" in tag:
        potion["potion"] = _ns(tag.pop("Potion"))
    if "CustomPotionColor" in tag:
        potion["custom_color"] = tag.pop("CustomPotionColor")
    if "CustomPotionEffects" in tag:
        effects = []
        for effect in tag.pop("CustomPotionEffects") or []:
            if isinstance(effect, dict) and "Id" not in effect:
                new = {"id": _ns(effect.get("id", Raw("speed")))}
                for old_key, new_key in (("Amplifier", "amplifier"), ("Duration", "duration"),
                                         ("ShowParticles", "show_particles"), ("Ambient", "ambient")):
                    if old_key in effect:
                        new[new_key] = effect[old_key]
                effects.append(new)
        if effects:
            potion["custom_effects"] = effects
    if potion:
        comps["potion_contents"] = potion
    for old, new in (("CanDestroy", "can_break"), ("CanPlaceOn", "can_place_on")):
        if old in tag:
            comps[new] = {"predicates": [{"blocks": _ns(b)} for b in tag.pop(old) or []]}
    if "SkullOwner" in tag:
        owner = tag.pop("SkullOwner")
        comps["profile"] = owner if isinstance(owner, str) else {"name": owner.get("Name", "")} if isinstance(owner, dict) else owner
    if "pages" in tag and ("title" in tag or "author" in tag):
        comps["written_book_content"] = {"pages": tag.pop("pages"), "title": tag.pop("title", ""),
                                         "author": tag.pop("author", "")}
    elif "pages" in tag:
        comps["writable_book_content"] = {"pages": tag.pop("pages")}
    if "EntityTag" in tag:
        comps["entity_data"] = tag.pop("EntityTag")
    if "BlockEntityTag" in tag:
        comps["block_entity_data"] = tag.pop("BlockEntityTag")
    tag.pop("HideFlags", None)  # tooltip flags changed shape; dropping only affects tooltips
    if tag:
        custom.update(tag)
    if custom:
        comps["custom_data"] = custom
    return comps


def convert_item_compound(item):
    """{id, Count, tag} (pre-1.20.5) -> {id, count, components}; recurse into nested items."""
    if not isinstance(item, dict):
        return item, False
    changed = False
    out = {}
    for key, value in item.items():
        new, sub = convert_nbt(value)
        out[key] = new
        changed |= sub
    if "id" in out and ("Count" in out or "tag" in out):
        if "Count" in out:
            out["count"] = Num(str(int(_num(out.pop("Count")))))
        if "tag" in out:
            comps = tag_to_components(out.pop("tag"))
            if comps:
                out["components"] = {f"minecraft:{k}": v for k, v in comps.items()}
        changed = True
    return out, changed


def convert_nbt(value):
    """Recursively convert every item compound inside an NBT value."""
    if isinstance(value, dict):
        return convert_item_compound(value)
    if isinstance(value, list) and not isinstance(value, TypedArray):
        changed = False
        out = []
        for entry in value:
            new, sub = convert_nbt(entry)
            out.append(new)
            changed |= sub
        return out, changed
    return value, False


def components_argument(comps):
    """Components as the [k=v,...] suffix of an item stack argument."""
    return "[" + ",".join(f"{k}={dump_snbt(v)}" for k, v in comps.items()) + "]"


# ---------------------------------------------------------------- commands

# Item-stack arguments: give/clear take `<item>{nbt}`; item replace ... with <item>{nbt}.
_ITEM_ARG = re.compile(
    r"(?P<head>\b(?:give|clear)\s+(?:@[a-z](?:\[[^\]]*\])?|\S+)\s+|\bwith\s+)"
    r"(?P<item>#?[a-z0-9_.\-]+:?[a-z0-9_./\-]*)\{")


def convert_command(command):
    """Rewrite pre-1.20.5 item NBT in one command; return (new_command, changed).

    `give/clear <target> <item>{tag}` and `... with <item>{tag}` become `<item>[components]`;
    any other SNBT compound has its item compounds ({id, Count, tag}) converted in place.
    """
    out, i, changed = [], 0, False
    while True:
        brace = command.find("{", i)
        if brace == -1:
            out.append(command[i:])
            break
        item_arg = next((m for m in _ITEM_ARG.finditer(command, i) if m.end() - 1 == brace), None)
        try:
            value, end = parse_snbt(command, brace)
        except SNBTError:
            out.append(command[i:brace + 1])
            i = brace + 1
            continue
        out.append(command[i:brace])
        if item_arg is not None and isinstance(value, dict):
            comps = tag_to_components(value)
            out.append(components_argument(comps) if comps else "")
            changed = True
        else:
            new, sub = convert_nbt(value)
            out.append(dump_snbt(new) if sub else command[brace:end])
            changed |= sub
        i = end
    return "".join(out), changed


def convert_function_text(text):
    lines, changed = [], 0
    for line in text.splitlines():
        stripped = line.lstrip()
        if stripped and not stripped.startswith("#"):
            new, sub = convert_command(line)
            if sub:
                changed += 1
                line = new
        lines.append(line)
    return "\n".join(lines) + ("\n" if text.endswith("\n") else ""), changed


# ---------------------------------------------------------------- JSON (advancements, recipes, loot)

def convert_json(data):
    """Item fields renamed in 1.20.5: icon/result {"item": ..} -> {"id": ..}; drop nbt strings."""
    changed = False
    if isinstance(data, dict):
        out = {}
        for key, value in data.items():
            new, sub = convert_json(value)
            out[key] = new
            changed |= sub
        for holder in ("icon", "result"):
            item = out.get(holder)
            if isinstance(item, dict) and "item" in item and "id" not in item:
                item["id"] = item.pop("item")
                item.pop("nbt", None)
                if "count" not in item and "Count" in item:
                    item["count"] = item.pop("Count")
                changed = True
        return out, changed
    if isinstance(data, list):
        out = []
        for value in data:
            new, sub = convert_json(value)
            out.append(new)
            changed |= sub
        return out, changed
    return data, False


# ---------------------------------------------------------------- datapacks

def _renamed(parts):
    """Path parts inside a pack -> 1.21 names (data/<ns>/<folder>/... and data/<ns>/tags/<kind>/...)."""
    parts = list(parts)
    for start in range(len(parts) - 2):
        if parts[start] == "data":
            if parts[start + 2] in FOLDER_RENAMES:
                parts[start + 2] = FOLDER_RENAMES[parts[start + 2]]
            if parts[start + 2] == "tags" and len(parts) > start + 3 and parts[start + 3] in TAG_RENAMES:
                parts[start + 3] = TAG_RENAMES[parts[start + 3]]
            break
    return parts


def _migrate_file(name, data, stats):
    if name.endswith(".mcfunction"):
        text, changed = convert_function_text(data.decode("utf-8", "replace"))
        stats["function_lines_converted"] += changed
        return text.encode("utf-8")
    if name.endswith(".json") and "/data/" in "/" + name:
        try:
            parsed = json.loads(data.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return data
        parsed, changed = convert_json(parsed)
        if changed:
            stats["json_files_converted"] += 1
            return json.dumps(parsed, indent=2).encode("utf-8")
        return data
    if name.endswith("pack.mcmeta") and name.count("/") == 0:
        try:
            meta = json.loads(data.decode("utf-8-sig"))
        except (ValueError, UnicodeDecodeError):
            return data
        pack = meta.setdefault("pack", {})
        if pack.get("pack_format") != PACK_FORMAT:
            stats["pack_format_updated"] += 1
            pack["pack_format"] = PACK_FORMAT
            pack.pop("supported_formats", None)
        return json.dumps(meta, indent=2).encode("utf-8")
    return data


def _new_stats():
    return {"packs": 0, "files_renamed": 0, "function_lines_converted": 0,
            "json_files_converted": 0, "pack_format_updated": 0}


def migrate_pack_folder(pack, stats):
    files = [p for p in pack.rglob("*") if p.is_file()]
    for path in files:
        relative = path.relative_to(pack).parts
        target = pack.joinpath(*_renamed(relative))
        data = _migrate_file("/".join(relative), path.read_bytes(), stats)
        if target != path:
            stats["files_renamed"] += 1
            if target.exists():  # a 1.21 overlay/copy already there: keep it
                path.unlink()
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            path.unlink()
        target.write_bytes(data)
    for directory in sorted((p for p in pack.rglob("*") if p.is_dir()), key=lambda p: -len(p.parts)):
        if not any(directory.iterdir()):
            directory.rmdir()


def migrate_pack_zip(path, stats):
    buffer = io.BytesIO()
    seen = set()
    with zipfile.ZipFile(path) as old, zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as new:
        names = [i for i in old.infolist() if not i.is_dir()]
        # Prefer files already at their 1.21 path over renamed duplicates.
        for info in sorted(names, key=lambda i: _renamed(i.filename.split("/")) != i.filename.split("/")):
            target = "/".join(_renamed(info.filename.split("/")))
            if target in seen:
                continue
            seen.add(target)
            if target != info.filename:
                stats["files_renamed"] += 1
            new.writestr(target, _migrate_file(info.filename, old.read(info), stats))
    path.write_bytes(buffer.getvalue())


def migrate_datapacks(world):
    """Rewrite every datapack of a world copy in place; return statistics."""
    stats = _new_stats()
    packs = Path(world) / "datapacks"
    if not packs.is_dir():
        return stats
    for pack in sorted(packs.iterdir()):
        try:
            if pack.is_dir() and (pack / "pack.mcmeta").exists():
                migrate_pack_folder(pack, stats)
                stats["packs"] += 1
            elif pack.suffix == ".zip" and zipfile.is_zipfile(pack):
                migrate_pack_zip(pack, stats)
                stats["packs"] += 1
        except (OSError, zipfile.BadZipFile) as exc:
            stats.setdefault("errors", []).append(f"{pack.name}: {exc}")
    return stats


def command_block_patches(command_blocks):
    """Command blocks needing new text: [{dim, pos, command}] from tools/maps/inspect_map.scan() or nbt.command_blocks()."""
    patches = []
    for block in command_blocks:
        new, changed = convert_command(block["command"])
        if changed:
            patches.append({"dim": block["dim"], "pos": block["pos"], "old": block["command"], "command": new})
    return patches


def patch_commands(patch):
    """Host commands that rewrite one command block in a loaded world."""
    x, y, z = patch["pos"]
    dimension = {"overworld": "minecraft:overworld", ".": "minecraft:overworld", "DIM-1": "minecraft:the_nether",
                 "DIM1": "minecraft:the_end"}.get(patch["dim"])
    if dimension is None:
        match = re.match(r"dimensions/([^/]+)/([^/]+)", patch["dim"])
        dimension = f"{match.group(1)}:{match.group(2)}" if match else "minecraft:overworld"
    command = patch["command"].replace("\\", "\\\\").replace("'", "\\'")
    prefix = f"execute in {dimension} run "
    return [prefix + f"forceload add {x} {z}",
            prefix + f"data merge block {x} {y} {z} {{Command:'{command}'}}",
            prefix + f"forceload remove {x} {z}"]
