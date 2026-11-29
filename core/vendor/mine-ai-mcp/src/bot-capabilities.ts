import type { Bot } from "mineflayer";
import { plugin as toolPlugin, type Tool } from "mineflayer-tool";
import { observeDamageRegistry } from "./world/damage-registry.js";

export type BotTool = Pick<Tool, "equipForBlock">;

/**
 * Mineflayer creation options every Mine AI MCP bot shares.
 *
 * Mineflayer replays the physics ticks it missed while the event loop was
 * busy, up to four per 50 ms interval, from an accumulator it never bounds.
 * Two Nether exploration captures on 8 September 2026 ran at 70 ticks per
 * second for their whole 20 s window, the bot moving at three and a half
 * times normal speed; and inside every burst the route executor's step
 * handoff, which resolves between ticks, left the finished step's controls
 * driving the remaining ticks of the burst. One tick per interval drops a
 * stalled tick instead of replaying it.
 */
export const BOT_PHYSICS_OPTIONS = { maxCatchupTicks: 1 } as const;

/**
 * Install the physical bot plugins Mine AI MCP needs.
 *
 * Navigation is not among them: it is not a Mineflayer plugin, and the session
 * constructs its runtime explicitly.
 */
export function loadBotPlugins(bot: Bot): void {
  observeDamageRegistry(bot);
  if (!botTool(bot)) bot.loadPlugin(toolPlugin);
  respawnAfterEndCredits(bot);
}

/**
 * Leave the End through the exit portal like a vanilla client.
 *
 * The server takes a player who enters the End exit portal out of the End and
 * sends a "win game" state change; the player stays out of every world until
 * the client answers with a respawn request (after the credits, or at once once
 * they were seen). Mineflayer 4.39 answers only the first time and writes the
 * request with a field this protocol does not have (`action`, not `actionId`),
 * so the bot stayed stranded at the portal. Answer every time.
 */
export function respawnAfterEndCredits(bot: Bot): void {
  bot._client.on("game_state_change", (packet: { reason?: number | string }) => {
    if (packet?.reason === 4 || packet?.reason === "win_game") {
      bot._client.write("client_command", { actionId: 0 });
    }
  });
}

function botTool(bot: Bot): BotTool | null {
  const tool = (bot as Bot & { tool?: Partial<BotTool> }).tool;
  return typeof tool?.equipForBlock === "function" ? tool : null;
}

/** Return the exact Tool capability Collect uses, or explain the host defect. */
export function requireBotTool(bot: Bot): BotTool {
  const tool = botTool(bot);
  if (!tool) {
    throw new Error("Collect Block requires the mineflayer-tool plugin.");
  }
  return tool;
}

/** Verify ambient plugin typings against the capabilities installed at runtime. */
export function assertBotPluginsLoaded(bot: Bot): void {
  requireBotTool(bot);
}
