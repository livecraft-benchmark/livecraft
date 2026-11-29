import { bindTimingBot, codeStep, timedCall, timingInstructions, untilAborted } from "../vendor/mine-ai-mcp/src/server/code-timing.js";
// LiveCraft Basic tools: rich observations with line-of-sight, local/manual controls.
// observations.ts reuses the full interface's queries and world-memory collectors.
// No full navigation runtime, survival reflexes, automatic combat or collection is started.
// Existing observe/inventory/recipe summaries remain for compatibility; prefer view_status,
// view_blocks, view_frontier, query_bot_data and view_crafting_requirements for full information.
// Actions keep local reach, line-of-sight checks, and one-action-at-a-time semantics.
// HTTP: POST/GET/DELETE /mcp; GET /health. Dependencies use mine-ai's node_modules.
import { blockVisible, entityVisible } from "./visibility.js";
import { attachFullObservations } from "./observations.js";
import http from "node:http";
import { randomUUID } from "node:crypto";
import { parseArgs } from "node:util";
import mineflayer from "mineflayer";
import pathfinderPkg from "mineflayer-pathfinder";
import toolPkg from "mineflayer-tool";
import { Vec3 } from "vec3";
import { z } from "zod";
import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { StreamableHTTPServerTransport } from "@modelcontextprotocol/sdk/server/streamableHttp.js";

const { pathfinder, Movements, goals } = pathfinderPkg as any;
const { plugin: toolPlugin } = toolPkg as any;

const { values: opt } = parseArgs({ options: {
  "minecraft-host": { type: "string", default: "127.0.0.1" }, "minecraft-port": { type: "string", default: "25565" },
  "listen-host": { type: "string", default: "127.0.0.1" }, "listen-port": { type: "string", default: "8790" },
  "data-root": { type: "string" }, "world-id": { type: "string", default: "limited-world" },
  username: { type: "string", default: "Agent" }, version: { type: "string", default: "1.21.1" },
} });

const log = (...a: unknown[]) => console.log(new Date().toISOString(), ...a);
const REACH = 4.5;             // survival block reach (from the eye)
const ENTITY_REACH = 3.5;      // survival attack reach
const SCAN_RADIUS = 16, MAX_SCAN_RADIUS = 32;
const GO_RANGE = 64;           // go_to: target within this distance
const MAX_TICKS = 400;         // longest single action (20 s), as one visual act

// ---------------------------------------------------------------- bot lifecycle (reconnects after a drop)
let bot: mineflayer.Bot | null = null;
let connected = false;
let observations: ReturnType<typeof attachFullObservations> | null = null;
// Names and schemas of the observation tools, kept across reconnects so MCP sessions can open while the bot is away.
type ObservationTool = { name: string; description: string; inputSchema: any };
let observationTools: ObservationTool[] | null = null;
let observationToolsReady: () => void;
const observationToolsKnown = new Promise<void>((resolve) => { observationToolsReady = resolve; });
let activeControl: { action: string; startedAt: string } | null = null;
function connect() {
  const b = mineflayer.createBot({ host: opt["minecraft-host"], port: Number(opt["minecraft-port"]),
    username: opt.username!, version: opt.version, auth: "offline", ...(codeStep ? { checkTimeoutInterval: 86400000 } : {}), maxCatchupTicks: 1 } as mineflayer.BotOptions);
  b.setMaxListeners(40);
  b.loadPlugin(pathfinder);
  b.loadPlugin(toolPlugin);
  b.once("spawn", () => {
    const moves = new Movements(b);
    moves.canDig = false;              // walking never breaks blocks...
    moves.allow1by1towers = false;     // ...or builds pillars
    moves.scafoldingBlocks = []; // dependency spells this with one f
    moves.allowParkour = true;
    moves.allowSprinting = true;
    (b as any).pathfinder.setMovements(moves);
    try {
      observations = attachFullObservations(b, opt["data-root"], opt["world-id"]!,
        () => ({ owner: activeControl ? "foreground" : "idle", activeAction: activeControl }));
    } catch (e) { log("observation setup failed:", e); b.quit(); return; }
    if (!observationTools) {
      observationTools = observations.actions.map((a) => ({ name: a.name, description: a.description, inputSchema: a.inputSchema }));
      observationToolsReady();
    }
    bindTimingBot(b);
    connected = true;
    log("spawned");
  });
  // The server clears status effects on death, but mineflayer keeps applying them (a levitating player would keep
  // rising after respawning): forget them on respawn.
  b.on("respawn", () => { if (b.entity) (b.entity as any).effects = {}; recordEvent(b, "respawn"); });
  b.on("death", () => recordEvent(b, "death"));
  b.on("entityHurt", (en) => { if (en === b.entity) recordEvent(b, "hurt"); });
  b.on("playerCollect", (collector, collected) => {
    if (collector === b.entity) recordEvent(b, "pickup", { item: itemText((collected as any).getDroppedItem?.()) });
  });
  let lastSample = 0;
  b.on("physicsTick", () => {
    if (Date.now() - lastSample < 200 || !b.entity) return;
    lastSample = Date.now();
    for (const en of Object.values(b.entities) as any[]) {
      if (!/^(eye_of_ender|ender_eye|arrow|spectral_arrow|fireball|small_fireball|dragon_fireball|ender_pearl)$/.test(en.name ?? "")) continue;
      if (en.isValid && entityVisible(b, en))
        recordEvent(b, "visible_projectile", { entity_id: en.id, entity: en.name, at: en.position.toArray().map(round1) });
    }
  });
  b.on("end", (reason) => { connected = false; observations?.close(); observations = null; log("disconnected:", reason); setTimeout(connect, 3000); });
  b.on("error", (e) => log("bot error:", e.message));
  b.on("kicked", (r) => log("kicked:", r));
  bot = b;
}
connect();

