// Two simple bots with practice money: buy in steps, and a grid. No screen and
// no storage here, so every rule can be tested.
//
// A bot is only its settings and a small state; real candles move it on. So
// nothing has to run in the background: whenever the page is opened, the
// candles since the last time are read and worked through, with the same result
// as if it had been watching. The test on past prices runs the same code.
//
// Where a candle leaves something open, the rules lean against the bot:
// - The first purchase happens at the open of the next candle, never at a
//   price already seen, and pays the full costs, like every purchase in steps.
// - A waiting grid order fills only when the price goes THROUGH it, and at its
//   own price even if the market jumped further.
// - Inside a candle the price takes the shortest way that fits its four
//   numbers. Real prices wander more, but nobody can know that from a candle.

import type { BarSeries } from "./bars";

export interface StepsPlan {
  kind: "steps";
  budget: number;
  /** The budget is split into this many equal purchases, one every `every` ms. */
  parts: number;
  every: number;
}

export interface GridPlan {
  kind: "grid";
  budget: number;
  /** The range around the first price, as fractions: 0.2 = 20 % below. */
  below: number;
  above: number;
  /** Steps between the lowest and the highest line. */
  cells: number;
}

export type BotPlan = (StepsPlan | GridPlan) & {
  /** Costs of one side, bps: an order at once (fee, half spread, slippage), and one that waits. */
  atOnceBps: number;
  waitBps: number;
};

export interface BotState {
  /** Candles before this time are done. */
  t: number;
  startT: number;
  /** The first price; 0 until the first candle came. */
  first: number;
  price: number;
  cash: number;
  coin: number;
  costs: number;
  buys: number;
  sells: number;
  /** What finished grid steps brought after their costs. */
  made: number;
  /** Per grid step: 1 holds coins and waits to sell at its upper line, 0 waits to buy at its lower. */
  held: number[];
  /** Everything bought at the start instead. */
  holdCoin: number;
  peak: number;
  fall: number;
  holdPeak: number;
  holdFall: number;
  /** The value over time, thinned so it never grows. */
  curve: number[];
  curveGap: number;
  curveNext: number;
}

export const DAY = 86_400_000;
export const MAX_CELLS = 50;
export const MAX_PARTS = 400;
/** Exchanges refuse smaller orders; on most of them the limit is 5 to 10 dollars. */
export const MIN_ORDER = 10;
const CURVE_MOST = 240;

export const newState = (p: BotPlan, startT: number): BotState => ({
  t: startT,
  startT,
  first: 0,
  price: 0,
  cash: p.budget,
  coin: 0,
  costs: 0,
  buys: 0,
  sells: 0,
  made: 0,
  held: [],
  holdCoin: 0,
  peak: p.budget,
  fall: 0,
  holdPeak: p.budget,
  holdFall: 0,
  curve: [p.budget],
  curveGap: 3_600_000,
  curveNext: startT + 3_600_000,
});

/** The grid's lines for a first price, lowest first. Each is the same percentage above the one before. */
export function linesOf(p: GridPlan, first: number): number[] {
  const low = first * (1 - p.below);
  const ratio = (1 + p.above) / (1 - p.below);
  return Array.from({ length: p.cells + 1 }, (_, i) => low * ratio ** (i / p.cells));
}

/** How far apart two lines are, as a fraction. */
export const gapOf = (p: GridPlan): number => ((1 + p.above) / (1 - p.below)) ** (1 / p.cells) - 1;

/** What one grid step brings after its two fees, as a fraction. */
export const stepNet = (p: GridPlan & { waitBps: number }): number => gapOf(p) - (2 + gapOf(p)) * (p.waitBps / 10_000);

/** Coins per step: every step buys for the same amount, and together they use the budget. */
function coinsPer(p: GridPlan & { atOnceBps: number; waitBps: number }, lines: readonly number[], first: number): number[] {
  const now = 1 + p.atOnceBps / 10_000;
  const later = 1 + p.waitBps / 10_000;
  let need = 0;
  for (let i = 0; i < p.cells; i++) need += above(lines[i], first) ? (first / lines[i]) * now : later;
  return lines.slice(0, p.cells).map((l) => p.budget / need / l);
}
// Rounding must not decide on which side of the first price a line lies.
const above = (line: number, first: number) => line >= first * (1 - 1e-9);

