// Auto plans: rules the user sets that predict nothing (engine::auto_plan).
// Buy an amount on a schedule, keep a mix of coins, trail a stop under a coin
// held. Every order a plan makes is one hand order with its preview, its checks
// and saving before it is sent; the engine decides everything, this file only
// asks and words the answer.

import { call, type TicketRoute } from "./ticket";
import { money, signedPct } from "./design/format";
import { fmtDay } from "./lib/intl";
import type { MarketRef } from "./trading/feeds";
import type { Passport } from "./types";

export type Every = "day" | "week" | "month";

export interface Target {
  marketId: string;
  /** Share of the mix in percent. */
  pct: number;
}

export type PlanKind =
  | { kind: "buy"; marketId: string; usd: number; every: Every }
  | { kind: "mix"; targets: Target[]; bandPct: number; every: Every }
  | { kind: "trail"; marketId: string; pct: number };

export interface PlanCaps {
  perOrderUsd: number;
  perDayUsd: number;
  perMonthUsd: number;
}

export interface PlanSpec {
  name: string;
  kind: PlanKind;
  route: TicketRoute;
  caps: PlanCaps;
  /** PLAN_PHRASE for real money. */
  phrase?: string;
}

export type PlanState = "running" | "paused" | "ended";

export interface PlanRun {
  atMs: number;
  ok: boolean;
  text: string;
  usd: number;
}

export interface PlanView {
  id: string;
  name: string;
  kind: PlanKind;
  route: TicketRoute;
  caps: PlanCaps;
  state: PlanState;
  createdMs: number;
  nextMs: number;
  note: string;
  peak: number;
  runs: PlanRun[];
  spentTodayUsd: number;
  spentMonthUsd: number;
}

export interface AutoStatus {
  plans: PlanView[];
  /** The kill switch holds every plan. */
  held: boolean;
  phrase: string;
}

export interface Series {
  marketId: string;
  closes: [number, number][];
}

export interface Sim {
  fromMs: number;
  toMs: number;
  paidUsd: number;
  valueUsd: number;
  trades: number;
  costsUsd: number;
  worstPct: number;
  worstMs: number;
  maxFallPct: number;
  holdValueUsd?: number;
  exitMs?: number;
}

export interface Forecast {
  runsPerYear: number;
  costBps: number;
  costYearUsd: number;
  sim?: Sim;
  worstYear?: { fromMs: number; toMs: number; resultPct: number };
}

/** Typed to run one plan with real money, at its start and at every resume. */
export const PLAN_PHRASE = "RUN THIS PLAN WITH REAL MONEY";

export const createPlan = (spec: PlanSpec) => call<string>("auto_create", { spec }, "/api/auto/create", spec);
export const pausePlan = (id: string) => call<null>("auto_pause", { id }, "/api/auto/pause", { id });
export const resumePlan = (id: string, phrase = "") => call<string>("auto_resume", { id, phrase }, "/api/auto/resume", { id, phrase });
export const deletePlan = (id: string) => call<null>("auto_delete", { id }, "/api/auto/delete", { id });
export const forecastPlan = (kind: PlanKind, route: TicketRoute, amount: number, series: Series[]) =>
  call<Forecast>("auto_forecast", { kind, route, amount, series }, "/api/auto/forecast", { kind, route, amount, series });

const EVERY_WORD: Record<Every, string> = { day: "day", week: "week", month: "month" };

/** One line for a plan, e.g. "Buy $50 of BTC every week". */
export function planWords(k: PlanKind, sym: (id: string) => string): string {
  switch (k.kind) {
    case "buy":
      return `Buy ${money(k.usd)} of ${sym(k.marketId)} every ${EVERY_WORD[k.every]}`;
    case "mix":
      return `Keep ${k.targets.map((t) => `${round(t.pct)}% ${sym(t.marketId)}`).join(", ")}, trade back at ${round(k.bandPct)} points off, checked every ${EVERY_WORD[k.every]}`;
    case "trail":
      return `Stop ${round(k.pct)}% under the highest price of ${sym(k.marketId)}`;
  }
}

const round = (x: number) => Math.round(x * 100) / 100;

/** The coin of an engine market: "BTC/USD" gives "BTC". */
export const coinOf = (symbol: string) => symbol.split("/")[0];

/** Binance's spot symbol for an engine market, for past daily prices. */
export const binanceSymbol = (symbol: string) => `${coinOf(symbol).toUpperCase()}USDT`;

/** Where the past prices of a market come from: Alpaca for US shares, Binance for coins, also for those traded at Alpaca. */
export const pastOf = (marketId: string, symbol: string): MarketRef => (marketId.startsWith("alpaca:") && !symbol.includes("/") ? { source: "alpaca", symbol } : { source: "binance", symbol: binanceSymbol(symbol) });

