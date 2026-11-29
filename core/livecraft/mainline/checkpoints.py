"""Canonical stage starts for the mainline spec.

Two origins, one manifest format (``<out>/<checkpoint>-<seed>.json`` next to the world ZIP):

* generated: fresh world on a fixed seed + the setup recipe in the spec (kit, position anchor,
  structures, time, respawn). The recipe is the source of truth; the ZIP is a cache.
* played: a save from a real playthrough (human or agent). It is accepted only if the
  evaluator confirms the previous stage's end-state checks on it.
"""
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from .evaluator import MainlineEvaluator, _is_final, _leaves, load_spec

ARMOR_SLOTS = {"head": "armor.head", "chest": "armor.chest", "legs": "armor.legs", "feet": "armor.feet",
               "offhand": "weapon.offhand"}


class SetupError(RuntimeError):
    pass


def _run(host, command, log, allow_noop=False):
    """allow_noop: commands like clear/effect clear report failure when there was nothing to do."""
    reply = host.command(command)
    log.append({"command": command, "success": bool(reply.get("success")), "messages": reply.get("messages", [])})
    if not reply.get("success") and not allow_noop:
        raise SetupError(f"{command}: {reply.get('messages')}")
    return reply


def build_starter_house(host, x, z, level, log):
    """The standard hut at column (x, z); returns (player position, bed head position).

    5x5 oak planks, 3x3 interior two blocks high, floor replacing the top ground block, door in the south
    wall. Interior: bed along the north wall, crafting table; furnace and torch from 'stone', chest from 'iron'.
    """
    g = host.probe(surface=[int(x), int(z)])["surface_y"]
    x, z = int(x), int(z)
    _run(host, f"fill {x - 3} {g} {z - 3} {x + 3} {g + 4} {z + 3} minecraft:air", log, allow_noop=True)
    _run(host, f"fill {x - 2} {g - 3} {z - 2} {x + 2} {g - 2} {z + 2} minecraft:dirt replace minecraft:air", log, allow_noop=True)
    _run(host, f"fill {x - 2} {g - 1} {z - 2} {x + 2} {g + 2} {z + 2} minecraft:oak_planks hollow", log)
    _run(host, f"setblock {x} {g} {z + 2} minecraft:oak_door[facing=north,half=lower,hinge=left]", log)
    _run(host, f"setblock {x} {g + 1} {z + 2} minecraft:oak_door[facing=north,half=upper,hinge=left]", log)
    _run(host, f"setblock {x - 1} {g} {z - 1} minecraft:red_bed[facing=east,part=foot]", log)
    _run(host, f"setblock {x} {g} {z - 1} minecraft:red_bed[facing=east,part=head]", log)
    _run(host, f"setblock {x + 1} {g} {z - 1} minecraft:crafting_table", log)
    if level in ("stone", "iron"):
        _run(host, f"setblock {x + 1} {g} {z} minecraft:furnace[facing=west]", log)
        _run(host, f"setblock {x - 1} {g + 1} {z + 1} minecraft:wall_torch[facing=east]", log)
    if level == "iron":
        _run(host, f"setblock {x - 1} {g} {z} minecraft:chest[facing=east]", log)
    return (x + 0.5, g, z + 0.5), (x, g, z - 1)


def prepare_portal_room(host, advance, sx, sz, log):
    """Activate the End portal of the stronghold nearest to (sx, sz) and put a bed beside it.

    Returns the bed head position (the respawn point), as a human leaves it after stage G.
    """
    q = {"id": "minecraft:stronghold", "from": [sx, sz], "piece": True, "piece_type": "minecraft:shpr",
         "frames": True, "bed_spot": True}
    room = host.probe(structure=q)["structure"]
    if "piece_bbox" not in room or len(room.get("frames", [])) != 12 or "bed_spot" not in room:
        raise SetupError(f"Portal room not usable: { {k: v for k, v in room.items() if k != 'frames'} }")
    x1, _, z1, x2, _, z2 = room["piece_bbox"]
    _run(host, f"forceload add {x1} {z1} {x2} {z2}", log)
    advance(5)
    xs = [int(f["pos"][0]) for f in room["frames"]]
    zs = [int(f["pos"][2]) for f in room["frames"]]
    fy = room["frames"][0]["pos"][1]
    for f in room["frames"]:
        x, y, z = (int(v) for v in f["pos"])
        _run(host, f"setblock {x} {y} {z} minecraft:end_portal_frame[facing={f['facing']},eye=true]", log, allow_noop=True)
    _run(host, f"fill {min(xs) + 1} {int(fy)} {min(zs) + 1} {max(xs) - 1} {int(fy)} {max(zs) - 1} minecraft:end_portal", log)
    bx, by, bz = (int(v) for v in room["bed_spot"])
    _run(host, f"setblock {bx} {by} {bz} minecraft:red_bed[facing=east,part=foot]", log)
    _run(host, f"setblock {bx + 1} {by} {bz} minecraft:red_bed[facing=east,part=head]", log)
    _run(host, f"forceload remove {x1} {z1} {x2} {z2}", log)
    return bx + 1, by, bz


