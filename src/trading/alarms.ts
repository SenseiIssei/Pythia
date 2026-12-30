// When an alarm goes off, and what it then says. Pure: prices in, answers out.

import { ALARM_LINES, type Alarm, type AlarmRule, type AlarmWhat, type Fired, type ScanShow, type Sent } from "./alarmStore";
import type { Bar, BarSeries } from "./bars";
import { marketLabel, parseMarketKey, type Timeframe } from "./feeds";
import { emaLine, rsiLine, smaLine, vwapLine } from "./indicators";
import { priceText } from "./planState";
import type { Hit, HitKind } from "./scan";
import { scanRules } from "./scanRules";

/** A candle and how long it lasts: a gap is read in candles of different lengths. */
export interface Span {
  b: Bar;
  ms: number;
}

/** Whether a candle, finished or running, carried the price to the level after `since`. */
export function reached(up: boolean, level: number, since: number, { b, ms }: Span): boolean {
  if (b.t + ms <= since) return false;
  // The candle the alarm was set in may have been there before it: only its price now counts.
  const p = b.t >= since ? (up ? b.h : b.l) : b.c;
  return up ? p >= level : p <= level;
}

export type CandleRule = Extract<AlarmRule, { kind: "rsi" | "line" }>;

/** Numbers to compare per candle: the value and what it has to cross. */
function columns(r: CandleRule, s: BarSeries): { x: ArrayLike<number>; y: Float64Array | number } {
  const out = new Float64Array(s.n);
  if (r.kind === "rsi") {
    rsiLine(s.c, s.n, 14, out);
    return { x: out, y: r.level };
  }
  if (r.line === "vwap") vwapLine(s.t, s.h, s.l, s.c, s.v, s.n, out);
  else if (r.line === "sma50") smaLine(s.c, s.n, 50, out);
  else emaLine(s.c, s.n, r.line === "ema9" ? 9 : 21, out);
  return { x: s.c, y: out };
}

const DAY = 86_400_000;

/** The first (or, for repeating alarms, the last) of the `n` closed candles that crossed over and closed after `after`. */
export function crossing(r: CandleRule, s: BarSeries, n: number, tfMs: number, after: number, last: boolean): { i: number; value: number; level: number } | null {
  if (n < 2 || s.t[n - 1] + tfMs <= after) return null;
  const { x, y } = columns(r, s);
  const at = (i: number) => (typeof y === "number" ? y : y[i]);
  let found: { i: number; value: number; level: number } | null = null;
  for (let i = Math.max(1, s.indexAt(after - tfMs)); i < n; i++) {
    if (s.t[i] + tfMs <= after) continue;
    // VWAP starts again every day: its first candle crosses nothing.
    if (r.kind === "line" && r.line === "vwap" && Math.floor(s.t[i] / DAY) !== Math.floor(s.t[i - 1] / DAY)) continue;
    const [a, b] = [x[i - 1] - at(i - 1), x[i] - at(i)];
    if (r.up ? a <= 0 && b > 0 : a >= 0 && b < 0) {
      found = { i, value: x[i], level: at(i) };
      if (!last) break;
    }
  }
  return found;
}

/** Candles that cover a gap without asking for thousands: minutes for a day, then longer ones. */
export function gapTimeframe(ms: number, max: number): Timeframe {
  const steps: [Timeframe, number][] = [["1m", 60_000], ["15m", 900_000], ["1h", 3_600_000], ["4h", 14_400_000]];
  return steps.find(([, t]) => ms / t < max - 2)?.[0] ?? "1d";
}

/** The filter chips of the scanner page, also what its alarm listens to. */
export const SCAN_KINDS: Record<"breakout" | "opening" | "volume" | "move", readonly HitKind[]> = {
  breakout: ["high", "low"],
  opening: ["openHigh", "openLow"],
  volume: ["volume"],
  move: ["move"],
};
// i18n: words
const SCAN_LABEL = { all: "everything", breakout: "breakouts", opening: "opening range breaks", volume: "unusual volume", move: "big moves" } as const;
const isKind = (show: ScanShow): show is keyof typeof SCAN_KINDS => show in SCAN_KINDS;
export const scanLabel = (show: ScanShow): string =>
  show === "all" || isKind(show) ? SCAN_LABEL[show] : `"${scanRules().find((r) => `own:${r.id}` === show)?.name ?? "a rule you removed"}"`;
