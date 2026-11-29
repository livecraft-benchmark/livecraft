"""Score a saved world against the mainline spec, without running the game.

    python -m livecraft.mainline.offline <world_dir> --stage A [--baseline-stats stats.json]

Reads stats/<uuid>.json, advancements/<uuid>.json, playerdata/<uuid>.dat and the region files.
A cross-check, not the score: both interfaces are scored live by MainlineEvaluator (the code interface through
the mod's evaluation host on the dedicated server). This reads statistics, advancements and every end-state
check (inventory, equipment, final position, final near_block, enclosed, respawn); "at some point" positions
and blocks use the run's trajectory. Checks it cannot see (dragon fight, structure distance) are unknown.

Stats in a save are lifetime totals: pass the stats file saved at the stage start as --baseline-stats
(not needed when the stage starts from S0, a fresh world).
"""
import argparse
import gzip
import json
import math
import struct
import sys
import zlib
from collections import deque
from pathlib import Path

from .evaluator import _combine, _leaves, load_spec

# Blocks without a collision shape (passable for the enclosure fill). Name fragments, matched on the id.
PASSABLE = ("air", "torch", "short_grass", "tall_grass", "fern", "flower", "tulip", "daisy", "poppy", "dandelion",
            "orchid", "allium", "bluet", "cornflower", "lily_of_the_valley", "wither_rose", "peony", "lilac", "rose_bush",
            "sunflower", "sapling", "mushroom", "sugar_cane", "wheat", "carrots", "potatoes", "beetroots", "sweet_berry",
            "vine", "button", "lever", "pressure_plate", "rail", "_sign", "banner", "water", "lava", "fire", "cobweb",
            "tripwire", "redstone_wire", "dead_bush", "nether_portal", "seagrass", "kelp", "glow_lichen", "moss_carpet_no",
            "pink_petals", "spore_blossom", "hanging_roots", "cave_vines", "light")
INV_SLOTS = {"container.*": range(0, 36), "armor.*": range(100, 104), "weapon.offhand": [-106],
             "armor.head": [103], "armor.chest": [102], "armor.legs": [101], "armor.feet": [100]}
EQUIP = {"head": 103, "chest": 102, "legs": 101, "feet": 100, "offhand": -106}


# ---------------------------------------------------------------- NBT

class _R:
    def __init__(self, b):
        self.b, self.i = b, 0

    def take(self, n):
        v = self.b[self.i:self.i + n]
        self.i += n
        return v

    def u(self, f):
        return struct.unpack(">" + f, self.take(struct.calcsize(f)))[0]

    def string(self):
        return self.take(self.u("H")).decode("utf-8", "replace")

    def payload(self, t):
        if t == 1: return self.u("b")
        if t == 2: return self.u("h")
        if t == 3: return self.u("i")
        if t == 4: return self.u("q")
        if t == 5: return self.u("f")
        if t == 6: return self.u("d")
        if t == 7: return self.take(self.u("i"))
        if t == 8: return self.string()
        if t == 9:
            et, n = self.u("b"), self.u("i")
            return [self.payload(et) for _ in range(n)]
        if t == 10:
            d = {}
            while (ct := self.u("b")) != 0:
                name = self.string()
                d[name] = self.payload(ct)
            return d
        if t == 11:
            n = self.u("i")
            return list(struct.unpack(f">{n}i", self.take(4 * n)))
        if t == 12:
            n = self.u("i")
            return list(struct.unpack(f">{n}q", self.take(8 * n)))
        raise ValueError(f"bad NBT tag {t}")

    def root(self):
        t = self.u("b")
        self.string()
        return self.payload(t)


def read_nbt(raw):
    if raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    elif raw[:1] == b"\x78":
        raw = zlib.decompress(raw)
    return _R(raw).root()


# ---------------------------------------------------------------- blocks

