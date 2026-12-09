import type { EngineState } from "./client";

/** A state push: parts the window already has are left out and named here. */
export type StatePush = EngineState & { unchanged?: ("journal" | "orders")[] };

/**
 * The state after a push. The engine sends the journal and the order list only
 * when they changed; otherwise the ones already here stay, as the same arrays,
 * so views memoised on them do not rebuild.
 */
export function applyPush(prev: EngineState, push: StatePush): EngineState {
  const { unchanged, ...next } = push;
  if (unchanged) {
    for (const k of unchanged) {
      if (k === "journal") next.journal = prev.journal;
      else if (k === "orders") next.orders = prev.orders;
    }
  }
  return next;
}
