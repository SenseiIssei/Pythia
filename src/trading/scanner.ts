// The scanner's round: reads the busiest markets of a group, then sleeps until
// the next candle closes and reads only what is new. No open connection and no
// asking in between. While the window is hidden it does nothing and catches up
// afterwards, unless an alarm listens too.

import { BarSeries } from "./bars";
import { TF_MS, TooManyRequests, fetchBars, listMarkets, marketKey, type MarketRef, type MarketRow, type Timeframe } from "./feeds";
import { LOOKBACK, closedCount, hitsAt, usualRange, type Hit, type Opening } from "./scan";

export type Group = "coins" | "perps" | "shares";
export const SCAN_TFS = ["5m", "15m", "1h"] as const satisfies readonly Timeframe[];
export type ScanTf = (typeof SCAN_TFS)[number];

/** Markets per group: what the exchange's free allowance carries with room left for the chart. */
const MARKETS: Record<Group, number> = { coins: 60, perps: 30, shares: 30 };
const AT_ONCE: Record<Group, number> = { coins: 6, perps: 4, shares: 4 };
/** Candles kept per market: a day of 5 minute ones and the look back, 48 bytes each. */
const CAP = 400;
const FIRST_READ = 345;
/** Candles back that the list shows. */
export const SHOWN_CANDLES = 12;
/** A usual candle below 0.02 %: a coin that is a dollar, with nothing to see. */
const STILL = 0.0002;
/** The busiest markets change slowly. */
const LIST_AGE = 3_600_000;
/** After an error, and at least this long after "too many requests". */
const PAUSE = 60_000;

export interface Finding {
  key: string;
  market: MarketRef;
  /** When the candle closed, ms. */
  at: number;
  hits: Hit[];
  /** Its close, and what the market did since, as a fraction. */
  close: number;
  since: number;
  /** A usual candle's range now, as a fraction of the price. */
  usual: number;
}

export interface ScanState {
  findings: Finding[];
  /** Markets read in this round, and all of them. */
  done: number;
  total: number;
  failed: number;
  reading: boolean;
  /** When the last full round ended, and when the next one starts. */
  readAt: number | null;
  nextAt: number | null;
  error: string | null;
}

export const EMPTY_SCAN: ScanState = { findings: [], done: 0, total: 0, failed: 0, reading: false, readAt: null, nextAt: null, error: null };

const openingFor = (g: Group): Opening => (g === "shares" ? "newYork" : "utc");

/** The markets of a group, the busiest first. */
export function pickMarkets(rows: readonly MarketRow[], g: Group): MarketRef[] {
  return rows
    .filter((r) => g === "coins" || r.symbol.includes(":") === (g === "shares"))
    .slice(0, MARKETS[g])
    .map(({ source, symbol }) => ({ source, symbol }));
}

/** What stood out in one market's last closed candles. */
export function findingsOf(m: MarketRef, s: BarSeries, tfMs: number, g: Group, now: number): Finding[] {
  const n = closedCount(s, tfMs, now);
  if (n < LOOKBACK + 2) return [];
  const out: Finding[] = [];
  const last = s.c[s.n - 1];
  const usual = usualRange(s, n) / last;
  if (!(usual >= STILL)) return [];
  for (let i = Math.max(0, n - SHOWN_CANDLES); i < n; i++) {
    // A market that fell silent must not show old candles as new ones.
    if (s.t[i] + tfMs * (SHOWN_CANDLES + 1) <= now) continue;
    const hits = hitsAt(s, i, tfMs, openingFor(g));
    if (hits.length > 0) out.push({ key: `${marketKey(m)}:${s.t[i]}`, market: m, at: s.t[i] + tfMs, hits, close: s.c[i], since: last / s.c[i] - 1, usual });
  }
  return out;
}

/** The newest first; in the same candle the one with more against it, then the bigger volume. */
export function sortFindings(list: Finding[]): Finding[] {
  const size = (f: Finding) => f.hits.reduce((a, h) => Math.max(a, h.times ?? 0), 0);
  return list.sort((a, b) => b.at - a.at || b.hits.length - a.hits.length || size(b) - size(a));
}

/** The next close, plus a moment for the exchange to finish the candle. */
export const nextRound = (now: number, tfMs: number) => (Math.floor(now / tfMs) + 1) * tfMs + 2500;

interface Listener {
  on: (s: ScanState) => void;
  /** Goes on while the window is hidden. */
  background: boolean;
}

