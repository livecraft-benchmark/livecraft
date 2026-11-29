# Minecraft map task: Caveblock Classic (beta 0.9) (Caveblock early tech)

You are playing a community-made Minecraft map in Minecraft Java Edition 1.21.1.

## The map

An inverted skyblock: the whole world is solid stone and you start in a small cave with a patch of grass, a bucket of water, chests and a trader villager. Dig out the stone to expand your cave, trade with the villager for starting resources such as a sapling, and work your way up the usual survival tech tree (wood, stone tools, furnace, iron).

## Goal

Make as much progress through the map as you can.

## How you are scored

Progress is checked automatically from the game's own state (the map's progress signals, your position, blocks, items). Your messages, notes or files are never scored. Each milestone below is worth the given points (100 in total); order and method are up to you. A reached milestone keeps counting even if you later fall back, die or lose the item.

| Milestone | Points |
|---|---|
| Collect a log | 12 |
| Craft a crafting table | 12 |
| Mine stone (cobblestone) | 12 |
| Get a sapling | 12 |
| Get a stone pickaxe | 13 |
| Craft a furnace | 13 |
| Smelt iron | 13 |
| Get an iron pickaxe | 13 |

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
