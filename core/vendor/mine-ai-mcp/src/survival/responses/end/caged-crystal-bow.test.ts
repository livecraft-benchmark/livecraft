/**
 * A bow request against a crystal inside its native iron-bar cage.
 *
 * The End fight's two guarded pillars enclose their crystal in walls and a
 * roof of connected iron bars; only a few stances see it, through the cage
 * corners or not at all. Finding them means testing the crystal's whole
 * firing area, which once ran as one synchronous scan (about 5.3 s here) and
 * tripped the runtime supervisor's five-second heartbeat deadline.
 *
 * The world is a real Prismarine world (real collision shapes, real ray
 * casts) with a vanilla-shaped main island and the ten vanilla spikes, the
 * geometry and positions observed in the stage-H trials.
 */
import minecraftData from "minecraft-data";
import type { Bot } from "mineflayer";
import assert from "node:assert/strict";
import { EventEmitter } from "node:events";
import { createRequire } from "node:module";
import test, { type TestContext } from "node:test";
import { Vec3 } from "vec3";
import type { NavigationRuntime } from "../../../navigation/index.js";
import { MineflayerWorldView } from "../../../navigation/mineflayer/world.js";
import { botFixture } from "../../../test-support/bot.js";
import { TestEndCombat as EndCombat } from "../../../test-support/combat.js";
import { CrystalObservation } from "../../perception/combat/crystal.js";
import type { FootingRecovery } from "../footing.js";

const require = createRequire(import.meta.url);
const registry = minecraftData("1.21.4");
const Chunk = require("prismarine-chunk")(registry);
const World = require("prismarine-world")(registry);
const Block = require("prismarine-block")(registry);
const injectBlocks = require("mineflayer/lib/plugins/blocks.js");

const ISLAND_RADIUS = 90;

/** Vanilla 1.21 spikes as observed in the trials: crystal = (x+0.5, height+1, z+0.5). */
const SPIKES = [
  [42, 0, 97], [33, -25, 100], [33, 24, 91], [12, 39, 85], [12, -40, 88],
  [-13, 39, 82], [-13, -40, 76], [-34, -25, 94], [-34, 24, 103], [-42, -1, 79],
].map(([x, z, height]) => ({ x: x!, z: z!, height: height!, radius: 2 + Math.floor((height! - 76) / 3 / 3), guarded: height === 79 || height === 82 }));

