"""Text state for the hybrid visual setting (vrtstate / vstepstate).

format_state() turns the mod's "hud" reply (Controller.hud: the per-tick observation plus biome, time, armor, XP
progress, effects and the F3 targeted block / fluid / entity) into a short English block that the agent receives with
every look / act screenshot. It holds only what a human player can read from the HUD, the F3 debug screen and their own
inventory: no block search, no entity lists beyond the crosshair, no memory, no paths.
"""
import math

DIRECTIONS = ("south", "west", "north", "east")       # Minecraft Direction.fromYRot order
ARMOR_SLOTS = (("head", 39), ("chest", 38), ("legs", 37), ("feet", 36))
OFFHAND_SLOT = 40

GUIDE = ("Each look/act result also includes a text STATE block after the screenshot: what a human player can read "
         "from the HUD, the F3 debug screen and their own inventory at the moment of the screenshot. position "
         "(x, y, z; 'block' is the block you stand in), facing (yaw: 0 = south/+Z, 90 = west/-X, 180/-180 = "
         "north/-Z, -90 = east/+X; pitch: positive looks down), dimension, biome, time of day (24000 ticks per day: "
         "0-12000 day, 12000-13800 sunset, 13800-22200 night, 22200-24000 sunrise; outside the overworld only the day count), health, food, saturation, armor, air, XP, "
         "the selected hotbar slot and held item, your whole inventory (hotbar slots 1-9 = keys hotbar.1-9; main "
         "inventory as row.column, rows 1-3 from the top of the inventory screen), armor and offhand, active effects, "
         "the block / fluid under the crosshair (as F3 'Targeted Block', up to 20 blocks away; 'in reach' means you "
         "can mine or use it now) and the entity under the crosshair, and the open screen if any. It contains nothing "
         "else: no searches, no nearby entity lists, no map.")


def _id(name):
    name = str(name)
    return name[len("minecraft:"):] if name.startswith("minecraft:") else name


def _num(value, digits=1):
    text = f"{float(value):.{digits}f}"
    return text[:-2] if digits == 1 and text.endswith(".0") else text


def _stack(item):
    return f"{_id(item['item'])} x{item['count']}"


def _phase(time_of_day):
    if time_of_day < 12000:
        return "day"
    if time_of_day < 13800:
        return "sunset"
    if time_of_day < 22200:
        return "night"
    return "sunrise"


def _seconds(ticks):
    if ticks < 0:
        return "infinite"
    seconds = ticks // 20
    return f"{seconds // 60}:{seconds % 60:02d}"


def _target(kind, target):
    text = f"{kind} {_id(target['id'])} at {' '.join(map(str, target['pos']))}"
    if "face" in target:
        text += f" ({target['face']} face{', in reach' if target.get('in_reach') else ', out of reach'})"
    return text


def format_state(hud, tick=None):
    """The compact STATE block (English, stable line order) for one look/act result."""
    lines = [f"STATE{'' if tick is None else f' (tick {tick})'}"]
    pos = hud.get("pos")
    if pos is None:
        return lines[0] + "\nunavailable (no player in a world at this moment)"
    x, y, z = (float(v) for v in pos)
    lines.append(f"position: x {x:.3f}, y {y:.3f}, z {z:.3f} (block {math.floor(x)} {math.floor(y)} {math.floor(z)})"
                 f" | dimension: {_id(hud.get('dimension', '?'))} | biome: {_id(hud.get('biome', '?'))}")
    yaw = ((float(hud.get("yaw", 0)) + 180) % 360) - 180          # Mth.wrapDegrees, as F3 shows it
    pitch = float(hud.get("pitch", 0))
    facing = DIRECTIONS[math.floor(yaw / 90 + 0.5) & 3]
    lines.append(f"facing: {facing} (yaw {yaw:.1f}, pitch {pitch:.1f})")
    if "day_time" in hud:
        day_time = int(hud["day_time"])
        tod = day_time % 24000
        if _id(hud.get("dimension", "")) == "overworld":
            lines.append(f"time: day {day_time // 24000 + 1}, {tod}/24000 ({_phase(tod)})")
        else:                     # no sun outside the overworld: F3 shows only the day count there
            lines.append(f"time: day {day_time // 24000 + 1}")
    health = _num(hud.get("health", 0))
    vitals = [f"health {health}/{_num(hud.get('max_health', 20))}" + (" (dead)" if hud.get("is_dead") else ""),
              f"food {hud.get('food', '?')}/20", f"saturation {_num(hud.get('saturation', 0))}",
              f"armor {hud.get('armor', '?')}", f"air {hud.get('air', '?')}/300",
              f"xp level {hud.get('xp_level', 0)}"
              + (f" ({round(100 * float(hud['xp_progress']))}% to next)" if "xp_progress" in hud else "")]
    lines.append(" | ".join(vitals))
    slots = {int(item["slot"]): item for item in hud.get("inventory", [])}
    selected = int(hud.get("selected_slot", 0))
    held = slots.get(selected)
    offhand = slots.get(OFFHAND_SLOT)
    lines.append(f"selected: hotbar.{selected + 1} = {_stack(held) if held else 'empty hand'}"
                 f" | offhand: {_stack(offhand) if offhand else 'empty'}")
    hotbar = [f"{s + 1} {_stack(slots[s])}" for s in range(9) if s in slots]
    lines.append("hotbar: " + (", ".join(hotbar) if hotbar else "empty"))
    main = [f"{(s - 9) // 9 + 1}.{(s - 9) % 9 + 1} {_stack(slots[s])}" for s in range(9, 36) if s in slots]
    lines.append("inventory (row.col): " + (", ".join(main) if main else "empty"))
    lines.append("armor: " + ", ".join(f"{name} {_stack(slots[s]) if s in slots else '-'}" for name, s in ARMOR_SLOTS))
    effects = [f"{_id(e['id'])} {e['level']} ({_seconds(int(e['ticks']))})" for e in hud.get("effects", [])]
    lines.append("effects: " + (", ".join(effects) if effects else "none"))
    crosshair = [_target("block", hud["target_block"]) if "target_block" in hud else "block none"]
    if "target_fluid" in hud:
        crosshair.append(_target("fluid", hud["target_fluid"]))
    entity = hud.get("target_entity")
    crosshair.append(f"entity {_id(entity['id'])}" + (f" \"{entity['name']}\"" if entity.get("name") else "")
                     if entity else "entity none")
    lines.append("crosshair: " + " | ".join(crosshair))
    if hud.get("is_gui_open"):
        screen = hud.get("container") or str(hud.get("screen") or "unknown").rsplit(".", 1)[-1]
        carried = hud.get("carried")
        lines.append(f"screen: {_id(screen)} open" + (f", carrying {_id(carried)}" if carried else ""))
    else:
        lines.append("screen: none")
    return "\n".join(lines)
