// A strategy script replayed on past candles, in two parts like every other
// test here: the newest 30 % are kept apart. Works in short slices, so the page
// stays usable meanwhile, and gives everything back at the end.

import type { BarSeries } from "../trading/bars";
import { TF_MS, type MarketRef, type Timeframe } from "../trading/feeds";
import { CURVE_POINTS, FIRST_PART, MIN_BARS, RANDOM_RUNS, WARMUP, rng, type PartResult } from "../trading/realtest";
import { Broker } from "./broker";
import { compile, tickOf, type InputValues, type Note, type Program } from "./compile";
import { loadOthers } from "./otherLoad";
import { parse, ScriptError } from "./parse";
import { Run } from "./run";

const SLICE_MS = 12;

export interface TrialOpts {
  /** What one side of a trade costs, bps. */
  costBps: number;
  shorts: boolean;
  market?: MarketRef;
  /** Reads candles of other lengths or markets; only tests bring their own. */
  load?: typeof loadOthers;
}

export interface Trial {
  title: string;
  notes: Note[];
  first: PartResult;
  later: PartResult;
}

export function brokerFor(p: Program, s: BarSeries, from: number, to: number, o: TrialOpts): Broker {
  return new Broker(s, { from, to, start: p.start, cost: o.costBps / 10_000, shorts: o.shorts, size: p.size, most: p.most, tick: tickOf(s.n ? s.c[s.n - 1] : 1) });
}

const breathe = () => new Promise<void>((r) => setTimeout(r));

/**
 * The same stretches with something open, in the same sizes, but at random
 * places. What they bring says how much of a result was the rule.
 */
function randomRuns(s: BarSeries, b: Broker, cost: number, runs: number): PartResult["random"] {
  const { spans, shares } = b;
  const n = spans.length;
  if (n === 0) return null;
  const { from, to } = b.o;
  const open = spans.reduce((a, x) => a + x, 0);
  const free = Math.max(0, to - from - 1 - open);
  const next = rng(20_261_231);
  const order = Uint32Array.from({ length: n }, (_, i) => i);
  const gaps = new Float64Array(n + 1);
  const one = (count: (win: boolean) => void): number => {
    let all = 0;
    for (let k = 0; k <= n; k++) all += gaps[k] = -Math.log(1 - next());
    for (let k = n - 1; k > 0; k--) {
      const j = Math.floor(next() * (k + 1));
      [order[k], order[j]] = [order[j], order[k]];
    }
    let net = 1;
    let at = from;
    let rest = 0;
    for (let k = 0; k < n; k++) {
      rest += (gaps[k] / all) * free;
      const i = Math.min(to - 1, at + Math.floor(rest));
      const e = Math.min(to - 1, i + spans[order[k]]);
      const w = shares[order[k]];
      const g = w * (s.o[e] / s.o[i] - 1) - Math.abs(w) * cost * (1 + s.o[e] / s.o[i]);
      count(g > 0);
      net *= Math.max(0, 1 + g);
      at += spans[order[k]];
    }
    return net - 1;
  };
  const nets = new Float64Array(runs);
  let wins = 0;
  for (let k = 0; k < runs; k++) nets[k] = one((w) => (wins += w ? 1 : 0));
  const like = b.cash / b.o.start - 1;
  let asGood = 0;
  for (const x of nets) if (x >= like) asGood++;
  nets.sort();
  return { runs, median: nets[runs >> 1], winRate: wins / (runs * n), asGood: (asGood + 1) / (runs + 1) };
}

export function resultOf(s: BarSeries, b: Broker, tfMs: number, runs = RANDOM_RUNS): PartResult {
  const { from, to, start, cost } = b.o;
  const v = b.curve;
  v[v.length - 1] = b.cash / start;
  const every = Math.max(1, Math.ceil(v.length / CURVE_POINTS));
  const curve = [1];
  for (let i = every - 1; i < v.length - 1; i += every) curve.push(v[i]);
  curve.push(v[v.length - 1]);
  const net = b.cash / start - 1;
  const grow = s.c[to - 1] / s.o[from];
  return {
    from: s.t[from],
    to: s.t[to - 1] + tfMs,
    bars: to - from,
    net,
    gross: net + b.paid / start,
    hold: grow - 1 - cost - cost * grow,
    maxFall: b.maxFall,
    trades: b.trades,
    wins: b.wins,
    perTrade: b.trades ? b.grossSum / b.trades : 0,
    costPerTrade: b.trades ? b.costSum / b.trades : 0,
    losingRun: b.losingRun,
    random: randomRuns(s, b, cost, runs),
    curve,
    list: b.list,
  };
}

/** Null when there are too few candles. */
export async function tryScript(source: string, values: InputValues, symbol: string, s: BarSeries, tf: Timeframe, o: TrialOpts, signal?: AbortSignal, runs = RANDOM_RUNS): Promise<Trial | null> {
  const tree = parse(source);
  if (s.n < MIN_BARS) return null;
  const cut = WARMUP + Math.floor((s.n - WARMUP) * FIRST_PART);
  let p = compile(tree, new Run(s, TF_MS[tf]), values, symbol, { market: o.market });
  if (p.strategy && p.wants.length) {
    const others = await (o.load ?? loadOthers)(p.wants, s.t[0], s.n + 2500, signal, s.t[s.n - 1] + TF_MS[tf]);
    signal?.throwIfAborted();
    p = compile(tree, new Run(s, TF_MS[tf]), values, symbol, { market: o.market, others });
  }
  if (!p.strategy) throw new ScriptError("Only a strategy can be tested. Start the script with strategy(\"My strategy\") and give orders with strategy.entry.", { line: 1, col: 1 });
  const parts: PartResult[] = [];
  for (const [from, to] of [
    [WARMUP, cut],
    [cut, s.n],
  ]) {
    const b = brokerFor(p, s, from, to, o);
    let since = performance.now();
    for (let i = 0; i < to; i++) {
      b.begin(i);
      p.step(i, b);
      if (i % 64 === 0 && performance.now() - since > SLICE_MS) {
        await breathe();
        signal?.throwIfAborted();
        since = performance.now();
      }
    }
    parts.push(resultOf(s, b, TF_MS[tf], runs));
    await breathe();
    signal?.throwIfAborted();
  }
  return { title: p.title, notes: p.notes, first: parts[0], later: parts[1] };
}
