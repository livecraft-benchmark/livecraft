import { visibleBot } from "./visibility.js";
import { visibleBlocks } from "./visible-blocks.js";
// Reuse mine-ai-mcp's observation implementations without starting its navigation,
// combat controllers, survival reflexes, or any automatic world actions.
import type { Bot } from "mineflayer";
import { SqlBotData, installMinecraftKnowledge, installActionQueryCatalog,
  snapshotBotStatus, updateBotStatus, recordContainerObservation } from "../vendor/mine-ai-mcp/src/bot-data/index.js";
import { actionSqlQueries } from "../vendor/mine-ai-mcp/src/actions/sql-action.js";
import { createViewBlocksAction } from "../vendor/mine-ai-mcp/src/actions/view-blocks/index.js";
import { createViewStatusAction } from "../vendor/mine-ai-mcp/src/actions/view-status/index.js";
import { createViewFrontierAction } from "../vendor/mine-ai-mcp/src/actions/view-frontier/index.js";
import { createQueryBotDataAction } from "../vendor/mine-ai-mcp/src/actions/query-bot-data/index.js";
import { createReadRecentEventsAction } from "../vendor/mine-ai-mcp/src/actions/read-recent-events/index.js";
import { createViewCraftingRequirementsAction } from "../vendor/mine-ai-mcp/src/actions/view-crafting-requirements/index.js";
import { createNoteSaveAction } from "../vendor/mine-ai-mcp/src/actions/note-save/index.js";
import { createNoteReadAction } from "../vendor/mine-ai-mcp/src/actions/note-read/index.js";
import { attachSessionFrontier } from "../vendor/mine-ai-mcp/src/runtime/frontier.js";
import { observeBotStatus } from "../vendor/mine-ai-mcp/src/runtime/bot-status.js";
import { observePlayerEvents } from "../vendor/mine-ai-mcp/src/runtime/player-events.js";
import { observeEquipmentEvents } from "../vendor/mine-ai-mcp/src/runtime/equipment-events.js";
import { setNavigationPolicyProvider } from "../vendor/mine-ai-mcp/src/survival/state/navigation-policy.js";

export function attachFullObservations(bot: Bot, root: string | undefined, worldId: string,
  activity: () => { owner: "idle" | "foreground"; activeAction: { action: string; startedAt: string } | null }) {
  const data = SqlBotData.create({ storage: root ? { kind: "persistent", root } : { kind: "temporary" },
    identity: { worldId, scope: { kind: "bot", botId: bot.username } } });
  const resources = new DisposableStack();
  resources.use(data);
  try {
    // Status must describe this setting's actual controls, not advertise full's reflexes.
    setNavigationPolicyProvider(bot, () => ({ scaffold_blocks: [], bucket_fall_save: false,
      bucket_drops: false, hostile_avoidance_multiplier: 1 }));
    installMinecraftKnowledge(data, bot.registry);
    // Full's palette memory would bypass line-of-sight through SQL/material maps.
    // Keep chunk/biome/frontier memory, but do not store unseen palette materials.
    data.transaction(db => {
      db.exec("DELETE FROM frontier_chunk_materials");
      db.exec("CREATE TRIGGER IF NOT EXISTS limited_visible_materials BEFORE INSERT ON frontier_chunk_materials BEGIN SELECT RAISE(IGNORE); END");
    });
    const frontier = resources.use(attachSessionFrontier(bot, data));
    resources.defer(observeBotStatus(bot, data));
    resources.defer(observeEquipmentEvents(bot, data));
    resources.defer(observePlayerEvents(bot, data, () => {
      (bot as any).pathfinder.setGoal(null); bot.clearControlStates();
    }));
    const actions = [createViewBlocksAction(bot), createViewStatusAction(bot, data, activity),
      createViewFrontierAction(data, () => snapshotBotStatus(bot)),
      createQueryBotDataAction(data, () => updateBotStatus(data, snapshotBotStatus(bot))),
      createReadRecentEventsAction(data, bot.username), createViewCraftingRequirementsAction(bot),
      createNoteReadAction(data, bot.username), createNoteSaveAction(bot, data)];
    installActionQueryCatalog(data, actionSqlQueries(actions));
    const byName = new Map(actions.map(a => [a.name, a]));
    return {
      actions,
      async call(name: string, args: unknown, signal?: AbortSignal) {
        const action = byName.get(name);
        if (!action) throw new Error(`Unknown observation ${name}`);
        if (name === "view_blocks") return visibleBlocks(bot, args, signal);
        if (name === "view_status") {
          const observed = visibleBot(bot);
          setNavigationPolicyProvider(observed, () => ({ scaffold_blocks: [], bucket_fall_save: false,
            bucket_drops: false, hostile_avoidance_multiplier: 1 }));
          const statusAction = createViewStatusAction(observed, data, activity);
          return statusAction.resultSchema.parse(await statusAction.execute(statusAction.parse(args), { signal }));
        }
        if (name === "view_frontier") await frontier.idle();
        const result = await action.execute(action.parse(args) as never, { signal });
        return action.resultSchema.parse(result);
      },
      rememberContainer(block: any, window: any) {
        const size = window.inventoryStart;
        recordContainerObservation(data, { dimension: bot.game.dimension,
          x: block.position.x, y: block.position.y, z: block.position.z, blockName: block.name,
          slotCount: size, contents: window.slots.slice(0, size).flatMap((it: any, slot: number) =>
            it ? [{ slot, item: it.name, count: it.count }] : []),
          observedByBotId: bot.username, observedAt: new Date().toISOString() });
      },
      close() { resources.dispose(); },
    };
  } catch (error) { resources.dispose(); throw error; }
}
