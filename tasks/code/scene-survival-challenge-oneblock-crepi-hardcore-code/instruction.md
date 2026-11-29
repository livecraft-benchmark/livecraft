# Minecraft map task: Oneblock Original Hardcore (Crepi) (Mine up to phase 3 (one life))

You are playing a community-made Minecraft map in Minecraft Java Edition 1.21.1.

## The map

You stand on a single block floating in the sky. Mining it makes a new block appear in its place (sometimes a chest or a mob), and the kinds of blocks change as you progress through phases. Mine as many blocks as you can and build a safe platform around you: falling into the void kills you. This is the hardcore version: the difficulty is hard and you have only one life, so your first death ends the run.

## Goal

Make as much progress through the map as you can.

## How you are scored

Progress is checked automatically from the game's own state (the map's progress signals, your position, blocks, items). Your messages, notes or files are never scored. Each milestone below is worth the given points (100 in total); order and method are up to you. A reached milestone keeps counting even if you later fall back, die or lose the item.

| Milestone | Points |
|---|---|
| Mine 30 blocks | 10 |
| Mine 60 blocks | 10 |
| Mine 90 blocks | 10 |
| Mine 120 blocks | 10 |
| Mine 150 blocks | 10 |
| Mine 180 blocks | 10 |
| Mine 210 blocks | 10 |
| Mine 240 blocks | 10 |
| Mine 270 blocks | 10 |
| Mine 300 blocks | 10 |

The run ends early if you die; points already earned are kept.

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
