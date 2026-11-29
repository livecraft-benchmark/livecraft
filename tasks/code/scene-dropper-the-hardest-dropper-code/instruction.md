# Minecraft map task: The Hardest Dropper (DrJones4) (All levels (1-6 and the final level))

You are playing a community-made Minecraft map in Minecraft Java Edition 1.21.1.

## The map

A very hard dropper map: you have only half a heart, so any fall damage kills you. Each level is a long fall past obstacles that must end in the water at the bottom; landing in it completes the level and returns you to the pink lobby, where the door of the next level (the one with green carpet in the red-carpet corridor) is now open. Dying sends you back to the top of the current level. The final level starts when you press the button in its start room.

## Goal

You start at the top of level 1. Levels 1 to 6 and the final level (reached through the central corridor of the lobby once level 6 is done) are scored.

## How you are scored

Progress is checked automatically from the game's own state (the map's progress signals, your position, blocks, items). Your messages, notes or files are never scored. Each milestone below is worth the given points (100 in total); order and method are up to you. A reached milestone keeps counting even if you later fall back, die or lose the item.

| Milestone | Points |
|---|---|
| Clear level 1 (Rainbow) | 14 |
| Clear level 2 (Emojis) | 14 |
| Clear level 3 (Metropolis) | 14 |
| Clear level 4 (Donut) | 14 |
| Clear level 5 (Kitchen) | 14 |
| Clear level 6 (Paris) | 15 |
| Clear the final level | 15 |

Dying does not reduce the score, but every death is counted and reported next to it, so avoid dying. You respawn and keep playing.

## Stay alive

You have only half a heart, so any fall that does not end in the water kills you. Every death sends you back to the top of the current level and costs you the time to redo it. Do not die.

## Interface

You control the player through the `minecraft` MCP tools of the code interface, which take structured arguments and return structured results. The tool descriptions explain each action. The tool descriptions state whether the world pauses between actions (step mode) or keeps running while you think (realtime mode).

## Rules

Use only the game controls you are given. Do not type chat or commands, do not try to access
management interfaces, game files, credentials or the scoring machinery.

## Harbor specifics

The `minecraft` MCP server is the code interface.
