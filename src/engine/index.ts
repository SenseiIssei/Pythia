import type { EngineClient } from "./client";
import { isTauri } from "./client";
import { serverUrl } from "./serverEngine";

// Single app-wide engine. Three ways to answer the one EngineClient interface:
//   · native build              → TauriEngineClient (Rust daemon over IPC)
//   · browser + VITE_PYTHIA_SERVER → ServerEngineClient (standalone backend)
//   · browser, no backend       → PaperEngine (self-contained paper demo)
// Only the one in use is loaded: main.tsx waits for `loadEngine` before the
// first render, and everything after that asks `getEngine`.
let engine: EngineClient | null = null;

async function make(): Promise<EngineClient> {
  if (isTauri()) return new (await import("./tauriEngine")).TauriEngineClient();
  const url = serverUrl();
  return url ? new (await import("./serverClient")).ServerEngineClient(url) : new (await import("./paperEngine")).PaperEngine();
}

export async function loadEngine(): Promise<void> {
  if (engine) return;
  const e = await make();
  engine ??= e;
  engine.start();
}

export function getEngine(): EngineClient {
  if (!engine) throw new Error("getEngine before loadEngine (main.tsx)");
  return engine;
}

export type { EngineClient, EngineState } from "./client";
export { isTauri } from "./client";
