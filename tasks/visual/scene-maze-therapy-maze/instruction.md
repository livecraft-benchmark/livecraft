# Minecraft map task: The Therapy Maze (Escape the maze)

You are playing a community-made Minecraft map in Minecraft Java Edition 1.21.1.

## The map

Therapy Maze, Prosol CO. 1964: you are trapped in a narrow, lit maze. Escape it: find the exit marked by an "EXIT" sign and press the button there. A locked iron door next to the exit ("needs a key") cannot be opened; ignore it.

## Goal

Make as much progress through the map as you can.

## How you are scored

Progress is checked automatically from the game's own state (the map's progress signals, your position, blocks, items). Your messages, notes or files are never scored. Each milestone below is worth the given points (100 in total); order and method are up to you. A reached milestone keeps counting even if you later fall back, die or lose the item.

| Milestone | Points |
|---|---|
| Within 70 blocks of the EXIT button | 20 |
| Within 50 blocks of the EXIT button | 20 |
| Within 30 blocks of the EXIT button | 20 |
| Reach the exit area | 20 |
| Press EXIT and escape | 20 |

Dying does not reduce the score, but every death is counted and reported next to it, so avoid dying. You respawn and keep playing.

## Stay alive

Avoid dying. Staying alive matters as much as making progress: every death is counted, and dying costs you
time and the items you carry.

## Interface

You play like a human: the `minecraft` MCP tools give you screenshots (`look`) and let you press keyboard and mouse controls for some game ticks (`act`). The tool descriptions explain every control. Nothing else about the game state is available to you: read signs, books, chat, titles, health and inventory from the screen. The tool descriptions say whether the world waits between your actions (step mode) or keeps running (realtime mode).

## Rules

Use only the game controls you are given. Do not type chat or commands, do not try to access
management interfaces, game files, credentials or the scoring machinery.

## Harbor specifics

Play only through the `look` and `act` tools of the `minecraft` MCP server. Screenshots are 960 x 540
and cursor coordinates are pixels.
