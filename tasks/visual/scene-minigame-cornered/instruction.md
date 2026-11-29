# Minecraft map task: Cornered (Blokus-style board game) (One full game vs 3 AIs)

You are playing a community-made Minecraft map in Minecraft Java Edition 1.21.1.

## The map

A Blokus-style board game on a 20x20 board against three AI opponents. Each player has 21 polyomino pieces of their colour. Every new piece must touch a piece of your colour corner-to-corner but never edge-to-edge. When it is your turn you sit in a cockpit above the board: open your inventory and click a piece, move it with WASD, and use the hotbar items to rotate, flip and place it. The last hotbar item surrenders at once (you leave the match and keep your score); it is the only way to pass when you cannot place any more pieces. At the end you score one point per square you placed; play the whole game and try to score the most.

## Goal

Make as much progress through the map as you can.

## How you are scored

Progress is checked automatically from the game's own state (the map's progress signals, your position, blocks, items). Your messages, notes or files are never scored. Each milestone below is worth the given points (100 in total); order and method are up to you. A reached milestone keeps counting even if you later fall back, die or lose the item.

| Milestone | Points |
|---|---|
| Place at least 10 squares | 8 |
| Place at least 20 squares | 8 |
| Place at least 30 squares | 8 |
| Place at least 40 squares | 8 |
| Place at least 50 squares | 8 |
| Place at least 60 squares | 8 |
| Place at least 70 squares | 8 |
| Place at least 80 squares | 8 |
| Place at least 89 squares (all 21 pieces) | 9 |
| Beat at least one AI at the end | 9 |
| Beat at least two AIs at the end | 9 |
| Beat all three AIs at the end | 9 |

Dying does not reduce the score, but every death is counted and reported next to it, so avoid dying. You respawn and keep playing.

## Stay alive

Nothing in this game can hurt or kill you. The one thing that can cost you the match is the surrender item on
the hotbar, which makes you leave the game at once.

## Interface

You play like a human: the `minecraft` MCP tools give you screenshots (`look`) and let you press keyboard and mouse controls for some game ticks (`act`). The tool descriptions explain every control. Nothing else about the game state is available to you: read signs, books, chat, titles, health and inventory from the screen. The tool descriptions say whether the world waits between your actions (step mode) or keeps running (realtime mode).

## Rules

Use only the game controls you are given. Do not type chat or commands, do not try to access
management interfaces, game files, credentials or the scoring machinery.

## Harbor specifics

Play only through the `look` and `act` tools of the `minecraft` MCP server. Screenshots are 960 x 540
and cursor coordinates are pixels.
