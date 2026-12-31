// Fetches the candles scripts ask for with request.security. One store for all
// charts of the window, so two scripts that want the same days read them once.
// There is no timer: a chart asks on every picture whether a candle is over,
// and nothing is read for charts nobody looks at.

import { BarSeries } from "../trading/bars";
import { fetchBars, PAGE_BARS, TF_MS } from "../trading/feeds";
import { loadHistory } from "../trading/realtest";
import { gather, reach, type Other, type Others, type Want } from "./other";

/** Candles of one series on a chart; the chart itself has 6,000. */
const MOST = 8000;
const KEPT = 12;
const AGAIN_MS = 30_000;
/** An exchange needs a moment to close a candle. */
const LATE_MS = 1500;

interface Entry {
  want: Want;
  from: number;
  rows: BarSeries | null;
  other: Other | null;
  busy: boolean;
  tried: number;
  used: number;
  error: Error | null;
}

export class OtherStore {
  private readonly all = new Map<string, Entry>();
  /** Goes up when something new is here. */
  rev = 0;
  private readonly waiting = new Set<() => void>();

  constructor(private readonly now: () => number = Date.now) {}

  /** Calls back once when the next candles are here. */
  tell(f: () => void): void {
    this.waiting.add(f);
  }

  get: Others = (w) => this.all.get(w.key)?.other ?? null;

  /** What went wrong with one of these, if it did and nothing is here instead. */
  trouble(list: readonly Want[]): { want: Want; error: Error } | null {
    for (const want of list) {
      const e = this.all.get(want.key);
      if (e?.error && !e.other) return { want, error: e.error };
    }
    return null;
  }

  /** Reads what is missing or over. `from` is where the chart begins. */
  ask(list: readonly Want[], from: number): void {
    const now = this.now();
    for (const want of list) {
      let e = this.all.get(want.key);
      if (!e || from < e.from) {
        if (e?.busy) continue;
        e = { want, from, rows: null, other: e?.other ?? null, busy: false, tried: 0, used: now, error: null };
        this.all.set(want.key, e);
        this.tidy();
      }
      e.used = now;
      const o = e.other;
      const over = !e.rows || !o || (o.done < o.s.n ? o.end[o.done] : o.end[o.s.n - 1] + want.len.ms) + LATE_MS <= now;
      if (over && !e.busy && now - e.tried > (e.error || e.rows ? AGAIN_MS / (e.error ? 1 : 6) : 0)) void this.read(e);
    }
  }

  private async read(e: Entry): Promise<void> {
    const { want } = e;
    const { market, len } = want;
    e.busy = true;
    e.tried = this.now();
    const quiet = new AbortController().signal;
    try {
      const count = reach(want, e.from, this.now(), MOST);
      const behind = e.rows ? Math.ceil((this.now() - e.rows.t[e.rows.n - 1]) / TF_MS[len.base]) + 1 : Infinity;
      if (!e.rows || behind > PAGE_BARS) {
        const rows = await loadHistory(market, len.base, count, quiet, () => undefined, this.now());
        const s = new BarSeries(rows.n + 1000);
        for (let i = 0; i < rows.n; i++) s.push(rows.at(i));
        e.rows = s;
      }
      e.rows.merge(await fetchBars(market, len.base, null, quiet, Math.min(PAGE_BARS, Math.max(3, behind === Infinity ? 3 : behind))));
      if (!e.rows.n) throw new Error("The exchange has no candles for this market.");
      e.other = gather(e.rows, want, this.now());
      e.error = null;
    } catch (x) {
      if (!e.other) e.rows = null;
      e.error = x instanceof TypeError ? new Error("The exchange cannot be reached. Check your connection.") : x instanceof Error ? x : new Error(String(x));
    }
    e.busy = false;
    this.rev++;
    const list = [...this.waiting];
    this.waiting.clear();
    for (const f of list) f();
  }

  private tidy(): void {
    while (this.all.size > KEPT) {
      const old = [...this.all].filter(([, e]) => !e.busy).sort((a, b) => a[1].used - b[1].used)[0];
      if (!old) return;
      this.all.delete(old[0]);
    }
  }
}

/** Everything a test needs, read at once. Only finished candles. */
export async function loadOthers(list: readonly Want[], from: number, most: number, signal?: AbortSignal, now = Date.now()): Promise<Others> {
  const got = new Map<string, Other>();
  const stop = signal ?? new AbortController().signal;
  for (const w of list) {
    const rows = await loadHistory(w.market, w.len.base, reach(w, from, now, most), stop, () => undefined, now);
    got.set(w.key, gather(rows, w, now));
  }
  return (w) => got.get(w.key) ?? null;
}
