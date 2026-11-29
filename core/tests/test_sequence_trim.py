"""A sequence a few frames over the limit is shortened from the end instead of rejected."""
from livecraft.gym_server import trim_sequence


def test_trim_sequence():
    actions = [{"camera": [0, 10]}, {"keys": ["attack"], "frames": 150}, {"keys": ["forward"], "frames": 64}]
    kept, note = trim_sequence(actions, 200)
    assert [a.get("frames", 1) for a in kept] == [1, 150, 49] and "requested 215" in note
    assert trim_sequence(actions[:2], 200) == (actions[:2], None)
    kept, _ = trim_sequence([{"frames": 150}, {"frames": 50}, {"frames": 30}], 200)
    assert [a["frames"] for a in kept] == [150, 50]                       # a segment past the limit is dropped