/** Why these settings cannot run, or null. */
export function planProblem(p: BotPlan): string | null {
  const costs = [p.atOnceBps, p.waitBps];
  if (!costs.every((c) => c >= 0 && c < 1000)) return "Costs must be between 0 and 10 % per side.";
  if (!(p.budget >= MIN_ORDER && p.budget <= 1e9)) return `The amount must be at least $${MIN_ORDER}.`;
  if (p.kind === "steps") {
    if (!Number.isInteger(p.parts) || p.parts < 2 || p.parts > MAX_PARTS) return `Choose 2 to ${MAX_PARTS} purchases.`;
    if (!(p.every >= DAY && p.every <= 60 * DAY)) return "Choose a pause between 1 and 60 days.";
    return p.budget / p.parts < MIN_ORDER ? `Each purchase would be below $${MIN_ORDER}, which exchanges refuse. Use more money or fewer purchases.` : null;
  }
  if (!(p.below >= 0.01 && p.below <= 0.9 && p.above >= 0.01 && p.above <= 5)) return "The range must reach 1 to 90 % below and 1 to 500 % above the price.";
  if (!Number.isInteger(p.cells) || p.cells < 2 || p.cells > MAX_CELLS) return `Choose 2 to ${MAX_CELLS} steps.`;
  if (stepNet(p) <= 0) return "The steps are so close together that the fees take more than a step brings. Use fewer steps or a wider range.";
  return (p.budget / p.cells) * (1 - p.below) < MIN_ORDER ? `Each step would be below $${MIN_ORDER}, which exchanges refuse. Use more money or fewer steps.` : null;
}

/** What the bot is worth if everything were sold at once. */
export const valueOf = (p: BotPlan, s: BotState): number => s.cash + s.coin * s.price * (1 - p.atOnceBps / 10_000);
/** What it would be worth had all the money gone in at the first price. */
export const holdValue = (p: BotPlan, s: BotState): number => (s.first > 0 ? s.holdCoin * s.price * (1 - p.atOnceBps / 10_000) : p.budget);

/** Moves a bot through finished candles. Changes `s`; candles it has already seen are skipped. */
export function runBot(p: BotPlan, s: BotState, bars: BarSeries, tfMs: number, from = 0, to = bars.n): void {
  const now = p.atOnceBps / 10_000;
  const wait = p.waitBps / 10_000;
  let lines: number[] = [];
  let coins: number[] = [];
  const setGrid = () => {
    if (p.kind !== "grid") return;
    lines = linesOf(p, s.first);
    coins = coinsPer(p, lines, s.first);
  };
  if (s.first > 0) setGrid();

  const buyNow = (coin: number, price: number) => {
    const cost = coin * price * now;
    s.cash -= coin * price + cost;
    s.coin += coin;
    s.costs += cost;
    s.buys++;
  };

  /** The price goes from where it is to `x`, and fills what waits on the way. */
  const go = (x: number) => {
    if (p.kind === "grid") {
      if (x < s.price) {
        for (let i = p.cells - 1; i >= 0 && lines[i] > x; i--) {
          if (s.held[i]) continue;
          const cost = coins[i] * lines[i] * wait;
          s.cash -= coins[i] * lines[i] + cost;
          s.coin += coins[i];
          s.costs += cost;
          s.held[i] = 1;
          s.buys++;
        }
      } else if (x > s.price) {
        for (let i = 0; i < p.cells && lines[i + 1] < x; i++) {
          if (!s.held[i]) continue;
          const cost = coins[i] * lines[i + 1] * wait;
          s.cash += coins[i] * lines[i + 1] - cost;
          s.coin -= coins[i];
          s.costs += cost;
          s.held[i] = 0;
          s.sells++;
          s.made += coins[i] * (lines[i + 1] - lines[i]) - cost - coins[i] * lines[i] * wait;
        }
      }
    }
    s.price = x;
  };

  for (let k = from; k < to; k++) {
    const t = bars.t[k];
    if (t < s.t) continue;
    const o = bars.o[k];
    if (s.first === 0) {
      s.first = s.price = o;
      s.holdCoin = p.budget / (o * (1 + now));
      if (p.kind === "grid") {
        setGrid();
        s.held = lines.slice(0, p.cells).map((l) => (above(l, o) ? 1 : 0));
        const coin = coins.reduce((sum, c, i) => sum + (s.held[i] ? c : 0), 0);
        if (coin > 0) buyNow(coin, o);
      }
    } else go(o);
    if (p.kind === "steps") {
      while (s.buys < p.parts && t >= s.startT + s.buys * p.every) buyNow(p.budget / p.parts / (o * (1 + now)), o);
    }
    if (bars.c[k] >= o) {
      go(bars.l[k]);
      go(bars.h[k]);
    } else {
      go(bars.h[k]);
      go(bars.l[k]);
    }
    go(bars.c[k]);
    s.t = t + tfMs;

    const v = valueOf(p, s);
    const h = holdValue(p, s);
    if (v > s.peak) s.peak = v;
    if (h > s.holdPeak) s.holdPeak = h;
    s.fall = Math.max(s.fall, 1 - v / s.peak);
    s.holdFall = Math.max(s.holdFall, 1 - h / s.holdPeak);
    if (s.t >= s.curveNext) {
      s.curve.push(v);
      if (s.curve.length > CURVE_MOST) {
        s.curve = s.curve.filter((_, i) => i % 2 === 0);
        s.curveGap *= 2;
      }
      s.curveNext = s.t + s.curveGap;
    }
  }
}