function need(): mineflayer.Bot {
  if (!bot || !connected || !bot.entity) throw new Error("The player is not connected yet; try again in a moment.");
  return bot;
}

// One action at a time, like one pair of hands. An aborted action (client cancel, step time limit) gives up its turn
// and stops walking; whatever it was waiting for is abandoned.
let busy: Promise<unknown> = Promise.resolve();
function exclusive<T>(fn: () => Promise<T>, signal?: AbortSignal): Promise<T> {
  const start = () => {
    const work = fn();
    if (!signal) return work;
    return untilAborted(work, signal).catch((error) => {
      if (signal.aborted && bot) { (bot as any).pathfinder?.stop(); bot.clearControlStates(); }
      throw error;
    });
  };
  const run = busy.then(start, start);
  busy = run.catch(() => undefined);
  return run;
}

// ---------------------------------------------------------------- geometry
const deg = (r: number) => (r * 180) / Math.PI;
const round1 = (x: number) => Math.round(x * 10) / 10;
function viewDir(yaw: number, pitch: number) {
  const c = Math.cos(pitch);
  return new Vec3(-Math.sin(yaw) * c, Math.sin(pitch), -Math.cos(yaw) * c);
}
function eye(b: mineflayer.Bot) { return b.entity.position.offset(0, b.entity.height * 0.9, 0); }
function compass(yaw: number) {
  const d = viewDir(yaw, 0);
  const names = ["south", "south-west", "west", "north-west", "north", "north-east", "east", "south-east"];
  return names[Math.floor(((deg(Math.atan2(-d.x, d.z)) + 360 + 22.5) % 360) / 45)];
}
const xyz = (p: Vec3) => [Math.floor(p.x), Math.floor(p.y), Math.floor(p.z)];
const FACES = [new Vec3(0, -1, 0), new Vec3(0, 1, 0), new Vec3(0, 0, -1), new Vec3(0, 0, 1), new Vec3(-1, 0, 0), new Vec3(1, 0, 0)];
const EMPTY = new Set(["air", "cave_air", "void_air"]);

/** Distance from the eye to the nearest point of an entity's box (how reach is measured in the game). */
function reachTo(b: mineflayer.Bot, en: any) {
  const e = eye(b), w = (en.width ?? 0.6) / 2, h = en.height ?? 1.8, p = en.position;
  const clamp = (v: number, lo: number, hi: number) => Math.max(lo, Math.min(hi, v));
  return new Vec3(clamp(e.x, p.x - w, p.x + w), clamp(e.y, p.y, p.y + h), clamp(e.z, p.z - w, p.z + w)).distanceTo(e);
}
// Short, non-consuming history of loaded projectiles and own events; no scoring information.
let eventId = 0;
const events: any[] = [];
function recordEvent(b: mineflayer.Bot, kind: string, data: Record<string, unknown> = {}) {
  events.push({ id: ++eventId, at_ms: Date.now(), dimension: (b.game as any)?.dimension, kind, ...data });
  if (events.length > 256) events.shift();
}
function recentEvents(after = 0) {
  const now = Date.now();
  return events.filter(e => e.id > after && now - e.at_ms <= 60000)
    .map(({ at_ms, ...e }) => ({ ...e, age_ms: now - at_ms }));
}

// ---------------------------------------------------------------- perception
function itemText(it: any) { return it ? `${it.name} x${it.count}` : "empty"; }

