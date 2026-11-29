# Minecraft stage H: The End fight

You are playing Minecraft Java Edition 1.21.1, survival mode, normal
difficulty.

## Start

- Position: on the obsidian platform in the End, about 100 blocks east of the main island.
- Inventory: Diamond Pickaxe x1, Iron Sword x1, Bow x1, Arrow x128, Steak x32, Cobblestone x128, Water Bucket x1, Ender Pearl x4, wearing Iron Helmet, Iron Chestplate, Iron Leggings, Iron Boots, Shield (offhand).
- Time: day 9, noon; weather clear.
- Your respawn point is a bed in the stronghold's End portal room; the portal there is active.

## Goal

Reach the main island, destroy the end crystals, defeat the Ender Dragon and return to the Overworld through the exit portal.

## Tasks

Each task is checked automatically and scored independently: your score is the number of tasks
passed out of 9. Order and method are up to you; complete as many as you can.

| ID | Task | Passes when |
|---|---|---|
| H01 | Reach the main island | be at some point in the End, within 60 blocks horizontally of (0, 0) |
| H02 | Destroy 1 end crystal | end crystals alive <= 9 |
| H03 | Destroy 5 end crystals | end crystals alive <= 5 |
| H04 | Destroy all end crystals | end crystals alive <= 0 |
| H05 | Dragon health <= 150 | Ender Dragon health <= 150 |
| H06 | Dragon health <= 100 | Ender Dragon health <= 100 |
| H07 | Dragon health <= 50 | Ender Dragon health <= 50 |
| H08 | Defeat the Ender Dragon | earn advancement minecraft:end/kill_dragon |
| H09 | Return to the Overworld after the kill | (earn advancement minecraft:end/kill_dragon) AND (at the end, be in the Overworld) (Dying in the End also lands in the Overworld, so the kill is required) |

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