/** Daily closes from bar arrays, oldest first, only real prices. */
export function closesOf(t: ArrayLike<number>, c: ArrayLike<number>, n: number): [number, number][] {
  const out: [number, number][] = [];
  for (let i = 0; i < n; i++) if (Number.isFinite(c[i]) && c[i] > 0) out.push([t[i], c[i]]);
  return out;
}

/** What a draft still lacks, in a few words, or null. The engine checks again. */
export function draftProblem(k: PlanKind, caps: PlanCaps): string | null {
  const pos = (x: number) => Number.isFinite(x) && x > 0;
  if (k.kind === "buy" && !pos(k.usd)) return "Enter an amount.";
  if (k.kind === "mix") {
    if (k.targets.length < 2) return "A mix needs at least 2 coins.";
    if (new Set(k.targets.map((t) => t.marketId)).size !== k.targets.length) return "A coin is in the mix twice.";
    const sum = k.targets.reduce((a, t) => a + (t.pct || 0), 0);
    if (Math.abs(sum - 100) > 0.01) return `The shares add up to ${round(sum)}%, they must make 100%.`;
    if (!(k.bandPct >= 1 && k.bandPct <= 50)) return "Trade back at 1 to 50 points off.";
  }
  if (k.kind === "trail" && !(k.pct >= 1 && k.pct <= 50)) return "Trail 1% to 50% below the highest price.";
  if (k.kind !== "trail") {
    if (!pos(caps.perOrderUsd) || !pos(caps.perDayUsd) || !pos(caps.perMonthUsd)) return "Set the caps per order, day and month.";
    if (caps.perOrderUsd > caps.perDayUsd || caps.perDayUsd > caps.perMonthUsd) return "The caps must grow from order to day to month.";
    if (k.kind === "buy" && k.usd > caps.perOrderUsd) return "The amount is over the cap per order.";
  }
  return null;
}

/** Caps that fit a buy plan: one buy per order, a day's buy, a month's buys. */
export function capsFor(usd: number, every: Every): PlanCaps {
  const perMonth = { day: 31, week: 5, month: 1 }[every];
  return { perOrderUsd: usd, perDayUsd: usd, perMonthUsd: usd * perMonth };
}

const day = (ms: number) => fmtDay(new Date(ms), "en-GB", { day: "numeric", month: "short", year: "numeric" });

/** The honest preview in plain lines: what it costs, what past prices did, the worst of it. */
export function forecastLines(f: Forecast, k: PlanKind): string[] {
  const out: string[] = [];
  const bps = `${(f.costBps / 100).toFixed(2)}% an order`;
  if (k.kind === "trail") out.push(`Selling costs about ${money(f.costYearUsd)} in fees and spread (${bps}).`);
  else out.push(`About ${money(f.costYearUsd)} a year in fees and spread (${bps}${f.runsPerYear ? `, up to ${f.runsPerYear} runs a year` : ""}).`);
  const s = f.sim;
  if (!s) {
    out.push("No past prices to try it on.");
    return out;
  }
  const result = s.paidUsd > 0 ? (s.valueUsd / s.paidUsd - 1) * 100 : 0;
  out.push(`On past prices from ${day(s.fromMs)} to ${day(s.toMs)}: ${money(s.paidUsd)} put in, worth ${money(s.valueUsd)} (${signedPct(result, 1)}), costs ${money(s.costsUsd)}.`);
  if (s.holdValueUsd != null) {
    out.push(k.kind === "trail" ? `Held to the end instead: ${money(s.holdValueUsd)}.` : `Left alone without trading back: ${money(s.holdValueUsd)}.`);
  }
  if (s.worstPct < 0) out.push(`Worst moment: ${signedPct(s.worstPct, 1)} against what was put in, on ${day(s.worstMs)}.`);
  if (s.maxFallPct < 0) out.push(`Largest fall from a high: ${signedPct(s.maxFallPct, 1)}.`);
  if (f.worstYear) out.push(`Worst year to have started: ${signedPct(f.worstYear.resultPct, 1)} (${day(f.worstYear.fromMs)} to ${day(f.worstYear.toMs)}).`);
  out.push("Past prices, not a forecast. It can do worse.");
  return out;
}

/** Why a strategy does not trade real money yet, in one sentence. */
export function whyNotLive(p: Passport | undefined): string | null {
  if (p?.liveReady) return null;
  if (!p) return "Not with real money yet: its checks have not run.";
  if (p.stale) return "Not with real money yet: its checks ran with other settings, so they must run again.";
  const why = (p.blockedReason ?? "").trim().replace(/\.$/, "");
  if (why) return `Not with real money yet: ${why.charAt(0).toLowerCase()}${why.slice(1)}.`;
  const open = p.gates.filter((g) => g.status !== "pass").length;
  return `Not with real money yet: ${open} of its ${p.gates.length} checks are not passed.`;
}

// i18n: words
export const ROUTE_WORD: Record<TicketRoute, string> = { paper: "Practice", demo: "Demo", live: "Real money" };