function endWorld() {
  const state = (name: string) => registry.blocksByName[name]!.defaultState;
  const cells = new Map<string, number>();
  const put = (x: number, y: number, z: number, stateId: number) => cells.set(`${x},${y},${z}`, stateId);
  const END_STONE = state("end_stone");
  for (let x = -ISLAND_RADIUS; x <= ISLAND_RADIUS; x++)
    for (let z = -ISLAND_RADIUS; z <= ISLAND_RADIUS; z++) {
      const r = Math.hypot(x, z);
      if (r > ISLAND_RADIUS) continue;
      const top = 63 - Math.floor(r / 30) + Math.round(Math.sin(x / 9) + Math.cos(z / 11));
      const bottom = Math.floor(top - 45 * Math.sqrt(1 - (r / ISLAND_RADIUS) ** 2));
      for (let y = bottom; y < top; y++) put(x, y, z, END_STONE);
    }
  const OBSIDIAN = state("obsidian");
  for (const spike of SPIKES) {
    for (let dx = -spike.radius; dx <= spike.radius; dx++)
      for (let dz = -spike.radius; dz <= spike.radius; dz++) {
        if (dx * dx + dz * dz > spike.radius * spike.radius + 1) continue;
        for (let y = 50; y < spike.height; y++) put(spike.x + dx, y, spike.z + dz, OBSIDIAN);
      }
    put(spike.x, spike.height, spike.z, state("bedrock"));
    put(spike.x, spike.height + 1, spike.z, state("fire"));
    if (!spike.guarded) continue;
    const bars = new Set<string>();
    for (let dx = -2; dx <= 2; dx++)
      for (let dz = -2; dz <= 2; dz++)
        for (let dy = 0; dy <= 3; dy++)
          if (Math.abs(dx) === 2 || Math.abs(dz) === 2 || dy === 3) bars.add(`${spike.x + dx},${spike.height + dy},${spike.z + dz}`);
    for (const key of bars) {
      const [x, y, z] = key.split(",").map(Number) as [number, number, number];
      const connects = (nx: number, nz: number) => {
        const neighbour = `${nx},${y},${nz}`;
        return bars.has(neighbour) || cells.get(neighbour) === OBSIDIAN ? "true" : "false";
      };
      const bar = Block.fromProperties("iron_bars", {
        east: connects(x + 1, z), west: connects(x - 1, z), north: connects(x, z - 1), south: connects(x, z + 1), waterlogged: "false",
      }, 0);
      put(x, y, z, bar.stateId);
    }
  }
  const world = new World(null).sync;
  const columns = new Map<string, InstanceType<typeof Chunk>>();
  const columnAt = (cx: number, cz: number) => {
    const key = `${cx},${cz}`;
    let column = columns.get(key);
    if (!column) columns.set(key, (column = new Chunk({ minY: 0, worldHeight: 256 })));
    return column;
  };
  // Load a ring of empty columns too, as a client with view distance 12 would.
  for (let cx = -12; cx <= 11; cx++) for (let cz = -12; cz <= 11; cz++) columnAt(cx, cz);
  for (const [key, stateId] of cells) {
    const [x, y, z] = key.split(",").map(Number) as [number, number, number];
    const cx = Math.floor(x / 16), cz = Math.floor(z / 16);
    columnAt(cx, cz).setBlockStateId(new Vec3(x - cx * 16, y, z - cz * 16), stateId);
  }
  for (const [key, column] of columns) {
    const [cx, cz] = key.split(",").map(Number) as [number, number];
    world.setColumn(cx, cz, column);
  }
  return { world, setBlock: (x: number, y: number, z: number, name: string) => world.setBlockStateId(new Vec3(x, y, z), state(name)) };
}

function cagedCrystalFixture(feet = new Vec3(7.51, 64, 0.49)) {
  const { world, setBlock } = endWorld();
  const bot = botFixture({
    dimension: "the_end",
    position: feet,
    items: [{ name: "bow", count: 1 }, { name: "arrow", count: 52 }, { name: "cobblestone", count: 109 }],
  }, { clearControlStates: () => {}, deactivateItem: () => {}, supportFeature: () => false });
  bot._client = new EventEmitter() as Bot["_client"];
  Object.assign(bot.game, { minY: 0, height: 256 });
  injectBlocks(bot, { version: "1.21.4" });
  (bot as { world: unknown }).world = world;
  // Crystal #94 (caged) and #98 (caged), plus the dragon and endermen nearby.
  bot.entities[94] = { id: 94, name: "end_crystal", isValid: true, position: new Vec3(-12.5, 83, 39.5),
    velocity: new Vec3(0, 0, 0), metadata: {} } as unknown as Bot["entity"];
  bot.entities[98] = { id: 98, name: "end_crystal", isValid: true, position: new Vec3(-41.5, 80, -0.5),
    velocity: new Vec3(0, 0, 0), metadata: {} } as unknown as Bot["entity"];
  bot.entities[99] = { id: 99, name: "ender_dragon", isValid: true, position: new Vec3(-16.6, 86, -21.3),
    velocity: new Vec3(0, 0, 0), yaw: 0, metadata: { 9: 200, 16: 0 } } as unknown as Bot["entity"];
  for (let i = 0; i < 12; i++) {
    const angle = (i / 12) * Math.PI * 2;
    bot.entities[200 + i] = { id: 200 + i, name: "enderman", isValid: true,
      position: new Vec3(Math.cos(angle) * 55, 64, Math.sin(angle) * 55), velocity: new Vec3(0, 0, 0), metadata: {} } as unknown as Bot["entity"];
  }
  const routes: unknown[] = [];
  const navigation = {
    world: new MineflayerWorldView(bot),
    navigate: async (request: unknown) => {
      routes.push(request);
      return { status: "failed", reason: "fixture: no route", elapsedMs: 1 } as const;
    },
  } as unknown as NavigationRuntime;
  const end = new EndCombat(bot, navigation, { needed: false } as FootingRecovery);
  return { bot, end, routes, setBlock };
}

