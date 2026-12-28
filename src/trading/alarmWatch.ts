// Watches the alarms that are on. Levels: one open line per exchange, which
// pushes the prices. RSI and averages: one read per market after each candle
// closes. Scanner: the scanner itself. Nothing is asked in between, and
// nothing runs without an alarm.
//
// Closed or asleep, Pythia sees nothing. So at the start, and after every
// break in the line, it reads the candles of the gap and tells late what it
// would have told then.

import { isTauri } from "../engine/client";
import { addFired, alarmState, loadSeen, markSent, onAlarms, saveSeen, switchAlarm, type Alarm, type AlarmWhat, type Fired } from "./alarmStore";
import { SCAN_KINDS, crossing, firedText, gapTimeframe, isCandle, isPrice, isScan, reached, type Span } from "./alarms";
import { sendFired } from "./alarmSend";
import { readAway } from "./alarmAway";
import { BarSeries } from "./bars";
import { PAGE_BARS, TF_MS, fetchBars, marketKey, marketLabel, parseMarketKey, streamMany, type MarketRef, type Source, type Timeframe } from "./feeds";
import { closedCount } from "./scan";
import { nextRound, scannerFor, type Finding } from "./scanner";

const MINUTE = 60_000;
/** No price for this long: the computer slept, and what came meanwhile has to be read. */
const SILENT = 2 * MINUTE;
/** Candles kept for the averages: a day of minutes for VWAP. */
const CAP = 1500;
/** The scanner's hits are gathered: a chat message every few minutes helps nobody. */
export const SCAN_PAUSE = 10 * MINUTE;
/** A round is a little early or late; two candles of 5m still count as ten minutes. */
const ROUND_SLACK = MINUTE;
const SCAN_HITS = 40;
const DAY = 86_400_000;

interface Line {
  symbols: string;
  stop: () => void;
  heard: number;
}
interface Candles {
  s: BarSeries;
  /** When to read next. */
  due: number;
}
interface Listening {
  stop: () => void;
  toldAt: number;
}

export class AlarmWatch {
  private readonly lines = new Map<Source, Line>();
  private readonly candles = new Map<string, Candles>();
  private readonly scans = new Map<string, Listening>();
  private readonly seen = loadSeen();
  private savedAt = 0;
  private readonly catching = new Set<string>();
  private readonly ctrl = new AbortController();
  private readonly off: () => void;
  private readonly guard: number;
  private timer = 0;
  private busy = false;

  constructor() {
    this.off = onAlarms(this.sync);
    window.addEventListener("pagehide", this.save);
    this.sync();
    for (const m of this.priceMarkets()) void this.catchUp(m);
    this.guard = window.setInterval(this.reopenDead, SILENT);
    // Still on their way when the app closed; the engine sends the same key only once.
    for (const f of alarmState().log) if (f.sent === "waiting") this.send(f);
  }

  stop(): void {
    this.ctrl.abort();
    this.off();
    window.clearTimeout(this.timer);
    window.clearInterval(this.guard);
    this.lines.forEach((l) => l.stop());
    this.scans.forEach((l) => l.stop());
    window.removeEventListener("pagehide", this.save);
    this.save();
  }

  private get on(): Alarm[] {
    return alarmState().alarms.filter((a) => a.on);
  }

  private priceMarkets(): string[] {
    return [...new Set(this.on.filter(isPrice).map((a) => a.market))].sort();
  }

  /** Nothing before the alarm was set counts, nor what was already looked at. */
  private from = (a: Alarm) => Math.max(a.since, this.seen[a.id] ?? 0);

  private save = () => {
    this.savedAt = Date.now();
    const ids = new Set(alarmState().alarms.map((a) => a.id));
    for (const id of Object.keys(this.seen)) if (!ids.has(id)) delete this.seen[id];
    saveSeen(this.seen);
  };

  private saw(a: Alarm, t: number): void {
    this.seen[a.id] = Math.max(this.seen[a.id] ?? 0, t);
    if (Date.now() - this.savedAt > MINUTE) this.save();
  }

  /** The alarms changed: open and close what they need, leave the rest alone. */
  private sync = () => {
    if (this.ctrl.signal.aborted) return;
    const markets = this.priceMarkets().map((k) => parseMarketKey(k)!);
    for (const source of ["binance", "hyperliquid"] as const) {
      const list = markets.filter((m) => m.source === source).map((m) => m.symbol);
      const symbols = list.join(",");
      const had = this.lines.get(source);
      if ((had?.symbols ?? "") === symbols) continue;
      had?.stop();
      this.lines.delete(source);
      if (list.length > 0) this.lines.set(source, this.open(source, list, symbols));
    }

    const groups = new Set(this.on.filter(isCandle).map((a) => `${a.market}|${a.rule.tf}`));
    for (const k of this.candles.keys()) if (!groups.has(k)) this.candles.delete(k);
    for (const k of groups) if (!this.candles.has(k)) this.candles.set(k, { s: new BarSeries(CAP), due: 0 });
    this.plan();

    const scans = new Map(this.on.filter(isScan).map((a) => [a.id, a]));
    for (const [id, l] of this.scans) {
      if (scans.has(id)) continue;
      l.stop();
      this.scans.delete(id);
    }
    for (const [id, a] of scans) {
      if (this.scans.has(id)) continue;
      const reader = scannerFor(a.rule.group, a.rule.tf);
      const l: Listening = { stop: () => {}, toldAt: 0 };
      this.scans.set(id, l);
      l.stop = reader.attach((st) => !st.reading && this.scanned(id, l, st.findings), true);
      if (!reader.state.reading) this.scanned(id, l, reader.state.findings);
    }
  };

