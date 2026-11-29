import json
"""Offline tests of the mainline evaluator against a fake host (no game)."""
import re

from livecraft.mainline import MainlineEvaluator, load_spec


class FakeHost:
    """Answers the vanilla commands and probe requests the evaluator issues."""

    def __init__(self):
        self.objectives = {}          # name -> criterion
        self.stats = {}               # criterion -> value
        self.advancements = set()
        self.items = {}               # (slot pattern, id) -> count
        self.state = {"dimension": "minecraft:overworld", "pos": [0.5, 70.0, 0.5]}
        self.near = {}
        self.dragon = {"present": False}

    def command(self, command):
        if m := re.fullmatch(r"scoreboard objectives add (\S+) (\S+)", command):
            self.objectives[m[1]] = m[2]
            return {"success": True, "result": 1, "messages": []}
        if command.startswith("advancement revoke @s only "):
            self.advancements.discard(command.rsplit(" ", 1)[1])
            return {"success": True, "result": 1, "messages": []}
        if command.startswith("scoreboard objectives remove"):
            return {"success": False, "result": 0, "messages": ["Unknown objective"]}
        if command == "scoreboard players list @s":
            lines = [f"[{n}]: {self.stats[c]}" for n, c in self.objectives.items() if c in self.stats]
            return {"success": True, "result": len(lines), "messages": ["Agent has scores:", *lines]}
        if m := re.fullmatch(r"execute if entity @s\[advancements=\{(\S+)=true\}\]", command):
            ok = m[1] in self.advancements
            return {"success": ok, "result": int(ok), "messages": []}
        if m := re.fullmatch(r"execute if items entity @s (\S+) (\S+)", command):
            n = self.items.get((m[1], m[2]), 0)
            return {"success": n > 0, "result": n, "messages": []}
        raise AssertionError(command)

    def probe(self, **query):
        reply = {"ok": True, **self.state, "world_spawn": [0, 70, 0]}
        if "near" in query:
            reply["near"] = [self.near.get(q["block"], 0) for q in query["near"]]
        if query.get("dragon"):
            reply["dragon"] = self.dragon
        if "structure" in query:
            reply["structure"] = {"found": True, "locate": [300, 0, 0]}
        return reply


def stage(stage_id):
    host = FakeHost()
    ev = MainlineEvaluator(host, load_spec(), setting="stage", stage=stage_id, sample_every=1)
    ev.start(0)
    return host, ev


def test_stats_count_only_after_start_and_tags_expand():
    host, ev = stage("A")
    assert "minecraft.picked_up:minecraft.birch_log" in host.objectives.values()   # #logs expanded
    host.stats["minecraft.picked_up:minecraft.oak_log"] = 3
    host.stats["minecraft.picked_up:minecraft.birch_log"] = 2
    ev.on_tick(5)
    report = ev.report(5)
    passed = {t["id"] for t in report["tasks"] if t["passed"]}
    assert "A01" in passed and "A02" not in passed          # 5 logs: >= 4 but not >= 12
    assert report["tasks"][0]["first_tick"] == 5


def test_final_checks_only_at_finish_and_composites():
    host, ev = stage("C")
    host.items[("container.*", "minecraft:iron_pickaxe")] = 1
    host.items[("container.*", "minecraft:water_bucket")] = 1
    host.items[("container.*", "minecraft:flint_and_steel")] = 1
    ev.on_tick(10)
    assert not any(t["passed"] for t in ev.report(10)["tasks"] if t["id"] == "C15")
    host.items[("armor.head", "minecraft:iron_helmet")] = 1
    host.state = {"dimension": "minecraft:overworld", "pos": [0.5, 30.0, 0.5]}    # went down to mine
    ev.on_tick(15)
    host.state = {"dimension": "minecraft:overworld", "pos": [0.5, 70.0, 0.5]}
    report = ev.finish(20)
    rows = {t["id"]: t["passed"] for t in report["tasks"]}
    assert rows["C15"] and rows["C14"]                       # handoff + out and back at the start position
    assert report["final"] and report["passed"] == 2


def test_return_tasks_need_the_trip_out():
    host, ev = stage("C")                                    # never leaves the start: C14 must not pass
    assert not {t["id"]: t["passed"] for t in ev.finish(20)["tasks"]}["C14"]
    host, ev = stage("D")                                    # already in the Overworld, never in the Nether
    rows = {t["id"]: t["passed"] for t in ev.finish(20)["tasks"]}
    assert not rows["D08"] and not rows["D09"]


