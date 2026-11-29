"""Server-side evaluator for the vanilla mainline spec (tasks/data/mainline/mainline-v3.json) and map eval.json files.

Reads only host-side state through a ``host`` object with ``command(cmd) -> reply`` and
``probe(**query) -> reply`` (MinecraftEnv.evaluation provides both): vanilla commands for
statistics (scoreboard stat criteria), advancements and inventory, and the mod probe for
position, respawn, blocks around the player, structures and the dragon fight.

    ev = MainlineEvaluator(env.evaluation, load_spec(), setting="stage", stage="D")
    ev.start(env.evaluation.read_state()["tick"])
    env.tick_listeners.append(ev.on_tick)
    ...                                   # agent plays
    report = ev.finish(tick)
"""
import json
import math
import os
import re
from pathlib import Path

# The task content lives in the tasks dataset next to this repository; LIVECRAFT_MAINLINE_SPEC overrides it
# (Harbor tasks mount their own copy).
SPEC_PATH = Path(os.environ.get("LIVECRAFT_MAINLINE_SPEC") or
                 Path(__file__).resolve().parents[3] / "tasks" / "data" / "mainline" / "mainline-v3.resolved.json")
OBJECTIVE_PREFIX = "msp_"
STAT_CRITERIA = {"crafted": "crafted", "mined": "mined", "picked_up": "picked_up", "used": "used",
                 "killed": "killed", "custom": "custom"}
INVENTORY_SLOTS = ("container.*", "armor.*", "weapon.offhand")
EQUIPMENT_SLOTS = {"head": "armor.head", "chest": "armor.chest", "legs": "armor.legs", "feet": "armor.feet",
                   "offhand": "weapon.offhand"}
RELOCATE_DISTANCE = 512   # re-run the structure lookup after moving this far from the last lookup


FALL_BLOCKS = 5                # a sampled descent this deep counts as a fall (stage "fall_blocks" overrides)

def load_spec(path=SPEC_PATH):
    return json.loads(Path(path).read_text(encoding="utf-8"))


COMPOSITES = ("all", "any", "count")


def _leaves(check, path="0"):
    if check["type"] in COMPOSITES:
        for i, sub in enumerate(check["of"]):
            yield from _leaves(sub, f"{path}.{i}")
    else:
        yield path, check


def _ordered_before(check, path="0", before=()):
    """leaf path -> [(part, part path)]: the earlier parts of enclosing "all" composites marked "ordered": true,
    which must hold before the leaf can count (e.g. back in the Overworld *after* the dragon was killed)."""
    if check["type"] not in COMPOSITES:
        return {path: list(before)}
    out, prior = {}, list(before)
    for i, sub in enumerate(check["of"]):
        out.update(_ordered_before(sub, f"{path}.{i}", tuple(prior)))
        if check["type"] == "all" and check.get("ordered"):
            prior.append((sub, f"{path}.{i}"))
    return out


def _is_final(leaf):
    """Leaves that are not latched: end-state checks, inventory read every sample (when="ever"), latch=false."""
    if leaf.get("latch") is False:
        return True
    return leaf["type"] in ("inventory", "equipment") and leaf.get("when") != "ever" or leaf.get("when") == "final"


def _combine(check, values, path="0"):
    """values: leaf path -> True/False/None (None = unknown yet)."""
    if check["type"] in COMPOSITES:
        parts = [_combine(sub, values, f"{path}.{i}") for i, sub in enumerate(check["of"])]
        if check["type"] == "count":     # at least `min` of the parts hold
            if parts.count(True) >= check["min"]:
                return True
            return None if parts.count(True) + parts.count(None) >= check["min"] else False
        if check["type"] == "all":
            return False if False in parts else (None if None in parts else True)
        return True if True in parts else (None if None in parts else False)
    return values.get(path)


def _stat_ids(leaf):
    return leaf.get("resolved_ids") or leaf["ids"]


def points_until(tasks, passed, tick):
    """Points of the tasks first passed at or before `tick` (passed: task id -> first tick). The official score of a
    run whose stage fail condition held counts only these, with tick = the fail tick (later units do not count)."""
    return sum(t.get("points", 1) for t in tasks if t["id"] in passed and passed[t["id"]] <= tick)