  // ── levels ──

  private open(source: Source, list: string[], symbols: string): Line {
    const line: Line = { symbols, heard: Date.now(), stop: () => {} };
    const missed = () => list.forEach((symbol) => void this.catchUp(marketKey({ source, symbol })));
    line.stop = streamMany(source, list, "1m", {
      state: () => {},
      gap: missed,
      bar: (symbol, b) => {
        const now = Date.now();
        if (now - line.heard > SILENT) missed();
        line.heard = now;
        this.price(marketKey({ source, symbol }), [{ b, ms: MINUTE }], b.c, now);
      },
    });
    return line;
  }

  /** After twice that long the line may be dead without having said so. */
  private reopenDead = () => {
    for (const [source, l] of [...this.lines]) {
      if (Date.now() - l.heard < 2 * SILENT) continue;
      l.stop();
      const list = l.symbols.split(",");
      this.lines.set(source, this.open(source, list, l.symbols));
      for (const symbol of list) void this.catchUp(marketKey({ source, symbol }));
    }
  };

  /** Looks at candles of one market, the oldest first. */
  private price(market: string, spans: readonly Span[], last: number, now: number): void {
    // While a gap is being read, only that may say what has been looked at.
    const live = !this.catching.has(market);
    for (const a of this.on) {
      if (!isPrice(a) || a.market !== market) continue;
      const { up, level } = a.rule;
      const x = spans.find((s) => reached(up, level, a.since, s));
      if (x) this.fire(a, Math.min(now, x.b.t + x.ms), { kind: "price", up, level, price: last });
      else if (live) this.saw(a, now);
    }
  }

  private async catchUp(market: string): Promise<void> {
    if (this.catching.has(market)) return;
    const mine = this.on.filter((a) => isPrice(a) && a.market === market);
    const from = Math.min(...mine.map(this.from));
    const now = Date.now();
    // A moment ago and in the candle that still runs: the next price tells it all.
    if (mine.length === 0 || (now - from < 5000 && Math.floor(from / MINUTE) === Math.floor(now / MINUTE))) return;
    this.catching.add(market);
    try {
      const spans = await spansSince(parseMarketKey(market)!, from, now, this.ctrl.signal);
      this.catching.delete(market);
      if (!this.ctrl.signal.aborted && spans.length > 0) this.price(market, spans, spans[spans.length - 1].b.c, now);
    } catch {
      // Tried again soon: until then nothing counts as looked at.
      window.setTimeout(() => {
        this.catching.delete(market);
        if (!this.ctrl.signal.aborted) void this.catchUp(market);
      }, MINUTE);
    }
  }

  // ── RSI and averages ──

  private plan(): void {
    window.clearTimeout(this.timer);
    if (this.busy || this.candles.size === 0) return;
    const due = Math.min(...[...this.candles.values()].map((c) => c.due));
    this.timer = window.setTimeout(() => void this.read(), Math.max(0, due - Date.now()));
  }

  private async read(): Promise<void> {
    this.busy = true;
    for (const [key, c] of [...this.candles]) {
      if (c.due > Date.now() || this.ctrl.signal.aborted || !this.candles.has(key)) continue;
      const [market, tf] = key.split("|") as [string, Timeframe];
      const started = Date.now();
      try {
        await this.fill(c.s, parseMarketKey(market)!, tf, this.on.some((a) => a.rule.kind === "line" && a.rule.line === "vwap" && a.market === market && a.rule.tf === tf));
        if (this.ctrl.signal.aborted) return;
        this.closed(key, c.s, TF_MS[tf]);
        c.due = nextRound(started, TF_MS[tf]);
      } catch {
        c.due = Date.now() + MINUTE;
      }
    }
    this.busy = false;
    if (!this.ctrl.signal.aborted) this.plan();
  }

  private async fill(s: BarSeries, m: MarketRef, tf: Timeframe, vwap: boolean): Promise<void> {
    const tfMs = TF_MS[tf];
    const gap = s.n > 0 ? Math.ceil((Date.now() - s.t[s.n - 1]) / tfMs) + 1 : Infinity;
    if (gap >= PAGE_BARS) s.clear();
    s.merge(await fetchBars(m, tf, null, this.ctrl.signal, Math.max(2, Math.min(PAGE_BARS, gap))));
    // Late in the day a thousand minutes do not reach back to its start.
    if (vwap && s.n > 0 && s.t[0] > Math.floor(Date.now() / DAY) * DAY) s.prepend(await fetchBars(m, tf, s.t[0], this.ctrl.signal, CAP - PAGE_BARS));
  }