def test_ever_checks_latch_and_any_allows_routes():
    host, ev = stage("D")
    host.state = {"dimension": "minecraft:overworld", "pos": [0.5, -40.0, 0.5]}
    ev.on_tick(1)
    host.state = {"dimension": "minecraft:overworld", "pos": [0.5, 70.0, 0.5]}
    host.near["minecraft:obsidian"] = 10                     # a cast frame, no obsidian picked up
    ev.on_tick(2)
    rows = {t["id"]: t["passed"] for t in ev.report(2)["tasks"]}
    assert rows["D01"] and rows["D02"] and rows["D06"]


def test_dragon_crystals_unknown_until_arena_loaded():
    host, ev = stage("H")
    host.dragon = {"present": True, "arena_loaded": False, "health": 200.0, "previously_killed": False}
    ev.on_tick(1)
    assert not any(t["passed"] for t in ev.report(1)["tasks"])
    host.dragon = {"present": True, "arena_loaded": True, "crystals_alive": 9, "health": 140.0,
                   "previously_killed": False}
    ev.on_tick(2)
    rows = {t["id"]: t["passed"] for t in ev.report(2)["tasks"]}
    assert rows["H02"] and rows["H05"] and not rows["H03"] and not rows["H06"]


def test_structure_distance_and_arrival_center():
    host, ev = stage("E")
    host.state = {"dimension": "minecraft:the_nether", "pos": [0.0, 64.0, 0.0]}
    host.advancements.add("minecraft:story/enter_the_nether")
    ev.on_tick(1)
    host.state = {"dimension": "minecraft:the_nether", "pos": [250.0, 64.0, 0.0]}
    ev.on_tick(2)
    rows = {t["id"]: t["passed"] for t in ev.report(2)["tasks"]}
    assert rows["E01"] and rows["E02"] and rows["E03"]       # 250 from arrival, 50 from the fortress


class SceneHost(FakeHost):
    """Adds map scoreboards and blocks for scene (community map) evals."""

    def __init__(self):
        super().__init__()
        self.map_scores = {}          # (holder, objective) -> value
        self.blocks = {}              # (x, y, z) -> block
        self.state["respawn"] = {"dimension": "minecraft:overworld", "pos": [0, 64, 0]}

    def command(self, command):
        if m := re.fullmatch(r"scoreboard players get (\S+) (\S+)", command):
            v = self.map_scores.get((m[1], m[2]))
            return {"success": v is not None, "result": v or 0, "messages": []}
        if m := re.fullmatch(r"execute if block (-?\d+) (-?\d+) (-?\d+) (\S+)", command):
            ok = self.blocks.get((int(m[1]), int(m[2]), int(m[3]))) == m[4]
            return {"success": ok, "result": int(ok), "messages": []}
        return super().command(command)


def scene_spec():
    pos = lambda box: {"type": "position", "dimension": "minecraft:overworld", "box": box}
    lamp = lambda z: {"type": "block", "pos": [10, 103, z], "block": "minecraft:redstone_lamp[lit=true]"}
    return {"curriculum_id": "scene", "stages": [{
        "id": "run", "budget_minutes": 10, "sample_every": 1,
        "fail": {"type": "stat", "stat": ["custom"], "ids": ["minecraft:deaths"], "min": 2},
        "tasks": [
            {"id": "lvl", "title": "", "points": 10, "check": {"type": "score", "holder": "@s", "objective": "level", "min": 3}},
            {"id": "two", "title": "", "points": 20, "check": {"type": "count", "min": 2, "of": [lamp(-22), lamp(-21), lamp(-20)]}},
            {"id": "box", "title": "", "points": 30, "check": pos([998, 3, -2, 6, 5, 6])},
            {"id": "spawn", "title": "", "points": 10, "check": {"type": "respawn", "dimension": "minecraft:overworld", "pos": [75, 301, 90]}},
            {"id": "first_try", "title": "", "points": 10, "check": {"type": "all", "of": [
                pos([-5, 190, -5, 10, 20, 10]),
                {"type": "stat", "stat": ["custom"], "ids": ["minecraft:deaths"], "max": 0, "latch": False}]}},
            {"id": "win", "title": "", "points": 20, "check": {"type": "score", "holder": "p", "objective": "PLAYER1",
                                                               "above": ["a", "b"], "when": "final", "min": 0}},
        ]}]}


