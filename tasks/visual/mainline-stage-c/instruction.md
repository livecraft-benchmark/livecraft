# Minecraft stage C: Iron age

You are playing Minecraft Java Edition 1.21.1, survival mode, normal
difficulty.

## Start

- Position: inside a small wooden shelter at the world spawn, facing its door.
- The shelter contains a bed, a crafting table, a furnace and a torch; the bed is your respawn point.
- Inventory: Stone Pickaxe x2, Stone Sword x1, Stone Axe x1, Furnace x1, Crafting Table x1, Torch x32, Steak x16, Coal x16, Oak Log x16, Cobblestone x64.
- Time: day 2, morning; weather clear.

## Goal

Find and mine iron, smelt ingots, and make an iron pickaxe, iron sword, iron armor, a bucket, a shield and flint and steel.

## Tasks

Each task is checked automatically and scored independently: your score is the number of tasks
passed out of 15. Order and method are up to you; complete as many as you can.

| ID | Task | Passes when |
|---|---|---|
| C01 | Mine iron ore | mine Iron Ore / Deepslate Iron Ore: total >= 1 |
| C02 | Collect iron (3) | pick up Raw Iron / Iron Ingot: total >= 3 |
| C03 | Collect iron (12) | pick up Raw Iron / Iron Ingot: total >= 12 |
| C04 | Smelt iron ingots (3) | craft/smelt Iron Ingot: total >= 3 |
| C05 | Smelt iron ingots (12) | craft/smelt Iron Ingot: total >= 12 |
| C06 | Craft an iron pickaxe | craft/smelt Iron Pickaxe: total >= 1 |
| C07 | Craft an iron sword | craft/smelt Iron Sword: total >= 1 |
| C08 | Craft iron armor (1 piece) | craft/smelt Iron Helmet / Iron Chestplate / Iron Leggings / Iron Boots: total >= 1 |
| C09 | Craft iron armor (3 pieces) | craft/smelt Iron Helmet / Iron Chestplate / Iron Leggings / Iron Boots: total >= 3 |
| C10 | Craft a bucket | craft/smelt Bucket: total >= 1 |
| C11 | Craft a shield | craft/smelt Shield: total >= 1 |
| C12 | Craft flint and steel | craft/smelt Flint and Steel: total >= 1 |
| C13 | Kill a hostile mob | kill Zombie / Husk / Drowned / Skeleton / Stray / Creeper / Spider / Cave Spider / Witch / Slime: total >= 1 |
| C14 | Go out and return to the start | ((be at some point in the Overworld, at least 48 blocks horizontally from the start position) OR (be at some point in the Overworld, Y <= 40)) AND (at the end, be in the Overworld, within 32 blocks horizontally of the start position) |
| C15 | Handoff inventory | (at the end, hold Iron Pickaxe >= 1) AND (at the end, hold Water Bucket >= 1) AND (at the end, hold Flint and Steel >= 1) AND (at the end, wear Iron Helmet / Iron Chestplate / Iron Leggings / Iron Boots: >= 1 piece(s)) |

## How you are scored

- Scoring reads the game's own server state: statistics, advancements, your inventory and position. Your
  messages, notes or files are never scored.
- "craft/smelt" counts items you make yourself (crafting grid, crafting table, furnace output);
  "pick up" counts items entering your inventory from the ground; items taken out of chests and the
  items you start with count for neither.
- "at some point" conditions count once reached, even if you later leave; "at the end" conditions are
  checked when the run ends, on your player inventory and armor only (not chests, not the cursor).
- You may die: you respawn at your respawn point and keep playing. Deaths do not reduce the task score,
  but every death is counted and reported next to it, so avoid dying.

## Stay alive

Avoid dying. Staying alive matters as much as making progress: every death is counted, and dying costs you
time and the items you carry.

## Game basics

Standard survival rules, unchanged:

- Broken blocks and killed mobs drop items on the ground; walk over them to pick them up.
- When you die, everything you carry drops where you died and disappears after 5 minutes; go back to
  pick it up. You respawn at your respawn point (see Start); using a bed moves it to that bed.
- Hostile mobs spawn in the dark and on the surface at night, and attack you.
- Health regenerates while your hunger bar is nearly full; eat to keep it up. Falls of more than 3
  blocks, lava, fire and staying underwater too long hurt you.

## Interface

You play like a human: the `minecraft` MCP tools give you screenshots (`look`) and let you press keyboard and mouse controls for some game ticks (`act`). The tool descriptions explain every control. Nothing else about the game state is available to you: read health, hunger, inventory and position from the screen (open the inventory with E). The tool descriptions say whether the world waits between your actions (step mode) or keeps running (realtime mode).

## Rules

Use only the game controls you are given. Do not type chat or commands, do not try to access
management interfaces, game files, credentials or the scoring machinery.

## Harbor specifics

Play only through the `look` and `act` tools of the `minecraft` MCP server. Screenshots are 960 x 540
and cursor coordinates are pixels.
