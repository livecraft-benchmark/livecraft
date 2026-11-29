import { appendFileSync } from "node:fs";

/** LiveCraft: one JSON line per body-acting event, attributed to the model or to a named autonomous source. */
export const ACTION_SOURCE_LOG_ENV = "LIVECRAFT_CODE_ACTION_SOURCE_LOG";

export type ActionSource = "model" | "reflex" | "baseline" | "guard" | "runtime";

export interface ActionSourceLog {
  record(source: ActionSource, event: string, fields?: Record<string, unknown>): void;
}

export const noActionSourceLog: ActionSourceLog = { record: () => {} };

export function createActionSourceLog(
  file: string | undefined = process.env[ACTION_SOURCE_LOG_ENV],
  context: Record<string, unknown> = {},
): ActionSourceLog {
  if (!file) return noActionSourceLog;
  let failed = false;
  return {
    record(source, event, fields = {}) {
      try {
        appendFileSync(file, JSON.stringify({ t: new Date().toISOString(), source, event, ...context, ...fields }) + "\n");
      } catch (cause) {
        if (failed) return;
        failed = true;
        process.stderr.write(`[mine-ai-mcp] action source log unavailable: ${cause instanceof Error ? cause.message : String(cause)}\n`);
      }
    },
  };
}
