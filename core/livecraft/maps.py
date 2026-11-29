"""Community map dataset helpers (../tasks): map id -> world (dataset/full), map sets (data/sets)."""
import json

from .paths import ROOT

TASKS = ROOT.parent / "tasks"
# The worlds used for evaluation: one per map in the full set, mostly copies upgraded to DataVersion 3955 by a vanilla
# server (player data kept; world GameType and Difficulty reset to the server defaults, see each map report's setup).
DATASET = TASKS / "dataset" / "full"
# Bundled resources.zip that 1.21.1 cannot load (custom shaders): load these maps without it.
BROKEN_PACKS = {"pve-arena/arena-of-darkness"}


def world_dir(map_id):
    """The world folder of a map in the dataset, or None."""
    path = DATASET / map_id / "world"
    return path if (path / "level.dat").exists() else None


def load_set(name):
    """Map set from data/sets/<name>.json ("full" = all usable maps, "lite" = 2 per category)."""
    return json.loads((TASKS / "data" / "sets" / f"{name}.json").read_text(encoding="utf-8"))


def report_path(map_id):
    return TASKS / "docs" / "map-reports" / f"{map_id.replace('/', '--')}.md"