class Blocks:
    """Block names and sky light from the region files of one dimension (chunks cached)."""

    def __init__(self, world, dimension):
        sub = {"minecraft:overworld": "", "minecraft:the_nether": "DIM-1", "minecraft:the_end": "DIM1"}[dimension]
        self.region_dir = Path(world) / sub / "region"
        self.chunks = {}

    def _chunk(self, cx, cz):
        key = (cx, cz)
        if key not in self.chunks:
            self.chunks[key] = None
            path = self.region_dir / f"r.{cx >> 5}.{cz >> 5}.mca"
            if path.exists():
                data = path.read_bytes()
                loc = struct.unpack(">I", data[4 * ((cx & 31) + (cz & 31) * 32):][:4])[0]
                off, cnt = loc >> 8, loc & 0xFF
                if off and cnt:
                    length, comp = struct.unpack(">IB", data[off * 4096:off * 4096 + 5])
                    body = data[off * 4096 + 5:off * 4096 + 4 + length]
                    nbt = _R(zlib.decompress(body) if comp == 2 else gzip.decompress(body)).root()
                    self.chunks[key] = {s["Y"]: s for s in nbt.get("sections", [])}
        return self.chunks[key]

    def _section(self, x, y, z):
        ch = self._chunk(x >> 4, z >> 4)
        return None if ch is None else ch.get(y >> 4)

    def state(self, x, y, z):
        sec = self._section(x, y, z)
        if sec is None or "block_states" not in sec:
            return None
        bs = sec["block_states"]
        pal = bs["palette"]
        if len(pal) == 1 or "data" not in bs:
            return pal[0]
        bits = max(4, math.ceil(math.log2(len(pal))))
        per = 64 // bits
        idx = ((y & 15) << 8) | ((z & 15) << 4) | (x & 15)
        word = bs["data"][idx // per] & 0xFFFFFFFFFFFFFFFF
        return pal[(word >> ((idx % per) * bits)) & ((1 << bits) - 1)]

    def name(self, x, y, z):
        s = self.state(x, y, z)
        return None if s is None else s["Name"]

    def sky(self, x, y, z):
        sec = self._section(x, y, z)
        if sec is None:
            return 15
        light = sec.get("SkyLight")
        if not light:
            return 0 if "block_states" in sec and len(sec["block_states"]["palette"]) > 1 else 15
        idx = ((y & 15) << 8) | ((z & 15) << 4) | (x & 15)
        return (light[idx >> 1] >> ((idx & 1) * 4)) & 15

    def passable(self, x, y, z):
        s = self.state(x, y, z)
        if s is None:
            return True
        name = s["Name"].split(":", 1)[1]
        if name == "snow":
            return s.get("Properties", {}).get("layers", "1") == "1"
        return any(p in name for p in PASSABLE)


def _matches(state, block, resolved):
    if state is None:
        return False
    base, _, props = block.partition("[")
    if base.startswith("#"):
        if state["Name"] not in resolved:
            return False
    elif state["Name"] != base:
        return False
    for kv in filter(None, props.rstrip("]").split(",")):
        k, v = kv.split("=")
        if state.get("Properties", {}).get(k) != v:
            return False
    return True


def count_near(blocks, center, block, radius, resolved=()):
    cx, cy, cz = (math.floor(v) for v in center)
    return sum(_matches(blocks.state(x, y, z), block, set(resolved))
               for x in range(cx - radius, cx + radius + 1)
               for y in range(cy - radius, cy + radius + 1)
               for z in range(cz - radius, cz + radius + 1))


def enclosed(blocks, pos, max_cells):
    """Same rule as the probe: flood the passable cells from feet and head; no cell may see the sky."""
    x, y, z = (math.floor(v) for v in pos)
    seen = {(x, y, z), (x, y + 1, z)}
    queue = deque(seen)
    while queue and len(seen) <= max_cells:
        p = queue.popleft()
        if blocks.sky(*p) >= 15:
            return False, len(seen)
        for d in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)):
            n = (p[0] + d[0], p[1] + d[1], p[2] + d[2])
            if n not in seen and blocks.passable(*n):
                seen.add(n)
                queue.append(n)
    return len(seen) <= max_cells, len(seen)


# ---------------------------------------------------------------- scoring

def offline_uuid(name):
    """UUID an offline-mode server gives a player name (Java UUID.nameUUIDFromBytes("OfflinePlayer:" + name))."""
    import hashlib
    import uuid as _uuid
    h = bytearray(hashlib.md5(f"OfflinePlayer:{name}".encode()).digest())
    h[6] = (h[6] & 0x0F) | 0x30
    h[8] = (h[8] & 0x3F) | 0x80
    return str(_uuid.UUID(bytes=bytes(h)))


