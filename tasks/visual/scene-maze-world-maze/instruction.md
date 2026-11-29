# Minecraft map task: World Maze (Full run)

You are playing a community-made Minecraft map in Minecraft Java Edition 1.21.1.

## The map

One very long maze that runs through many 'world' themes (grass and dirt, stone, nether, end and more), with many branches and dead ends. Find the path all the way to the end and press the button there. Beware of the grumpy button partway through: punching it sends you back. The maze floats in the void: some sections have holes in the floor, and falling through one kills you and sends you back to the maze entrance.

## Goal

Make as much progress through the map as you can.

## How you are scored

Progress is checked automatically from the game's own state (the map's progress signals, your position, blocks, items). Your messages, notes or files are never scored. Each milestone below is worth the given points (100 in total); order and method are up to you. A reached milestone keeps counting even if you later fall back, die or lose the item.

| Milestone | Points |
|---|---|
| Reach z 100 (about 11% of the way south) | 10 |
| Reach z 150 (about 21% of the way south) | 10 |
| Reach z 200 (about 31% of the way south) | 10 |
| Reach z 250 (about 41% of the way south) | 10 |
| Reach z 300 (about 51% of the way south) | 10 |
| Reach z 350 (about 61% of the way south) | 10 |
| Reach z 400 (about 71% of the way south) | 10 |
| Reach z 450 (about 81% of the way south) | 10 |
| Reach z 500 (about 91% of the way south) | 10 |
| Press the final button | 10 |

Dying does not reduce the score, but every death is counted and reported next to it, so avoid dying. You respawn and keep playing.

## Stay alive

Falling through a hole in the floor into the void kills you and sends you back to the maze entrance, and you lose the time to cross the maze again. Do not fall.

## Interface

You play like a human: the `minecraft` MCP tools give you screenshots (`look`) and let you press keyboard and mouse controls for some game ticks (`act`). The tool descriptions explain every control. Nothing else about the game state is available to you: read signs, books, chat, titles, health and inventory from the screen. The tool descriptions say whether the world waits between your actions (step mode) or keeps running (realtime mode).

## Rules

Use only the game controls you are given. Do not type chat or commands, do not try to access
management interfaces, game files, credentials or the scoring machinery.

## Harbor specifics

Play only through the `look` and `act` tools of the `minecraft` MCP server. Screenshots are 960 x 540
and cursor coordinates are pixels.
