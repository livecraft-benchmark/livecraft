# Minecraft stage G: Activate the End portal

You are playing Minecraft Java Edition 1.21.1, survival mode, normal
difficulty.

## Start

- Position: inside the entrance staircase room of the stronghold nearest to the world spawn.
- Inventory: Eye of Ender x12, Diamond Pickaxe x1, Iron Sword x1, Bow x1, Arrow x64, Steak x24, Cobblestone x64, Torch x32, White Bed x1, wearing Iron Helmet, Iron Chestplate, Iron Leggings, Iron Boots, Shield (offhand).
- Time: day 8, noon; weather clear.
- Your respawn point is set at the start position.

## Goal

Find the End portal room in the stronghold, fill it with eyes of ender to activate it, set a respawn point nearby and enter the End.

## Tasks

Each task is checked automatically and scored independently: your score is the number of tasks
passed out of 7. Order and method are up to you; complete as many as you can.

| ID | Task | Passes when |
|---|---|---|
| G01 | Find the portal room | be at some point within 5 blocks of End Portal Frame in the Overworld |
| G02 | Fill 4 portal frames | be at some point within 8 blocks of 4 x End Portal Frame [eye=true] in the Overworld (Counts frames already filled at generation) |
| G03 | Fill 8 portal frames | be at some point within 8 blocks of 8 x End Portal Frame [eye=true] in the Overworld (Counts frames already filled at generation) |
| G04 | Deal with the silverfish spawner | (mine Monster Spawner: total >= 1) OR (kill Silverfish: total >= 3) |
| G05 | Set respawn near the portal room | respawn point newly set during this run in the Overworld, within 16 blocks of End Portal Frame |
| G06 | Enter the End | earn advancement minecraft:story/enter_the_end |
| G07 | Arrive equipped | (at the end, be in the End) AND (at the end, hold Bow >= 1) AND (at the end, hold Arrow >= 32) AND (at the end, hold Steak / Cooked Porkchop / Cooked Mutton / Cooked Chicken / Cooked Rabbit / Cooked Cod / Cooked Salmon / Baked Potato >= 8) |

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