def test_scene_checks_points_and_fail():
    host = SceneHost()
    ev = MainlineEvaluator(host, scene_spec(), setting="stage", stage="run")
    ev.start(0)
    host.map_scores[("@s", "level")] = 3
    host.blocks[(10, 103, -22)] = "minecraft:redstone_lamp[lit=true]"
    ev.on_tick(1)
    host.map_scores[("@s", "level")] = 1            # fell back a level: still counted
    host.blocks[(10, 103, -20)] = "minecraft:redstone_lamp[lit=true]"
    host.state.update(pos=[1003.9, 4.0, 3.5], respawn={"dimension": "minecraft:overworld", "pos": [75, 301, 90]})
    ev.on_tick(2)
    host.stats["minecraft.custom:minecraft.deaths"] = 1
    host.state["pos"] = [0.5, 200.0, 0.5]           # back up high, but after a death: no first-try bonus
    host.map_scores.update({("p", "PLAYER1"): 50, ("a", "PLAYER1"): 40, ("b", "PLAYER1"): 55})
    ev.on_tick(3)
    rows = {t["id"]: t["passed"] for t in ev.report(3)["tasks"]}
    assert rows == {"lvl": True, "two": True, "box": True, "spawn": True, "first_try": False, "win": False}
    assert not ev.done
    host.stats["minecraft.custom:minecraft.deaths"] = 2
    ev.on_tick(4)
    assert ev.done and ev.failed == 4
    report = ev.finish(5)
    assert report["points"] == 70 and report["points_total"] == 100 and report["failed_tick"] == 4
    assert report["points_at_fail"] == 70 and report["score_at_fail"] == 0.7


def test_units_after_the_fail_tick_are_reported_without_them():
    host = SceneHost()
    ev = MainlineEvaluator(host, scene_spec(), setting="stage", stage="run")
    ev.start(0)
    assert ev.report(0)["points_at_fail"] is None and ev.report(0)["score_at_fail"] is None
    host.map_scores[("@s", "level")] = 3
    ev.on_tick(1)                                   # lvl (10) before the fail
    host.stats["minecraft.custom:minecraft.deaths"] = 2
    host.state["pos"] = [1003.9, 4.0, 3.5]          # box (30) in the same sample as the fail: still counts
    ev.on_tick(2)
    host.blocks[(10, 103, -22)] = host.blocks[(10, 103, -21)] = "minecraft:redstone_lamp[lit=true]"
    ev.on_tick(3)                                   # two (20) after the fail: reported, not in the at-fail score
    report = ev.finish(4)
    assert report["failed_tick"] == 2 and report["points"] == 60
    assert report["points_at_fail"] == 40 and report["score_at_fail"] == 0.4


def test_box_edges_and_final_score_rank():
    host = SceneHost()
    ev = MainlineEvaluator(host, scene_spec(), setting="stage", stage="run")
    ev.start(0)
    host.state["pos"] = [1005.0, 3.0, -2.0]         # x = 998 + 6 + 1 is outside
    host.map_scores.update({("p", "PLAYER1"): 60, ("a", "PLAYER1"): 40, ("b", "PLAYER1"): 55})
    ev.on_tick(1)
    rows = {t["id"]: t["passed"] for t in ev.report(1)["tasks"]}
    assert not rows["box"] and not rows["win"]       # rank only counts at the end
    assert {t["id"]: t["passed"] for t in ev.finish(2)["tasks"]}["win"]


def test_falls_and_progress_regressions_are_reported_not_scored():
    spec = scene_spec()
    spec["stages"][0].update(progress={"type": "score", "holder": "@s", "objective": "level"}, fall_blocks=4)
    host = SceneHost()
    ev = MainlineEvaluator(host, spec, setting="stage", stage="run")
    host.map_scores[("@s", "level")] = 1
    ev.start(0)
    for tick, (y, level) in enumerate([(73, 2), (75, 3), (72, 3), (70, 3), (71, 2), (70.5, 2), (70.5, 3), (60, 3)], 1):
        host.state["pos"] = [0.5, y, 0.5]                   # 75 -> 70 is one fall; 70.5 -> 60 is still falling
        host.map_scores[("@s", "level")] = level
        ev.on_tick(tick)
    stats = ev.report(8)["stats"]
    assert stats == {"falls": 2, "fall_blocks": 4, "regressions": 1, "progress": 3, "progress_max": 3}
    assert ev.report(8)["points"] == 10                    # level >= 3 once: scoring is unchanged


