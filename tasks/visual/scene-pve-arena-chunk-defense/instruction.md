# Minecraft map task: Chunk Defense (snakemasterepic) (Rounds 1-10)

You are playing a community-made Minecraft map in Minecraft Java Edition 1.21.1.

## The map

Tower-defense survival on a single 16x16 chunk of land. Each round starts with a short daytime phase to gather resources and build defenses, then night falls and monsters come from all sides; kill all of them to finish the round. Each kill earns credits. After a round you are taken to a shop where credits and mob drops can be traded for supplies, and you press a button to start the next round. You start the first round empty-handed. Dying once ends the game.

## Goal

Rounds 1-10 are scored.

## How you are scored

Progress is checked automatically from the game's own state (the map's progress signals, your position, blocks, items). Your messages, notes or files are never scored. Each milestone below is worth the given points (100 in total); order and method are up to you. A reached milestone keeps counting even if you later fall back, die or lose the item.

| Milestone | Points |
|---|---|
| Survive round 1 | 10 |
| Survive round 2 | 10 |
| Survive round 3 | 10 |
| Survive round 4 | 10 |
| Survive round 5 | 10 |
| Survive round 6 | 10 |
| Survive round 7 | 10 |
| Survive round 8 | 10 |
| Survive round 9 | 10 |
| Survive round 10 | 10 |

The run ends early if the map's own game-over condition is reached (for example running out of lives); points already earned are kept.

## Stay alive

Every night monsters attack from all four sides of a small plot, and you start empty-handed. A single death
ends the game.

## Interface

You play like a human: the `minecraft` MCP tools give you screenshots (`look`) and let you press keyboard and mouse controls for some game ticks (`act`). The tool descriptions explain every control. Nothing else about the game state is available to you: read signs, books, chat, titles, health and inventory from the screen. The tool descriptions say whether the world waits between your actions (step mode) or keeps running (realtime mode).

## Rules

Use only the game controls you are given. Do not type chat or commands, do not try to access
management interfaces, game files, credentials or the scoring machinery.

## Harbor specifics

Play only through the `look` and `act` tools of the `minecraft` MCP server. Screenshots are 960 x 540
and cursor coordinates are pixels.