function status(b: mineflayer.Bot) {
  const t = (b.time as any).timeOfDay ?? 0;
  const p = b.entity.position;
  return {
    position: [round1(p.x), round1(p.y), round1(p.z)], dimension: (b.game as any).dimension,
    facing: `${compass(b.entity.yaw)}, looking ${Math.round(Math.abs(deg(b.entity.pitch)))}° ${b.entity.pitch >= 0 ? "up" : "down"}`,
    health: `${Math.round(b.health)}/20`, food: `${b.food}/20`, xp_level: b.experience.level,
    air: (b as any).oxygenLevel ?? 20, on_ground: b.entity.onGround, in_water: (b.entity as any).isInWater ?? false,
    time: t < 12300 || t > 23850 ? "day" : "night", time_of_day: t, raining: b.isRaining,
    held: itemText(b.heldItem), standing_on: b.blockAt(p.offset(0, -0.5, 0))?.name ?? "?",
  };
}

/** Optional local block summary; full loaded-chunk queries live in observations.ts. */
function surroundings(b: mineflayer.Bot, radius: number, perKind = 12, names: string[] = [], facingOnly = false) {
  const c = b.entity.position.floored();
  const groups = new Map<string, { count: number; nearest: { at: number[]; d: number }[] }>();
  const e = eye(b);
  for (let dx = -radius; dx <= radius; dx++) for (let dy = -radius; dy <= radius; dy++) for (let dz = -radius; dz <= radius; dz++) {
    const pos = c.offset(dx, dy, dz);
    const center = pos.offset(0.5, 0.5, 0.5);
    const d = center.distanceTo(e);
    if (d > radius + 0.5) continue;
    if (facingOnly && center.minus(e).normalize().dot(viewDir(b.entity.yaw, b.entity.pitch)) < 0.5) continue;
    const block = b.blockAt(pos);
    if (!block || EMPTY.has(block.name) || (names.length && !names.includes(block.name))) continue;
    if (!blockVisible(b, pos)) continue;
    const g = groups.get(block.name) ?? { count: 0, nearest: [] };
    g.count++;
    g.nearest.push({ at: [pos.x, pos.y, pos.z], d });
    g.nearest.sort((a1, a2) => a1.d - a2.d);
    if (g.nearest.length > perKind) g.nearest.pop();
    groups.set(block.name, g);
  }
  return [...groups.entries()].sort((a1, a2) => a1[1].nearest[0].d - a2[1].nearest[0].d).slice(0, 80)
    .map(([name, g]) => ({ block: name, visible: g.count, nearest: g.nearest.map((n) => `${n.at.join(" ")} (${round1(n.d)} m)`) }));
}

function loadedEntities(b: mineflayer.Bot) {
  const out = [];
  for (const en of Object.values(b.entities) as any[]) {
    if (en === b.entity || !en.position || !entityVisible(b, en)) continue;
    const dist = en.position.distanceTo(b.entity.position);

    let name = en.name ?? en.displayName ?? en.type;
    if (en.name === "item") { const it = en.getDroppedItem?.(); if (it) name = `dropped ${it.name} x${it.count}`; }
    if (en.type === "player") name = `player ${en.username ?? ""}`.trim();
    out.push({ id: en.id, entity: name, at: [round1(en.position.x), round1(en.position.y), round1(en.position.z)], distance: round1(dist) });
  }
  return out.sort((a, c) => a.distance - c.distance).slice(0, 100);
}

const text = (data: unknown) => ({ content: [{ type: "text" as const, text: typeof data === "string" ? data : JSON.stringify(data, null, 1) }] });
const fail = (message: string) => ({ ...text(message), isError: true });
async function ticks(b: mineflayer.Bot, n: number) {
  const k = Math.max(1, Math.min(MAX_TICKS, Math.round(n)));
  // mineflayer's physics tick (and waitForTicks) stops while riding a boat, minecart or mount, and its own timeout
  // then throws: whichever comes first, k ticks or k * 50 ms of real time.
  await Promise.race([b.waitForTicks(k).catch(() => undefined), new Promise((r) => setTimeout(r, k * 50 + 250))]);
}

