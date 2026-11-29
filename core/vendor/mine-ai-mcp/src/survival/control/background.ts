/**
 * LiveCraft ablation switch for autonomous survival between model requests.
 *
 * normal (default): unchanged upstream behaviour.
 * disabled: reflexes, the idle water hold and the per-tick Enderman gaze
 * correction may act only while a model-requested foreground action is
 * admitted (running, suspended by a reflex, or resuming). With no admitted
 * request the body is never taken: dangers are still sensed and reported, the
 * decision is published as a stand-down excluded by "background_survival".
 * Foreground tools, including their own use of the combat/End executors and
 * reflex interruptions while they run, are unchanged.
 */
export const BACKGROUND_SURVIVAL_ENV = "LIVECRAFT_CODE_BACKGROUND_SURVIVAL";
export const BACKGROUND_SURVIVAL_FIELD = "background_survival";
export type BackgroundSurvival = "normal" | "disabled";

export function backgroundSurvivalSetting(value: string | undefined = process.env[BACKGROUND_SURVIVAL_ENV]): BackgroundSurvival {
  if (value === undefined || value === "" || value === "normal") return "normal";
  if (value === "disabled") return "disabled";
  throw new Error(`${BACKGROUND_SURVIVAL_ENV} must be normal or disabled, got ${JSON.stringify(value)}`);
}

export class BackgroundSurvivalGate {
  constructor(
    readonly setting: BackgroundSurvival,
    private readonly runner: { admitted(): boolean },
  ) {}

  /** Whether an autonomous survival behaviour may act on the body right now. */
  permits(): boolean {
    return this.setting === "normal" || this.runner.admitted();
  }

  /** Attribution only: whether the body currently belongs to an admitted model request. */
  duringRequest(): boolean {
    return this.runner.admitted();
  }
}

export const backgroundInstructions = (setting: BackgroundSurvival): string | null =>
  setting === "disabled"
    ? "Background survival is disabled: automatic survival responses (fighting or evading hostiles, eating, escaping fire or lava, surfacing for air, recovering footing, dodging the dragon) only run while one of your foreground actions is running. Between actions, including while you think, the bot does nothing on its own."
    : null;
