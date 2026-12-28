// Switching on real orders by hand in one step. The engine has two locks for
// it: live routing armed for the venue, and the typed phrase for orders by
// hand. One phrase in one sheet turns both; if the second refuses, the first
// goes back to where it was.

import { setLiveConfig } from "./live";
import { HAND_PHRASE, setHandLive } from "./ticket";
import type { AutopilotConfig, AutopilotStatus, LiveConfig, LiveStatus, StrategyConfig, Venue } from "./types";

type Live = Pick<LiveStatus, "armed" | "paper" | "dryRun" | "venues" | "timeoutSec" | "extendedHours" | "connected">;

/** Orders of this venue reach the real account. */
export const armedReal = (live: Live, v: Venue) => live.armed && !live.paper && !live.dryRun && live.venues.includes(v);

/** Why it cannot be switched on in one step, or null. */
export function notNow(live: Live, v: Venue): string | null {
  if (!live.connected.includes(v)) return "Connect the account first.";
  if (live.armed && (live.paper || live.dryRun)) return "Live trading is set to a test right now. Switch it off on the Live page first.";
  return null;
}

const venueOf = (c: Pick<AutopilotConfig, "venue" | "assetClass">): Venue => c.assetClass ?? (c.venue === "alpaca" ? "alpaca" : "crypto");

/** What starts trading for real as soon as the venue is armed: it was set to Live before, with its own confirmation. */
export function wakesUp(strategies: readonly Pick<StrategyConfig, "name" | "state" | "venueClass">[], autopilots: readonly Pick<AutopilotStatus, "config" | "state">[], live: Live, v: Venue): string[] {
  if (armedReal(live, v)) return [];
  return [
    ...strategies.filter((s) => s.state === "live" && s.venueClass === v).map((s) => s.name),
    ...autopilots.filter((a) => a.config.mode === "live" && venueOf(a.config) === v && (a.state === "running" || a.state === "paused")).map((a) => a.config.name),
  ];
}

/** Arms the venue if needed, then allows orders by hand there. */
export async function switchOnReal(v: Venue, live: Live, phrase: string): Promise<void> {
  if (phrase.trim() !== HAND_PHRASE) throw new Error(`Type ${HAND_PHRASE} to switch this on.`);
  const why = notNow(live, v);
  if (why) throw new Error(why);
  const before: LiveConfig = { armed: live.armed, paper: live.paper, dryRun: live.dryRun, venues: live.venues, timeoutSec: live.timeoutSec || 120, extendedHours: live.extendedHours };
  const armed = armedReal(live, v);
  // A venue that was not armed adds nothing but itself: what an earlier session had armed stays off.
  if (!armed) await setLiveConfig({ ...before, armed: true, paper: false, dryRun: false, venues: live.armed ? [...live.venues, v] : [v], extendedHours: live.armed && live.extendedHours });
  try {
    await setHandLive(v, true, phrase);
  } catch (e) {
    if (!armed) await setLiveConfig(before).catch(() => {});
    throw e;
  }
}