export class Scanner {
  state: ScanState = EMPTY_SCAN;
  private readonly all = new Set<Listener>();
  private markets: { ref: MarketRef; s: BarSeries }[] = [];
  private listedAt = 0;
  private timer = 0;
  private ctrl: AbortController | null = null;

  constructor(
    readonly group: Group,
    readonly tf: ScanTf,
  ) {}

  /** Runs as long as somebody listens. Returns the function that ends it. */
  attach(on: Listener["on"], background = false): () => void {
    const l: Listener = { on, background };
    this.all.add(l);
    if (this.ctrl) this.plan();
    else this.start();
    return () => {
      if (this.all.delete(l) && this.all.size === 0) this.stop();
    };
  }

  private start(): void {
    this.ctrl = new AbortController();
    document.addEventListener("visibilitychange", this.onVisible);
    this.plan();
  }

  private stop(): void {
    this.ctrl?.abort();
    this.ctrl = null;
    window.clearTimeout(this.timer);
    document.removeEventListener("visibilitychange", this.onVisible);
    if (this.state.reading) this.state = { ...this.state, reading: false };
  }

  private onVisible = () => this.plan();

  private get resting(): boolean {
    return document.hidden && ![...this.all].some((l) => l.background);
  }

  /** Reads now when something is due, else sleeps until it is. */
  private plan(): void {
    window.clearTimeout(this.timer);
    if (!this.ctrl || this.state.reading || this.resting) return;
    const wait = (this.state.nextAt ?? 0) - Date.now();
    if (wait <= 0) void this.round(this.ctrl.signal);
    else this.timer = window.setTimeout(() => this.plan(), wait);
  }

  private set(p: Partial<ScanState>): void {
    this.state = { ...this.state, ...p };
    this.all.forEach((l) => l.on(this.state));
  }

  private async round(signal: AbortSignal): Promise<void> {
    const tfMs = TF_MS[this.tf];
    const started = Date.now();
    this.set({ reading: true, done: 0, failed: 0, error: null });
    let stopped: unknown = null;
    let failed = 0;
    try {
      if (Date.now() - this.listedAt > LIST_AGE) {
        const rows = await listMarkets(this.group === "coins" ? "binance" : "hyperliquid", signal);
        if (signal.aborted) return;
        const had = new Map(this.markets.map((m) => [marketKey(m.ref), m.s]));
        this.markets = pickMarkets(rows, this.group).map((ref) => ({ ref, s: had.get(marketKey(ref)) ?? new BarSeries(CAP) }));
        this.listedAt = Date.now();
      }
      const total = this.markets.length;
      this.set({ total });
      let next = 0;
      let done = 0;
      const worker = async () => {
        while (next < total && !stopped && !signal.aborted) {
          const { ref, s } = this.markets[next++];
          try {
            const gap = s.n > 0 ? Math.ceil((Date.now() - s.t[s.n - 1]) / tfMs) + 1 : FIRST_READ;
            const bars = await fetchBars(ref, this.tf, null, signal, Math.max(2, Math.min(FIRST_READ, gap)));
            // After a long pause the new candles do not meet the old ones.
            if (gap > FIRST_READ) s.clear();
            s.merge(bars);
          } catch (e) {
            if (e instanceof TooManyRequests) stopped = e;
            failed++;
          }
          if (++done % 10 === 0 && !signal.aborted) this.set({ done });
        }
      };
      await Promise.all(Array.from({ length: AT_ONCE[this.group] }, worker));
      if (signal.aborted) return;
      if (total > 0 && failed === total) stopped ??= new Error();
      const now = Date.now();
      const findings = sortFindings(this.markets.flatMap(({ ref, s }) => findingsOf(ref, s, tfMs, this.group, now)));
      this.set({ findings, done, failed, readAt: stopped ? this.state.readAt : now });
    } catch (e) {
      if (signal.aborted) return;
      stopped = e;
    }
    const now = Date.now();
    const error = stopped ? (stopped instanceof TooManyRequests ? stopped.message : "The markets could not be read. Check your connection.") : null;
    // Counted from its start: a round that ran over a close goes again at once, for that candle.
    this.set({ reading: false, error, nextAt: stopped ? now + PAUSE : nextRound(started, tfMs) });
    this.plan();
  }
}

const known = new Map<string, WeakRef<Scanner>>();

/** One scanner per choice, so the page and an alarm never read the same markets twice. Gone when nobody holds it. */
export function scannerFor(group: Group, tf: ScanTf): Scanner {
  const key = `${group}|${tf}`;
  let s = known.get(key)?.deref();
  if (!s) known.set(key, new WeakRef((s = new Scanner(group, tf))));
  return s;
}