function blockInReach(b: mineflayer.Bot, x: number, y: number, z: number) {
  const pos = new Vec3(Math.floor(x), Math.floor(y), Math.floor(z));
  const block = b.blockAt(pos);
  if (!block) throw new Error(`Block ${pos.x} ${pos.y} ${pos.z} is not loaded.`);
  const d = pos.offset(0.5, 0.5, 0.5).distanceTo(eye(b));
  if (d > REACH + 0.5) throw new Error(`Target at ${pos.x} ${pos.y} ${pos.z} is ${round1(d)} m away; reach is ${REACH} m. Use go_to first.`);
  if (!blockVisible(b, pos)) throw new Error("Target is occluded; move to a clear line of sight first.");
  return block;
}
function carried(b: mineflayer.Bot, name: string) {
  const it = b.inventory.items().find((i) => i.name === name);
  if (!it) throw new Error(`You do not carry ${name}.`);
  return it;
}
function nearbyBlock(b: mineflayer.Bot, name: RegExp) {
  return b.findBlock({ matching: (bl: any) => name.test(bl.name), maxDistance: REACH + 1,
                       useExtraInfo: (bl: any) => bl.position.offset(0.5, 0.5, 0.5).distanceTo(eye(b)) <= REACH + 0.5 }) as any;
}