def _surface_at(host, x, z, log):
    """Deterministic start: the centre of column (x, z), on top of its highest solid block, facing south."""
    y = host.probe(surface=[int(x), int(z)])["surface_y"]
    _run(host, f"tp @s {int(x) + 0.5} {y} {int(z) + 0.5} 0 0", log)


def apply_checkpoint(host, advance, spec, checkpoint_id):
    """Run the setup recipe on a freshly created world. advance(n) runs n no-op ticks.

    Returns the list of executed commands with their replies (stored in the manifest).
    """
    cp = spec["checkpoints"][checkpoint_id]
    log = []
    _run(host, "gamerule spawnRadius 0", log)
    _run(host, "weather clear 6000", log)
    probe = host.probe()
    sx, _, sz = probe["world_spawn"]
    anchor = cp["position"]
    bed = None
    if anchor == "world_spawn":
        _surface_at(host, sx, sz, log)
    elif anchor == "starter_house":
        (px, py, pz), bed = build_starter_house(host, sx, sz, cp["house"], log)
        _run(host, f"tp @s {px} {py} {pz} 0 0", log)
    elif anchor == "stronghold_start_piece":
        found = host.probe(structure={"id": "minecraft:stronghold", "from": [sx, sz], "piece": True})["structure"]
        if not found.get("found") or "spot" not in found:
            raise SetupError(f"No standable stronghold start piece found: {found}")
        x, y, z = found["spot"]
        _run(host, f"tp @s {x} {y} {z}", log)
    elif anchor == "end_spawn_platform":
        # Saved worlds with a live End arena come back with duplicated end crystals, so the
        # save stays in the Overworld and the move into the End happens after loading (on_load).
        _surface_at(host, sx, sz, log)
    else:
        raise SetupError(f"Unknown position anchor {anchor}")
    advance(5)   # let the destination chunks load before building next to the player
    for structure in cp.get("structures", []):
        if structure == "nether_portal_lit_adjacent_to_start":
            _run(host, "fill ~1 ~ ~2 ~6 ~4 ~4 minecraft:air", log, allow_noop=True)
            _run(host, "fill ~2 ~-1 ~3 ~5 ~3 ~3 minecraft:obsidian", log)
            _run(host, "fill ~3 ~ ~3 ~4 ~2 ~3 minecraft:nether_portal[axis=x]", log)
        elif structure == "nether_portal_lit_outside_house":
            # 4 blocks south of the house door, facing it; frame on the ground, 2x3 portal
            x, y, z = int(sx), int(bed[1]), int(sz) + 6
            _run(host, f"fill {x - 2} {y} {z - 1} {x + 3} {y + 4} {z + 1} minecraft:air", log, allow_noop=True)
            _run(host, f"fill {x - 1} {y - 1} {z} {x + 2} {y + 3} {z} minecraft:obsidian", log)
            _run(host, f"fill {x} {y} {z} {x + 1} {y + 2} {z} minecraft:nether_portal[axis=x]", log)
        else:
            raise SetupError(f"Unknown structure {structure}")
    _run(host, "clear @s", log, allow_noop=True)
    for item in cp["kit"]:
        _run(host, f"give @s {item['id']} {item['count']}", log)
    for item in cp["equip"]:
        _run(host, f"item replace entity @s {ARMOR_SLOTS[item['slot']]} with {item['id']}", log)
    _run(host, f"time set {cp.get('day', 0) * 24000 + cp['time_of_day']}", log)
    if cp.get("respawn") == "start":
        _run(host, "spawnpoint @s ~ ~ ~", log)
    elif cp.get("respawn") == "house_bed":
        _run(host, f"spawnpoint @s {bed[0]} {bed[1]} {bed[2]}", log)
    elif cp.get("respawn") == "stronghold_portal_room":
        rx, ry, rz = prepare_portal_room(host, advance, sx, sz, log)
        _run(host, f"spawnpoint @s {rx} {ry} {rz}", log)
    _run(host, "effect clear @s", log, allow_noop=True)
    # Advancements earned by holding the kit stay granted, as for a human who got here by playing; the
    # evaluator silently revokes the ones its tasks score at the start of the episode.
    advance(1)
    return log


