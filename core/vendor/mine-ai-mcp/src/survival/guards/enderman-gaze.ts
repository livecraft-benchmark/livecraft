import type { Bot } from "mineflayer";
import type { CombatEngagement } from "../control/combat/contract.js";
import { endermanGazeRisk } from "../perception/combat/gaze.js";
import type { BackgroundSurvivalGate } from "../control/background.js";
import { noActionSourceLog, type ActionSourceLog } from "../../runtime/action-source-log.js";

/** Correct both requested looks and an idle gaze as Endermen move into it. */
export function attachEndermanGazeControl(
  bot: Bot,
  engagement: () => CombatEngagement | null,
  background: BackgroundSurvivalGate | null = null,
  sources: ActionSourceLog = noActionSourceLog,
): Disposable {
  let correcting: "corrected" | "suppressed" | null = null;
  const look = bot.look;
  const safePitch = (yaw: number, pitch: number) => {
    const active = engagement();
    const selected = active?.kind === "mob" ? active.targetId : undefined;
    const unsafe = (candidate: number) => endermanGazeRisk(bot, bot.entity.position, yaw, candidate, selected);
    if (!unsafe(pitch)) return pitch;
    // Retain movement yaw. A cliff can put an Enderman below us, so test the
    // downward alternative as well instead of assuming the ground is safe.
    return [-Math.PI / 2, Math.PI / 2, 0].find((candidate) => !unsafe(candidate)) ?? pitch;
  };
  const guarded: Bot["look"] = (yaw, pitch, force) => look.call(bot, yaw, safePitch(yaw, pitch), force);
  bot.look = guarded;
  // The look wrapper above only adjusts looks an owner requested. This tick
  // turns the head by itself; the ablation gate limits it to admitted requests.
  const tick = () => {
    const pitch = safePitch(bot.entity.yaw, bot.entity.pitch);
    if (pitch === bot.entity.pitch) {
      correcting = null;
      return;
    }
    const permitted = !background || background.permits();
    const state = permitted ? "corrected" : "suppressed";
    if (correcting !== state)
      sources.record("guard", state, { name: "enderman_gaze",
        ...(background ? { setting: background.setting, duringRequest: background.duringRequest() } : {}) });
    correcting = state;
    if (permitted) void look.call(bot, bot.entity.yaw, pitch, true);
  };
  bot.on("physicsTick", tick);
  return {
    [Symbol.dispose]() {
      bot.off("physicsTick", tick);
      if (bot.look === guarded) bot.look = look;
    },
  };
}
