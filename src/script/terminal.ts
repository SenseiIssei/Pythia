// The scripts without a window: this file and what it needs are packed into
// server/src/scripts.js by `npm run scripts:terminal`, and pythia-server runs
// that in a small JavaScript engine for `chartaurus script` and `chartaurus
// roles --script`. So a script says the same in a terminal as in the app.
// There is no network in here: candles come from the program around it.

import { BarSeries, type Bar } from "../trading/bars";
import { TF_MS, marketLabel, type MarketRef, type Timeframe } from "../trading/feeds";
import { MIN_BARS, type PartResult } from "../trading/realtest";
import { check } from "./check";
import type { Input, InputValues } from "./compile";
import { gather, reach, type Other } from "./other";
import type { loadOthers } from "./otherLoad";
import { ScriptError } from "./parse";
import { scriptSays } from "./says";
import { tryScript } from "./trial";

type Row = [number, number, number, number, number, number];

export interface Job {
  name: string;
  text: string;
  /** Settings as typed: the name of an input and its value. */
  set: [string, string][];
  /** Left out: the script is only read. */
  market?: string;
  tf: Timeframe;
  bars: Row[];
  /** The candles are from a file, so there are no others. */
  file: boolean;
  test: boolean;
  /** Say what a strategy brought on all the candles together. */
  record: boolean;
  costBps: number;
  shorts: boolean;
}

export interface Report {
  title: string;
  strategy: boolean;
  inputs: Pick<Input, "key" | "label" | "kind" | "value" | "options">[];
  /** What was left out, as the Scripts page shows it. */
  notes: string[];
  says: string;
  first: Part | null;
  /** The newest 30 %, which nobody should tune on. */
  later: Part | null;
  tooShort: boolean;
}

export type Part = Omit<PartResult, "curve" | "list">;
/** Candles of a market, oldest first, as JSON. Throws when it has none. */
export type Candles = (symbol: string, tf: string, count: number) => string;

const bar = ([t, o, h, l, c, v]: Row): Bar => ({ t, o, h, l, c, v });

function setting(inputs: readonly Input[], [name, text]: [string, string]): [string, InputValues[string]] {
  const same = (s: string) => s.trim().toLowerCase() === name.trim().toLowerCase();
  const i = inputs.find((x) => same(x.label)) ?? inputs.find((x) => same(x.key));
  if (!i) throw new Error(inputs.length ? `The script has no setting "${name}". It has: ${inputs.map((x) => x.label).join(", ")}` : "This script has no settings.");
  if (i.kind === "bool") {
    if (!/^(true|false)$/i.test(text)) throw new Error(`"${i.label}" is true or false.`);
    return [i.key, text.toLowerCase() === "true"];
  }
  if (i.kind === "int" || i.kind === "float") {
    const n = text.trim() === "" ? NaN : Number(text);
    if (!Number.isFinite(n) || (i.kind === "int" && !Number.isInteger(n))) throw new Error(`"${i.label}" needs a ${i.kind === "int" ? "whole " : ""}number.`);
    if ((i.min != null && n < i.min) || (i.max != null && n > i.max)) throw new Error(`"${i.label}" goes from ${i.min ?? "any"} to ${i.max ?? "any"}.`);
    return [i.key, n];
  }
  const pick = i.options?.find((o) => String(o).toLowerCase() === text.trim().toLowerCase());
  if (i.options && pick == null) throw new Error(`"${i.label}" is one of: ${i.options.join(", ")}`);
  return [i.key, pick ?? text];
}

const part = ({ curve: _c, list: _l, ...p }: PartResult): Part => p;

export async function work(job: Job, candles: Candles): Promise<Report> {
  const read = check(job.text, {});
  if (read.error) throw read.error;
  const { title, strategy, inputs, notes } = read.ok;
  const values = Object.fromEntries(job.set.map((s) => setting(inputs, s)));
  const out: Report = {
    title,
    strategy,
    inputs: inputs.map(({ key, label, kind, value, options }) => ({ key, label, kind, value: values[key] ?? value, options })),
    notes: notes.map((n) => `Line ${n.line}: ${n.text}`),
    says: "",
    first: null,
    later: null,
    tooShort: false,
  };
  if (!job.market) return out;
  const market: MarketRef = { source: "binance", symbol: job.market };
  const s = new BarSeries(Math.max(1, job.bars.length));
  for (const r of job.bars) s.push(bar(r));
  const load: typeof loadOthers = async (list, from, most, _stop, now = Date.now()) => {
    const got = new Map<string, Other>();
    for (const w of list) {
      let rows = s;
      if (w.market.source !== market.source || w.market.symbol !== market.symbol || w.len.base !== job.tf) {
        if (job.file) throw new ScriptError("The script asks for other candles than the file has. That works with a market of Binance, without a file.", w.at);
        if (w.market.source !== "binance") throw new ScriptError(`In a terminal a script can read markets of Binance only, not ${marketLabel(w.market)}.`, w.at);
        const more = JSON.parse(candles(w.market.symbol, w.len.base, reach(w, from, now, most))) as Row[];
        rows = new BarSeries(Math.max(1, more.length));
        for (const r of more) rows.push(bar(r));
        if (!rows.n) throw new ScriptError(`There are no candles of ${marketLabel(w.market)}.`, w.at);
      }
      got.set(w.key, gather(rows, w, now));
    }
    return (w) => got.get(w.key) ?? null;
  };
  out.says = await scriptSays({ name: job.name, text: job.text, values }, market, job.tf, job.bars.map(bar), undefined, load, job.record);
  if (job.test && strategy) {
    const t = await tryScript(job.text, values, marketLabel(market), s, job.tf, { costBps: job.costBps, shorts: job.shorts, market, load });
    out.tooShort = !t;
    if (t) [out.first, out.later] = [part(t.first), part(t.later)];
  }
  return out;
}

/** What the program around it calls. Mistakes come back as text, never as an exception. */
export async function answer(job: string, candles: Candles): Promise<string> {
  try {
    const j = JSON.parse(job) as Job;
    if (!Object.hasOwn(TF_MS, j.tf)) throw new Error(`There are no candles of ${j.tf}. There are ${Object.keys(TF_MS).join(", ")}.`);
    return JSON.stringify({ ok: await work(j, candles), minBars: MIN_BARS });
  } catch (e) {
    return JSON.stringify({ error: e instanceof ScriptError ? `line ${e.at.line}: ${e.message}` : e instanceof Error ? e.message : String(e) });
  }
}
