# Minecraft map task: Worker Simulator (TEHEK) (Loader: earn 100)

You are playing a community-made Minecraft map in Minecraft Java Edition 1.21.1.

## The map

An economy simulator: take jobs around a big city to earn money. You start working as a loader at the harbour: take a box from the truck (interact with it), carry it to one of the delivery points and drop it off to get paid (farther points pay more; carrying a box slows you down). On-screen text shows untranslated keys. Earn as much money as you can.

## Goal

Make as much progress through the map as you can.

## How you are scored

Progress is checked automatically from the game's own state (the map's progress signals, your position, blocks, items). Your messages, notes or files are never scored. Each milestone below is worth the given points (100 in total); order and method are up to you. A reached milestone keeps counting even if you later fall back, die or lose the item.

| Milestone | Points |
|---|---|
| Have 10 money | 10 |
| Have 20 money | 10 |
| Have 30 money | 10 |
| Have 40 money | 10 |
| Have 50 money | 10 |
| Have 60 money | 10 |
| Have 70 money | 10 |
| Have 80 money | 10 |
| Have 90 money | 10 |
| Have 100 money | 10 |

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
