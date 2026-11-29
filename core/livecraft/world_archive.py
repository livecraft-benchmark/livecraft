"""World folders and ZIP snapshots (Minecraft saves, not process snapshots)."""
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import tempfile
import zipfile


def write_world_archive(world_dir, destination, metadata=None):
    """Atomically archive a flushed world; never modify the original world."""
    world_dir, destination = Path(world_dir).resolve(), Path(destination).resolve()
    if not (world_dir / "level.dat").is_file():
        raise ValueError("A world directory must contain level.dat")
    if destination.is_relative_to(world_dir):
        raise ValueError("Save the archive outside the active world directory")
    destination.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(suffix=".zip", dir=destination.parent)
    os.close(fd)
    try:
        with zipfile.ZipFile(temp, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=1) as out:
            # Same layout as the legacy MineStudio snapshots: level.dat first,
            # under ./saves/gym-world/.
            files = [world_dir / "level.dat"] + sorted(
                p for p in world_dir.rglob("*")
                if p.is_file() and p.name not in {"level.dat", "session.lock"}
            )
            for path in files:
                if path.is_symlink():
                    raise ValueError(f"World symlinks are not supported: {path}")
                name = "./saves/gym-world/" + path.relative_to(world_dir).as_posix()
                # ZipFile.write normalizes away './', which the legacy layout uses.
                with path.open("rb") as source, out.open(name, "w") as target:
                    shutil.copyfileobj(source, target)
            out.writestr("minestudio-snapshot.json", json.dumps(metadata or {}, default=str))
        os.replace(temp, destination)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)
    return destination


def prepare_world(source, destination):
    """Copy a world folder or the world inside a ZIP to a new ``destination`` folder."""
    source, destination = Path(source).resolve(), Path(destination).resolve()
    if destination.exists():
        raise ValueError("The world destination must not exist yet")
    if source.is_dir():
        if not (source / "level.dat").is_file():
            raise ValueError("A world directory must contain level.dat")
        shutil.copytree(source, destination, ignore=shutil.ignore_patterns("session.lock"), symlinks=False)
        return destination
    if not source.is_file():
        raise FileNotFoundError(source)
    with zipfile.ZipFile(source) as archive:
        levels = [n for n in archive.namelist() if PurePosixPath(n).name == "level.dat"]
        if len(levels) != 1:
            raise ValueError("A world ZIP must contain exactly one level.dat")
        prefix = levels[0][:-len("level.dat")]
        members = []
        for item in archive.infolist():
            if not item.filename.startswith(prefix) or item.is_dir():
                continue
            relative = item.filename[len(prefix):]
            if not relative or relative == "session.lock":
                continue
            path = PurePosixPath(relative)
            if path.is_absolute() or ".." in path.parts or "\\" in relative:
                raise ValueError("Invalid path in world ZIP")
            members.append((path, item))
        for path, item in members:
            target = destination.joinpath(*path.parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(item) as src, target.open("wb") as dst:
                shutil.copyfileobj(src, dst)
    return destination
