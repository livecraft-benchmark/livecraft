import { scanLoadedBlocks } from "../vendor/mine-ai-mcp/src/world/loaded-block-scan.js";
import type { Bot } from "mineflayer";
import { Vec3 } from "vec3";
import { isLiquid } from "../vendor/mine-ai-mcp/src/world/index.js";
import { blockMatchesSelector } from "../vendor/mine-ai-mcp/src/actions/collect-block/collection-facts.js";
import { parseViewBlocksRequest } from "../vendor/mine-ai-mcp/src/actions/view-blocks/contract.js";
import { blockVisible } from "./visibility.js";

export async function visibleBlocks(bot: Bot, args: unknown, signal?: AbortSignal) {
  const request = parseViewBlocksRequest(args), feet = bot.entity.position.floored();
  const cell = (p: Vec3): any => {
    const base = { x: p.x, y: p.y, z: p.z };
    const block = bot.blockAt(p);
    if (!block || !blockVisible(bot, p)) return { ...base, name: "unobserved", shape: "unknown" };
    const properties = block.getProperties() as any;
    return { ...base, name: block.name,
      shape: isLiquid(block) ? "liquid" : block.boundingBox === "block" ? "solid" : "open",
      ...(isLiquid(block) && properties.level !== undefined ? { level: Number(properties.level) } : {}),
      ...([true, "true"].includes(properties.waterlogged) ? { waterlogged: true } : {}) };
  };
  const report: any = { dimension: bot.game.dimension, feet: { x: feet.x, y: feet.y, z: feet.z },
    loadedChunks: bot.world.getColumns().length, find: null, box: null,
    cells: request.cells.map(p => cell(new Vec3(p.x, p.y, p.z))) };
  if (request.box) {
    const b = request.box, layers = [];
    for (let y=b.y+b.halfHeight; y>=b.y-b.halfHeight; y--) {
      const rows = [];
      for (let z=b.z-b.halfWidth; z<=b.z+b.halfWidth; z++) {
        const blocks = [];
        for (let x=b.x-b.halfWidth; x<=b.x+b.halfWidth; x++) blocks.push(cell(new Vec3(x,y,z)).name);
        rows.push({ z, blocks });
      }
      layers.push({ y, rows });
    }
    report.box = { center: { x:b.x, y:b.y, z:b.z }, halfWidth:b.halfWidth, halfHeight:b.halfHeight, layers };
  }
  if (request.find) {
    report.find = [];
    for (const name of request.find.blockNames) {
      const stateIds = new Set<number>();
      for (const block of Object.values(bot.registry.blocksByName)) {
        if (blockMatchesSelector(block.name, name))
          for (let id=block.minStateId; id<=block.maxStateId; id++) stateIds.add(id);
      }
      if (!stateIds.size) return { status:"failed", error:`Unknown block ${name}`, blocks:report };
      const { positions } = await scanLoadedBlocks(bot, {center:feet, stateIds, limit:10001}, signal);
      const listed = []; let checked = 0;
      // Bound work for ubiquitous materials; do not expose the hidden candidate count.
      for (const pos of positions) {
        signal?.throwIfAborted();
        if (checked >= 10000 || listed.length >= request.find.limit) break;
        if (++checked % 64 === 0) await new Promise(resolve => setTimeout(resolve, 0));
        if (!blockVisible(bot, pos)) continue;
        listed.push({...cell(pos), distance:Math.round(pos.distanceTo(feet)*10)/10,
          above:cell(pos.offset(0,1,0)).name, below:cell(pos.offset(0,-1,0)).name});
      }
      report.find.push({name, found:listed.length, listed,
        search_complete:checked===positions.length});
    }
  }
  return {status:"succeeded", blocks:report};
}
