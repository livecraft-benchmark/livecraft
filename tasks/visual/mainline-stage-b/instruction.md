# Minecraft stage B: Stone tools and light

You are playing Minecraft Java Edition 1.21.1, survival mode, normal
difficulty.

## Start

- Position: inside a small wooden shelter at the world spawn, facing its door.
- The shelter contains a bed and a crafting table; the bed is your respawn point.
- Inventory: Wooden Pickaxe x1, Crafting Table x1, Oak Log x16, Stick x8, Bread x8.
- Time: day 2, morning; weather clear.

## Goal

Make stone tools and a furnace, get fuel, craft and place torches, cook food and go underground.

## Tasks

Each task is checked automatically and scored independently: your score is the number of tasks
passed out of 13. Order and method are up to you; complete as many as you can.

| ID | Task | Passes when |
|---|---|---|
| B01 | Collect stone (4) | pick up stone tool materials (cobblestone/cobbled deepslate/blackstone): total >= 4 |
| B02 | Collect stone (16) | pick up stone tool materials (cobblestone/cobbled deepslate/blackstone): total >= 16 |
| B03 | Collect stone (64) | pick up stone tool materials (cobblestone/cobbled deepslate/blackstone): total >= 64 |
| B04 | Craft a stone pickaxe | craft/smelt Stone Pickaxe: total >= 1 |
| B05 | Craft another stone tool | craft/smelt Stone Sword / Stone Axe / Stone Shovel: total >= 1 |
| B06 | Craft a furnace | craft/smelt Furnace: total >= 1 |
| B07 | Get fuel | pick up or craft/smelt Coal / Charcoal: total >= 4 (Coal (mined/picked up) or charcoal (smelted) both count) |
| B08 | Craft torches | craft/smelt Torch: total >= 8 |
| B09 | Place torches | use/place Torch: total >= 4 |
| B10 | Get cooked food | craft/smelt or pick up Steak / Cooked Porkchop / Cooked Mutton / Cooked Chicken / Cooked Rabbit / Cooked Cod / Cooked Salmon / Baked Potato: total >= 3 (Furnace, smoker or campfire all count) |
| B11 | Kill a hostile mob | kill Zombie / Husk / Drowned / Skeleton / Stray / Creeper / Spider / Cave Spider / Witch / Slime: total >= 1 |
| B12 | Go underground | be at some point in the Overworld, Y <= 50 |
| B13 | Handoff inventory | (at the end, hold Stone Pickaxe >= 1) AND (at the end, hold Torch >= 4) AND (at the end, hold Steak / Cooked Porkchop / Cooked Mutton / Cooked Chicken / Cooked Rabbit / Cooked Cod / Cooked Salmon / Baked Potato >= 2) |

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
