"""Minimal read-only NBT and region (Anvil) reader, enough to find command blocks."""
import gzip
import struct
import zlib
from pathlib import Path


class _Reader:
    def __init__(self, data):
        self.b, self.i = data, 0

    def take(self, n):
        value = self.b[self.i:self.i + n]
        self.i += n
        return value

    def u(self, fmt):
        return struct.unpack(">" + fmt, self.take(struct.calcsize(fmt)))[0]

    def string(self):
        return self.take(self.u("H")).decode("utf-8", "replace")

    def payload(self, kind):
        if kind == 1: return self.u("b")
        if kind == 2: return self.u("h")
        if kind == 3: return self.u("i")
        if kind == 4: return self.u("q")
        if kind == 5: return self.u("f")
        if kind == 6: return self.u("d")
        if kind == 7: self.take(self.u("i")); return None
        if kind == 8: return self.string()
        if kind == 9:
            item, count = self.u("b"), self.u("i")
            return [self.payload(item) for _ in range(count)]
        if kind == 10:
            out = {}
            while True:
                child = self.u("b")
                if child == 0:
                    return out
                name = self.string()
                out[name] = self.payload(child)
        if kind == 11: self.take(4 * self.u("i")); return None
        if kind == 12: self.take(8 * self.u("i")); return None
        raise ValueError(f"bad NBT tag {kind}")

    def root(self):
        kind = self.u("b")
        self.string()
        return self.payload(kind)


def read_nbt(data):
    if data[:2] == b"\x1f\x8b":
        data = gzip.decompress(data)
    elif data[:1] == b"\x78":
        data = zlib.decompress(data)
    return _Reader(data).root()


def region_chunks(path):
    data = Path(path).read_bytes()
    if len(data) < 8192:
        return
    for index in range(1024):
        entry = struct.unpack(">I", data[index * 4:index * 4 + 4])[0]
        offset, sectors = (entry >> 8) * 4096, entry & 0xFF
        if not offset or not sectors or offset + 5 > len(data):
            continue
        length, kind = struct.unpack(">IB", data[offset:offset + 5])
        payload = data[offset + 5:offset + 4 + length]
        try:
            raw = {1: gzip.decompress, 2: zlib.decompress, 3: lambda b: b}.get(kind, lambda b: None)(payload)
            if raw:
                yield _Reader(raw).root()
        except Exception:
            continue


def command_blocks(world):
    """[{dim, pos, command}] for every command block with a command (all dimensions)."""
    world = Path(world)
    found = []
    for region in world.rglob("region/*.mca"):
        dimension = str(region.parent.parent.relative_to(world)) or "overworld"
        dimension = "overworld" if dimension == "." else dimension
        for chunk in region_chunks(region):
            entities = chunk.get("block_entities")
            if entities is None:
                entities = (chunk.get("Level") or {}).get("TileEntities") or []
            for entity in entities or []:
                kind = str(entity.get("id", ""))
                if ("command_block" in kind.lower() or kind == "Control") and entity.get("Command"):
                    found.append({"dim": dimension, "pos": [entity.get("x"), entity.get("y"), entity.get("z")],
                                  "command": entity["Command"]})
    return found
