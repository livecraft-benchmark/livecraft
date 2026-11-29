# Minecraft stage A: Start and wood tools

You are playing Minecraft Java Edition 1.21.1, survival mode, normal
difficulty.

## Start

- Position: on the surface at the world spawn.
- Inventory: nothing (empty-handed).
- Time: day 1, morning; weather clear.
- Your respawn point is the world spawn in the Overworld.

## Goal

Starting empty-handed, make basic wooden tools, gather food, build a small shelter with a bed, a crafting table and a door, and set your respawn point at the bed.

## Tasks

Each task is checked automatically and scored independently: your score is the number of tasks
passed out of 14. Order and method are up to you; complete as many as you can.

| ID | Task | Passes when |
|---|---|---|
| A01 | Collect logs (4) | pick up any logs: total >= 4 |
| A02 | Collect logs (12) | pick up any logs: total >= 12 |
| A03 | Collect logs (32) | pick up any logs: total >= 32 |
| A04 | Craft planks | craft/smelt any planks: total >= 12 |
| A05 | Craft a crafting table | craft/smelt Crafting Table: total >= 1 |
| A06 | Craft sticks | craft/smelt Stick: total >= 4 |
| A07 | Craft a wooden pickaxe | craft/smelt Wooden Pickaxe: total >= 1 |
| A08 | Craft another wooden tool | craft/smelt Wooden Sword / Wooden Axe / Wooden Shovel: total >= 1 |
| A09 | Get food | pick up Raw Beef / Raw Porkchop / Raw Mutton / Raw Chicken / Raw Rabbit / Raw Cod / Raw Salmon / Steak / Cooked Porkchop / Cooked Mutton / Cooked Chicken / Cooked Rabbit / Cooked Cod / Cooked Salmon / Baked Potato / Apple / Bread: total >= 3 |
| A10 | Get wool | pick up any wool: total >= 3 (Killing or shearing sheep both count) |
| A11 | Craft a bed | craft/smelt any bed: total >= 1 |
| A12 | Set respawn at your bed | respawn point set in the Overworld, within 2 blocks of any bed |
| A13 | Build a shelter | (at the end, stand in a closed room in the Overworld (walls and a roof; doors close it)) AND (at the end, be within 6 blocks of any bed in the Overworld) AND (at the end, be within 6 blocks of Crafting Table in the Overworld) AND (at the end, be within 6 blocks of any wooden door in the Overworld) (At the end: inside a closed room with walls and a roof, with a bed, a crafting table and a wooden door within 6 blocks) |
| A14 | Handoff inventory | (at the end, hold Wooden Pickaxe >= 1) AND (at the end, hold Crafting Table >= 1) AND (at the end, hold any logs >= 8) |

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
