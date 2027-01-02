// What a script of the user's own says on a market, as text for the four AI
// roles. Worked out here with the same code that draws it on the chart: a model
// gets numbers to weigh and never has to run or guess a rule.

import { BarSeries, type Bar } from "../trading/bars";
import { TF_MS, marketLabel, type MarketRef, type Timeframe } from "../trading/feeds";
import { brokerFor } from "./trial";
import { compile, type Plot } from "./compile";
import { loadOthers } from "./otherLoad";
import { parse } from "./parse";
import { Run } from "./run";
import type { OwnScript } from "./store";

/** As in crates/pythia-core/src/roles.rs. */
const MOST = 4000;
const MOST_LINES = 14;
const COST_BPS = 15;
const AGO = [1, 7, 30];

const num = (x: number) => (Number.isFinite(x) ? String(Number(x.toPrecision(6))) : "nothing");
const day = (t: number) => new Date(t).toISOString().slice(0, 10);
/** When a candle began: shorter ones need the clock too. */
const when = (s: BarSeries, i: number, ms: number) => (ms < 86_400_000 ? `${new Date(s.t[i]).toISOString().slice(0, 16).replace("T", " ")} UTC` : day(s.t[i]));
const clean = (s: string) => s.replace(/\s+/g, " ").trim().slice(0, 60);

function lineOf(p: Plot, s: BarSeries, k: number, ms: number): string | null {
  const name = `"${clean(p.title) || `line ${k + 1}`}"`;
  const last = s.n - 1;
  if (p.kind === "back") return null;
  if (p.kind === "mark") {
    const at: string[] = [];
    let all = 0;
    for (let i = last; i >= 0; i--)
      if (Number.isFinite(p.v[i]) && p.v[i] !== 0) {
        all++;
        if (at.length < 3) at.push(i === last ? `${when(s, i, ms)}, the newest candle` : when(s, i, ms));
      }
    return `${name} is a mark: ${all ? `on ${all} of ${s.n} candles, last on ${at.join("; ")}` : "on no candle"}`;
  }
  const before = AGO.filter((n) => n <= last).map((n) => `${n} candle${n === 1 ? "" : "s"} before ${num(p.v[last - n])}`);
  return `${name}: now ${num(p.v[last])}, ${before.join(", ")}`;
}

/** `record`: also what a strategy brought on all these candles. Not beside a test that keeps the newest ones apart. */
export async function scriptSays(script: Pick<OwnScript, "name" | "text" | "values">, market: MarketRef, tf: Timeframe, bars: readonly Bar[], signal?: AbortSignal, load: typeof loadOthers = loadOthers, record = true): Promise<string> {
  const tree = parse(script.text);
  const s = new BarSeries(Math.max(1, bars.length));
  for (const b of bars) s.push(b);
  if (!s.n) return "";
  const ms = TF_MS[tf];
  const make = (others?: Awaited<ReturnType<typeof loadOthers>>) => compile(tree, new Run(s, ms), script.values, marketLabel(market), { market, others });
  let p = make();
  if (p.wants.length) {
    const others = await load(p.wants, s.t[0], s.n + 2500, signal, s.t[s.n - 1] + ms);
    signal?.throwIfAborted();
    p = make(others);
  }
  // Like on the chart: a strategy trades with what it has, and nothing is closed at the end.
  const b = p.strategy ? brokerFor(p, s, 0, Infinity, { costBps: COST_BPS, shorts: true }) : null;
  for (let i = 0; i < s.n; i++) {
    b?.begin(i);
    p.step(i, b);
  }
  const out = [`"${clean(script.name)}", on ${s.n} candles of ${tf} up to ${when(s, s.n - 1, ms)}`];
  if (b) {
    const open = b.size;
    const since = b.lots[0];
    out.push(
      `It is a strategy. ${open ? `Its rules are ${open > 0 ? "in, betting on a rise," : "in, betting on a fall,"} since ${when(s, since.i, ms)} at ${num(b.price)}` : "Its rules are out of the market now"}.`,
    );
    if (record) out.push(
      `On these candles it made ${b.trades} finished trade${b.trades === 1 ? "" : "s"}, ${b.wins} with a gain, and ${num(((b.cash + b.open(s.c[s.n - 1])) / b.o.start - 1) * 100)}% in all with ${COST_BPS / 100}% costs a side; simply holding made ${num((s.c[s.n - 1] / s.c[0] - 1) * 100)}%.`,
    );
  }
  const lines = p.plots.map((x, k) => lineOf(x, s, k, ms)).filter((x) => x != null);
  const levels = p.levels.map((l) => `Fixed level "${clean(l.title)}" at ${num(l.p)}`);
  out.push(...[...lines, ...levels].slice(0, MOST_LINES));
  if (p.draws) out.push("It also draws lines, boxes, labels or tables, which are not described here.");
  if (out.length === 1) out.push("It draws nothing that has a value.");
  return out.join("\n").slice(0, MOST);
}