def _horizontal(a, b):
    return math.hypot(a[0] - b[0], a[-1] - b[-1])


class MainlineEvaluator:
    def __init__(self, host, spec=None, *, setting="stage", stage=None, sample_every=20, resume=None):
        """resume: a snapshot() of an earlier evaluator of the same task, taken together with the world save this
        episode continues from; the run then continues its passed tasks, statistics and tick count."""
        self.host = host
        self.resume_state = resume
        self.spec = spec or load_spec()
        if setting == "stage":
            st = next(s for s in self.spec["stages"] if s["id"] == stage)
            self.tasks, self.start_checkpoint, self.budget_minutes = st["tasks"], st.get("start"), st["budget_minutes"]
            self.fail_check = st.get("fail")
            sample_every = st.get("sample_every", sample_every)
            self.progress_source = st.get("progress")
            self.fall_blocks = st.get("fall_blocks", FALL_BLOCKS)
        elif setting == "long_horizon":
            lh = self.spec["settings"]["long_horizon"]
            # Scored units (scoring v2: the stage tasks, see mainline_spec.long_horizon_units) when the spec has
            # them; the milestones L01-L18 are then reported alongside at 0 points.
            units = self.spec.get("long_horizon_units")
            milestones = [{**m, "points": 0} for m in self.spec["milestones"]] if units else self.spec["milestones"]
            self.tasks, self.start_checkpoint, self.budget_minutes = (units or []) + milestones, lh["start"], lh["budget_minutes"]
        else:
            raise ValueError("setting must be 'stage' or 'long_horizon'")
        if setting != "stage":
            self.fail_check = None
            self.progress_source, self.fall_blocks = None, FALL_BLOCKS
        self.setting, self.stage, self.sample_every = setting, stage, sample_every
        self.objectives = {}          # (kind, id) -> objective name
        self.latched = {}             # (task id, leaf path) -> True once an 'ever' leaf held
        self.passed = {}              # task id -> first tick passed
        self.scores = {}
        self.advancements = set()
        self.structure_cache = {}     # (structure, dimension) -> {"at": [x, z], "from": [x, z]}
        self.arrival = {}             # dimension -> first sampled position
        self.start_pos = None
        self.start_respawn = None
        self.start_tick = None
        self.last_sample = None
        self.samples = 0
        self.finished = None
        self.failed = None            # tick (relative to start) at which the stage's fail condition first held
        # Statistics that do not score: falls (a sampled descent of >= fall_blocks), and regressions of the stage's
        # optional progress signal (e.g. a parkour map's level score dropping back after a fall).
        self.falls = 0
        self._descent = None          # [top y, lowest y so far] of the current descent
        self.regressions = 0
        self.progress = None
        self.progress_max = None

    # ---------------------------------------------------------------- setup

    def _checked(self):
        """Tasks plus the stage's fail condition (as a pseudo-task), for setup and probing."""
        return self.tasks + ([{"id": "_fail", "check": self.fail_check}] if self.fail_check else [])

    def _cmd(self, command):
        return self.host.command(command)

    def start(self, tick):
        """Create one stat-tracking scoreboard objective per (statistic, id); they count from now."""
        wanted = [("custom", "minecraft:deaths")]
        for task in self._checked():
            for _, leaf in _leaves(task["check"]):
                if leaf["type"] == "stat":
                    wanted += [(kind, rid) for kind in leaf["stat"] for rid in _stat_ids(leaf)]
        for kind, rid in dict.fromkeys(wanted):
            name = f"{OBJECTIVE_PREFIX}{len(self.objectives)}"
            self._cmd(f"scoreboard objectives remove {name}")   # a reused world may carry old scores
            criterion = f"minecraft.{STAT_CRITERIA[kind]}:{rid.replace(':', '.')}"
            reply = self._cmd(f"scoreboard objectives add {name} {criterion}")
            if not reply.get("success"):
                raise RuntimeError(f"Cannot track {criterion}: {reply.get('messages')}")
            self.objectives[(kind, rid)] = name
        state = self.host.probe()
        if self.resume_state:
            self._restore(self.resume_state, tick)
        else:
            # Advancements scored by these tasks must be earned during the episode (a played save may hold them).
            for adv in sorted({leaf["id"] for t in self.tasks for _, leaf in _leaves(t["check"])
                               if leaf["type"] == "advancement"}):
                self._cmd(f"advancement revoke @s only {adv}")
            self.start_pos = state.get("pos")
            self.start_respawn = state.get("respawn")     # for respawn checks with "changed": true
            self.start_tick = tick
        self._sample(tick, final=False)
        return self

    # ---------------------------------------------------------------- checkpoints

    def snapshot(self, tick):
        """Everything needed to continue this run from a world save taken at `tick` (see resume)."""
        return {"version": 1, "setting": self.setting, "stage": self.stage, "ticks": tick - self.start_tick,
                "passed": self.passed, "latched": [[task, path] for (task, path) in self.latched],
                "scores": [[kind, rid, value] for (kind, rid), value in self.scores.items()],
                "start_pos": self.start_pos, "start_respawn": self.start_respawn, "arrival": self.arrival,
                "structure_cache": [[s, d, v] for (s, d), v in self.structure_cache.items()],
                "failed": self.failed, "falls": self.falls, "regressions": self.regressions,
                "progress": self.progress, "progress_max": self.progress_max,
                "resumes": (self.resume_state or {}).get("resumes", 0)}

    def _restore(self, snap, tick):
        if snap.get("setting") != self.setting or snap.get("stage") != self.stage:
            raise ValueError("The checkpoint belongs to a different task")
        self.start_tick = tick - snap["ticks"]            # ticks keep counting from the saved run
        self.passed = dict(snap["passed"])
        self.latched = {(task, path): True for task, path in snap["latched"]}
        # The tracking objectives were just recreated at 0: the saved counts carry on as offsets.
        self.score_offsets = {(kind, rid): value for kind, rid, value in snap["scores"]}
        self.start_pos, self.start_respawn = snap["start_pos"], snap["start_respawn"]
        self.arrival = snap["arrival"]
        self.structure_cache = {(s, d): v for s, d, v in snap["structure_cache"]}
        self.failed = snap["failed"]
        self.falls, self.regressions = snap["falls"], snap["regressions"]
        self.progress, self.progress_max = snap["progress"], snap["progress_max"]
        self.resume_state = {**snap, "resumes": snap.get("resumes", 0) + 1}

    # ---------------------------------------------------------------- sampling

    def on_tick(self, tick, _state=None):
        if self.finished is None and (self.last_sample is None or tick - self.last_sample >= self.sample_every):
            self._sample(tick, final=False)

    def _read_scores(self):
        names = {v: k for k, v in self.objectives.items()}
        reply = self._cmd("scoreboard players list @s")
        offsets = getattr(self, "score_offsets", {})
        scores = {k: offsets.get(k, 0) for k in self.objectives}
        for line in reply.get("messages", []):
            for name, value in re.findall(rf"\[({OBJECTIVE_PREFIX}\d+)\]: (-?\d+)", line):
                if name in names:
                    scores[names[name]] = offsets.get(names[name], 0) + int(value)
        return scores

    def _has_advancement(self, adv):
        if adv in self.advancements:
            return True
        reply = self._cmd(f"execute if entity @s[advancements={{{adv}=true}}]")
        if reply.get("success") and reply.get("result", 0) > 0:
            self.advancements.add(adv)
            return True
        return False

    def _count_items(self, ids, slots):
        total = 0
        for rid in ids:
            for slot in slots:
                reply = self._cmd(f"execute if items entity @s {slot} {rid}")
                total += int(reply.get("result", 0)) if reply.get("success") else 0
        return total

    def _structure_distance(self, leaf, probe):
        if probe.get("dimension") != leaf["dimension"]:
            return None
        pos = probe["pos"]
        key = (leaf["structure"], leaf["dimension"])
        cached = self.structure_cache.get(key)
        if cached is None or _horizontal(cached["from"], pos) > RELOCATE_DISTANCE:
            reply = self.host.probe(structure={"id": leaf["structure"], "dimension": leaf["dimension"]})
            found = reply.get("structure", {})
            cached = {"from": [pos[0], pos[2]], "at": [found["locate"][0], found["locate"][2]] if found.get("found") else None}
            self.structure_cache[key] = cached
        return None if cached["at"] is None else _horizontal(cached["at"], [pos[0], pos[2]])

    def _leaf(self, leaf, probe, final):
        t = leaf["type"]
        if t == "stat":
            n = sum(self.scores.get((k, rid), 0) for k in leaf["stat"] for rid in _stat_ids(leaf))
            return n >= leaf.get("min", -2**31) and n <= leaf.get("max", 2**31)
        if t == "advancement":
            return self._has_advancement(leaf["id"])
        if t == "inventory":
            return self._count_items(leaf["ids"], INVENTORY_SLOTS) >= leaf["min"] if final or leaf.get("when") == "ever" else None
        if t == "equipment":
            return self._count_items(leaf["ids"], [EQUIPMENT_SLOTS[s] for s in leaf["slots"]]) >= leaf["min"] if final else None
        if t == "position":
            if leaf.get("when") == "final" and not final:
                return None
            if probe.get("dimension") != leaf["dimension"]:
                return False
            x, y, z = probe["pos"]
            if "y_max" in leaf and y > leaf["y_max"] or "y_min" in leaf and y < leaf["y_min"]:
                return False
            if "box" in leaf:          # volume selector style: [x, y, z, dx, dy, dz], each block inclusive
                bx, by, bz, dx, dy, dz = leaf["box"]
                if not (bx <= x < bx + dx + 1 and by <= y < by + dy + 1 and bz <= z < bz + dz + 1):
                    return False
            if "center3" in leaf:      # sphere: within radius of an exact point (e.g. a level's start)
                if math.dist(leaf["center3"], [x, y, z]) > leaf["radius"]:
                    return False
                return True
            if "center" in leaf:
                c = leaf["center"]
                center = self.start_pos if c == "start" else self.arrival.get(leaf["dimension"]) if c == "arrival" else [c[0], 0, c[1]]
                if center is None:
                    return False
                d = _horizontal(center, [x, y, z])
                if "radius" in leaf and d > leaf["radius"] or "min_radius" in leaf and d < leaf["min_radius"]:
                    return False
            return True
        if t == "score":
            # A map's own scoreboard, e.g. {"holder": "@e[tag=cob.block,limit=1]", "objective": "cob.block", "min": 30}
            if leaf.get("when") == "final" and not final:
                return None
            value = self._score(leaf.get("holder", "@s"), leaf["objective"])
            if value is None:
                return False
            if "above" in leaf:        # beat other holders on the same objective; "of": "all" (default) or "any"
                beats = [o is not None and value > o for o in (self._score(h, leaf["objective"]) for h in leaf["above"])]
                if not (all(beats) if leaf.get("of", "all") == "all" else any(beats)):
                    return False
            return leaf.get("min", -2**31) <= value <= leaf.get("max", 2**31)
        if t == "tag":
            reply = self._cmd(f"execute if entity @s[tag={leaf['tag']}]")
            return bool(reply.get("success")) and int(reply.get("result", 0)) > 0
        if t == "entity":              # some entity matches the selector, e.g. "@e[type=minecraft:oak_boat]"
            reply = self._cmd(f"execute if entity {leaf['selector']}")
            return bool(reply.get("success")) and int(reply.get("result", 0)) > 0
        if t == "block":               # block state at absolute coordinates (forceload far chunks in setup)
            if leaf.get("when") == "final" and not final:
                return None
            x, y, z = leaf["pos"]
            reply = self._cmd(f"execute if block {x} {y} {z} {leaf['block']}")
            return bool(reply.get("success")) and int(reply.get("result", 0)) > 0
        if t == "near_block":
            if leaf.get("when") == "final" and not final:
                return None
            return probe.get("dimension") == leaf["dimension"] and probe["_near"].get((leaf["block"], leaf["radius"]), 0) >= leaf["min"]
        if t == "enclosed":
            if not final:
                return None
            if probe.get("dimension") != leaf["dimension"]:
                return False
            return bool(self.host.probe(enclosed=leaf["max_cells"]).get("enclosed", {}).get("enclosed"))
        if t == "structure_distance":
            d = self._structure_distance(leaf, probe)
            return d is not None and d <= leaf["max_distance"]
        if t == "respawn":
            r = probe.get("respawn")
            if not r or r["dimension"] != leaf["dimension"]:
                return False
            if "pos" in leaf and list(r["pos"]) != list(leaf["pos"]):
                return False
            if leaf.get("changed") and self.start_respawn and list(r["pos"]) == list(self.start_respawn["pos"]) \
                    and r["dimension"] == self.start_respawn["dimension"]:
                return False          # must be set during the run, not inherited from the start state
            if "near_block" in leaf:
                reply = self.host.probe(near=[{"block": leaf["near_block"], "radius": leaf["radius"],
                                               "at": r["pos"], "dimension": r["dimension"]}])
                return reply["near"][0] > 0
            return True
        if t == "dragon_fight":
            dragon = probe.get("dragon") or {}
            if not dragon.get("present"):
                return False
            ok = True
            if "crystals_alive_max" in leaf:
                ok &= dragon.get("crystals_alive", 99) <= leaf["crystals_alive_max"]
            if "dragon_health_max" in leaf:
                ok &= dragon.get("previously_killed", False) or dragon.get("health", 1e9) <= leaf["dragon_health_max"]
            if leaf.get("dragon_killed"):
                ok &= dragon.get("previously_killed", False)
            return ok
        raise ValueError(f"Unknown check type {t}")

    def _probe(self):
        near, dragon = [], False
        for task in self._checked():
            for _, leaf in _leaves(task["check"]):
                if leaf["type"] == "near_block":
                    near.append((leaf["block"], leaf["radius"]))
                elif leaf["type"] == "dragon_fight":
                    dragon = True
        near = list(dict.fromkeys(near))
        reply = self.host.probe(near=[{"block": b, "radius": r} for b, r in near], dragon=dragon)
        reply["_near"] = dict(zip(near, reply.get("near", [])))
        return reply

    def _sample(self, tick, final):
        self.last_sample, self.samples = tick, self.samples + 1
        probe = self._probe()
        if probe.get("dimension") and probe["dimension"] not in self.arrival:
            self.arrival[probe["dimension"]] = probe["pos"]
        if probe.get("dimension") or not self.scores:
            # A player who is offline (the code bot reconnecting after a kick) has no readable scores: keep the last
            # ones instead of dropping every count (and the deaths) to 0 in reports and checkpoints.
            self.scores = self._read_scores()
        for task in self.tasks:
            if task["id"] in self.passed:
                continue
            values = {}
            before = _ordered_before(task["check"])
            for path, leaf in _leaves(task["check"]):
                key = (task["id"], path)
                if self.latched.get(key):
                    values[path] = True
                    continue
                if any(_combine(part, values, p) is not True for part, p in before[path]):
                    values[path] = False       # an earlier part of an ordered "all" has not held yet
                    continue
                v = self._leaf(leaf, probe, final)
                if v and not _is_final(leaf):
                    self.latched[key] = True
                values[path] = v
            if _combine(task["check"], values):
                self.passed[task["id"]] = tick - self.start_tick
        if self.fail_check and self.failed is None:
            values = {p: self._leaf(leaf, probe, final) for p, leaf in _leaves(self.fail_check)}
            if _combine(self.fail_check, values):
                self.failed = tick - self.start_tick
        self._note_stats(probe)
        self._last_probe = probe

    def _note_stats(self, probe):
        pos = probe.get("pos")
        if pos:
            y = pos[1]
            if self._descent is None:
                self._descent = [y, y]
            elif y < self._descent[1]:
                self._descent[1] = y
            else:                     # the descent ended (level or climbing): count it if it was long enough
                if self._descent[0] - self._descent[1] >= self.fall_blocks:
                    self.falls += 1
                self._descent = [y, y]
        if self.progress_source:
            value = self._progress_value(probe)
            if value is not None:
                if self.progress is not None and value < self.progress:
                    self.regressions += 1
                self.progress = value
                self.progress_max = value if self.progress_max is None else max(self.progress_max, value)

    def _progress_value(self, probe):
        src = self.progress_source
        if src["type"] == "score":
            return self._score(src.get("holder", "@s"), src["objective"])
        if src["type"] == "respawn_y":     # checkpoints that climb: the respawn point's height
            r = probe.get("respawn")
            return r["pos"][1] if r else None
        if src["type"] == "respawn_order":  # checkpoints listed in route order: index of the current respawn point
            r = probe.get("respawn")
            if not r:
                return None
            order = [list(p) for p in src["positions"]]
            return order.index(list(r["pos"])) if list(r["pos"]) in order else None
        raise ValueError(f"Unknown progress type {src['type']}")

    def _stats_report(self):
        falls = self.falls + (1 if self._descent and self._descent[0] - self._descent[1] >= self.fall_blocks else 0)
        out = {"falls": falls, "fall_blocks": self.fall_blocks}
        if self.progress_source:
            out.update(regressions=self.regressions, progress=self.progress, progress_max=self.progress_max)
        return out

    def _score(self, holder, objective):
        reply = self._cmd(f"scoreboard players get {holder} {objective}")
        return int(reply.get("result", 0)) if reply.get("success") else None

    @property
    def done(self):
        """The run can stop: every task passed or the fail condition held (the runner also enforces the budget)."""
        return len(self.passed) == len(self.tasks) or self.failed is not None

    # ---------------------------------------------------------------- result

    def finish(self, tick):
        """Evaluate end-state checks and return the final report. Call before the world is closed."""
        if self.finished is None:
            self._sample(tick, final=True)
            self.finished = tick
        return self.report(self.finished)

    def report(self, tick):
        """Current report; end-state ("at the end") checks only count once finish() has run."""
        rows = [{"id": t["id"], "title": t["title"], "passed": t["id"] in self.passed,
                 "first_tick": self.passed.get(t["id"])} for t in self.tasks]
        n = sum(r["passed"] for r in rows)
        weight = {t["id"]: t.get("points", 1) for t in self.tasks}
        earned = sum(weight[r["id"]] for r in rows if r["passed"])
        possible = sum(weight.values())
        # Report only (the run is not changed): the score counting only units reached by the fail tick.
        at_fail = None if self.failed is None else points_until(self.tasks, self.passed, self.failed)
        score_at_fail = None
        if at_fail is not None:        # same ratio as the reward: points / points_total, else passed / total
            n_at_fail = sum(1 for r in rows if r["passed"] and r["first_tick"] <= self.failed)
            score_at_fail = at_fail / possible if possible else n_at_fail / len(rows) if rows else 0.0
        return {
            "spec": self.spec["curriculum_id"], "spec_revision": self.spec.get("spec_revision"),
            "setting": self.setting, "stage": self.stage, "start_checkpoint": self.start_checkpoint,
            "start_tick": self.start_tick, "ticks": tick - self.start_tick,
            "budget_wall_s": int(self.budget_minutes * 60),   # the limit is wall-clock time (enforced by the runner)
            "passed": n, "total": len(rows), "score": n / len(rows) if rows else 0.0,
            "points": earned, "points_total": possible, "failed_tick": self.failed,
            "points_at_fail": at_fail, "score_at_fail": score_at_fail,
            "done": self.done,
            "deaths": self.scores.get(("custom", "minecraft:deaths"), 0),
            "stats": self._stats_report(),
            "samples": self.samples, "final": self.finished is not None, "tasks": rows,
            "resumes": (self.resume_state or {}).get("resumes", 0),
            "milestones": sorted(r["id"] for r in rows if r["passed"] and r["id"].startswith("L"))
            if self.setting == "long_horizon" else None,
        }
