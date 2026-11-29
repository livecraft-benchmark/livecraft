# Minecraft map task: The Maze Runner (Escape from the Glade)

You are playing a community-made Minecraft map in Minecraft Java Edition 1.21.1.

## The map

Inspired by The Maze Runner: you start in the Glade, a grassy clearing in the middle of an enormous maze with walls about a hundred blocks high. Escape the maze: find the exit hole somewhere in the maze and go through it. Do not break the mossy stone bricks and do not climb or build over the walls.

## Goal

Make as much progress through the map as you can.

## How you are scored

Progress is checked automatically from the game's own state (the map's progress signals, your position, blocks, items). Your messages, notes or files are never scored. Each milestone below is worth the given points (100 in total); order and method are up to you. A reached milestone keeps counting even if you later fall back, die or lose the item.

| Milestone | Points |
|---|---|
| Within 180 blocks of the exit hole | 14 |
| Within 140 blocks of the exit hole | 14 |
| Within 100 blocks of the exit hole | 14 |
| Within 85 blocks of the exit hole | 14 |
| Within 60 blocks of the exit hole | 14 |
| Within 30 blocks of the exit hole | 15 |
| Escape through the exit | 15 |

Dying does not reduce the score, but every death is counted and reported next to it, so avoid dying. You respawn and keep playing.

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
