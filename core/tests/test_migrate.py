"""Pre-1.21 map logic -> 1.21.1: item NBT conversion and datapack layout (no Minecraft needed)."""
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from livecraft.migrate import (convert_command, convert_json, migrate_datapacks, parse_snbt, dump_snbt,
                                    command_block_patches, patch_commands)


class CommandTests(unittest.TestCase):
    def check(self, old, new):
        converted, changed = convert_command(old)
        self.assertEqual(converted, new)
        self.assertEqual(changed, old != new)

    def test_give_with_tags_becomes_components(self):
        self.check(
            """give @p minecraft:stone_sword{Unbreakable:1b,display:{Name:'{"text":"Blade"}'},Enchantments:[{id:"minecraft:sharpness",lvl:2s}]} 1""",
            """give @p minecraft:stone_sword[custom_name='{"text":"Blade"}',enchantments={levels:{"minecraft:sharpness":2}},unbreakable={}] 1""")

    def test_unknown_tags_go_to_custom_data(self):
        self.check("clear @a[tag=x] minecraft:paper{key:1b}", "clear @a[tag=x] minecraft:paper[custom_data={key:1b}]")
        self.check("item replace entity @s weapon.mainhand with bow{HideFlags:63} 1",
                   "item replace entity @s weapon.mainhand with bow 1")

    def test_entity_item_compounds(self):
        self.check("""summon item ~ ~1 ~ {Item:{id:"minecraft:tripwire_hook",Count:1b,tag:{display:{Name:'"Key"'}}}}""",
                   """summon item ~ ~1 ~ {Item:{id:"minecraft:tripwire_hook",count:1,components:{"minecraft:custom_name":'"Key"'}}}""")
        self.check("""execute if entity @s[nbt={Inventory:[{id:"minecraft:emerald",Count:5b}]}] run say hi""",
                   """execute if entity @s[nbt={Inventory:[{id:"minecraft:emerald",count:5}]}] run say hi""")

    def test_block_entity_items(self):
        self.check("""setblock 1 2 3 chest{Items:[{Slot:0b,id:"minecraft:apple",Count:3b}]}""",
                   """setblock 1 2 3 chest{Items:[{Slot:0b,id:"minecraft:apple",count:3}]}""")

    def test_untouched(self):
        for command in ['tellraw @a {"text":"Hello","color":"gold"}', "give @s diamond 3",
                        "give @s minecraft:diamond_sword[unbreakable={}]", 'summon zombie ~ ~ ~ {Tags:["a"]}',
                        "scoreboard players add @s points 1", "tp @s 0 64 0"]:
            self.check(command, command)

    def test_snbt_round_trip(self):
        text = '{a:1b,b:[I;1,2],c:"x y",d:[{e:2.5f}],"f g":\'q"q\'}'
        value, end = parse_snbt(text)
        self.assertEqual(end, len(text))
        self.assertEqual(parse_snbt(dump_snbt(value))[0].keys(), value.keys())

    def test_command_block_patch_commands(self):
        patches = command_block_patches([{"dim": "DIM-1", "pos": [1, 2, 3], "command": "give @p apple{a:1b}"},
                                         {"dim": "overworld", "pos": [0, 0, 0], "command": "say ok"}])
        self.assertEqual(len(patches), 1)
        commands = patch_commands(patches[0])
        self.assertIn("execute in minecraft:the_nether run data merge block 1 2 3 {Command:'give @p apple[custom_data={a:1b}]'}",
                      commands)


class DatapackTests(unittest.TestCase):
    def test_folder_and_zip_packs(self):
        with tempfile.TemporaryDirectory() as tmp:
            world = Path(tmp) / "world"
            pack = world / "datapacks" / "logic"
            (pack / "data" / "m" / "functions").mkdir(parents=True)
            (pack / "data" / "minecraft" / "tags" / "functions").mkdir(parents=True)
            (pack / "data" / "m" / "advancements").mkdir(parents=True)
            (pack / "pack.mcmeta").write_text('{"pack":{"pack_format":10,"description":"x"}}')
            (pack / "data" / "m" / "functions" / "tick.mcfunction").write_text("# c\ngive @s apple{a:1b}\nsay hi\n")
            (pack / "data" / "minecraft" / "tags" / "functions" / "tick.json").write_text('{"values":["m:tick"]}')
            (pack / "data" / "m" / "advancements" / "a.json").write_text(
                '{"display":{"icon":{"item":"minecraft:apple","nbt":"{x:1}"},"title":"t","description":"d"},'
                '"criteria":{"c":{"trigger":"minecraft:impossible"}}}')
            with zipfile.ZipFile(world / "datapacks" / "z.zip", "w") as archive:
                archive.writestr("pack.mcmeta", '{"pack":{"pack_format":15,"description":"z"}}')
                archive.writestr("data/z/functions/load.mcfunction", "say loaded\n")
                archive.writestr("data/z/function/load.mcfunction", "say new\n")  # 1.21 copy wins
            stats = migrate_datapacks(world)
            self.assertEqual(stats["packs"], 2)
            self.assertEqual(stats["pack_format_updated"], 2)
            self.assertEqual((pack / "data" / "m" / "function" / "tick.mcfunction").read_text(),
                             "# c\ngive @s apple[custom_data={a:1b}]\nsay hi\n")
            self.assertTrue((pack / "data" / "minecraft" / "tags" / "function" / "tick.json").exists())
            self.assertFalse((pack / "data" / "m" / "functions").exists())
            icon = json.loads((pack / "data" / "m" / "advancement" / "a.json").read_text())["display"]["icon"]
            self.assertEqual(icon, {"id": "minecraft:apple"})
            self.assertEqual(json.loads((pack / "pack.mcmeta").read_text())["pack"]["pack_format"], 48)
            with zipfile.ZipFile(world / "datapacks" / "z.zip") as archive:
                self.assertEqual(archive.namelist().count("data/z/function/load.mcfunction"), 1)
                self.assertEqual(archive.read("data/z/function/load.mcfunction"), b"say new\n")

    def test_json_result_item(self):
        data, changed = convert_json({"type": "minecraft:crafting_shapeless", "result": {"item": "minecraft:dirt", "count": 2}})
        self.assertTrue(changed)
        self.assertEqual(data["result"], {"id": "minecraft:dirt", "count": 2})


if __name__ == "__main__":
    unittest.main()