def test_checkpoint_order_progress_and_no_stats_without_movement():
    spec = scene_spec()
    spec["stages"][0]["progress"] = {"type": "respawn_order", "positions": [[0, 64, 0], [5, 70, 5], [9, 80, 9]]}
    host = SceneHost()
    ev = MainlineEvaluator(host, spec, setting="stage", stage="run")
    ev.start(0)
    for tick, cp in enumerate([[5, 70, 5], [9, 80, 9], [5, 70, 5], [1, 2, 3]], 1):
        host.state["respawn"] = {"dimension": "minecraft:overworld", "pos": cp}
        ev.on_tick(tick)
    assert ev.report(4)["stats"] == {"falls": 0, "fall_blocks": 5, "regressions": 1, "progress": 1, "progress_max": 2}


def test_snapshot_and_resume_continue_the_run():
    spec = scene_spec()
    spec["stages"][0]["progress"] = {"type": "score", "holder": "@s", "objective": "level"}
    host = SceneHost()
    ev = MainlineEvaluator(host, spec, setting="stage", stage="run")
    host.map_scores[("@s", "level")] = 1
    ev.start(100)
    host.map_scores[("@s", "level")] = 3
    host.stats["minecraft.custom:minecraft.deaths"] = 1
    host.blocks[(10, 103, -22)] = "minecraft:redstone_lamp[lit=true]"     # one lamp of two: latched, not passed
    ev.on_tick(130)
    snap = json.loads(json.dumps(ev.snapshot(150)))      # it goes through a file
    assert snap["passed"] == {"lvl": 30} and snap["ticks"] == 50

    host2 = SceneHost()                                  # the resumed world: fresh tracking objectives at 0
    host2.map_scores[("@s", "level")] = 3
    ev2 = MainlineEvaluator(host2, spec, setting="stage", stage="run", resume=snap)
    ev2.start(1000)
    host2.blocks[(10, 103, -21)] = "minecraft:redstone_lamp[lit=true]"   # the second lamp: "two" now passes
    host2.stats["minecraft.custom:minecraft.deaths"] = 1                  # one more death after resuming
    ev2.on_tick(1010)
    report = ev2.report(1010)
    rows = {t["id"]: t["first_tick"] for t in report["tasks"] if t["passed"]}
    assert rows == {"lvl": 30, "two": 60} and report["ticks"] == 60 and report["resumes"] == 1
    assert report["deaths"] == 2 and ev2.failed == 60      # fail at 2 deaths counts both runs
    assert ev2.snapshot(1010)["resumes"] == 1
    try:
        MainlineEvaluator(host2, spec, setting="stage", stage="other", resume=snap)
        raise AssertionError("a snapshot of another stage must be refused")
    except StopIteration:
        pass


def test_long_horizon_scores_stage_units_and_reports_milestones():
    from pathlib import Path
    spec = json.loads((Path(__file__).resolve().parents[2] / "tasks/data/mainline/mainline-v3.resolved.json").read_text())
    units = spec["long_horizon_units"]
    assert len(units) == 76 and not {"A14", "C14", "E01"} & {u["id"] for u in units}
    host = FakeHost()
    ev = MainlineEvaluator(host, spec, setting="long_horizon")
    ev.start(0)
    for name, criterion in list(host.objectives.items()):
        if "picked_up" in criterion and "oak_log" in criterion:
            host.stats[criterion] = 40                      # 40 oak logs: A01-A03 and the milestone L01
    ev.on_tick(20)
    report = ev.report(20)
    passed = {t["id"] for t in report["tasks"] if t["passed"]}
    assert {"A01", "A02", "A03", "L01"} <= passed
    assert report["points_total"] == 76 and report["points"] == len(passed - {"L01"}) and report["milestones"] == ["L01"]


