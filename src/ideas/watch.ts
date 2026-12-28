// Looks for ideas each time a 1 hour candle closes, on the candles the scanner
// has read anyway: no reading of its own, except for ideas whose market the
// scanner no longer follows. It runs while the Ideas page is open and sleeps
// in between.

import { BarSeries } from "../trading/bars";
import { costPresets } from "../trading/costs";
import { baseOf, fetchBars, marketKey, parseMarketKey, type MarketRef } from "../trading/feeds";
import { patternTitle, statsText } from "../trading/patterns";
import { scannerFor, type PatternHit, type ScanState } from "../trading/scanner";
import { fingerprint } from "../trading/testLog";
import type { CostVenue } from "../types";
import { MOST_OPEN, changeLog, follow, overAt, readLog, wanted, type Idea, type Log } from "./log";
import { HOLD, HOUR, RULES, TF, costShare, look, netOf, spent, targetOf, type Look, type RuleId } from "./rules";

/** New ideas an hour. More would only mean more trades, and every trade costs. */
export const MOST_NEW = 3;
/** The price has to be this young to be an entry. */
const FRESH = 2 * 60_000;
const AT_ONCE = 4;
/** Markets read again in one round at most. */
const MOST_READS = 40;

/** What one side of a trade costs there, bps: fee, half the spread and slippage. */
export function sideCost(venue: CostVenue, base: string): number {
  const all = costPresets(base);
  const p = all.find((x) => x.id === venue) ?? all.find((x) => x.id === "binance")!;
  return p.taker + p.slip;
}

export interface Seen {
  ref: MarketRef;
  s: BarSeries;
  l: Look;
}

/** Everything worth a look among the candles the scanner holds. */
export function seeAll(held: readonly { ref: MarketRef; s: BarSeries }[], now: number): Seen[] {
  return held.flatMap(({ ref, s }) => {
    const l = look(s, now);
    return l ? [{ ref, s, l }] : [];
  });
}

/** The pattern the last closed candle of a market confirmed, in one direction. */
const patternOf = (hits: readonly PatternHit[], key: string, x: Seen, direction: "up" | "down") =>
  hits.find((h) => h.at === x.s.t[x.l.i] + HOUR && h.pattern.direction === direction && h.pattern.state === "triggered" && marketKey(h.market) === key);

/** New ideas of this candle, at most MOST_NEW, those first where costs take the least. */
export function newIdeas(seen: readonly Seen[], patterns: readonly PatternHit[], log: Log, venue: CostVenue, now: number): Idea[] {
  const running = new Set(log.open.filter((x) => !x.r && now < overAt(x)).map((x) => x.m));
  const written = new Set([...log.open, ...log.done].map((x) => x.id));
  const bet = (x: Seen) => ({ p: x.l.price, u: x.l.usual, c: sideCost(venue, baseOf(x.ref)) });

  const found = seen.flatMap((x) => {
    const m = marketKey(x.ref);
    const bar = x.s.t[x.s.n - 1];
    const id = `${m}@${bar}`;
    if (running.has(m) || written.has(id)) return [];
    const pattern = patternOf(patterns, m, x, "up");
    const [rule, ...also]: RuleId[] = pattern ? ["pattern", ...x.l.up] : x.l.up;
    const b = bet(x);
    // Where even a hit target would not pay the costs there is nothing to look at.
    if (!rule || spent(b, x.s) || netOf(b.p, targetOf(b.p, b.u), b.c) <= 0) return [];
    return [{ x, m, bar, id, rule, also, b, pattern: pattern?.pattern, share: costShare(b) }];
  });
  // Those already written in this very candle count: a page opened twice does not double them.
  const already = log.open.filter((o) => found.some((f) => f.bar === o.bar)).length;
  return found
    .sort((a, b) => a.share - b.share || a.m.localeCompare(b.m))
    .slice(0, Math.max(0, Math.min(MOST_NEW - already, MOST_OPEN - log.open.length)))
    .flatMap(({ x, m, bar, id, rule, also, b, pattern }) => {
      // Drawn by the idea's own name, so nobody can draw again until it suits.
      const from = fingerprint(id) % seen.length;
      for (let k = 0; k < seen.length; k++) {
        const o = seen[(from + k) % seen.length];
        const twin = bet(o);
        if (o === x || o.s.t[o.s.n - 1] !== bar || spent(twin, o.s)) continue;
        return [
          {
            id,
            m,
            rule,
            also,
            at: now,
            bar,
            ...b,
            ...(pattern && { name: patternTitle(pattern) }),
            ...(pattern?.stats && { stats: statsText(pattern.stats) }),
            up: x.l.trendUp,
            vol: x.l.volume,
            day: x.l.day,
            r: null,
            twin: { m: marketKey(o.ref), ...twin, r: null },
          },
        ];
      }
      return [];
    });
}

