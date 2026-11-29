# Acknowledgements

LiveCraft is **built on [MineStudio](https://github.com/CraftJarvis/MineStudio)** (CraftJarvis; MIT License,
Copyright (c) 2024 Shaofei Cai). Its keyboard/mouse Gym contract (`minestudio/simulator/gym_env.py`, Minecraft 1.16.5)
is the starting point of our 1.21.1 environment, and its MIT license is kept in `core/LICENSE`.

## Software we build on or include

| Project | How it is used | License |
|---|---|---|
| [MineStudio](https://github.com/CraftJarvis/MineStudio) (CraftJarvis) | Base of the environment design and Gym action/observation contract | MIT |
| [mine-ai-mcp](https://github.com/aibengineering/mine-ai-mcp) (aibengineering) | Code-interface MCP action tools, vendored in `core/vendor/mine-ai-mcp` (commit `de4fef3`, local changes in its `PORT.md`); see `core/THIRD_PARTY_NOTICES.md` | MIT |
| [Mineflayer](https://github.com/PrismarineJS/mineflayer) (PrismarineJS) | Bot client under the code interfaces | MIT |
| [Fabric Loader](https://fabricmc.net/) and [Fabric Loom](https://github.com/FabricMC/fabric-loom) | Mod loader and build tooling for the client / server mod | Apache-2.0 |
| [Mixin](https://github.com/SpongePowered/Mixin) (SpongePowered) | Bytecode injection in the mod | MIT |
| Minecraft Java Edition 1.21.1 (Mojang Studios) and the official Mojang mappings | The game; not redistributed, downloaded under the [Minecraft EULA](https://www.minecraft.net/eula) | Mojang terms |
| [Gymnasium](https://gymnasium.farama.org/) (Farama Foundation) | Environment API | MIT |
| [Harbor](https://docs.harborframework.com/) | Packaging and running the tasks as agent evaluations (`harbor/`); Harbor itself is used unmodified | Apache-2.0 |
| [Claude Code](https://docs.anthropic.com/en/docs/claude-code) (Anthropic), [Codex CLI](https://github.com/openai/codex) (OpenAI) | Agent harnesses of the evaluated systems (installed in the agent image at build time, not redistributed) | Anthropic terms / Apache-2.0 |
| [PyAV](https://github.com/PyAV-Org/PyAV), [OpenCV](https://opencv.org/), [NumPy](https://numpy.org/) | Recording and image handling | BSD / Apache-2.0 / BSD |

## Papers, benchmarks and references for the task design

| Reference | Used for |
|---|---|
| [Voyager](https://voyager.minedojo.org/) (Wang et al., 2023) | Tech-tree milestones (wooden / stone / iron / diamond tools) |
| [MineDojo](https://minedojo.org/) (Fan et al., 2022) | Open-ended Minecraft agent evaluation |
| [MineRL](https://minerl.readthedocs.io/) (Guss et al., 2019) | ObtainDiamond milestone reward chain |
| MCU task groups as used in [MineEvolve](https://arxiv.org/pdf/2603.13131) | Tech-tree task groups of the mainline |
| [Minecraft speedrunning](https://en.wikipedia.org/wiki/Minecraft_speedrunning), [Speedrunning / Nether](https://en.wikibooks.org/wiki/Minecraft_Speedrunning/Nether) | Mainline route and resource thresholds (12 pearls, 6 rods) |
| [Minecraft Wiki](https://minecraft.wiki/) | Game mechanics, ids, structures |

## Community maps

The 70 map tasks use community-made maps, adapted to Minecraft 1.21.1 for this benchmark (datapack upgrade, per-map
start setup and scoring in each task's `eval.json`). The worlds are not stored in this repository; they are installed
from a separate package (`scripts/fetch_maps.py`). All rights to the maps remain with their creators.
Thank you to all creators:

| Map id | Map | Creator | Source |
|---|---|---|---|
| `ctm/enigmas-prison` | Enigma's Prison | Link2012 | [source](https://www.minecraftforum.net/forums/mapping-and-modding-java-edition/maps/3165908-ctm-collection-links-potato-pack-7-new-maps-48) |
| `ctm/isle-oblivion` | Isle Oblivion | DINOCREATOR & Phoraxe | [source](https://mapcraft.me/ctm-maps/isle-oblivion) |
| `ctm/mansion-finders` | The Mansion - A Finders CTM | user_zysb6jpzjav9in4r | [source](https://www.curseforge.com/minecraft/worlds/the-mansion-a-finders-ctm) |
| `ctm/mapwreck-2` | Mapwreck 2: Voidswept Caverns | CTM Community | [source](https://mapcraft.me/ctm-maps/mapwreck-2-voidswept-caverns) |
| `ctm/mapwreck-7` | Mapwreck 7: Subterranean | CTM Community | [source](https://mapcraft.me/ctm-maps/mapwreck-7-subterranean-1-4) |
| `ctm/the-empress` | The Empress | q2kro & ImSheol | [source](https://mapcraft.me/ctm-maps/the-empress-1-0) |
| `dropper/delightful-dropper-2` | Delightful Dropper 2 | EdanEA, jwicker6 | [source](https://www.curseforge.com/minecraft/worlds/delightful-dropper-2) |
| `dropper/pogdrop` | PogDrop | TheP8 / Vankkeri | [source](https://mapcraft.me/dropper-maps/pogdrop) |
| `dropper/the-drop-2` | The Drop 2 | Chocobodo | [source](https://mapcraft.me/dropper-maps/the-drop-2-1-0) |
| `dropper/the-dropper-h4rs` | THE DROPPER (H4rs) v1.2 | H4rs | [source](https://mapcraft.me/dropper-maps/the-dropper-by-h4rs-1-2) |
| `dropper/the-easiest-dropper` | The Easiest Dropper | DrJones4 | [source](https://mapcraft.me/dropper-maps/the-easiest-dropper) |
| `dropper/the-hardest-dropper` | The Hardest Dropper | DrJones4 | [source](https://mapcraft.me/dropper-maps/the-hardest-dropper) |
| `escape/escape-room-updated` | Escape Room – Updated (v1.0.x) | Ricciodilego | [source](https://www.curseforge.com/minecraft/worlds/escape-room-updated) |
| `escape/escape-rooms-4-2` | Escape Rooms 4^2 | Fireless007 | [source](https://www.curseforge.com/minecraft/worlds/escape-rooms-4-2) |
| `escape/escape-the-puzzle-house` | Escape the Puzzle House | Andersbahl1234 | [source](https://www.minecraftmaps.com/50894-escape-the-puzzle-house) |
| `escape/escape-the-puzzle-house-2` | Escape The Puzzle House 2 | Andersbahl1234 | [source](https://mapcraft.me/puzzle-maps/escape-the-puzzle-house-2) |
| `escape/indigo-hotel` | INDIGO HOTEL – Escape Room | henrico | [source](https://www.curseforge.com/minecraft/worlds/indigo-hotel-escape-room) |
| `escape/just-another-escape-house` | Just Another Escape House | Suhn Jhi | [source](https://www.planetminecraft.com/project/1-17-1-just-another-escape-house/) |
| `escape/misplaced` | Misplaced v8.4 | InfiniteXgg | [source](https://www.curseforge.com/minecraft/worlds/misplaced-a-backrooms-horror-map) |
| `escape/whispers-in-hall` | Whispers in the Hall | That Dude | [source](https://www.minecraftmaps.com/50493-whispers-in-the-hall) |
| `find-the-button/big-button-adventure-2` | The Big Button Adventure 2 | Milu012345 | [source](https://www.curseforge.com/minecraft/worlds/the-big-button-adventure-2) |
| `find-the-button/buttonquest-25-realms` | ButtonQuest: The 25 Mythical Realms | Yuliun, GHJURD & Xmmaud | [source](https://mapcraft.me/finding-maps/buttonquest-the-25-mythical-realms) |
| `find-the-button/ftb-community-edition` | Find the Button: Community Edition | Drag0n_Tamer | [source](https://mapcraft.me/finding-maps/find-the-button-community-edition-1-0) |
| `find-the-button/ftb-overworld` | Find the Button: Overworld | Mento | [source](https://www.planetminecraft.com/project/find-the-button-overworld-6076754/) |
| `find-the-button/ftb-plus-2` | Find The Button 2 | d_de_diego_d | [source](https://www.curseforge.com/minecraft/worlds/find-the-button-plus-2) |
| `find-the-button/im1294-find-the-button` | Find the Button (IM1294) | FireMaster1294 | [source](https://www.curseforge.com/minecraft/worlds/im1294-find-the-button) |
| `find-the-button/leandrov-find-the-button` | FIND_THE_BUTTON | leandrov | [source](https://www.curseforge.com/minecraft/worlds/find-the-buttons) |
| `maze/amazeing` | aMAZEing | Shumanman | [source](https://mapcraft.me/maze-maps/amazeing-1-1) |
| `maze/amazing-bathroom-run` | An Amazing Bathroom Run | TheZaius | [source](https://mapcraft.me/maze-maps/an-amazing-bathroom-run-1-0) |
| `maze/confounding-obelisk` | Confounding Obelisk | DeuxiemeCarlin | [source](https://mapcraft.me/maze-maps/confounding-obelisk) |
| `maze/safari-maze` | Safari Maze | Das_Skou | [source](https://mapcraft.me/maze-maps/safari-maze-1-0) |
| `maze/the-complex` | The Complex: An Open-World Maze | DeuxiemeCarlin | [source](https://mapcraft.me/maze-maps/the-complex-an-open-world-maze-1-01) |
| `maze/the-maze-runner-mapcraft` | The Maze Runner | Samster99 & David1220 | [source](https://mapcraft.me/maze-maps/the-maze-runner) |
| `maze/therapy-maze` | The Therapy Maze | SimonČeli & MrYellow | [source](https://mapcraft.me/maze-maps/the-therapy-maze-1-0) |
| `maze/winding-lanes` | Winding Lanes | DeuxiemeCarlin | [source](https://mapcraft.me/maze-maps/winding-lanes) |
| `maze/world-maze` | World Maze | AsianPlaneBoi | [source](https://mapcraft.me/maze-maps/world-maze) |
| `minigame/build-boat-diamonds` | Build a Boat for Diamonds | TheWorfer27 | [source](https://theworfer27.itch.io/build-a-boat-for-diamonds) |
| `minigame/cornered` | Cornered | TheWorfer27 / Smarty | [source](https://theworfer27.itch.io/cornered) |
| `minigame/worker-simulator` | Worker Simulator | TEHEK | [source](https://www.minecraftmaps.com/51041-worker-simulator) |
| `parkour/easy-parkour-smaximum` | Easy Parkour!!! | Smaximum_yt | [source](https://www.planetminecraft.com/project/easy-parkour-6366247/) |
| `parkour/hielke-dimension-parkour` | Dimension Parkour | Hielke | [source](https://hielkemaps.com/maps/dimension-parkour) |
| `parkour/hielke-parkour-egg` | Parkour Egg | Hielke | [source](https://hielkemaps.com/maps/parkour-egg) |
| `parkour/hielke-parkour-paradise` | Parkour Paradise | Hielke | [source](https://hielkemaps.com/maps/parkour-paradise) |
| `parkour/hielke-parkour-paradise-2` | Parkour Paradise 2 | Hielke | [source](https://hielkemaps.com/maps/parkour-paradise-2) |
| `parkour/hielke-parkour-paradise-3` | Parkour Paradise 3 | Hielke | [source](https://hielkemaps.com/maps/parkour-paradise-3) |
| `parkour/hielke-parkour-pyramid` | Parkour Pyramid | Hielke | [source](https://hielkemaps.com/maps/parkour-pyramid) |
| `parkour/hielke-parkour-spiral` | Parkour Spiral | Hielke | [source](https://hielkemaps.com/maps/parkour-spiral) |
| `parkour/hielke-parkour-spiral-2` | Parkour Spiral 2 | Hielke | [source](https://hielkemaps.com/maps/parkour-spiral-2) |
| `parkour/hielke-parkour-spiral-3` | Parkour Spiral 3 | Hielke | [source](https://hielkemaps.com/maps/parkour-spiral-3) |
| `parkour/hielke-parkour-town` | Parkour Town | Hielke | [source](https://hielkemaps.com/maps/parkour-town) |
| `parkour/hielke-parkour-volcano` | Parkour Volcano | Hielke | [source](https://hielkemaps.com/maps/parkour-volcano) |
| `parkour/jump-jump-jump` | Jump! Jump! Jump! | JUDEH | [source](https://mapcraft.me/parkour-maps/jump-jump-jump-) |
| `parkour/project-run-2` | Project Run 2 | Minigame Makers (100+ builders) | [source](https://www.planetminecraft.com/project/project-run-2-6442126/) |
| `parkour/tornado-parkour` | Tornado Parkour | Jerries | [source](https://mapcraft.me/parkour-maps/tornado-parkour-by-jerries) |
| `parkour/twisted-parkour` | Twisted Parkour | HavyFI | [source](https://www.minecraftmaps.com/51915-twisted-parkour) |
| `puzzle/evergrowth` | Evergrowth | Gamemode 4 | [source](https://www.curseforge.com/minecraft/worlds/evergrowth) |
| `puzzle/variety` | Variety | FatalVortex | [source](https://www.curseforge.com/minecraft/worlds/variety) |
| `pve-arena/aghanims-labyrinth-2` | Aghanim's Labyrinth 2 | MrKheese | [source](https://mapcraft.me/pve-maps/aghanim-s-labyrinth-2-1-1-1) |
| `pve-arena/apocalyptic-wave-survival` | Apocalyptic: Wave Survival | kingzustin | [source](https://www.curseforge.com/minecraft/worlds/apocalyptic-wave-survival) |
| `pve-arena/azureth` | Azureth | Belven | [source](https://mapcraft.me/pve-maps/azureth-1-0) |
| `pve-arena/chunk-defense` | Chunk Defense | snakemasterepic | [source](https://mapcraft.me/pve-maps/chunk-defense) |
| `pve-arena/cold-war-zombies` | Minecraft Zombies Cold War | Dulmari_Games | [source](https://mapcraft.me/pve-maps/minecraft-zombies-cold-war-1-0) |
| `pve-arena/preparing-versus-enemies` | PVE: Preparing Versus Enemies | Joepstin | [source](https://mapcraft.me/pve-maps/pve-preparing-versus-enemies-1-0) |
| `pve-arena/zombie-swarm` | Zombie Swarm: Wave Survival 3.4 | kingzustin | [source](https://www.curseforge.com/minecraft/worlds/zombie-swarm-wave-survival) |
| `survival-challenge/caveblock-classic` | Caveblock Classic (beta 0.9) | Crepi | [source](https://www.curseforge.com/minecraft/worlds/caveblock-original) |
| `survival-challenge/oneblock-crepi` | Oneblock Original v3.0.2 | Crepi (Crimson Creations) | [source](https://www.curseforge.com/minecraft/worlds/oneblock) |
| `survival-challenge/oneblock-crepi-hardcore` | Oneblock Original Hardcore | Crepi (Crimson Creations) | [source](https://www.curseforge.com/minecraft/worlds/oneblock) |
| `survival-challenge/oneblock-reborn` | OneBlock Reborn 1.1.6 | Gamerz_Riot | [source](https://www.curseforge.com/minecraft/worlds/oneblock-reborn) |
| `survival-challenge/skyblock-advanced` | SkyBlock: Advanced (Season 2 v1.7) | darkfated | [source](https://www.curseforge.com/minecraft/worlds/skyblock-advanced) |
| `survival-challenge/skygrid-classic` | SkyGrid Classic (1.21.x file) | noxgame1230 | [source](https://www.curseforge.com/minecraft/worlds/skygrid-classic) |
