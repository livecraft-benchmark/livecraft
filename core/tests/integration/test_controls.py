"""Keyboard/mouse controls in the world, on the real client (one shared episode)."""
import unittest

import numpy as np

from game import ARENA_Y, Game, make_env, requires_game


@requires_game
class ControlTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.env = make_env()
        cls.env.reset(seed=11)
        cls.g = Game(cls.env)

    @classmethod
    def tearDownClass(cls):
        cls.env.close()

    def setUp(self):
        self.g.arena()

    def test_one_step_is_exactly_one_server_tick(self):
        g = self.g
        before, env_tick = g.gametime(), self.env.evaluation.read_state()["tick"]
        for _ in range(25):
            g.wait(1)
        _, _, _, _, info = g.wait(40)
        self.assertEqual(info["executed_ticks"], 40)
        self.assertEqual(g.gametime() - before, 65)
        self.assertEqual(self.env.evaluation.read_state()["tick"] - env_tick, 65)

    def test_walk_sprint_sneak_back_strafe(self):
        g = self.g

        def moved(**keys):
            g.arena()
            start = g.pos()
            g.step(frames=20, **keys)
            return g.pos() - start

        walk, sprint, sneak = moved(forward=1), moved(forward=1, sprint=1), moved(forward=1, sneak=1)
        back, left, right = moved(back=1), moved(left=1), moved(right=1)
        print("walk", walk, "sprint", sprint, "sneak", sneak, "back", back, "left", left, "right", right)
        self.assertGreater(walk[2], 3.0)                 # facing +Z (yaw 0), ~4.3 blocks/s
        self.assertLess(abs(walk[0]), 0.01)
        self.assertGreater(sprint[2], walk[2] * 1.2)
        self.assertLess(sneak[2], walk[2] * 0.45)
        self.assertLess(back[2], -2.0)
        self.assertGreater(left[0], 2.0)                 # facing +Z, left is +X
        self.assertLess(right[0], -2.0)

    def test_jump_goes_up_and_lands(self):
        g = self.g
        heights = []
        g.step(jump=1)
        for _ in range(15):
            g.wait(1)
            heights.append(g.pos()[1])
        self.assertGreater(max(heights), ARENA_Y + 1.0)
        self.assertAlmostEqual(heights[-1], ARENA_Y, places=3)

    def test_sneak_does_not_walk_off_an_edge(self):
        g = self.g
        g.cmd(f"/fill -8 {ARENA_Y - 1} 2 8 {ARENA_Y - 1} 8 minecraft:air")  # platform ends at z=2
        g.step(forward=1, sneak=1, frames=60)
        self.assertGreaterEqual(g.pos()[1], ARENA_Y - 0.01)
        self.assertLess(g.pos()[2], 2.4)

    def test_camera_degrees_and_pitch_limit(self):
        g = self.g
        g.step(camera=[10, -30])
        s = g.state()
        self.assertAlmostEqual(s["pitch"], 10, places=3)
        self.assertAlmostEqual(s["yaw"], -30, places=3)
        g.step(camera=[120, 0])
        self.assertAlmostEqual(g.state()["pitch"], 90, places=3)
        g.step(camera=[-180, 0])
        self.assertAlmostEqual(g.state()["pitch"], -90, places=3)

    def test_camera_moves_the_picture(self):
        g = self.g
        before = self.env.render().astype(int)
        g.step(camera=[0, 90])
        after = self.env.render().astype(int)
        self.assertGreater(np.abs(after - before).mean(), 5)

    def test_hotbar_keys_and_wheel(self):
        g = self.g
        for i in range(1, 10):
            g.step(**{f"hotbar.{i}": 1})
            self.assertEqual(g.state()["selected_slot"], i - 1)
        g.step(**{"hotbar.5": 1})
        g.step(dwheel=[1])
        up = g.state()["selected_slot"]
        g.step(dwheel=[-1])
        g.step(dwheel=[-1])
        down = g.state()["selected_slot"]
        print("wheel +1 ->", up, " then -2 ->", down)
        self.assertEqual({up, down}, {3, 5})

    def test_mine_block_by_holding_attack(self):
        g = self.g
        g.cmd(f"/setblock 0 {ARENA_Y + 1} 2 minecraft:dirt")
        g.wait(2)
        g.step(attack=1, frames=10)
        self.assertTrue(g.is_block(0, ARENA_Y + 1, 2, "minecraft:dirt"))   # 0.75 s by hand
        g.step(attack=1, frames=20)
        self.assertTrue(g.is_block(0, ARENA_Y + 1, 2, "minecraft:air"))
        g.step(forward=1, frames=20)              # walk over the drop to pick it up
        self.assertEqual(g.count("dirt"), 1)

    def test_place_block_with_use(self):
        g = self.g
        g.cmd(f"/setblock 0 {ARENA_Y + 1} 2 minecraft:stone", "/give @s minecraft:dirt 5")
        g.step(**{"hotbar.1": 1})
        g.step(use=1)
        g.wait(2)
        self.assertTrue(g.is_block(0, ARENA_Y + 1, 1, "minecraft:dirt"))
        self.assertEqual(g.count("dirt"), 4)

    def test_drop_and_swap_hands(self):
        g = self.g
        g.cmd("/give @s minecraft:cobblestone 10")
        g.step(**{"hotbar.1": 1})
        g.step(drop=1)
        g.wait(2)
        self.assertEqual(g.count("cobblestone"), 9)
        g.step(swapHands=1)
        g.wait(2)
        self.assertEqual(g.slot_item(40), ("minecraft:cobblestone", 9))  # 40 = offhand
        self.assertEqual(g.slot_item(0), (None, 0))

    def test_eat_food_when_hungry(self):
        g = self.g
        g.cmd("/effect give @s minecraft:hunger 10 255 true")  # drains saturation, then food
        g.wait(150)
        g.query("/effect clear @s")
        hungry = g.state()["food"]
        self.assertLess(hungry, 20)
        g.cmd("/give @s minecraft:bread 1")
        g.step(**{"hotbar.1": 1})
        g.step(use=1, frames=40)
        g.wait(2)
        self.assertGreater(g.state()["food"], hungry)
        self.assertEqual(g.count("bread"), 0)

    def test_pick_block_selects_matching_item(self):
        g = self.g
        g.cmd(f"/setblock 0 {ARENA_Y + 1} 2 minecraft:oak_log", "/item replace entity @s hotbar.6 with minecraft:oak_log 3")
        g.wait(2)                                 # host edits reach the client on the next tick
        g.step(**{"hotbar.1": 1})
        g.step(pickItem=1)
        g.wait(1)
        self.assertEqual(g.state()["selected_slot"], 6)

    def test_esc_in_world_opens_nothing_and_inventory_toggles(self):
        g = self.g
        g.step(ESC=1)
        g.wait(1)
        self.assertFalse(g.state()["is_gui_open"])
        g.step(inventory=1)
        self.assertTrue(g.state()["is_gui_open"])
        self.assertTrue(g.state()["screen"].endswith("InventoryScreen"))
        g.step(inventory=1)                       # still held: no second press
        self.assertTrue(g.state()["is_gui_open"])
        g.wait(1)
        g.step(inventory=1)                       # released, pressed again: E closes it
        self.assertFalse(g.state()["is_gui_open"])
        g.wait(1)
        g.step(inventory=1)
        g.step(ESC=1)
        self.assertFalse(g.state()["is_gui_open"])

    def test_world_keeps_running_with_mobs(self):
        g = self.g
        g.cmd("/summon minecraft:zombie 0.5 200 5.5")
        g.wait(1)
        start = g.query("/data get entity @e[type=minecraft:zombie,limit=1] Pos")["messages"][0]
        g.wait(60)
        end = g.query("/data get entity @e[type=minecraft:zombie,limit=1] Pos")["messages"][0]
        self.assertNotEqual(start, end)


    def test_sequence_is_seamless(self):
        g = self.g
        g.arena()
        start = g.pos()
        g.step(forward=1, sprint=1, frames=20)
        single = g.pos() - start
        g.arena()
        start, t0 = g.pos(), g.gametime()
        _, _, _, _, info = self.env.step_sequence(
            [{"forward": 1, "sprint": 1, "frames": 10}, {"forward": 1, "sprint": 1, "frames": 10}], keyframes=True)
        split = g.pos() - start
        print("single", single, "sequence", split)
        self.assertEqual(g.gametime() - t0, 20)
        self.assertEqual(len(info["keyframes"]), 2)
        np.testing.assert_allclose(split, single, atol=1e-6)    # no release/deceleration in between

    def test_sequence_turn_then_mine(self):
        g = self.g
        g.arena(yaw=-90)                                         # facing +X; the block is to the right
        g.cmd(f"/setblock 0 {ARENA_Y + 1} 2 minecraft:dirt")
        g.wait(2)
        self.env.step_sequence([{"camera": [0, 90]}, {"attack": 1, "frames": 40}])
        self.assertTrue(g.is_block(0, ARENA_Y + 1, 2, "minecraft:air"))

if __name__ == "__main__":
    unittest.main()
