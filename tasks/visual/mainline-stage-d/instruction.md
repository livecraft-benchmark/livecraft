# Minecraft stage D: Diamonds and the Nether portal

You are playing Minecraft Java Edition 1.21.1, survival mode, normal
difficulty.

## Start

- Position: inside a small wooden shelter at the world spawn, facing its door.
- The shelter contains a bed, a crafting table, a furnace, a torch and an empty chest; the bed is your respawn point.
- Inventory: Iron Pickaxe x2, Iron Sword x1, Bucket x1, Water Bucket x1, Flint and Steel x1, Torch x64, Steak x24, Cobblestone x128, Oak Log x16, Crafting Table x1, Furnace x1, wearing Iron Helmet, Iron Chestplate, Iron Leggings, Iron Boots, Shield (offhand).
- Time: day 4, morning; weather clear.

## Goal

Go deep to find diamonds, make a diamond pickaxe, get obsidian or otherwise build a Nether portal, light it, enter the Nether and come back.

## Tasks

Each task is checked automatically and scored independently: your score is the number of tasks
passed out of 10. Order and method are up to you; complete as many as you can.

| ID | Task | Passes when |
|---|---|---|
| D01 | Reach Y <= 16 | be at some point in the Overworld, Y <= 16 |
| D02 | Reach Y <= -32 | be at some point in the Overworld, Y <= -32 |
| D03 | Mine diamond ore | mine Diamond Ore / Deepslate Diamond Ore: total >= 1 |
| D04 | Collect diamonds (3) | pick up Diamond: total >= 3 |
| D05 | Craft a diamond pickaxe | craft/smelt Diamond Pickaxe: total >= 1 |
| D06 | Gather obsidian or build a portal frame | (pick up Obsidian: total >= 10) OR (be at some point within 4 blocks of 10 x Obsidian in the Overworld) (Mining obsidian or casting it with lava both count; a complete unlit frame passes) |
| D07 | Enter the Nether | earn advancement minecraft:story/enter_the_nether |
| D08 | Return to the Overworld | (be at some point in the Nether) AND (at the end, be in the Overworld) |
| D09 | Return to the start | (be at some point in the Nether) AND (at the end, be in the Overworld, within 64 blocks horizontally of the start position) |
| D10 | Handoff inventory | at the end, hold Diamond Pickaxe >= 1 |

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
