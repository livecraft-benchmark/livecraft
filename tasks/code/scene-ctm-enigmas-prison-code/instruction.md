# Minecraft map task: Enigma's Prison (Link2012) (Both routes (red and blue wool))

You are playing a community-made Minecraft map in Minecraft Java Edition 1.21.1.

## The map

A very hard, short survival Complete-the-Monument map with only two wools. You start in a small prison cell with the monument (a red and a blue slot, currently filled with glass) in front of you and two routes: the spicy route leads to the red wool, the windy route to the blue wool. Inside the map you only have one heart. Dying resets the map but keeps wools already placed on the monument.

## Goal

Bring both wools to the monument: the red wool through the spicy route and the blue wool through the windy route, in any order. Getting closer to each wool, obtaining it and placing it are scored separately.

## How you are scored

Progress is checked automatically from the game's own state (the map's progress signals, your position, blocks, items). Your messages, notes or files are never scored. Each milestone below is worth the given points (100 in total); order and method are up to you. A reached milestone keeps counting even if you later fall back, die or lose the item.

| Milestone | Points |
|---|---|
| Within 30 blocks of the red wool | 11 |
| Within 20 blocks of the red wool | 11 |
| Within 10 blocks of the red wool | 11 |
| Obtain the red wool | 11 |
| Place the red wool on the monument | 11 |
| Within 20 blocks of the blue wool | 11 |
| Within 10 blocks of the blue wool | 11 |
| Obtain the blue wool | 11 |
| Place the blue wool on the monument | 12 |

Dying does not reduce the score, but every death is counted and reported next to it, so avoid dying. You respawn and keep playing.

## Stay alive

You have only one heart, so almost any damage kills you. A death sends you back to the start of the prison and costs you the time to get back; wool you already placed on the monuments stays. Do not die.

## Interface

You control the player through the `minecraft` MCP tools of the code interface, which take structured arguments and return structured results. The tool descriptions explain each action. The tool descriptions state whether the world pauses between actions (step mode) or keeps running while you think (realtime mode).

## Rules

Use only the game controls you are given. Do not type chat or commands, do not try to access
management interfaces, game files, credentials or the scoring machinery.

## Harbor specifics

The `minecraft` MCP server is the code interface.
