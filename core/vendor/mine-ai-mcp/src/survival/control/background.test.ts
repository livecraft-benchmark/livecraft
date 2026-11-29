import type { Bot } from "mineflayer";
import assert from "node:assert/strict";
import { EventEmitter } from "node:events";
import test from "node:test";
import { z } from "zod";
import { actionResultSchema, defineAction } from "../../actions/index.js";
import type { ActionSource, ActionSourceLog } from "../../runtime/action-source-log.js";
import { ActionRunner } from "../../session/action-runner.js";
import { waterFixture } from "../../test-support/water.js";
import { attachIdleWaterControl } from "../baseline/idle-water.js";
import { BackgroundSurvivalGate, backgroundSurvivalSetting, type BackgroundSurvival } from "./background.js";
import { ReflexDriver } from "./driver.js";

const settled = () => new Promise<void>((resolve) => setImmediate(resolve));
const botFixture = () =>
  Object.assign(new EventEmitter(), { health: 20, food: 20, game: { dimension: "overworld" } }) as unknown as Bot;

function memoryLog() {
  const entries: { source: ActionSource; event: string; fields: Record<string, unknown> }[] = [];
  const log: ActionSourceLog = { record: (source, event, fields = {}) => entries.push({ source, event, fields }) };
  return { entries, log };
}

const schema = z.object({});
const holdAction = (until: Promise<void>) =>
  defineAction({
    name: "stub",
    description: "stub",
    inputSchema: schema,
    resultSchema: actionResultSchema({}),
    formatResult: (result) => result.status,
    parse: () => ({}),
    execution: { kind: "task" },
    execute: async (_request, context) => {
      await Promise.race([until, new Promise((resolve) => context.signal?.addEventListener("abort", resolve))]);
      return { status: "succeeded" as const };
    },
  });

function reflexDriver(setting: BackgroundSurvival) {
  const bot = botFixture();
  const runner = new ActionRunner();
  const { entries, log } = memoryLog();
  const driver = new ReflexDriver(bot, runner, { background: new BackgroundSurvivalGate(setting, runner), sources: log });
  let acts = 0;
  driver.register({
    name: "hunger_reflex",
    sense: () => ({ kind: "observed", danger: true, evidence: { food: 4 } }),
    decide: () => ({ kind: "respond", response: true, name: "eat", reason: "Hungry." }),
    facts: () => ({ capability: "hunger", response: "eat", scope: "food:bread", facts: () => null, permissions: () => null }),
    act: async () => {
      acts++;
      return "ate";
    },
    failure: () => null,
    continuation: () => ({ kind: "return", reason: "ate" }),
    describe: (outcome) => outcome,
  });
  return { bot, runner, driver, entries, acts: () => acts };
}

test("the setting defaults to normal and rejects unknown values", () => {
  assert.equal(backgroundSurvivalSetting(undefined), "normal");
  assert.equal(backgroundSurvivalSetting(""), "normal");
  assert.equal(backgroundSurvivalSetting("normal"), "normal");
  assert.equal(backgroundSurvivalSetting("disabled"), "disabled");
  assert.throws(() => backgroundSurvivalSetting("off"), /normal or disabled/);
});

test("normal: a reflex takes an idle body", async () => {
  const { bot, driver, entries, acts } = reflexDriver("normal");
  bot.emit("physicsTick");
  await settled();
  assert.equal(acts(), 1);
  assert.deepEqual(entries.filter((e) => e.source === "reflex").map((e) => e.event), ["claimed", "settled"]);
  assert.equal(entries[0]!.fields.duringRequest, false);
  await driver[Symbol.asyncDispose]();
});

test("disabled: an idle body is never claimed, but an admitted request still is", async () => {
  const { bot, runner, driver, entries, acts } = reflexDriver("disabled");
  for (let tick = 0; tick < 50; tick++) bot.emit("physicsTick");
  await settled();
  assert.equal(acts(), 0);
  assert.deepEqual(entries.map((e) => e.event), ["suppressed"], "one suppression entry per stand-down");
  const decision = driver.snapshot()[0]!.decision as { kind: string; candidates: { excluded: { field: string } }[] };
  assert.equal(decision.kind, "stand_down");
  assert.equal(decision.candidates[0]!.excluded.field, "background_survival");
  assert.equal(runner.status().owner, "idle");

  let finish!: () => void;
  const pending = runner.run(holdAction(new Promise<void>((resolve) => (finish = resolve))), {});
  await settled();
  assert.equal(runner.admitted(), true);
  bot.emit("physicsTick");
  await settled();
  assert.equal(acts(), 1, "the reflex interrupts the model's own action as before");
  const claimed = entries.find((e) => e.event === "claimed")!;
  assert.equal(claimed.fields.duringRequest, true);
  assert.equal(claimed.fields.interrupted, "stub");
  finish();
  await pending;
  assert.equal(runner.admitted(), false);
  const before = acts();
  for (let tick = 0; tick < 50; tick++) bot.emit("physicsTick");
  await settled();
  assert.equal(acts(), before, "idle again: no more claims");
  await driver[Symbol.asyncDispose]();
});

test("disabled: the idle water hold is suppressed and reported once", async (t) => {
  const fixture = waterFixture(t);
  const { entries, log } = memoryLog();
  const runner = fixture.reflex.runner;
  const control = attachIdleWaterControl(fixture.bot, { active: false }, runner,
    new BackgroundSurvivalGate("disabled", runner), log);
  fixture.entity.isInWater = true;
  fixture.bot.emit("physicsTick");
  fixture.bot.emit("physicsTick");
  assert.deepEqual(fixture.controls.filter(([key]) => key === "jump"), []);
  assert.deepEqual(entries.map((e) => [e.source, e.event]), [["baseline", "suppressed"]]);
  control[Symbol.dispose]();
});