def enter_end_platform(host, advance, log):
    """Teleport onto the obsidian platform at (100, 48, 0) in the End, as a portal entry would."""
    _run(host, "execute in minecraft:the_end run forceload add 96 -4 104 4", log)
    advance(5)
    _run(host, "execute in minecraft:the_end run fill 98 48 -2 102 48 2 minecraft:obsidian", log, allow_noop=True)
    _run(host, "execute in minecraft:the_end if block 100 48 0 minecraft:obsidian", log)
    _run(host, "execute in minecraft:the_end run fill 98 49 -2 102 51 2 minecraft:air", log, allow_noop=True)
    _run(host, "execute in minecraft:the_end run tp @s 100.5 49 0.5 90 0", log)
    _run(host, "execute in minecraft:the_end run forceload remove 96 -4 104 4", log)
    advance(5)


ON_LOAD = {"end_spawn_platform": enter_end_platform}


def load(env, manifest_path):
    """Start an evaluation episode from a checkpoint manifest: load the ZIP, run its on_load steps."""
    manifest_path = Path(manifest_path)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    world_zip = manifest_path.parent / manifest["world_zip"]
    if _sha256(world_zip) != manifest["world_sha256"]:
        raise SetupError(f"{world_zip} does not match the manifest sha256")
    env.reset(options={"world_path": str(world_zip)})
    log = []
    for step in manifest.get("on_load", []):
        ON_LOAD[step](env.evaluation, lambda n: env.step({"frames": n}), log)
    return manifest, log


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_manifest(out_dir, checkpoint_id, seed, origin, world_zip, extra):
    out_dir = Path(out_dir)
    manifest = {
        "checkpoint": checkpoint_id, "seed": seed, "origin": origin,
        "minecraft_version": "1.21.1", "world_zip": Path(world_zip).name, "world_sha256": _sha256(world_zip),
        "created_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), **extra,
    }
    path = out_dir / f"{checkpoint_id}-{seed}.json"
    path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path, manifest


def generate(env, checkpoint_id, seed, out_dir, spec=None):
    """Create the canonical start for checkpoint_id on seed and save it as a ZIP + manifest."""
    spec = spec or load_spec()
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    env.reset(seed=seed)
    log = apply_checkpoint(env.evaluation, lambda n: env.step({"frames": n}), spec, checkpoint_id)
    state = env.evaluation.probe()
    world_zip = out_dir / f"{checkpoint_id}-{seed}.zip"
    env.save_world(world_zip)
    on_load = [spec["checkpoints"][checkpoint_id]["position"]] if spec["checkpoints"][checkpoint_id]["position"] in ON_LOAD else []
    return write_manifest(out_dir, checkpoint_id, seed, "generated", world_zip, {
        "spec_revision": spec.get("spec_revision"), "setup": log, "on_load": on_load,
        "start_state": {k: state.get(k) for k in ("dimension", "pos", "respawn", "world_spawn")},
    })


def run_checkpoint_name(n, new, keep=8):
    """Directory name of the n-th checkpoint saved during a run: the newly passed task ids, or "periodic". At most
    `keep` ids are named ("-plus<k>" for the rest): the first checkpoint of a resumed long-horizon run can follow
    dozens of passed tasks, and a name over the 255-byte limit made every later checkpoint of the run fail."""
    if not new:
        return f"{n:03d}-periodic"
    return f"{n:03d}-milestone-" + "-".join(new[:keep]) + (f"-plus{len(new) - keep}" if len(new) > keep else "")


def handoff_stage(spec, checkpoint_id):
    """The stage whose exit is checkpoint_id (its end-state checks define a valid handoff)."""
    return next((s for s in spec["stages"] if s.get("exit_checkpoint") == checkpoint_id), None)


def register_played(env, checkpoint_id, world_zip, out_dir, seed=None, spec=None):
    """Validate a played save as a start for checkpoint_id; copy it into out_dir if it passes."""
    import shutil
    spec = spec or load_spec()
    stage = handoff_stage(spec, checkpoint_id)
    if stage is None:
        raise ValueError(f"{checkpoint_id} is not the exit of any stage")
    finals = [t for t in stage["tasks"] if any(_is_final(leaf) for _, leaf in _leaves(t["check"]))]
    env.reset(options={"world_path": str(world_zip)})
    ev = MainlineEvaluator(env.evaluation, spec, setting="stage", stage=stage["id"])
    ev.tasks = finals
    ev.start(0)
    report = ev.finish(0)
    accepted = report["passed"] == report["total"]
    result = {"accepted": accepted, "handoff_stage": stage["id"], "handoff_checks": report["tasks"]}
    if not accepted:
        return None, result
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    tag = seed if seed is not None else _sha256(world_zip)[:12]
    dest = out_dir / f"{checkpoint_id}-{tag}.zip"
    shutil.copyfile(world_zip, dest)
    state = env.evaluation.probe()
    return write_manifest(out_dir, checkpoint_id, tag, "played", dest, {
        "spec_revision": spec.get("spec_revision"), "source": str(world_zip), "validation": result,
        "start_state": {k: state.get(k) for k in ("dimension", "pos", "respawn", "world_spawn")},
    })
