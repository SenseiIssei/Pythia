// Alarms the person's own server watches as well, so they are told with every
// device off (server/src/alarms.rs). It looks when one of its candles closes.
// The desktop app is its own engine and has no such server: there Chartaurus has
// to be running.

import { isTauri } from "../engine/client";
import { serverUrl } from "../engine/serverEngine";
import { addAlarm, addFired, alarmState, markAway, removeAlarm, switchAlarm, type Alarm, type AlarmRule, type AlarmWhat, type Sent } from "./alarmStore";
import { TF_MS, type Timeframe } from "./feeds";

export interface AwayAlarm {
  id: string;
  market: string;
  rule: Exclude<AlarmRule, { kind: "scan" }>;
  repeat: boolean;
  on: boolean;
  /** The last time it went off, whoever saw it first. */
  last: { at: number; what: AlarmWhat; sent: Sent } | null;
}

/** What `GET /api/alerts/watch` says. */
export interface AwayServer {
  /** Why it can watch nothing: no chat to write to, or nowhere to keep the list. */
  missing: "chat" | "file" | null;
  max: number;
  /** Minutes of the candles it reads. */
  candleMin: number;
  markets: string[];
  /** Candle lengths by "rsi" or the name of the average. */
  frames: Record<string, string[]>;
  alarms: AwayAlarm[];
}

const MINUTE = 60_000;
/** It may have done what it was asked all the same. */
class NoAnswer extends Error {
  constructor() {
    super("Your server does not answer.");
  }
}

/** Whether there is a server that could. */
export const hasServer = (): boolean => !isTauri() && serverUrl() != null;

async function ask(path: string, body?: unknown): Promise<unknown> {
  const init: RequestInit = { signal: AbortSignal.timeout(8000), ...(body != null && { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }) };
  let r: Response;
  try {
    r = await fetch(`${serverUrl()}/api/alerts/watch${path}`, init);
  } catch {
    throw new NoAnswer();
  }
  const a = (await r.json().catch(() => null)) as { error?: string } | null;
  if (r.ok && a) return a;
  if (r.status === 404) throw new Error("Your server is an older version and cannot do this yet.");
  throw a?.error ? new Error(`Your server says: ${a.error}.`) : new NoAnswer();
}

const alarmOf = (a: Alarm) => ({ id: a.id, market: a.market, rule: a.rule, repeat: a.repeat });

/** Why this server cannot watch it; null when it can. */
export function whyNotAway(s: AwayServer, market: string, rule: AlarmRule | null): string | null {
  if (s.missing === "chat") return "Your server has no chat to write to. Connect Telegram, Discord or Slack first (page Notifications).";
  if (s.missing === "file") return "Your server has nowhere to keep it. Set PYTHIA_STATE_FILE there and start it again.";
  if (!s.markets.includes(market)) return "Your server has no prices for this market. It watches the coins it trades, on Binance spot.";
  if (rule && (rule.kind === "rsi" || rule.kind === "line")) {
    const can = s.frames[rule.kind === "rsi" ? "rsi" : rule.line] ?? [];
    if (!can.includes(rule.tf)) return can.length > 0 ? `Your server cannot watch ${rule.tf} candles for this, only ${can.join(", ")}.` : "Your server cannot watch this one.";
  }
  return null;
}

/** Reads the server's list and takes over what it told while this device was off. */
export async function readAway(): Promise<AwayServer> {
  const s = (await ask("")) as AwayServer;
  const { alarms, log } = alarmState();
  for (const a of alarms) {
    const there = s.alarms.find((x) => x.id === a.id);
    // It took it, only its answer never came.
    if (there && !a.away) markAway(a.id, true);
    else if (!a.away) continue;
    // Removed from another device: this one says so instead of promising it.
    if (!there && a.on) markAway(a.id, false);
    const last = there?.last;
    if (!there || !last || last.at < a.since) continue;
    const near = "tf" in a.rule ? TF_MS[a.rule.tf as Timeframe] + MINUTE : Infinity;
    if (!log.some((f) => f.key.startsWith(`${a.id}:`) && f.at >= a.since && Math.abs(f.at - last.at) <= near)) {
      addFired({ key: `${a.id}:${Math.floor(last.at / MINUTE)}`, at: last.at, market: a.market, what: last.what, sent: last.sent });
    }
    if (a.on && !there.on) switchAlarm(a.id, false);
  }
  return s;
}

/** Hands an alarm of this device to the server. Null when it took it. */
async function give(a: Alarm): Promise<string | null> {
  try {
    await ask("", alarmOf(a));
    if (!a.away) markAway(a.id, true);
    return null;
  } catch (e) {
    if (a.away) markAway(a.id, false);
    // Too late is not no: its list tells.
    if (e instanceof NoAnswer && (await readAway().catch(() => null))?.alarms.some((x) => x.id === a.id)) return null;
    const where = e instanceof NoAnswer ? "The alert is set on this device; Price alerts shows later whether the server has it too." : "The alert is set on this device only.";
    return `${(e as Error).message} ${where}`;
  }
}

/** Sets it here and on the server. Null when both have it, else what is missing. */
export async function addBoth(a: Pick<Alarm, "market" | "rule" | "repeat">): Promise<string | null> {
  const why = addAlarm(a);
  return why ?? give(alarmState().alarms.at(-1)!);
}

const GONE = (e: unknown) => `${(e as Error).message} The alert may still be on there, so nothing was changed.`;

/** Takes one off the server, also one set on another device. */
export async function dropAway(id: string): Promise<string | null> {
  try {
    await ask("/remove", { id });
    return null;
  } catch (e) {
    return GONE(e);
  }
}

/** On or off on both sides. Off on the server first: it must not go on telling what the person switched off. */
export async function switchBoth(a: Alarm, on: boolean): Promise<string | null> {
  if (!a.away) return switchAlarm(a.id, on);
  if (on) {
    const why = switchAlarm(a.id, true);
    return why ?? give(alarmState().alarms.find((x) => x.id === a.id) ?? a);
  }
  const why = await dropAway(a.id);
  if (why) return why;
  return switchAlarm(a.id, false);
}

export async function removeBoth(a: Alarm): Promise<string | null> {
  const why = a.away ? await dropAway(a.id) : null;
  // One that is off tells nothing any more, there neither.
  if (why && a.on) return why;
  removeAlarm(a.id);
  return null;
}
