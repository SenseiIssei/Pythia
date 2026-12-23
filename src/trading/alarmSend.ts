// From an alarm to the person's chat, over the channels Pythia already has:
// the server's Telegram, Discord or Slack, or the desktop app's webhook.
// Addresses and keys stay there; this hands over numbers and fixed words.

import { isTauri } from "../engine";
import { serverUrl } from "../engine/serverEngine";
import type { Fired, Sent } from "./alarmStore";
import { wire } from "./alarms";

/** Null when it did not get through and is worth another try. */
async function once(f: Fired): Promise<Sent | null> {
  const body = wire(f, Date.now());
  if (isTauri()) {
    try {
      const { invoke } = await import("@tauri-apps/api/core");
      await invoke("chart_alert", { alert: body });
      return "sent";
    } catch (e) {
      const why = String(e);
      return why.includes("no webhook") ? "none" : why.includes("too many") ? "limit" : "failed";
    }
  }
  const base = serverUrl();
  if (!base) return "none";
  try {
    const r = await fetch(`${base}/api/alerts/chart`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    if (r.status === 409) return "none";
    if (r.status === 429) return "limit";
    // An older server does not know it.
    if (r.status >= 400 && r.status < 500) return "failed";
    if (!r.ok) return null;
    const a = (await r.json()) as { queued?: boolean; quietNow?: boolean; muted?: boolean };
    return !a.queued ? "off" : a.muted ? "muted" : a.quietNow ? "quiet" : "sent";
  } catch {
    return null;
  }
}

const PAUSES = [5000, 30_000, 120_000];

/** Tries again a few times; the engine sends the same key only once. */
export async function sendFired(f: Fired): Promise<Sent> {
  for (const pause of [...PAUSES, 0]) {
    const s = await once(f);
    if (s) return s;
    if (pause) await new Promise((r) => setTimeout(r, pause));
  }
  return "failed";
}