// ---------------------------------------------------------------- tools
async function createServer() {
  const server = new McpServer({ name: "minecraft-limited", version: "5.0.0" }, { instructions: timingInstructions });
  const tool = (name: string, description: string, shape: z.ZodRawShape, fn: (a: any, signal?: AbortSignal) => Promise<unknown>) =>
    server.registerTool(name, { description, inputSchema: shape }, async (args: any, extra: any) => {
      try { return text(await timedCall(!["observe", "inventory", "recipe"].includes(name), (signal) => fn(args, signal), extra?.signal)); } catch (e) { return fail(e instanceof Error ? e.message : String(e)); }
    });
  const act = (fn: (b: mineflayer.Bot, a: any) => Promise<unknown>) => (a: any, signal?: AbortSignal) => exclusive(async () => {
    activeControl = { action: "limited_control", startedAt: new Date().toISOString() };
    try { return await fn(need(), a); } finally { activeControl = null; }
  }, signal);
  const xyzShape = { x: z.number(), y: z.number(), z: z.number() };

  // Same implementations and input fields as full. No full action runner or survival automation is loaded.
  if (!observationTools) {
    // Only before the first spawn; after that the catalogue survives reconnects.
    await Promise.race([observationToolsKnown, new Promise((r) => setTimeout(r, 120_000))]);
    if (!observationTools) throw new Error("Observation service is not ready.");
  }
  for (const action of observationTools) {
    server.registerTool(action.name, {
      description: (action.name === "view_blocks" ? "Find unobstructed blocks across loaded chunks, or query box/cells. Occluded and unloaded cells are unobserved (shape unknown); above/below also require visibility. found counts only listed visible hits, not all loaded matches. search_complete=false means more candidates may remain; do not infer absence. Same input fields as C-full."
        : action.name === "view_status" ? "Observe own status, inventory and equipment, and ONLY unobstructed entities: players, mobs, drops, dragon, crystals and breath clouds. No extra distance cap; blocked entities are omitted before grouping/counting. Crystal cage information may be unknown when obstructed."
        : action.description) + " This is C-limited: movement, mining and combat remain manual; no full automation tools are available.",
      inputSchema: action.inputSchema.extend({ rationale: z.string().optional() }),
    }, async ({ rationale, ...args }: any, extra: any) => {
      try {
        need();
        return text(await timedCall(false, (signal) => {
          if (!observations) throw new Error("The player is not connected yet; try again in a moment.");
          return observations.call(action.name, args, signal ?? extra.signal);
        }, extra.signal));
      }
      catch (e) { return fail(e instanceof Error ? e.message : String(e)); }
    });
  }

  tool("observe", `Compatibility summary: own status, unobstructed entities without an extra range cap, situation (same as view_status), and nearby block coordinates. Prefer view_status for inventory, durability and End-fight details; view_blocks for find unobstructed blocks across loaded chunks (buried ore is hidden), box grids and exact cells. radius/per_kind/block_names/facing_only affect only this convenience block summary, not view_blocks or situation. recent_events retains projectile positions sampled only while unobstructed and own events. ${timingInstructions}`,
    { radius: z.number().int().min(2).max(MAX_SCAN_RADIUS).default(SCAN_RADIUS),
      per_kind: z.number().int().min(1).max(64).default(12),
      block_names: z.array(z.string()).max(16).default([]), facing_only: z.boolean().default(false),
      after_event: z.number().int().min(0).default(0) },
    async (a) => { const b = need(); return { status: status(b),
      situation: (await observations!.call("view_status", {} ) as any).situation,
      blocks: surroundings(b, a.radius, a.per_kind, a.block_names, a.facing_only),
      entities: loadedEntities(b), recent_events: recentEvents(a.after_event), latest_event_id: eventId }; });

  tool("inventory", "Every carried stack by slot (hotbar 36-44, main 9-35, armor 5-8, offhand 45), the held item and armor. Takes no game time.",
    {}, async () => {
      const b = need();
      const slots: Record<string, string> = {};
      b.inventory.slots.forEach((it, i) => { if (it) slots[i] = itemText(it); });
      return { slots, held: itemText(b.heldItem), empty_slots: b.inventory.emptySlotCount() };
    });

  tool("recipe", "Recipe book: the recipes that make `item`, with their ingredients, how many items one craft gives, and whether a crafting table is needed. Takes no game time.",
    { item: z.string() }, async (a) => {
      const b = need();
      const item = b.registry.itemsByName[a.item];
      if (!item) return `Unknown item ${a.item}.`;
      const recipes = b.recipesAll(item.id, null, true).slice(0, 4);
      if (!recipes.length) return `${a.item} has no crafting recipe (it may come from smelting, mining or mobs).`;
      return recipes.map((r: any) => {
        const ing: Record<string, number> = {};
        for (const d of r.delta) if (d.count < 0) { const n = b.registry.items[d.id]?.name ?? d.id; ing[n] = (ing[n] ?? 0) - d.count; }
        return { ingredients: ing, makes: r.result.count, needs_crafting_table: r.requiresTable };
      });
    });

  tool("go_to", `Walk to within \`range\` blocks of a point at most ${GO_RANGE} blocks away, finding a route over the terrain you are on (jumping up single blocks, dropping down short heights, swimming). It never breaks or places blocks: if the way is blocked, mine or build it yourself. Stops after ${MAX_TICKS} ticks. Also the way to pick up dropped items: walk onto them.`,
    { ...xyzShape, range: z.number().min(0).max(8).default(1) },
    act(async (b, a) => {
      const start = b.entity.position.clone();
      const target = new Vec3(a.x, a.y, a.z);
      if (target.distanceTo(start) > GO_RANGE) return `That point is ${round1(target.distanceTo(start))} blocks away; go_to reaches at most ${GO_RANGE}. Walk part of the way first.`;
      const pf = (b as any).pathfinder;
      const goal = new goals.GoalNear(a.x, a.y, a.z, a.range);
      let outcome = "path ended before reaching target";
      let timer: ReturnType<typeof setTimeout> | undefined;
      try {
        outcome = await Promise.race([
          pf.goto(goal).then(() => "path ended before reaching target",
            (e: Error) => `stopped: ${e.message}`),
          new Promise<string>(resolve => { timer = setTimeout(() => {
            resolve("action_timeout: this walk stopped after 20 seconds; the episode continues");
          }, MAX_TICKS * 50); }),
        ]);
      } finally {
        if (timer) clearTimeout(timer);
        pf.setGoal(null);
        b.clearControlStates();
      }
      await ticks(b, 1);
      const reached = goal.isEnd(b.entity.position.floored());
      return { outcome: reached ? "arrived" : outcome, reached,
        remaining_distance: round1(b.entity.position.distanceTo(target)),
        moved: round1(b.entity.position.distanceTo(start)), status: status(b) };
    }));

  tool("move", "Hold movement keys for a number of game ticks (20 ticks = 1 s): forward/back/left/right relative to where you face, jump, sprint, sneak. For precise steps, jumps and parkour.",
    { forward: z.boolean().default(false), back: z.boolean().default(false), left: z.boolean().default(false), right: z.boolean().default(false),
      jump: z.boolean().default(false), sprint: z.boolean().default(false), sneak: z.boolean().default(false),
      ticks: z.number().int().min(1).max(MAX_TICKS).default(20) },
    act(async (b, a) => {
      const start = b.entity.position.clone();
      for (const k of ["forward", "back", "left", "right", "jump", "sprint", "sneak"] as const) b.setControlState(k, Boolean(a[k]));
      try { await ticks(b, a.ticks); } finally { b.clearControlStates(); }
      await ticks(b, 1);
      return { moved: round1(b.entity.position.distanceTo(start)), status: status(b) };
    }));

  tool("look_at", "Turn to look at a point (e.g. a block centre: x+0.5, y+0.5, z+0.5). Instant.",
    xyzShape, act(async (b, a) => { await b.lookAt(new Vec3(a.x, a.y, a.z), true); await ticks(b, 1); return status(b); }));

  tool("mine_block", "Break one block within reach (4.5 m) that you can see, holding the best carried tool for it (equipped automatically). Takes as long as in the game; a wrong tool is slower and may drop nothing. Drops stay on the ground: go_to them to pick them up.",
    xyzShape, act(async (b, a) => {
      const block = blockInReach(b, a.x, a.y, a.z);
      if (EMPTY.has(block.name)) return "That cell is empty.";
      if (!blockVisible(b, block.position)) return `${block.name} at ${a.x} ${a.y} ${a.z} is hidden behind other blocks; clear the way first.`;
      await (b as any).tool.equipForBlock(block, {}).catch(() => undefined);
      let broken = false;
      const dig = b.dig(block, true).then(() => { broken = true; }, () => undefined);
      await Promise.race([dig, ticks(b, MAX_TICKS)]);
      if (!broken) b.stopDigging();
      await ticks(b, 2);
      return { block: block.name, broken, with: itemText(b.heldItem) };
    }));

  tool("place_block", "Place a carried block into an empty cell within reach, against a neighbouring solid block (as with right-click). `against` picks that neighbour (e.g. the wall a lever or button goes on; in adventure mode some items only attach to particular blocks); otherwise the first solid neighbour is used, the one below first. Fails if the cell is occupied, has nothing to attach to, or you stand in it.",
    { item: z.string(), ...xyzShape, against: z.object(xyzShape).optional() }, act(async (b, a) => {
      const pos = new Vec3(Math.floor(a.x), Math.floor(a.y), Math.floor(a.z));
      const cell = blockInReach(b, pos.x, pos.y, pos.z);
      if (!EMPTY.has(cell.name) && cell.boundingBox !== "empty") return `${pos.x} ${pos.y} ${pos.z} is occupied by ${cell.name}.`;
      await b.equip(carried(b, a.item), "hand");
      const faces = a.against
        ? FACES.filter((f) => pos.plus(f).equals(new Vec3(Math.floor(a.against.x), Math.floor(a.against.y), Math.floor(a.against.z))))
        : FACES;
      if (a.against && !faces.length) return "`against` must be a block next to the cell (sharing a face).";
      for (const f of faces) {
        const ref = b.blockAt(pos.plus(f));
        if (ref && ref.boundingBox === "block" && !EMPTY.has(ref.name)) {
          await b.placeBlock(ref, f.scaled(-1));
          await ticks(b, 1);
          return { placed: a.item, at: [pos.x, pos.y, pos.z], against: ref.name };
        }
      }
      return "Nothing solid next to that cell to place against.";
    }));

  tool("attack", `Hit an entity (by id from observe) within ${ENTITY_REACH} m that you can see, \`hits\` times, waiting for the attack to recharge between hits (about 0.6 s). Uses the held item: equip a weapon first.`,
    { entity_id: z.number().int(), hits: z.number().int().min(1).max(10).default(1) },
    act(async (b, a) => {
      let done = 0;
      for (; done < a.hits; done++) {
        const en: any = b.entities[a.entity_id];
        if (!en || !en.isValid) return { hits: done, target: "gone (dead or out of view)" };
        const dist = reachTo(b, en);
        if (dist > ENTITY_REACH) return { hits: done, target: `${en.name} is ${round1(dist)} m out of reach (${ENTITY_REACH} m); get closer` };
        if (!entityVisible(b, en)) return { hits: done, target: `${en.name} is behind blocks` };
        await b.lookAt(en.position.offset(0, (en.height ?? 1) * 0.8, 0), true);
        b.attack(en);
        await ticks(b, 12);
      }
      const en: any = b.entities[a.entity_id];
      return { hits: done, target: en?.isValid ? `${en.name} still there` : "gone", health: `${Math.round(b.health)}/20` };
    }));

  tool("use_block", "Right-click a block within reach that you can see: open or toggle doors, trapdoors, gates, buttons, levers; sleep in a bed (at night); use a crafting table, anvil and so on. Chests and furnaces have their own tools.",
    xyzShape, act(async (b, a) => {
      const block = blockInReach(b, a.x, a.y, a.z);
      if (!blockVisible(b, block.position)) return `${block.name} is hidden behind other blocks.`;
      if (/_bed$/.test(block.name)) { await b.sleep(block); return "sleeping"; }
      await b.activateBlock(block);
      await ticks(b, 2);
      const after = b.blockAt(block.position);
      if (b.currentWindow) b.closeWindow(b.currentWindow);
      return { used: block.name, now: after?.name, state: after?.getProperties?.() };
    }));

  tool("use_entity", `Right-click an entity (by id from observe) within ${ENTITY_REACH} m that you can see: get into a boat or minecart, ride a horse, sit on a seat, trade with a villager, shear a sheep or milk a cow (with the tool in hand), and so on. \`dismount\` gets out of what you ride.`,
    { entity_id: z.number().int().optional(), dismount: z.boolean().default(false) },
    act(async (b, a) => {
      if (a.dismount) { b.dismount(); await ticks(b, 2); return { riding: ((b as any).vehicle ?? (b.entity as any).vehicle) ? "still riding" : "nothing" }; }
      const en: any = b.entities[a.entity_id];
      if (!en || !en.isValid) return "No such entity in view.";
      const dist = reachTo(b, en);
      if (dist > ENTITY_REACH) return `${en.name} is ${round1(dist)} m out of reach (${ENTITY_REACH} m); get closer.`;
      if (!entityVisible(b, en)) return `${en.name} is behind blocks.`;
      await b.lookAt(en.position.offset(0, (en.height ?? 1) * 0.6, 0), true);
      await b.activateEntity(en);
      await ticks(b, 3);
      const vehicle: any = ((b as any).vehicle ?? (b.entity as any).vehicle);
      return { used_on: en.name, riding: vehicle ? (vehicle.name ?? "something") : "nothing", window: b.currentWindow ? (b.currentWindow as any).type : null };
    }));

  tool("use_item", "Use the held item (or `item`, equipped first) by holding right-click for `ticks`: eat or drink (32 ticks), draw and release a bow, raise a shield, throw an ender pearl or snowball, fill/empty a bucket where you look.",
    { item: z.string().optional(), ticks: z.number().int().min(1).max(MAX_TICKS).default(32) },
    act(async (b, a) => {
      if (a.item) await b.equip(carried(b, a.item), "hand");
      if (!b.heldItem) return "Nothing in hand.";
      const name = b.heldItem.name;
      const beforeEvent = eventId;
      b.activateItem();
      await ticks(b, a.ticks);
      b.deactivateItem();
      await ticks(b, 1);
      return { used: name, food: `${b.food}/20`, health: `${Math.round(b.health)}/20`, held: itemText(b.heldItem), recent_events: recentEvents(beforeEvent), latest_event_id: eventId };
    }));

  tool("equip", "Equip a carried item: in hand, off-hand, or as armour (head, torso, legs, feet).",
    { item: z.string(), slot: z.enum(["hand", "off-hand", "head", "torso", "legs", "feet"]).default("hand") },
    act(async (b, a) => { await b.equip(carried(b, a.item), a.slot); return { held: itemText(b.heldItem) }; }));

  tool("drop", "Drop `count` of a carried item on the ground in front of you.",
    { item: z.string(), count: z.number().int().min(1).max(2304).default(1) },
    act(async (b, a) => { const it = carried(b, a.item); await b.toss(it.type, null, a.count); return { dropped: `${a.item} x${a.count}` }; }));

  tool("craft", "Craft `item` with one recipe step, `count` times (as with the recipe book), from carried materials. 3x3 recipes use a crafting table within reach automatically; 2x2 recipes work anywhere. Craft intermediate items (planks, sticks, ...) first; use recipe to see ingredients.",
    { item: z.string(), count: z.number().int().min(1).max(64).default(1) },
    act(async (b, a) => {
      const item = b.registry.itemsByName[a.item];
      if (!item) return `Unknown item ${a.item}.`;
      const table = nearbyBlock(b, /^crafting_table$/);
      const recipes = b.recipesFor(item.id, null, 1, table ?? null);
      if (!recipes.length) {
        const all = b.recipesAll(item.id, null, true);
        if (!all.length) return `${a.item} has no crafting recipe.`;
        if (!b.recipesAll(item.id, null, null).length && !table) return `${a.item} needs a crafting table within reach.`;
        const need: Record<string, number> = {};
        for (const d of (all[0] as any).delta) if (d.count < 0) { const n = b.registry.items[d.id]?.name ?? d.id; need[n] = (need[n] ?? 0) - d.count; }
        return `Not enough materials for ${a.item} (carried/needed per craft, one recipe option): ` +
          Object.entries(need).map(([n, c]) => `${n} ${b.inventory.count(b.registry.itemsByName[n]?.id, null)}/${c}`).join(", ");
      }
      const before = b.inventory.count(item.id, null);
      await b.craft(recipes[0], a.count, table ?? undefined);
      await ticks(b, 1);
      return { crafted: a.item, gained: b.inventory.count(item.id, null) - before, now_carrying: b.inventory.count(item.id, null) };
    }));

  const stack = z.object({ item: z.string(), count: z.number().int().min(1).max(2304) });
  tool("chest", "Open a chest, barrel or similar container within reach, optionally deposit and withdraw items, and list its contents. Closes it afterwards.",
    { ...xyzShape, deposit: z.array(stack).default([]), withdraw: z.array(stack).default([]) },
    act(async (b, a) => {
      const block = blockInReach(b, a.x, a.y, a.z);
      const c: any = await b.openContainer(block);
      const log: string[] = [];
      try {
        for (const s of a.deposit) { const id = b.registry.itemsByName[s.item]?.id; await c.deposit(id, null, s.count).then(() => log.push(`deposited ${s.item} x${s.count}`), (e: Error) => log.push(`deposit ${s.item}: ${e.message}`)); }
        for (const s of a.withdraw) { const id = b.registry.itemsByName[s.item]?.id; await c.withdraw(id, null, s.count).then(() => log.push(`withdrew ${s.item} x${s.count}`), (e: Error) => log.push(`withdraw ${s.item}: ${e.message}`)); }
        observations!.rememberContainer(block, c);
        return { container: block.name, actions: log, contents: c.containerItems().map(itemText) };
      } finally { c.close(); }
    }));

  tool("furnace", "Use a furnace, smoker or blast furnace within reach: optionally put in items to smelt and fuel, take out what is done (or take back what is in the input / fuel slot), and see its state. Smelting takes 10 s per item (5 s in smokers and blast furnaces) and continues while you do other things.",
    { ...xyzShape, input: stack.optional(), fuel: stack.optional(), take_output: z.boolean().default(true),
      take_input: z.boolean().default(false), take_fuel: z.boolean().default(false) },
    act(async (b, a) => {
      const block = blockInReach(b, a.x, a.y, a.z);
      const f: any = await b.openFurnace(block);
      const log: string[] = [];
      try {
        if (a.input) { await f.putInput(b.registry.itemsByName[a.input.item]?.id, null, a.input.count); log.push(`input ${a.input.item} x${a.input.count}`); }
        if (a.fuel) { await f.putFuel(b.registry.itemsByName[a.fuel.item]?.id, null, a.fuel.count); log.push(`fuel ${a.fuel.item} x${a.fuel.count}`); }
        if (a.take_output && f.outputItem()) { const o = f.outputItem(); await f.takeOutput(); log.push(`took ${itemText(o)}`); }
        if (a.take_input && f.inputItem()) { const o = f.inputItem(); await f.takeInput(); log.push(`took back ${itemText(o)}`); }
        if (a.take_fuel && f.fuelItem()) { const o = f.fuelItem(); await f.takeFuel(); log.push(`took back ${itemText(o)}`); }
        await ticks(b, 1);
        observations!.rememberContainer(block, f);
        return { actions: log, input: itemText(f.inputItem()), fuel: itemText(f.fuelItem()), output: itemText(f.outputItem()),
                 progress: round1(f.progress ?? 0) };
      } finally { f.close(); }
    }));

  tool("wait", "Do nothing for a number of game ticks (20 = 1 s).",
    { ticks: z.number().int().min(1).max(MAX_TICKS) }, act(async (b, a) => { await ticks(b, a.ticks); return status(b); }));
  return server;
}

