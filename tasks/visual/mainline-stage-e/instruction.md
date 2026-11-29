# Minecraft stage E: Nether resources

You are playing Minecraft Java Edition 1.21.1, survival mode, normal
difficulty.

## Start

- Position: inside a small wooden shelter at the world spawn, facing its door.
- The shelter contains a bed, a crafting table, a furnace, a torch and an empty chest; the bed is your respawn point.
- A lit Nether portal stands a few blocks outside the shelter door.
- Inventory: Diamond Pickaxe x1, Iron Sword x1, Bow x1, Arrow x64, Steak x32, Cobblestone x128, Torch x32, Flint and Steel x1, Crafting Table x1, Oak Log x16, wearing Iron Helmet, Iron Chestplate, Iron Leggings, Iron Boots, Shield (offhand).
- Time: day 5, morning; weather clear.

## Goal

Use the lit portal next to you to enter the Nether, find a fortress and get blaze rods, get ender pearls, and bring them back to the Overworld.

## Tasks

Each task is checked automatically and scored independently: your score is the number of tasks
passed out of 11. Order and method are up to you; complete as many as you can.

| ID | Task | Passes when |
|---|---|---|
| E01 | Enter the Nether | earn advancement minecraft:story/enter_the_nether |
| E02 | Travel 100 blocks from the arrival portal | be at some point in the Nether, at least 100 blocks horizontally from where you arrived in this dimension |
| E03 | Get within 64 blocks of a fortress | be at some point within 64 blocks (horizontal) of a fortress in the Nether |
| E04 | Enter a Nether fortress | earn advancement minecraft:nether/find_fortress |
| E05 | Kill a blaze | kill Blaze: total >= 1 |
| E06 | Collect blaze rods (2) | pick up Blaze Rod: total >= 2 |
| E07 | Collect blaze rods (6) | pick up Blaze Rod: total >= 6 |
| E08 | Collect ender pearls (4) | pick up Ender Pearl: total >= 4 (Killing endermen or bartering with piglins both count) |
| E09 | Collect ender pearls (12) | pick up Ender Pearl: total >= 12 (Killing endermen or bartering with piglins both count) |
| E10 | Return to the Overworld | (be at some point in the Nether) AND (at the end, be in the Overworld) |
| E11 | Handoff inventory | (at the end, hold Blaze Rod >= 6) AND (at the end, hold Ender Pearl >= 12) |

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