/** Run `effect` while sampling the event loop every 10 ms; report the longest gap. */
async function measureLongestStall<T>(effect: () => Promise<T>): Promise<{ value: T; longestStallMs: number; elapsedMs: number }> {
  let last = performance.now();
  let longest = 0;
  const sampler = setInterval(() => {
    const now = performance.now();
    longest = Math.max(longest, now - last);
    last = now;
  }, 10);
  const started = performance.now();
  try {
    const value = await effect();
    longest = Math.max(longest, performance.now() - last);
    return { value, longestStallMs: longest, elapsedMs: performance.now() - started };
  } finally {
    clearInterval(sampler);
  }
}

async function runBowRequest(t: TestContext, f: ReturnType<typeof cagedCrystalFixture>, target: number, label: string) {
  const physics = setInterval(() => f.bot.emit("physicsTick"), 5);
  t.after(() => clearInterval(physics));
  using observation = new CrystalObservation(f.bot, target, "bow");
  const measured = await measureLongestStall(() => f.end.crystal(target, new AbortController().signal, observation));
  console.log(`[caged-crystal-bow] ${label}: longest event-loop stall ${measured.longestStallMs.toFixed(0)} ms, ` +
    `elapsed ${measured.elapsedMs.toFixed(0)} ms, outcome ${measured.value.outcome}: ${measured.value.reason}`);
  // The supervisor's deadline is 5000 ms; one slice stays two orders below it.
  assert.ok(measured.longestStallMs < 500, `event loop stalled ${measured.longestStallMs.toFixed(0)} ms`);
  assert.ok(measured.elapsedMs < 15_000, `search took ${measured.elapsedMs.toFixed(0)} ms`);
  assert.equal(measured.value.attacks, 0, "no arrow is released before reaching a firing stance");
  return measured.value;
}

// Vanilla guarded spikes have radius 2, so the obsidian disc leaves the four
// cage corners hanging over air: an arrow rising under a corner bar enters the
// cage through the corner's inner quadrant. Those few stances must be found,
// and the rest of the island examined, without stalling the heartbeat.
for (const target of [94, 98]) {
  test(`a bow request against native caged crystal #${target} routes to a corner-gap stance without stalling`, { timeout: 30_000 }, async (t) => {
    const f = cagedCrystalFixture();
    const result = await runBowRequest(t, f, target, `native cage #${target}`);
    assert.equal(f.routes.length, 1, "the few clear stances are handed to navigation");
    assert.equal(result.outcome, "stopped");
    assert.match(result.reason ?? "", /fixture: no route/);
  });
}

test("a sealed cage reports no line of fire promptly instead of hanging or routing", { timeout: 30_000 }, async (t) => {
  const f = cagedCrystalFixture();
  // Close the corner gaps under crystal #98's cage (spike -42,-1, height 79).
  for (const [dx, dz] of [[-2, -2], [-2, 2], [2, -2], [2, 2]] as const) f.setBlock(-42 + dx, 78, -1 + dz, "obsidian");
  const result = await runBowRequest(t, f, 98, "sealed cage #98");
  assert.equal(result.outcome, "stopped");
  assert.match(result.reason ?? "", /CRYSTAL_NO_LINE_OF_FIRE/);
  assert.match(result.reason ?? "", /inside iron bars/);
  assert.match(result.reason ?? "", /weapon "melee"/);
  assert.equal(f.routes.length, 0, "no route is requested when no stance can see the crystal");
});