/** Where the price stands to a grid's range. */
export function rangeOf(p: BotPlan, s: BotState): "inside" | "below" | "above" | null {
  if (p.kind !== "grid" || s.first === 0) return null;
  return s.price < s.first * (1 - p.below) ? "below" : s.price > s.first * (1 + p.above) ? "above" : "inside";
}

/** A purchase plan that has spent everything. */
export const allBought = (p: BotPlan, s: BotState): boolean => p.kind === "steps" && s.buys >= p.parts;

// ── the same bot on past prices ──

/** A grid is judged over this long; purchases in steps over as long as they take. */
export const GRID_SPAN = 90 * DAY;
export const spanOf = (p: BotPlan): number => (p.kind === "grid" ? GRID_SPAN : p.parts * p.every);

export interface Stretch {
  from: number;
  /** Results after costs as fractions. */
  net: number;
  hold: number;
  fall: number;
  holdFall: number;
  made: number;
}

/** The bot started anew in every stretch, one after the other, none overlapping; the newest ends with the last candle. */
export function tryPast(p: BotPlan, bars: BarSeries, tfMs: number): Stretch[] {
  const len = Math.round(spanOf(p) / tfMs);
  const out: Stretch[] = [];
  for (let to = bars.n; to - len >= 0; to -= len) {
    const s = newState(p, bars.t[to - len]);
    runBot(p, s, bars, tfMs, to - len, to);
    out.push({ from: s.startT, net: valueOf(p, s) / p.budget - 1, hold: holdValue(p, s) / p.budget - 1, fall: s.fall, holdFall: s.holdFall, made: s.made / p.budget });
  }
  return out.reverse();
}

export interface PastSummary {
  n: number;
  gained: number;
  /** Stretches in which the bot ended above holding, and above holding with half the money. */
  beatHold: number;
  beatHalf: number;
  net: number;
  hold: number;
  worst: number;
  worstHold: number;
  fall: number;
  holdFall: number;
}

const middle = (xs: number[]) => {
  const v = [...xs].sort((a, b) => a - b);
  const m = v.length >> 1;
  return v.length % 2 ? v[m] : (v[m - 1] + v[m]) / 2;
};

/** The middle, the worst and how often; null without a single stretch. */
export function sumUp(list: readonly Stretch[]): PastSummary | null {
  if (list.length === 0) return null;
  const count = (f: (x: Stretch) => boolean) => list.filter(f).length;
  return {
    n: list.length,
    gained: count((x) => x.net > 0),
    beatHold: count((x) => x.net > x.hold),
    beatHalf: count((x) => x.net > x.hold / 2),
    net: middle(list.map((x) => x.net)),
    hold: middle(list.map((x) => x.hold)),
    worst: Math.min(...list.map((x) => x.net)),
    worstHold: Math.min(...list.map((x) => x.hold)),
    fall: middle(list.map((x) => x.fall)),
    holdFall: middle(list.map((x) => x.holdFall)),
  };
}

