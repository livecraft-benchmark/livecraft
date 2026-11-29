# Minecraft stage F: Eyes of Ender and locating the stronghold

You are playing Minecraft Java Edition 1.21.1, survival mode, normal
difficulty.

## Start

- Position: inside a small wooden shelter at the world spawn, facing its door.
- The shelter contains a bed, a crafting table, a furnace, a torch and an empty chest; the bed is your respawn point.
- Inventory: Blaze Rod x8, Ender Pearl x16, Diamond Pickaxe x1, Iron Sword x1, Bow x1, Arrow x64, Steak x32, Cobblestone x128, Torch x32, Water Bucket x1, Crafting Table x1, White Bed x1, wearing Iron Helmet, Iron Chestplate, Iron Leggings, Iron Boots, Shield (offhand).
- Time: day 7, morning; weather clear.

## Goal

Craft eyes of ender and use them to find and enter a stronghold.

## Tasks

Each task is checked automatically and scored independently: your score is the number of tasks
passed out of 10. Order and method are up to you; complete as many as you can.

| ID | Task | Passes when |
|---|---|---|
| F01 | Craft blaze powder | craft/smelt Blaze Powder: total >= 12 |
| F02 | Craft eyes of ender (4) | craft/smelt Eye of Ender: total >= 4 |
| F03 | Craft eyes of ender (12) | craft/smelt Eye of Ender: total >= 12 |
| F04 | Throw an eye of ender | use/place Eye of Ender: total >= 1 |
| F05 | Throw eyes of ender (3) | use/place Eye of Ender: total >= 3 |
| F06 | Get within 800 blocks of a stronghold | be at some point within 800 blocks (horizontal) of a stronghold in the Overworld |
| F07 | Get within 200 blocks of a stronghold | be at some point within 200 blocks (horizontal) of a stronghold in the Overworld |
| F08 | Get within 50 blocks of a stronghold | be at some point within 50 blocks (horizontal) of a stronghold in the Overworld |
| F09 | Enter the stronghold | earn advancement minecraft:story/follow_ender_eye |
| F10 | Handoff inventory | at the end, hold Eye of Ender >= 10 |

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