/** Whether a hit is one of those a person chose to see or hear about. */
export const shows = (show: ScanShow, h: Hit): boolean => show === "all" || (isKind(show) ? SCAN_KINDS[show].includes(h.kind) : h.kind === "own" && `own:${h.rule}` === show);
// i18n: words
export const GROUP_LABEL = { coins: "Coins", perps: "Coin perps", shares: "Shares and more" } as const;

const lineLabel = (id: string) => ALARM_LINES.find((l) => l.id === id)?.label ?? id;
const nice = (p: number) => {
  const s = priceText(p);
  const [a, b] = s.split(".");
  return a.replace(/\B(?=(\d{3})+$)/g, ",") + (b ? `.${b}` : "");
};
export const labelOf = (market: string) => {
  const m = parseMarketKey(market);
  return m ? marketLabel(m) : market;
};

/** "rises to 65,000", "RSI below 30 (5m)". */
export function ruleText(r: AlarmRule): string {
  switch (r.kind) {
    case "price":
      return `${r.up ? "Rises to" : "Falls to"} ${nice(r.level)}`;
    case "rsi":
      return `RSI goes ${r.up ? "above" : "below"} ${r.level} (${r.tf})`;
    case "line":
      return `Closes ${r.up ? "above" : "below"} ${lineLabel(r.line)} (${r.tf})`;
    case "scan":
      return `${GROUP_LABEL[r.group]}, ${r.tf}: ${scanLabel(r.show)}`;
  }
}

// i18n: words
const HIT_WORD: Record<string, string> = { high: "breakout up", low: "breakout down", openHigh: "opening range up", openLow: "opening range down", volume: "volume", move: "move", own: "your rule" };

export function firedText(f: Pick<Fired, "market" | "what">): { title: string; body: string } {
  const w = f.what;
  const m = labelOf(f.market);
  switch (w.kind) {
    case "price":
      return { title: `${m} ${w.up ? "above" : "below"} ${nice(w.level)}`, body: `Price ${nice(w.price)}` };
    case "rsi":
      return { title: `${m}: RSI ${w.up ? "above" : "below"} ${w.level}`, body: `RSI ${w.value.toFixed(1)} at the close of a ${w.tf} candle, price ${nice(w.price)}` };
    case "line":
      return { title: `${m} closed ${w.up ? "above" : "below"} ${lineLabel(w.line)}`, body: `${w.tf} candle, price ${nice(w.price)}` };
    case "scan": {
      const names = [...new Set(w.hits.map((h) => h.market))];
      const shown = w.hits.slice(0, 4).map((h) => `${h.market} ${HIT_WORD[h.kind] ?? h.kind}${h.times ? ` ${h.times.toFixed(1)}x` : ""}`);
      return { title: `Scanner: ${names.length === 1 ? "1 market stands out" : `${names.length} markets stand out`}`, body: shown.join(", ") + (w.hits.length > 4 ? ` and ${w.hits.length - 4} more` : "") };
    }
  }
}

export const SENT_LABEL: Record<Sent, string> = {
  waiting: "Being sent",
  sent: "Sent to your chat",
  quiet: "Quiet hours: in the morning note",
  muted: "Notifications are muted",
  off: "Switched off in Notifications",
  limit: "Not sent: too many this hour",
  none: "Shown here only",
  failed: "Could not be sent",
};

/** The body of `POST /api/alerts/chart`. */
export function wire(f: Fired, now: number): { key: string; market: string; agoMin: number; what: AlarmWhat } {
  return { key: f.key, market: f.what.kind === "scan" ? "" : labelOf(f.market), agoMin: Math.max(0, Math.floor((now - f.at) / 60_000)), what: f.what };
}

export const isPrice = (a: Alarm): a is Alarm & { rule: Extract<AlarmRule, { kind: "price" }> } => a.rule.kind === "price";
export const isCandle = (a: Alarm): a is Alarm & { rule: CandleRule } => a.rule.kind === "rsi" || a.rule.kind === "line";
export const isScan = (a: Alarm): a is Alarm & { rule: Extract<AlarmRule, { kind: "scan" }> } => a.rule.kind === "scan";