// ---------------------------------------------------------------- HTTP (MCP streamable HTTP + /health)
const sessions = new Map<string, StreamableHTTPServerTransport>();
const httpServer = http.createServer(async (req, res) => {
  try {
    if (req.url === "/health") {
      res.writeHead(connected ? 200 : 503, { "content-type": "application/json" });
      res.end(JSON.stringify({ ok: connected, minecraft: { connected } }));
      return;
    }
    if (!req.url?.startsWith("/mcp")) { res.writeHead(404).end(); return; }
    let body: unknown;
    if (req.method === "POST") {
      const chunks: Buffer[] = [];
      for await (const c of req) chunks.push(c as Buffer);
      body = JSON.parse(Buffer.concat(chunks).toString() || "null");
    }
    const sid = req.headers["mcp-session-id"] as string | undefined;
    let transport = sid ? sessions.get(sid) : undefined;
    if (!transport) {
      if (req.method !== "POST" || sid) { res.writeHead(400).end(JSON.stringify({ error: "unknown session" })); return; }
      transport = new StreamableHTTPServerTransport({ sessionIdGenerator: () => randomUUID(),
        onsessioninitialized: (id) => { sessions.set(id, transport!); log("session", id); } });
      transport.onclose = () => { if (transport!.sessionId) sessions.delete(transport!.sessionId); };
      await (await createServer()).connect(transport);
    }
    await transport.handleRequest(req, res, body);
  } catch (e) {
    log("request failed:", e instanceof Error ? e.stack : e);
    if (!res.headersSent) res.writeHead(500).end();
  }
});
httpServer.listen(Number(opt["listen-port"]), opt["listen-host"], () => log(`listening on ${opt["listen-host"]}:${opt["listen-port"]}`));
