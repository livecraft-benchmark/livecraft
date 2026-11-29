#!/usr/bin/env python3
"""Install the 70 community-map worlds into the map tasks (the exact world.zip files used in the paper).

The worlds are distributed separately from the code (1.7 GB). Get the package, then:

    python3 scripts/fetch_maps.py --from /path/to/livecraft-maps         # unpacked package folder
    python3 scripts/fetch_maps.py --url https://.../livecraft-maps        # base URL serving <task>/world.zip
    python3 scripts/fetch_maps.py --check                                 # only verify what is installed

Every world is checked against tasks/maps-SHA256SUMS before it is installed into both
tasks/visual/<task>/environment/scene/world.zip and tasks/code/<task>-code/environment/scene/world.zip
(the two interfaces use the same world). Standard library only.
"""
import argparse
import hashlib
import os
import shutil
import sys
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SUMS = ROOT / "tasks" / "maps-SHA256SUMS"


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def targets(task):
    return [ROOT / "tasks" / "visual" / task / "environment" / "scene" / "world.zip",
            ROOT / "tasks" / "code" / f"{task}-code" / "environment" / "scene" / "world.zip"]


def install(src, task, digest):
    if sha256(src) != digest:
        raise SystemExit(f"{task}: checksum mismatch for {src}")
    first, second = targets(task)
    for dst in (first, second):
        if not dst.parent.is_dir():
            raise SystemExit(f"{task}: task folder missing ({dst.parent})")
    tmp = first.with_suffix(".zip.part")
    shutil.copyfile(src, tmp)
    os.replace(tmp, first)
    if second.exists():
        second.unlink()
    try:
        os.link(first, second)          # same bytes, no second copy on disk
    except OSError:
        shutil.copyfile(first, second)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--from", dest="folder", help="unpacked maps package (folders <task>/world.zip)")
    src.add_argument("--url", help="base URL of the maps package")
    src.add_argument("--check", action="store_true", help="verify the installed worlds only")
    ap.add_argument("--only", nargs="*", help="task names, e.g. scene-maze-amazeing")
    a = ap.parse_args()

    expected = {}
    for line in SUMS.read_text().splitlines():
        digest, rel = line.split(maxsplit=1)
        expected[rel.split("/")[0]] = digest
    tasks = sorted(expected) if not a.only else a.only
    unknown = [t for t in tasks if t not in expected]
    if unknown:
        raise SystemExit(f"unknown map tasks: {unknown}")

    if a.check:
        bad = [t for t in tasks for p in targets(t) if not p.is_file() or sha256(p) != expected[t]]
        print(f"{len(tasks) - len(set(bad))}/{len(tasks)} map worlds installed and verified")
        if bad:
            print("missing or wrong:", " ".join(sorted(set(bad))))
        sys.exit(1 if bad else 0)

    done = 0
    for task in tasks:
        if all(p.is_file() and sha256(p) == expected[task] for p in targets(task)):
            done += 1
            continue
        if a.folder:
            install(Path(a.folder) / task / "world.zip", task, expected[task])
        else:
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "world.zip"
                print(f"downloading {task}", flush=True)
                with urllib.request.urlopen(f"{a.url.rstrip('/')}/{task}/world.zip", timeout=600) as r, \
                        open(path, "wb") as f:
                    shutil.copyfileobj(r, f, 1 << 20)
                install(path, task, expected[task])
        done += 1
    print(f"{done}/{len(tasks)} map worlds installed and verified")


if __name__ == "__main__":
    main()
