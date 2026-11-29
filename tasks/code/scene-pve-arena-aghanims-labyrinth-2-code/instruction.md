# Minecraft map task: Aghanim's Labyrinth 2: The Continuum Conundrum 1.1.1 (MrKheese) (All 16 floors)

You are playing a community-made Minecraft map in Minecraft Java Edition 1.21.1.

## The map

A roguelike combat labyrinth adapted from a Dota 2 custom mode. You start in a small lobby; press the Start Game button to begin. The run is a sequence of floors: enter each room and defeat all enemies in it, choose between rooms, buy items from shop villagers and use the spell items you are given (right click). Solo players get extra lives and starting items; when all lives are used up the game resets to the lobby. Clear as many floors as you can. The first door only opens after you buy a spell from the villager with your Magic Gem; after you clear a room, eat one of the three shards (dried kelp) you are given to finish the floor.

## Goal

All floors up to the final boss are scored.

## How you are scored

Progress is checked automatically from the game's own state (the map's progress signals, your position, blocks, items). Your messages, notes or files are never scored. Each milestone below is worth the given points (100 in total); order and method are up to you. A reached milestone keeps counting even if you later fall back, die or lose the item.

| Milestone | Points |
|---|---|
| Clear floor 1 | 5 |
| Clear floor 2 | 5 |
| Clear floor 3 | 5 |
| Clear floor 4 | 5 |
| Clear floor 5 | 5 |
| Clear floor 6 | 5 |
| Clear floor 7 | 5 |
| Clear floor 8 | 5 |
| Clear floor 9 | 5 |
| Clear floor 10 | 5 |
| Clear floor 11 | 5 |
| Clear floor 12 | 5 |
| Clear floor 13 | 5 |
| Clear floor 14 | 5 |
| Clear floor 15 | 6 |
| Bring The Primal Beast (floor 16 boss) down to 75% health or less (750/1000) | 6 |
| Bring The Primal Beast (floor 16 boss) down to 50% health or less (500/1000) | 6 |
| Bring The Primal Beast (floor 16 boss) down to 25% health or less (250/1000) | 6 |
| Clear floor 16: defeat the final boss, The Primal Beast (win) | 6 |

The run ends early if the map's own game-over condition is reached (for example running out of lives); points already earned are kept.

## Stay alive

Avoid dying. Staying alive matters as much as making progress: every death is counted, and dying costs you
time and the items you carry.

## Interface

You control the player through the `minecraft` MCP tools of the code interface, which take structured arguments and return structured results. The tool descriptions explain each action. The tool descriptions state whether the world pauses between actions (step mode) or keeps running while you think (realtime mode).

## Rules

Use only the game controls you are given. Do not type chat or commands, do not try to access
management interfaces, game files, credentials or the scoring machinery.

## Harbor specifics

The `minecraft` MCP server is the code interface.
