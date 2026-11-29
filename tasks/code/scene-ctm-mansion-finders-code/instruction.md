# Minecraft map task: The Mansion - A Finders CTM (All ten diamonds)

You are playing a community-made Minecraft map in Minecraft Java Edition 1.21.1.

## The map

A puzzle-style 'finders' map in a large mansion (normal mode). Ten special diamonds named 'Precious Diamond 1' to '10' are hidden around the mansion; clues are in books on lecterns and in titles, so read them. Each diamond you drop into the storage barrel in the main hall clears one row of the glass mural there. Start the map with the button in front of you in the starting room (play normal mode, not hard mode): the first press plays a short tutorial, then press the start button again to begin.

## Goal

All ten diamonds are scored.

## How you are scored

Progress is checked automatically from the game's own state (the map's progress signals, your position, blocks, items). Your messages, notes or files are never scored. Each milestone below is worth the given points (100 in total); order and method are up to you. A reached milestone keeps counting even if you later fall back, die or lose the item.

| Milestone | Points |
|---|---|
| Find Precious Diamond 1 | 5 |
| Deliver Precious Diamond 1 (mural row 1 cleared) | 5 |
| Find Precious Diamond 2 | 5 |
| Deliver Precious Diamond 2 (mural row 2 cleared) | 5 |
| Find Precious Diamond 3 | 5 |
| Deliver Precious Diamond 3 (mural row 3 cleared) | 5 |
| Find Precious Diamond 4 | 5 |
| Deliver Precious Diamond 4 (mural row 4 cleared) | 5 |
| Find Precious Diamond 5 | 5 |
| Deliver Precious Diamond 5 (mural row 5 cleared) | 5 |
| Find Precious Diamond 6 | 5 |
| Deliver Precious Diamond 6 (mural row 6 cleared) | 5 |
| Find Precious Diamond 7 | 5 |
| Deliver Precious Diamond 7 (mural row 7 cleared) | 5 |
| Find Precious Diamond 8 | 5 |
| Deliver Precious Diamond 8 (mural row 8 cleared) | 5 |
| Find Precious Diamond 9 | 5 |
| Deliver Precious Diamond 9 (mural row 9 cleared) | 5 |
| Find Precious Diamond 10 | 5 |
| Deliver Precious Diamond 10 (mural row 10 cleared) | 5 |

Dying does not reduce the score, but every death is counted and reported next to it, so avoid dying. You respawn and keep playing.

## Stay alive

There are no hostile monsters in the mansion, but fall damage is on. Dying drops every item you carry,
including any Precious Diamond you have already found.

## Interface

You control the player through the `minecraft` MCP tools of the code interface, which take structured arguments and return structured results. The tool descriptions explain each action. The tool descriptions state whether the world pauses between actions (step mode) or keeps running while you think (realtime mode).

## Rules

Use only the game controls you are given. Do not type chat or commands, do not try to access
management interfaces, game files, credentials or the scoring machinery.

## Harbor specifics

The `minecraft` MCP server is the code interface.
