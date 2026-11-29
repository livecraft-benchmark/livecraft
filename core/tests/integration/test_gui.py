"""Screens driven by the mouse cursor, on the real client (one shared episode, 1280x720, GUI x2)."""
import unittest

import numpy as np

from game import ARENA_Y, Game, Gui, make_env, requires_game

RES, SCALE = (1280, 720), 2
BLOCK = f"0 {ARENA_Y + 1} 2"   # in front of the player at eye height


@requires_game
class GuiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.env = make_env(resolution=RES, gui_scale=SCALE)
        cls.env.reset(seed=21)
        cls.g = Game(cls.env)

    @classmethod
    def tearDownClass(cls):
        cls.env.close()

    def setUp(self):
        self.g.arena()

    def open_block(self, block, screen):
        self.g.cmd(f"/setblock {BLOCK} {block}")
        self.g.wait(2)
        self.g.step(use=1)
        self.g.wait(1)
        self.assertTrue(self.g.state()["screen"].endswith(screen), self.g.state()["screen"])

    def click(self, xy, button="attack", **keys):
        self.g.step(cursor=xy, frames=2, **{button: 1}, **keys)
        self.g.wait(1)  # release

    def test_crafting_table_with_left_drag_split(self):
        g = self.g
        g.cmd("/give @s minecraft:cobblestone 3", "/give @s minecraft:stick 2")
        self.open_block("minecraft:crafting_table", "CraftingScreen")
        gui = Gui(RES, SCALE, 166)
        grid = lambda col, row: gui.at(30 + 18 * col, 17 + 18 * row)
        self.click(gui.at(8, 142))                          # pick up 3 cobblestone
        self.assertEqual(g.state()["carried"], "minecraft:cobblestone x3")
        g.step(cursor=grid(0, 0), attack=1)                 # press on the first grid slot ...
        step = 18 * SCALE / (20 / 3 * SCALE)                # one slot, in camera degrees on a screen
        g.step(camera=[0, 0.1], attack=1)                   # ... wiggle inside it ...
        g.step(camera=[0, step], attack=1)                  # ... drag over the next two ...
        g.step(camera=[0, step], attack=1)
        g.wait(1)                                           # ... release: split evenly
        slots = {s["index"]: (s["item"], s["count"]) for s in g.state()["container_slots"]}
        self.assertEqual([slots.get(i) for i in (1, 2, 3)], [("minecraft:cobblestone", 1)] * 3)
        self.click(gui.at(26, 142))                         # pick up 2 sticks
        self.click(grid(1, 1), "use")                       # right-click: one each
        self.click(grid(1, 2), "use")
        self.assertIsNone(g.state()["carried"])
        slots = {s["index"]: s["item"] for s in g.state()["container_slots"]}
        self.assertEqual(slots.get(0), "minecraft:stone_pickaxe")
        self.click(gui.at(124, 35), sneak=1)               # shift-click the result
        g.step(ESC=1)
        g.wait(2)
        self.assertEqual(g.count("stone_pickaxe"), 1)
        self.assertEqual(g.count("cobblestone") + g.count("stick"), 0)

    def test_chest_shift_click_and_number_key_swap(self):
        g = self.g
        self.open_block('minecraft:chest{Items:[{Slot:0b,id:"minecraft:diamond",count:5},'
                        '{Slot:1b,id:"minecraft:emerald",count:2}]}', "ContainerScreen")
        s = g.state()
        self.assertEqual(s["container"], "minecraft:generic_9x3")
        self.assertIn({"index": 0, "item": "minecraft:diamond", "count": 5}, s["container_slots"])
        gui = Gui(RES, SCALE, 168)
        self.click(gui.at(8, 18), sneak=1)                  # shift-click diamonds into the inventory
        g.step(cursor=gui.at(26, 18))                       # hover the emeralds ...
        g.step(**{"hotbar.3": 1})                           # ... and press 3: swap into hotbar slot 3
        g.wait(1)
        chest = [s for s in g.state()["container_slots"] if s["index"] < 27]
        self.assertEqual(chest, [])
        g.step(ESC=1)
        g.wait(2)
        self.assertEqual(g.count("diamond"), 5)
        self.assertEqual(g.slot_item(2), ("minecraft:emerald", 2))

    def test_furnace_smelts_while_the_screen_stays_open(self):
        g = self.g
        g.cmd("/give @s minecraft:raw_iron 1", "/give @s minecraft:coal 1")
        self.open_block("minecraft:furnace", "FurnaceScreen")
        gui = Gui(RES, SCALE, 166)
        self.click(gui.at(8, 142), sneak=1)                 # raw iron -> input slot
        self.click(gui.at(26, 142), sneak=1)                # coal -> fuel slot
        slots = {s["index"]: s["item"] for s in g.state()["container_slots"]}
        self.assertEqual(slots.get(0), "minecraft:raw_iron")
        self.assertEqual(g.count("coal"), 0)                # lit at once: the coal is already burning
        g.wait(200)                                         # 10 s of smelting with the GUI open
        g.wait(5)
        self.click(gui.at(116, 35), sneak=1)                # take the ingot
        g.step(ESC=1)
        g.wait(2)
        self.assertEqual(g.count("iron_ingot"), 1)

    def test_camera_moves_the_cursor_and_cursor_is_clamped(self):
        g = self.g
        g.step(inventory=1)
        np.testing.assert_allclose(g.state()["cursor"], [640, 360])
        g.step(camera=[1.5, 3])                              # 20/3 px per degree x GUI scale 2
        np.testing.assert_allclose(g.state()["cursor"], [680, 380], atol=1e-6)
        g.step(cursor=[1279, 1279])                          # beyond the bottom edge
        np.testing.assert_allclose(g.state()["cursor"], [1279, 719])
        g.step(ESC=1)
        self.assertIsNone(self.env._cursor)

    def test_cursor_is_drawn_only_on_screens(self):
        g = self.g
        g.step(inventory=1)
        g.step(cursor=[300, 200])
        image = self.env.render()
        # Arrow sprite: black outline pixel at the hotspot, white fill two rows down.
        self.assertEqual(image[200, 300].tolist(), [0, 0, 0])
        self.assertEqual(image[202, 301].tolist(), [255, 255, 255])
        g.step(ESC=1)
        image = self.env.render()
        self.assertNotEqual(image[202, 301].tolist(), [255, 255, 255])


@requires_game
class CursorUnitsTests(unittest.TestCase):
    """Move a stack from the hotbar into the main inventory with each cursor unit."""

    def move_log(self, units, to_units):
        with make_env(resolution=RES, gui_scale=SCALE, cursor_units=units) as env:
            env.reset(seed=31)
            g = Game(env)
            g.arena()
            g.cmd("/give @s minecraft:oak_log 5")
            g.wait(2)
            g.step(inventory=1)
            gui = Gui(RES, SCALE, 166)
            for xy in (gui.at(8, 142), gui.at(8, 84)):       # hotbar slot 0 -> first inventory row
                g.step(cursor=to_units(xy), attack=1, frames=2)
                g.wait(1)
            g.step(ESC=1)
            g.wait(2)
            self.assertEqual(g.slot_item(0), (None, 0))
            self.assertEqual(g.slot_item(9), ("minecraft:oak_log", 5))

    def test_pixels(self):
        self.move_log("pixels", lambda xy: xy)

    def test_normalized_0_to_1000(self):
        self.move_log("normalized", lambda xy: [xy[0] * 1000 / RES[0], xy[1] * 1000 / RES[1]])


if __name__ == "__main__":
    unittest.main()