  private closed(key: string, s: BarSeries, tfMs: number): void {
    const now = Date.now();
    const n = closedCount(s, tfMs, now);
    if (n === 0) return;
    for (const a of this.on) {
      if (!isCandle(a) || `${a.market}|${a.rule.tf}` !== key) continue;
      const r = a.rule;
      const x = crossing(r, s, n, tfMs, this.from(a), a.repeat);
      const end = s.t[n - 1] + tfMs;
      if (x) {
        const base = { up: r.up, level: x.level, price: s.c[x.i], tf: r.tf };
        this.fire(a, s.t[x.i] + tfMs, r.kind === "rsi" ? { kind: "rsi", value: x.value, ...base } : { kind: "line", line: r.line, ...base });
      }
      this.saw(a, end);
    }
  }

  // ── the scanner ──

  private scanned(id: string, l: Listening, findings: readonly Finding[]): void {
    const a = this.on.find((x) => x.id === id);
    if (!a || !isScan(a)) return;
    const { show, tf } = a.rule;
    const from = this.from(a);
    const news = findings.filter((f) => f.at > from).map((f) => ({ f, hits: f.hits.filter((h) => show === "all" || SCAN_KINDS[show].includes(h.kind)) }));
    const hits = news.flatMap(({ f, hits }) => hits.map((h) => ({ market: marketLabel(f.market), kind: h.kind, ...(h.times != null && { times: Number(h.times.toFixed(2)) }), price: f.close })));
    if (hits.length === 0) return;
    // Too soon after the last message: the scanner still lists them after its next round.
    if (Date.now() - l.toldAt < SCAN_PAUSE - ROUND_SLACK) return;
    l.toldAt = Date.now();
    const at = Math.max(...news.filter((x) => x.hits.length > 0).map((x) => x.f.at));
    this.fire(a, at, { kind: "scan", tf, hits: hits.slice(0, SCAN_HITS) });
    this.saw(a, at);
    this.save();
  }

  // ── it went off ──

  private fire(a: Alarm, at: number, what: AlarmWhat): void {
    const f: Fired = { key: `${a.id}:${Math.floor(at / MINUTE)}`, at, market: a.market, what, sent: "waiting" };
    addFired(f);
    if (!a.repeat) switchAlarm(a.id, false);
    if (alarmState().notify) tellDevice(f);
    this.send(f);
  }

  private send(f: Fired): void {
    void sendFired(f).then((sent) => markSent(f.key, sent));
  }
}

/** A notification of the device (the desktop app puts its own in the same place); some phones only allow installed apps to show one. */
export function tellDevice(f: Fired): void {
  try {
    // The desktop app may always notify, but its plugin says "denied" after every start on Windows.
    if (!isTauri() && Notification.permission !== "granted") return;
    const { title, body } = firedText(f);
    const n = new Notification(title, { body, tag: f.key });
    n.onclick = () => {
      window.focus();
      n.close();
    };
  } catch {
    // The list and the note in the window still show it.
  }
}

/** Candles from `from` until now, the oldest first: fine ones where the first long one began too early. */
export async function spansSince(m: MarketRef, from: number, now: number, signal: AbortSignal): Promise<Span[]> {
  const tf = gapTimeframe(now - from, PAGE_BARS);
  const ms = TF_MS[tf];
  const start = Math.floor(from / ms) * ms;
  const read = async (t: Timeframe, before: number | null, span: number) =>
    (await fetchBars(m, t, before, signal, Math.min(PAGE_BARS, Math.ceil(span / TF_MS[t]) + 1))).map((b) => ({ b, ms: TF_MS[t] }));
  const long = (await read(tf, null, now - start)).filter((x) => x.b.t >= start);
  if (tf === "1m" || start === from) return long;
  const fine = await read("1m", start + ms, start + ms - from);
  return [...fine.filter((x) => x.b.t + MINUTE > from), ...long.filter((x) => x.b.t > start)];
}

/**
 * Watches in this window, or waits until the window that does is closed: two
 * open windows must not tell everything twice. Returns the function that ends it.
 */
export function watchAlarms(): () => void {
  let watch: AlarmWatch | null = null;
  let done = () => {};
  const ended = new Promise<void>((r) => (done = r));
  const ctrl = new AbortController();
  const run = async () => {
    // What the own server told meanwhile is not told again.
    if (alarmState().alarms.some((a) => a.away)) await readAway().catch(() => {});
    if (!ctrl.signal.aborted) watch = new AlarmWatch();
    return ended;
  };
  if (navigator.locks) navigator.locks.request("pythia-alarms", { signal: ctrl.signal }, run).catch(() => {});
  else void run();
  return () => {
    ctrl.abort();
    watch?.stop();
    done();
  };
}
