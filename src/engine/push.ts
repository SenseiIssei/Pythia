import type { EngineState } from "./client";

/**
 * A state push. Parts the reader already has are left out and named in
 * `unchanged`; of the tables in `merge` only the rows that changed are there.
 */
export type StatePush = Partial<EngineState> & { unchanged?: (keyof EngineState)[]; merge?: ("history" | "historyTs")[] };

/**
 * The state after a push. The engine sends only the parts that changed; the
 * others stay as the same objects, so views memoised on them do not rebuild.
 */
export function applyPush(prev: EngineState, push: StatePush): EngineState {
  const { unchanged, merge, ...next } = push;
  const kept = Object.fromEntries((unchanged ?? []).map((k) => [k, prev[k]]));
  const merged = Object.fromEntries((merge ?? []).map((k) => [k, { ...prev[k], ...push[k] }]));
  return { ...next, ...kept, ...merged } as EngineState;
}
