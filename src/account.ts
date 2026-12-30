// The account a person trades with: their own at an exchange or broker, its
// demo account, or practice money. Chosen once, shown in the top bar, and where
// every order window starts. Choosing it sends nothing and unlocks nothing: a
// real order still needs real trading switched on, its preview and a
// confirmation (SAFETY.md, 3h).

import { _t } from "./i18n/t";
import { useSyncExternalStore } from "react";
import type { TicketRoute } from "./ticket";
import type { LiveStatus, Venue } from "./types";

const KEY = "pythia.account";
const subs = new Set<() => void>();
const isRoute = (x: unknown): x is TicketRoute => x === "live" || x === "demo" || x === "paper";

let chosen: TicketRoute | null | undefined;

/** What the person picked; null until they did. */
export function chosenAccount(): TicketRoute | null {
  if (chosen === undefined) {
    try {
      const v = localStorage.getItem(KEY);
      chosen = isRoute(v) ? v : null;
    } catch {
      chosen = null;
    }
  }
  return chosen;
}

export function chooseAccount(a: TicketRoute): void {
  chosen = a;
  try {
    localStorage.setItem(KEY, a);
  } catch {
    // Private window: the choice lasts as long as the page.
  }
  subs.forEach((f) => f());
}

type Accounts = Pick<LiveStatus, "connected" | "demoVenues">;

/** The account in use: the chosen one, else the best one that is connected. */
export function accountFor(pick: TicketRoute | null, live: Accounts): TicketRoute {
  if (pick) return pick;
  if (live.connected.some(isReal)) return "live";
  return live.demoVenues?.some(isReal) ? "demo" : "paper";
}

const subscribe = (f: () => void) => {
  subs.add(f);
  return () => void subs.delete(f);
};
export const useChosenAccount = () => useSyncExternalStore(subscribe, chosenAccount, () => null);

/** The venues that take a real order by hand. */
export const REAL_VENUES: Venue[] = ["crypto", "alpaca"];
const isReal = (v: Venue) => REAL_VENUES.includes(v);

export const ACCOUNT_WORD: Record<TicketRoute, string> = { live: "Real account", demo: "Demo account", paper: _t("Practice") };

/** What the top bar says about the account. `on`: a real order could go out by hand. */
export function accountState(a: TicketRoute, live: Accounts, liveOn: readonly Venue[]): { on: boolean; label: string; detail: string } {
  if (a === "paper") return { on: false, label: "Practice", detail: "Practice money on real prices. Nothing can be lost." };
  if (a === "demo") {
    const ready = !!live.demoVenues?.some(isReal);
    return { on: false, label: ready ? "Demo" : "Demo: not connected", detail: ready ? "The exchange's own demo account. No real money." : "No demo account is connected yet." };
  }
  if (!live.connected.some(isReal)) return { on: false, label: "Not connected", detail: "No real account is connected yet." };
  const on = liveOn.length > 0;
  return { on, label: on ? "Real account" : "Real account: off", detail: on ? "Orders you confirm spend real money." : "Connected. Real orders are off until you switch them on." };
}
