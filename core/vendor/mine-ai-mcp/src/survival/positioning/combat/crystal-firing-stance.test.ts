import type { Bot } from "mineflayer";
import assert from "node:assert/strict";
import test from "node:test";
import { Vec3 } from "vec3";
import { registry } from "../../../test-support/bot.js";
import { searchFiringStances } from "./crystal-firing-stance.js";

const STONE = registry.blocksByName.stone!.defaultState;

/** Loaded columns within `chunks` of the origin with a stone floor at y 63 (feet at 64). */
function flatBot(chunks = 5) {
  const column = (cx: number, cz: number) => ({
    minY: -64,
    worldHeight: 384,
    getBlockStateId: (local: Vec3) => (local.y <= 63 ? STONE : 0),
    cx, cz,
  });
  return {
    registry,
    world: { getColumn: (cx: number, cz: number) => (Math.abs(cx) <= chunks && Math.abs(cz) <= chunks ? column(cx, cz) : null) },
  } as unknown as Bot;
}

const target = new Vec3(0.5, 64, 0.5);

test("stances come nearest to the bot first, inside the firing annulus, up to the limit", async () => {
  const from = new Vec3(30.5, 64, 0.5);
  const search = await searchFiringStances(flatBot(), {
    from, target, minDistance: 13, maxDistance: 20, limit: 5, usable: () => true,
  });
  assert.equal(search.complete, true);
  assert.equal(search.stances.length, 5);
  for (const feet of search.stances) {
    assert.equal(feet.y, 64, "feet stand on the floor");
    const distance = feet.offset(0.5, 0, 0.5).distanceTo(target);
    assert.ok(distance >= 13 && distance < 20, `stance ${feet} is ${distance} from the crystal`);
  }
  assert.deepEqual(search.stances[0], new Vec3(19, 64, 0), "the annulus cell nearest the bot comes first");
  const distances = search.stances.map(feet => feet.offset(0.5, 0, 0.5).distanceTo(from));
  assert.deepEqual(distances, [...distances].sort((a, b) => a - b));
});

test("an exhaustive empty search is complete; unloaded columns are not candidates", async () => {
  const search = await searchFiringStances(flatBot(0), {
    from: target, target, minDistance: 13, maxDistance: 64, limit: 32, usable: () => false,
  });
  assert.equal(search.complete, true);
  assert.equal(search.stances.length, 0);
  assert.equal(search.examined, search.candidates);
  // Only chunk 0,0 is loaded: its cells 13+ blocks from (0.5, 0.5) are its far corner.
  assert.ok(search.candidates > 0 && search.candidates < 256);
});

test("an expensive test yields between slices and stops at the compute budget", async () => {
  let last = performance.now(), longest = 0;
  const sampler = setInterval(() => {
    const now = performance.now();
    longest = Math.max(longest, now - last);
    last = now;
  }, 2);
  const slow = () => {
    const until = performance.now() + 1;
    while (performance.now() < until);
    return false;
  };
  try {
    const search = await searchFiringStances(flatBot(), {
      from: target, target, minDistance: 13, maxDistance: 64, limit: 32, usable: slow, sliceMs: 10, budgetMs: 150,
    });
    assert.equal(search.complete, false, "the budget ran out before every candidate was examined");
    assert.ok(search.examined < search.candidates);
    assert.ok(search.computeMs < 250, `compute ${search.computeMs} ms`);
  } finally {
    clearInterval(sampler);
  }
  assert.ok(longest < 60, `event loop stalled ${longest.toFixed(0)} ms`);
});

test("caller cancellation stops the search", async () => {
  const caller = new AbortController();
  let examined = 0;
  await assert.rejects(searchFiringStances(flatBot(), {
    from: target, target, minDistance: 13, maxDistance: 64, limit: 32, signal: caller.signal, sliceMs: 1,
    usable: () => {
      if (++examined === 10) caller.abort(new Error("cancelled"));
      const until = performance.now() + 0.2;
      while (performance.now() < until);
      return false;
    },
  }), /cancelled/);
  assert.ok(examined < 200);
});
