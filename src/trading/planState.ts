// What the position calculator remembers between visits: the account size, the
// risk per trade and the venue. On this device only; it leaves nowhere.

import type { BarSeries } from "./bars";
import { otherSide, type Side } from "./risk";

export interface PlanPrefs {
  account: string;
  riskPct: string;
  venue: string;
  maker: boolean;
  leverage: string;
}

const KEY = "pythia.plan";
const DEFAULTS: PlanPrefs = { account: "1000", riskPct: "1", venue: "binance", maker: false, leverage: "1" };

export function loadPlanPrefs(): PlanPrefs {
  try {
    const v = JSON.parse(localStorage.getItem(KEY) ?? "{}") as Partial<PlanPrefs>;
    const str = (x: unknown, d: string) => (typeof x === "string" && x.length <= 20 ? x : d);
    return {
      account: str(v.account, DEFAULTS.account),
      riskPct: str(v.riskPct, DEFAULTS.riskPct),
      venue: str(v.venue, DEFAULTS.venue),
      maker: v.maker === true,
      leverage: str(v.leverage, DEFAULTS.leverage),
    };
  } catch {
    return { ...DEFAULTS };
  }
}

export function savePlanPrefs(p: PlanPrefs): void {
  try {
    localStorage.setItem(KEY, JSON.stringify(p));
  } catch {
    // Not remembered next time; nothing else changes.
  }
}

/** Reads "1000", "1,5" and "1.234,56" or "1,234.56"; NaN for anything else. */
export function parseAmount(s: string): number {
  let x = s.trim().replace(/[\s'$€]/g, "");
  if (x === "") return NaN;
  const dot = x.lastIndexOf(".");
  const comma = x.lastIndexOf(",");
  if (dot >= 0 && comma >= 0) x = dot > comma ? x.replace(/,/g, "") : x.replace(/\./g, "").replace(",", ".");
  else if (comma >= 0) x = x.indexOf(",") === comma ? x.replace(",", ".") : x.replace(/,/g, "");
  return /^\d*\.?\d*$/.test(x) && x !== "." ? Number(x) : NaN;
}

/** How many decimals a market quotes, read off its own recent prices. */
export function quotedDigits(prices: ArrayLike<number>): number {
  let d = 0;
  for (let i = 0; i < prices.length; i++) while (d < 12 && Number(prices[i].toFixed(d)) !== prices[i]) d++;
  return d;
}

/** A price as text for an input: no thousands separators, no more decimals than the market quotes. */
export function priceText(p: number, digits = 16): string {
  if (!Number.isFinite(p)) return "";
  const x = Number(Number(p.toPrecision(7)).toFixed(digits));
  // toFixed keeps small prices out of the "1e-7" form, which nobody types.
  return x > 0 && x < 1e-6 ? x.toFixed(digits).replace(/0+$/, "") : String(x);
}

/** The prices of a plan as typed; the page owns them, so the chart can move them too. */
export interface PlanDraft {
  side: Side;
  entry: string;
  stop: string;
  target: string;
}

/** The newest price, the usual height of one candle and the decimals the market quotes. */
export interface LastPrice {
  price: number;
  range: number;
  digits: number;
}

export function lastPrice(s: BarSeries): LastPrice {
  const k = Math.min(14, s.n);
  let sum = 0;
  for (let i = s.n - k; i < s.n; i++) sum += s.h[i] - s.l[i];
  return { price: s.c[s.n - 1], range: k > 0 ? sum / k : 0, digits: quotedDigits(s.c.subarray(Math.max(0, s.n - 30), s.n)) };
}

/** Lines to begin with, a few candles apart so they can be grabbed; the person moves them. */
export function firstDraft(l: LastPrice): PlanDraft {
  const gap = Math.max(l.range * 3, l.price * 0.001);
  const text = (p: number) => priceText(p, l.digits);
  return { side: "long", entry: text(l.price), stop: text(l.price - gap), target: text(l.price + 2 * gap) };
}

/** One line was dragged. A stop pulled across the entry means the other direction, so the target changes sides too. */
export function dragDraft(d: PlanDraft, field: "entry" | "stop" | "target", p: number, digits?: number): PlanDraft {
  const next = { ...d, [field]: priceText(p, digits) };
  if (field === "stop") {
    const entry = parseAmount(d.entry);
    const target = parseAmount(d.target);
    next.side = p < entry ? "long" : "short";
    const flipped = otherSide(entry, target);
    if (flipped != null && target > entry !== (next.side === "long")) next.target = priceText(flipped, digits);
  }
  return next;
}

/** The lines the chart shows for a draft; null while the prices make no plan. */
export function draftLines(d: PlanDraft | null): { entry: number; stop: number; target: number | null } | null {
  if (!d) return null;
  const entry = parseAmount(d.entry);
  const stop = parseAmount(d.stop);
  const target = parseAmount(d.target);
  return entry > 0 && stop > 0 ? { entry, stop, target: target > 0 ? target : null } : null;
}