def test_long_horizon_returns_count_only_after_the_trip():
    """D08 / H09 lost their "at the end" timing in the long run; being in the Overworld at the start must not count."""
    from pathlib import Path
    spec = json.loads((Path(__file__).resolve().parents[2] / "tasks/data/mainline/mainline-v3.resolved.json").read_text())
    host = FakeHost()
    ev = MainlineEvaluator(host, spec, setting="long_horizon", sample_every=1)
    ev.start(0)
    host.state = {"dimension": "minecraft:the_nether", "pos": [0.0, 64.0, 0.0]}
    ev.on_tick(1)
    host.state = {"dimension": "minecraft:the_end", "pos": [0.0, 64.0, 0.0]}
    host.advancements.add("minecraft:end/kill_dragon")
    ev.on_tick(2)
    passed = {t["id"]: t["first_tick"] for t in ev.report(2)["tasks"] if t["passed"]}
    assert "D08" not in passed and "H09" not in passed and passed["H08"] == 2 and passed["L18"] == 2
    host.state = {"dimension": "minecraft:overworld", "pos": [0.5, 70.0, 0.5]}
    ev.on_tick(3)
    passed = {t["id"]: t["first_tick"] for t in ev.report(3)["tasks"] if t["passed"]}
    assert passed["D08"] == 3 and passed["H09"] == 3
    # The end-state reading at finish does not shortcut the order either: never killed, finished in the Overworld.
    host2 = FakeHost()
    ev2 = MainlineEvaluator(host2, spec, setting="long_horizon", sample_every=1)
    ev2.start(0)
    rows = {t["id"]: t["passed"] for t in ev2.finish(5)["tasks"]}
    assert not rows["D08"] and not rows["H09"]


def test_ordered_all_needs_the_earlier_part_first():
    host = FakeHost()
    spec = {"curriculum_id": "t", "stages": [{"id": "S", "budget_minutes": 1, "tasks": [
        {"id": "back", "title": "back", "check": {"type": "all", "ordered": True, "of": [
            {"type": "position", "dimension": "minecraft:the_nether", "when": "ever"},
            {"type": "position", "dimension": "minecraft:overworld"}]}}]}]}
    ev = MainlineEvaluator(host, spec, setting="stage", stage="S", sample_every=1)
    ev.start(0)                                              # in the Overworld: the second part may not latch yet
    host.state = {"dimension": "minecraft:the_nether", "pos": [0.0, 64.0, 0.0]}
    ev.on_tick(1)
    assert not ev.passed
    host.state = {"dimension": "minecraft:overworld", "pos": [0.0, 64.0, 0.0]}
    ev.on_tick(2)
    assert ev.passed == {"back": 2}


def test_offline_player_keeps_the_last_counts():
    """The code bot can be kicked and rejoin: while it is offline the probe has no player and the scoreboard
    command fails; the counts (and deaths) must not drop to 0 in the report or a checkpoint taken then."""
    host, ev = stage("A")
    host.stats["minecraft.picked_up:minecraft.oak_log"] = 3
    host.stats["minecraft.custom:minecraft.deaths"] = 2
    ev.on_tick(1)
    online = host.state
    host.state = {}                                          # offline: no dimension / position
    real = host.command
    host.command = lambda c: {"success": False, "result": 0, "messages": ["No entity was found"]} \
        if c == "scoreboard players list @s" else real(c)
    ev.on_tick(2)
    assert ev.report(2)["deaths"] == 2 and ev.snapshot(2)["scores"] and \
        dict(((k, r), v) for k, r, v in ev.snapshot(2)["scores"])[("picked_up", "minecraft:oak_log")] == 3
    host.state, host.command = online, real
    host.stats["minecraft.picked_up:minecraft.oak_log"] = 4    # back online: counting goes on
    ev.on_tick(3)
    assert "A01" in ev.passed and ev.report(3)["deaths"] == 2


def test_run_checkpoint_names_stay_short():
    from livecraft.mainline.checkpoints import run_checkpoint_name
    assert run_checkpoint_name(3, []) == "003-periodic"
    assert run_checkpoint_name(1, ["A01", "L01"]) == "001-milestone-A01-L01"
    many = [f"A{i:02d}" for i in range(94)]          # first checkpoint of a resumed long-horizon run
    name = run_checkpoint_name(1, many)
    assert name == "001-milestone-A00-A01-A02-A03-A04-A05-A06-A07-plus86" and len(name.encode()) < 255