/** What the page and the notes about one's own coins need of a market. */
export interface Glance {
  price: number;
  usual: number;
  down: RuleId[];
}

export interface IdeasView {
  scan: Pick<ScanState, "reading" | "done" | "total" | "readAt" | "nextAt" | "error">;
  /** By market key; empty before the first round. */
  now: ReadonlyMap<string, Glance>;
}

export const NOTHING_YET: IdeasView = { scan: { reading: false, done: 0, total: 0, readAt: null, nextAt: null, error: null }, now: new Map() };

/** Runs until the returned function is called. */
export function watchIdeas(venue: CostVenue, on: (v: IdeasView) => void): () => void {
  const reader = scannerFor("coins", TF);
  const ctrl = new AbortController();
  let glances: IdeasView["now"] = new Map();
  /** The candle that was worked on last. */
  let worked = 0;

  const catchUp = async (now: number) => {
    const held = new Map(reader.held.map((x) => [marketKey(x.ref), x.s]));
    const read = new Map<string, BarSeries>();
    const seriesOf = (m: string, bar: number) => {
      const s = held.get(m);
      return s && s.n > 0 && s.t[0] <= bar ? s : (read.get(`${m}@${bar}`) ?? null);
    };
    const missing = wanted(readLog())
      .filter((w) => !seriesOf(w.m, w.bar))
      .slice(0, MOST_READS);
    await Promise.all(
      Array.from({ length: AT_ONCE }, async () => {
        for (let w = missing.pop(); w && !ctrl.signal.aborted; w = missing.pop()) {
          const ref = parseMarketKey(w.m);
          if (!ref) continue;
          try {
            const s = new BarSeries(HOLD + 1);
            s.merge(await fetchBars(ref, TF, w.bar + (HOLD + 1) * HOUR, ctrl.signal, HOLD + 1));
            read.set(`${w.m}@${w.bar}`, s);
          } catch {
            // Tried again with the next candle.
          }
        }
      }),
    );
    if (!ctrl.signal.aborted) changeLog((log) => follow(log, seriesOf, now));
  };

  const work = (state: ScanState) => {
    const now = Date.now();
    const candle = Math.floor(now / HOUR);
    const seen = seeAll(reader.held, now);
    const patterns = state.patterns ?? [];
    glances = new Map(
      seen.map((x) => {
        const key = marketKey(x.ref);
        return [key, { price: x.l.price, usual: x.l.usual, down: patternOf(patterns, key, x, "down") ? ["pattern", ...x.l.down] : x.l.down }];
      }),
    );
    // Candles from an earlier visit still say how ideas ended, but their price is no entry.
    if (now - (state.readAt ?? 0) < FRESH) {
      changeLog((log) => {
        const fresh = newIdeas(seen, patterns, log, venue, now);
        return fresh.length > 0 ? { ...log, open: [...log.open, ...fresh] } : log;
      });
    }
    if (candle !== worked) void catchUp(now);
    worked = candle;
  };

  let patterns: ScanState["patterns"] = null;
  let failed = false;
  const heard = (state: ScanState) => {
    // The search for patterns comes last in a round; when it cannot run, the other rules still do.
    const ready = !state.reading && state.readAt != null && (state.patterns !== patterns || (state.patternsFailed && !failed));
    patterns = state.patterns;
    failed = state.patternsFailed;
    if (state.reading) failed = false;
    if (ready) work(state);
    on({ scan: state, now: glances });
  };
  const stop = reader.attach(heard);
  reader.wantPatterns(true);
  heard(reader.state);
  return () => {
    ctrl.abort();
    reader.wantPatterns(false);
    stop();
  };
}

/** Ideas in the order the page shows them: the ones still running, newest first. */
export const running = (log: Log, now: number) => log.open.filter((x) => !x.r && now < overAt(x)).sort((a, b) => b.at - a.at || RULES.indexOf(a.rule) - RULES.indexOf(b.rule));
