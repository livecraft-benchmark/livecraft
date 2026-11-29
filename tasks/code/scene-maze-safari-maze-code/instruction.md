# Minecraft map task: Safari Maze (Full run)

You are playing a community-made Minecraft map in Minecraft Java Edition 1.21.1.

## The map

You live in a house in the middle of a big hedge maze. Five levers (named "LEVER") are hidden around the maze: one each in the House, the Well, the Horse Stable, the Windmill and the Farm, kept in containers or item frames. Under the house is a puzzle room (reached through the "To The Puzzle Room" sign) with five iron blocks: put a lever on each iron block and switch it on. When all five are on, the map is complete. The maze has four destinations and many dead ends.

## Goal

This run: collect all five levers and place them in the puzzle room.

## How you are scored

Progress is checked automatically from the game's own state (the map's progress signals, your position, blocks, items). Your messages, notes or files are never scored. Each milestone below is worth the given points (100 in total); order and method are up to you. A reached milestone keeps counting even if you later fall back, die or lose the item.

| Milestone | Points |
|---|---|
| House lever taken (furnace) | 9 |
| Well lever taken (item frame) | 9 |
| Horse Stable lever taken (hopper) | 9 |
| Windmill lever taken (item frame) | 9 |
| Farm lever taken (hidden chest) | 9 |
| Lever on iron block 1 (-111 33 -194) switched on | 9 |
| Lever on iron block 2 (-111 33 -193) switched on | 9 |
| Lever on iron block 3 (-111 33 -192) switched on | 9 |
| Lever on iron block 4 (-111 33 -191) switched on | 9 |
| Lever on iron block 5 (-111 33 -190) switched on | 9 |
| All five on: teleported to the finale | 10 |

Dying does not reduce the score, but every death is counted and reported next to it, so avoid dying. You respawn and keep playing.

## Stay alive

You are very unlikely to die here: the map is peaceful and falls do no damage. What you can lose is the levers you have collected. Do not lose them.

## Interface

You control the player through the `minecraft` MCP tools of the code interface, which take structured arguments and return structured results. The tool descriptions explain each action. The tool descriptions state whether the world pauses between actions (step mode) or keeps running while you think (realtime mode).

## Rules

Use only the game controls you are given. Do not type chat or commands, do not try to access
management interfaces, game files, credentials or the scoring machinery.

## Harbor specifics

The `minecraft` MCP server is the code interface.