def load_player(world, player_name="Agent"):
    """The agent's data. Other players (e.g. a recording spectator) are ignored."""
    world = Path(world)
    uuid = offline_uuid(player_name)
    pdat = world / "playerdata" / f"{uuid}.dat"
    if not pdat.exists():
        files = list((world / "playerdata").glob("*.dat"))
        if len(files) != 1:
            raise FileNotFoundError(f"no playerdata for {player_name} ({uuid}) and {len(files)} other players")
        pdat = files[0]          # singleplayer-style worlds with one player
        uuid = pdat.stem
    player = read_nbt(pdat.read_bytes())
    stats_p = world / "stats" / f"{uuid}.json"
    adv_p = world / "advancements" / f"{uuid}.json"
    stats = json.loads(stats_p.read_text())["stats"] if stats_p.exists() else {}
    adv = json.loads(adv_p.read_text()) if adv_p.exists() else {}
    done = {k for k, v in adv.items() if isinstance(v, dict) and v.get("done")}
    return uuid, player, stats, done


def load_baseline(checkpoint, uuid):
    """Stats, finished advancements and respawn point of the agent in a start save (ZIP or folder)."""
    import zipfile
    checkpoint = Path(checkpoint)
    def read(rel):
        if checkpoint.is_dir():
            f = checkpoint / rel
            return json.loads(f.read_text()) if f.exists() else {}
        with zipfile.ZipFile(checkpoint) as z:
            names = [n for n in z.namelist() if n.endswith(rel)]
            return json.loads(z.read(names[0])) if names else {}
    stats = read(f"stats/{uuid}.json").get("stats", {})
    adv = read(f"advancements/{uuid}.json")
    rel = f"playerdata/{uuid}.dat"
    if checkpoint.is_dir():
        raw = (checkpoint / rel).read_bytes() if (checkpoint / rel).exists() else None
    else:
        with zipfile.ZipFile(checkpoint) as z:
            names = [n for n in z.namelist() if n.endswith(rel)]
            raw = z.read(names[0]) if names else None
    player = read_nbt(raw) if raw else {}
    respawn = ({"dimension": player.get("SpawnDimension", "minecraft:overworld"),
                "pos": [player["SpawnX"], player["SpawnY"], player["SpawnZ"]]} if "SpawnX" in player else None)
    return stats, {k for k, v in adv.items() if isinstance(v, dict) and v.get("done")}, respawn


