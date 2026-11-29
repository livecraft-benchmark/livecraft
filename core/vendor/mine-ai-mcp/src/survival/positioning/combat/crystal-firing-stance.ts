import type { Bot } from "mineflayer";
import { Vec3 } from "vec3";

/**
 * Firing stances for a bow shot at an End crystal, found without holding the
 * event loop.
 *
 * Every candidate is a standing cell on a full-collision floor block whose
 * distance to the crystal lies in `[minDistance, maxDistance)`. Testing one
 * (an arrow trajectory plus ray casts, breath and gaze checks) is expensive,
 * and a caged crystal has no clear stance at all, so the search must be able
 * to examine the whole firing area. It therefore runs in short slices,
 * yielding between them so the runtime heartbeat keeps beating, and stops at a
 * compute budget. `complete` is false only when that budget ran out first; a
 * complete empty search proves that no loaded stance has a clear shot.
 */
export interface FiringStanceSearch {
  /** Feet cells, nearest to `from` first. */
  readonly stances: readonly Vec3[];
  readonly complete: boolean;
  readonly candidates: number;
  readonly examined: number;
  readonly computeMs: number;
}

export interface FiringStanceRequest {
  readonly from: Vec3;
  readonly target: Vec3;
  readonly minDistance: number;
  readonly maxDistance: number;
  readonly limit: number;
  /** Exact test for one feet cell (standing geometry and a clear shot). */
  readonly usable: (feet: Vec3) => boolean;
  readonly signal?: AbortSignal;
  /** Synchronous work between yields. */
  readonly sliceMs?: number;
  /** Total synchronous work before the search reports itself incomplete. */
  readonly budgetMs?: number;
}

const DEFAULT_SLICE_MS = 12;
const DEFAULT_BUDGET_MS = 4_000;

/** prismarine-world's public type omits the 1.18+ column height fields its runtime columns carry. */
interface LoadedColumn {
  readonly minY?: number;
  readonly worldHeight?: number;
  getBlockStateId(position: Vec3): number;
}

const yieldToEventLoop = () => new Promise<void>((resolve) => setImmediate(resolve));

export async function searchFiringStances(bot: Bot, request: FiringStanceRequest): Promise<FiringStanceSearch> {
  const sliceMs = request.sliceMs ?? DEFAULT_SLICE_MS;
  const budgetMs = request.budgetMs ?? DEFAULT_BUDGET_MS;
  let computeMs = 0;
  let sliceStart = performance.now();
  const pause = async () => {
    const now = performance.now();
    if (now - sliceStart < sliceMs) return;
    computeMs += now - sliceStart;
    await yieldToEventLoop();
    request.signal?.throwIfAborted();
    sliceStart = performance.now();
  };
  const spent = () => computeMs + (performance.now() - sliceStart);

  // Collect floor/feet pairs from packed state IDs: a full-collision floor
  // under a cell that is not itself a full block. The exact standing test
  // (head room, safe support) belongs to `usable`.
  const fullBlock = (stateId: number) => bot.registry.blocksByStateId[stateId]?.boundingBox === "block";
  const target = request.target;
  const minSquared = request.minDistance ** 2;
  const maxSquared = request.maxDistance ** 2;
  const reach = Math.ceil(request.maxDistance);
  const local = new Vec3(0, 0, 0);
  const candidates: { feet: Vec3; distanceSquared: number }[] = [];
  request.signal?.throwIfAborted();
  for (let x = Math.floor(target.x) - reach; x <= Math.floor(target.x) + reach; x++) {
    for (let z = Math.floor(target.z) - reach; z <= Math.floor(target.z) + reach; z++) {
      // Distances use the stance's horizontal centre, as the shot does.
      const dx = x + 0.5 - target.x, dz = z + 0.5 - target.z;
      const horizontalSquared = dx * dx + dz * dz;
      if (horizontalSquared >= maxSquared) continue;
      const column = bot.world.getColumn(Math.floor(x / 16), Math.floor(z / 16)) as unknown as LoadedColumn | null;
      if (!column) continue;
      local.x = x - Math.floor(x / 16) * 16;
      local.z = z - Math.floor(z / 16) * 16;
      const minY = column.minY ?? 0;
      const lowY = Math.max(minY + 1, Math.ceil(target.y - request.maxDistance));
      const highY = Math.min(minY + (column.worldHeight ?? 256) - 2, Math.floor(target.y + request.maxDistance));
      local.y = lowY - 1;
      let floorSolid = fullBlock(column.getBlockStateId(local));
      for (let y = lowY; y <= highY; y++) {
        local.y = y;
        const solid = fullBlock(column.getBlockStateId(local));
        if (floorSolid && !solid) {
          const dy = y - target.y;
          const squared = horizontalSquared + dy * dy;
          if (squared >= minSquared && squared < maxSquared) {
            const feet = new Vec3(x, y, z);
            candidates.push({ feet, distanceSquared: feet.offset(0.5, 0, 0.5).distanceSquared(request.from) });
          }
        }
        floorSolid = solid;
      }
      await pause();
    }
  }
  candidates.sort((left, right) => left.distanceSquared - right.distanceSquared);

  const stances: Vec3[] = [];
  let examined = 0;
  for (const { feet } of candidates) {
    if (stances.length >= request.limit) break;
    if (spent() >= budgetMs)
      return { stances, complete: false, candidates: candidates.length, examined, computeMs: spent() };
    examined++;
    if (request.usable(feet)) stances.push(feet);
    await pause();
  }
  return {
    stances,
    complete: stances.length >= request.limit || examined === candidates.length,
    candidates: candidates.length,
    examined,
    computeMs: spent(),
  };
}

/** Iron bars in the native cage volume around a crystal, as the status view reports a cage. */
export function crystalCaged(bot: Bot, crystal: Vec3): boolean {
  const center = crystal.floored();
  for (let x = -2; x <= 2; x++)
    for (let z = -2; z <= 2; z++)
      for (let y = -1; y <= 2; y++) if (bot.blockAt(center.offset(x, y, z))?.name === "iron_bars") return true;
  return false;
}