def score(world, spec=None, setting="stage", stage=None, baseline_stats=None, player_name="Agent",
          trajectory=None, baseline=None):
    """trajectory: JSONL of {"pos", "dimension"} samples (the run's); baseline: the start save (ZIP/folder)."""
    spec = spec or load_spec()
    tasks = (next(s for s in spec["stages"] if s["id"] == stage)["tasks"] if setting == "stage" else spec["milestones"])
    uuid, player, stats, done = load_player(world, player_name)
    base = json.loads(Path(baseline_stats).read_text())["stats"] if baseline_stats else {}
    base_done, base_respawn = set(), None
    if baseline:
        base, base_done, base_respawn = load_baseline(baseline, uuid)
    samples = []
    if trajectory:
        for line in Path(trajectory).read_text().splitlines():
            try:
                e = json.loads(line)
            except json.JSONDecodeError:
                continue
            if e.get("pos") and len(e["pos"]) == 3 and e.get("dimension"):
                samples.append((e["dimension"], e["pos"]))
    start_pos = samples[0][1] if samples else None
    arrival = {}
    for d_, p_ in samples:
        arrival.setdefault(d_, p_)
    dim = player.get("Dimension", "minecraft:overworld")
    pos = player["Pos"]
    blocks = {}
    get_blocks = lambda d: blocks.setdefault(d, Blocks(world, d))
    inv = {}
    for it in player.get("Inventory", []):
        inv[it["Slot"]] = (it["id"], it.get("count", it.get("Count", 1)))
    respawn = None
    if "SpawnX" in player:
        respawn = {"dimension": player.get("SpawnDimension", "minecraft:overworld"),
                   "pos": [player["SpawnX"], player["SpawnY"], player["SpawnZ"]]}

    def stat(kind, rid):
        k = f"minecraft:{kind}"
        return stats.get(k, {}).get(rid, 0) - base.get(k, {}).get(rid, 0)

    def leaf(c):
        t = c["type"]
        if t == "stat":
            return sum(stat(k, rid) for k in c["stat"] for rid in c["resolved_ids"]) >= c["min"]
        if t == "advancement":
            return c["id"] in done and c["id"] not in base_done
        if t == "inventory":
            ids = set(c["resolved_ids"])
            return sum(n for s, (i, n) in inv.items() if i in ids and (0 <= s < 36 or 100 <= s <= 103 or s == -106)) >= c["min"]
        if t == "equipment":
            ids = set(c["resolved_ids"])
            return sum(1 for slot in c["slots"] if inv.get(EQUIP[slot], ("", 0))[0] in ids) >= c["min"]
        if t == "position":
            def at(d_, p_):
                if d_ != c["dimension"]:
                    return False
                if "y_max" in c and p_[1] > c["y_max"] or "y_min" in c and p_[1] < c["y_min"]:
                    return False
                if "center" in c:
                    ctr = {"start": start_pos, "arrival": arrival.get(c["dimension"])}.get(c["center"]) \
                        if isinstance(c["center"], str) else [c["center"][0], 0, c["center"][1]]
                    if ctr is None:
                        return None
                    dd = math.hypot(p_[0] - ctr[0], p_[2] - ctr[-1])
                    if "radius" in c and dd > c["radius"] or "min_radius" in c and dd < c["min_radius"]:
                        return False
                return True
            if c.get("when") == "final":
                return at(dim, pos)
            if not samples:
                return None
            results = [at(d_, p_) for d_, p_ in samples]
            return True if True in results else (None if None in results else False)
        if t == "near_block":
            if c.get("when") == "final":
                return dim == c["dimension"] and count_near(get_blocks(dim), pos, c["block"], c["radius"],
                                                            c.get("resolved_blocks", ())) >= c["min"]
            if not samples:
                return None
            # Blocks as they are at the end, around every visited spot: right for things that stay (frames, portals).
            spots = list(dict.fromkeys((d_, tuple(math.floor(v) for v in p_)) for d_, p_ in samples if d_ == c["dimension"]))
            step = max(1, len(spots) // 400)
            return any(count_near(get_blocks(d_), p_, c["block"], c["radius"], c.get("resolved_blocks", ())) >= c["min"]
                       for d_, p_ in spots[::step])
        if t == "enclosed":
            return dim == c["dimension"] and enclosed(get_blocks(dim), pos, c["max_cells"])[0]
        if t == "respawn":
            if not respawn or respawn["dimension"] != c["dimension"]:
                return False
            if c.get("changed") and respawn == base_respawn:
                return False                 # set during the run, not inherited from the start save
            if "near_block" in c:
                return count_near(get_blocks(respawn["dimension"]), respawn["pos"], c["near_block"], c["radius"],
                                  c.get("resolved_blocks", ())) > 0
            return True
        return None                      # needs the live trajectory

    rows = []
    for t in tasks:
        values = {path: leaf(c) for path, c in _leaves(t["check"])}
        rows.append({"id": t["id"], "title": t["title"], "title_zh": t.get("title_zh"),
                     "passed": _combine(t["check"], values), "leaves": values})
    known = [r for r in rows if r["passed"] is not None]
    passed = sum(1 for r in rows if r["passed"])
    return {"spec_revision": spec.get("spec_revision"), "setting": setting, "stage": stage, "world": str(world),
            "player": uuid, "dimension": dim, "pos": pos, "passed": passed, "total": len(rows),
            "unknown": len(rows) - len(known), "score": passed / len(rows), "deaths": stat("custom", "minecraft:deaths"),
            "tasks": rows}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("world")
    ap.add_argument("--stage")
    ap.add_argument("--long-horizon", action="store_true")
    ap.add_argument("--baseline-stats")
    ap.add_argument("--player", default="Agent")
    ap.add_argument("--trajectory", help="JSONL of {pos, dimension} samples from the run")
    ap.add_argument("--baseline", help="the stage's start save (ZIP/folder): its stats/advancements don't count")
    a = ap.parse_args()
    report = score(a.world, setting="long_horizon" if a.long_horizon else "stage", stage=a.stage,
                   baseline_stats=a.baseline_stats, player_name=a.player, trajectory=a.trajectory,
                   baseline=a.baseline)
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
