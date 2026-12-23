import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { MAX_ALARMS, addAlarm, alarmState, cleanAlarms, switchAlarm, type Alarm, type AlarmRule, type Fired } from "./alarmStore";
import { AlarmWatch, SCAN_PAUSE, spansSince } from "./alarmWatch";
import { crossing, firedText, gapTimeframe, reached, ruleText, wire } from "./alarms";
import { BarSeries, type Bar } from "./bars";
import { sendFired } from "./alarmSend";
import examples from "../../crates/pythia-core/src/alerts_chart_examples.json";

const M = 60_000;
const NOW = Date.UTC(2026, 11, 22, 12, 0, 30);
const bar = (t: number, c: number, h = c, l = c): Bar => ({ t, o: c, h, l, c, v: 1 });

describe("when an alarm goes off", () => {
  it("a level counts from the moment it was set", () => {
    const since = NOW;
    const open = NOW - 30_000;
    // The high of the running candle may be from before; its price is not.
    expect(reached(true, 110, since, { b: bar(open, 100, 120), ms: M })).toBe(false);
    expect(reached(true, 110, since, { b: bar(open, 111), ms: M })).toBe(true);
    expect(reached(true, 110, since, { b: bar(open + M, 100, 120), ms: M })).toBe(true);
    expect(reached(false, 90, since, { b: bar(open + M, 100, 120, 90), ms: M })).toBe(true);
    // Over before it was set: says nothing, however far it went.
    expect(reached(true, 110, since, { b: bar(open - M, 200), ms: M })).toBe(false);
  });

  const s = new BarSeries(400);
  // Falls for 40 candles, then rises: closes above its average once.
  for (let i = 0; i < 80; i++) s.push(bar(i * M, i < 40 ? 200 - i : 160 + (i - 40) * 3));
  const ema: AlarmRule & { kind: "line" } = { kind: "line", up: true, line: "ema9", tf: "1m" };

  it("an average is crossed by a close, once, and only after the alarm was set", () => {
    const x = crossing(ema, s, s.n, M, 0, false)!;
    expect(s.c[x.i - 1]).toBeLessThan(170);
    expect(s.c[x.i]).toBeGreaterThan(x.level);
    expect(crossing(ema, s, s.n, M, s.t[x.i] + M, false)).toBeNull();
    // The candle that is still running does not count.
    expect(crossing(ema, s, x.i, M, 0, false)).toBeNull();
    expect(crossing({ ...ema, up: false }, s, s.n, M, 0, false)).toBeNull();
  });

  it("the RSI goes through its number", () => {
    const x = crossing({ kind: "rsi", up: true, level: 50, tf: "1m" }, s, s.n, M, 0, true)!;
    expect(x.i).toBeGreaterThan(40);
    expect(x.value).toBeGreaterThan(50);
    expect(x.level).toBe(50);
  });

  it("the first candle of a day crosses no VWAP", () => {
    const d = new BarSeries(400);
    const day = Date.UTC(2026, 11, 22);
    d.push({ t: day - 2 * M, o: 10, h: 10, l: 10, c: 10, v: 1 });
    d.push({ t: day - M, o: 10, h: 10, l: 8, c: 8, v: 1 });
    d.push({ t: day, o: 8, h: 8, l: 5, c: 8, v: 1 });
    const vwap = { kind: "line", up: true, line: "vwap", tf: "1m" } as const;
    expect(crossing(vwap, d, 3, M, 0, false)).toBeNull();
    d.push({ t: day + M, o: 8, h: 8, l: 5, c: 5, v: 1 });
    d.push({ t: day + 2 * M, o: 5, h: 9, l: 5, c: 9, v: 1 });
    expect(crossing(vwap, d, 5, M, 0, false)?.i).toBe(4);
  });

  it("a long gap is read in longer candles", () => {
    expect([10 * M, 20 * 60 * M, 5 * 86_400_000, 30 * 86_400_000, 100 * 86_400_000, 900 * 86_400_000].map((g) => gapTimeframe(g, 1000))).toEqual(["1m", "15m", "15m", "1h", "4h", "1d"]);
  });
});

describe("what it says", () => {
  it("in plain words, with the engine's shape on the way out", () => {
    expect(ruleText({ kind: "price", up: true, level: 65000.5 })).toBe("Rises to 65,000.5");
    expect(ruleText({ kind: "scan", group: "shares", tf: "15m", show: "breakout" })).toBe("Shares and more, 15m: breakouts");
    const f: Fired = { key: "a:1", at: NOW, market: "hyperliquid:xyz:NVDA", what: { kind: "price", up: false, level: 180, price: 179.5 }, sent: "waiting" };
    expect(wire(f, NOW + 5 * M + 1)).toMatchObject({ key: "a:1", agoMin: 5, what: f.what });
    expect(firedText(f).title).toBe(`${wire(f, NOW).market} below 180`);
    expect(wire(f, NOW).market).toMatch(/^[\w /.:@-]{1,40}$/);
  });
});

describe("what the engine reads", () => {
  it("is what the app sends (the engine's own tests read the same examples)", () => {
    const markets = ["binance:BTCUSDT", "hyperliquid:xyz:NVDA", "binance:ETHUSDT", ""];
    const sent = examples.map((e, i) => wire({ key: e.key, at: NOW - e.agoMin * M, market: markets[i], what: e.what as Fired["what"], sent: "waiting" }, NOW));
    expect(sent).toEqual(examples);
  });
});

// ── with a browser's parts ──

const store = new Map<string, string>();
let sockets: { url: string; sent: string[]; onopen?: () => void; onmessage?: (e: { data: string }) => void; onclose?: () => void; closed: boolean; readyState: number }[] = [];
let asked: string[] = [];
let answer: (u: URL) => unknown = () => [];

beforeEach(() => {
  vi.useFakeTimers({ now: NOW });
  store.clear();
  sockets = [];
  asked = [];
  answer = () => [];
  const target = { addEventListener: () => {}, removeEventListener: () => {}, dispatchEvent: () => true };
  vi.stubGlobal("localStorage", { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => void store.set(k, v) });
  vi.stubGlobal("window", { ...target, setTimeout: (f: () => void, ms: number) => setTimeout(f, ms), clearTimeout: (id: number) => clearTimeout(id), setInterval: (f: () => void, ms: number) => setInterval(f, ms), clearInterval: (id: number) => clearInterval(id) });
  vi.stubGlobal("document", { hidden: true, ...target });
  vi.stubGlobal("fetch", async (url: string) => {
    asked.push(url);
    const body = answer(new URL(url));
    if (body instanceof Error) throw body;
    return { ok: true, status: 200, headers: new Headers(), json: async () => body };
  });
  vi.stubGlobal(
    "WebSocket",
    class {
      static OPEN = 1;
      sent: string[] = [];
      closed = false;
      readyState = 1;
      constructor(readonly url: string) {
        sockets.push(this);
      }
      send(s: string) {
        this.sent.push(s);
      }
      close() {
        this.closed = true;
      }
    },
  );
  // Whatever an earlier test left in memory.
  switchAlarm("none", false);
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

const push = (symbol: string, t: number, c: number, h = c, l = c) => sockets.at(-1)!.onmessage?.({ data: JSON.stringify({ e: "kline", k: { t, s: symbol, o: `${c}`, h: `${h}`, l: `${l}`, c: `${c}`, v: "1" } }) });
const price = (market: string, up: boolean, level: number) => addAlarm({ market, rule: { kind: "price", up, level }, repeat: false });
const kept = (p: Partial<Alarm> = {}) => {
  store.set("pythia.alarms", JSON.stringify([{ id: "x", market: "binance:BTCUSDT", rule: { kind: "price", up: true, level: 110 }, repeat: false, on: true, since: NOW - 600 * M, ...p }]));
  switchAlarm("none", false);
};

describe("the list", () => {
  it("drops what it cannot read and is bounded", () => {
    const ok = { id: "a", market: "binance:BTCUSDT", rule: { kind: "price", up: true, level: 1 }, on: true, since: 1 };
    expect(cleanAlarms([ok, null, { ...ok, market: "nowhere:X" }, { ...ok, rule: { kind: "price", up: true, level: -1 } }, { ...ok, rule: { kind: "line", up: true, line: "vwap", tf: "1d" } }, { ...ok, since: "x" }])).toHaveLength(1);
    expect(cleanAlarms("x")).toEqual([]);
    for (let i = 0; i < MAX_ALARMS; i++) expect(price("binance:BTCUSDT", true, 100 + i)).toBeNull();
    expect(price("binance:BTCUSDT", true, 5)).toContain("At most");
  });

  it("allows two scanner alarms at a time, also when switching one on again", () => {
    const scan = (tf: "5m" | "15m" | "1h") => addAlarm({ market: "", rule: { kind: "scan", group: "coins", tf, show: "all" }, repeat: true });
    expect([scan("5m"), scan("15m")]).toEqual([null, null]);
    expect(scan("1h")).toContain("At most 2");
    const [first] = alarmState().alarms;
    expect(switchAlarm(first.id, false)).toBeNull();
    expect(scan("1h")).toBeNull();
    expect(switchAlarm(first.id, true)).toContain("At most 2");
  });
});

describe("the watch", () => {
  it("one line per exchange; goes off once, switches off, closes the line", async () => {
    price("binance:BTCUSDT", true, 110);
    price("binance:ETHUSDT", false, 50);
    const w = new AlarmWatch();
    expect(sockets).toHaveLength(1);
    expect(sockets[0].url).toContain("btcusdt@kline_1m");
    sockets[0].onopen?.();
    expect(sockets[0].sent[0]).toContain("ethusdt@kline_1m");
    push("BTCUSDT", NOW - 30_000, 100, 120);
    expect(alarmState().log).toEqual([]);
    push("BTCUSDT", NOW - 30_000, 110.5);
    expect(alarmState().log).toHaveLength(1);
    expect(alarmState().log[0].what).toEqual({ kind: "price", up: true, level: 110, price: 110.5 });
    expect(alarmState().alarms.map((a) => a.on)).toEqual([false, true]);
    // Only the other market is left on a new line.
    expect(sockets[0].closed).toBe(true);
    expect(sockets[1].url).toContain("ethusdt");
    await vi.advanceTimersByTimeAsync(0);
    expect(alarmState().log[0].sent).toBe("none");
    push("ETHUSDT", NOW - 30_000, 49);
    expect(sockets.every((s) => s.closed)).toBe(true);
    expect(asked).toEqual([]);
    w.stop();
  });

  it("tells late what was reached while it was closed", async () => {
    kept();
    store.set("pythia.alarms.seen", JSON.stringify({ x: NOW - 300 * M }));
    const first = Math.floor(NOW / M) * M - 300 * M;
    answer = (u) => Array.from({ length: Number(u.searchParams.get("limit")) }, (_, i) => [first + i * M, "100", i === 40 ? "111" : "101", "99", "100", "1"]);
    const w = new AlarmWatch();
    await vi.advanceTimersByTimeAsync(0);
    expect(asked).toHaveLength(1);
    const [f] = alarmState().log;
    expect(f.at).toBe(first + 41 * M);
    expect(f.what).toMatchObject({ level: 110, price: 100 });
    w.stop();
  });

  it("an alarm set later does not go off for what was before it", async () => {
    kept({ id: "old", rule: { kind: "price", up: true, level: 500 } });
    price("binance:BTCUSDT", true, 110);
    const first = Math.floor(NOW / M) * M - 600 * M;
    answer = () => Array.from({ length: 601 }, (_, i) => [first + i * M, "100", "105", "99", i === 300 ? "120" : "100", "1"]);
    const w = new AlarmWatch();
    await vi.advanceTimersByTimeAsync(0);
    expect(asked).toHaveLength(1);
    expect(alarmState().log).toEqual([]);
    w.stop();
  });

  it("asks again when the gap could not be read", async () => {
    kept();
    answer = () => new TypeError("offline");
    const w = new AlarmWatch();
    await vi.advanceTimersByTimeAsync(0);
    const tried = asked.length;
    push("BTCUSDT", NOW - 30_000, 100);
    const t = Math.floor(NOW / M) * M;
    answer = () => [[t - M, "100", "112", "99", "100", "1"]];
    await vi.advanceTimersByTimeAsync(M + 1000);
    expect(asked.length).toBeGreaterThan(tried);
    expect(alarmState().log).toHaveLength(1);
    w.stop();
  });

  it("opens a silent line again and reads what it missed; sends what was still on its way", async () => {
    store.set("pythia.alarms.log", JSON.stringify([{ key: "w:1", at: NOW - M, market: "binance:BTCUSDT", what: { kind: "price", up: true, level: 1, price: 1 }, sent: "waiting" }]));
    price("binance:BTCUSDT", true, 110);
    const w = new AlarmWatch();
    await vi.advanceTimersByTimeAsync(0);
    expect(alarmState().log[0].sent).toBe("none");
    push("BTCUSDT", NOW - 30_000, 100);
    const t = Math.floor(NOW / M) * M;
    answer = () => [[t + M, "100", "115", "99", "100", "1"]];
    await vi.advanceTimersByTimeAsync(3 * M);
    expect(sockets).toHaveLength(1);
    await vi.advanceTimersByTimeAsync(2 * M);
    expect(sockets).toHaveLength(2);
    expect(sockets[0].closed).toBe(true);
    expect(alarmState().log[0]).toMatchObject({ at: t + 2 * M, what: { level: 110 } });
    w.stop();
  });

  it("reads indicators once after each close, not in between", async () => {
    addAlarm({ market: "binance:BTCUSDT", rule: { kind: "rsi", up: true, level: 50, tf: "5m" }, repeat: true });
    const m5 = 5 * M;
    let last = 100;
    answer = (u) => {
      const open = Math.floor(Date.now() / m5) * m5;
      const n = Number(u.searchParams.get("limit"));
      return Array.from({ length: n }, (_, i) => {
        const t = open - (n - 1 - i) * m5;
        const c = t >= NOW - 30_000 ? last : 200 - ((t / m5) % 1000) / 10;
        return [t, `${c}`, `${c}`, `${c}`, `${c}`, "1"];
      });
    };
    last = 260;
    const w = new AlarmWatch();
    await vi.advanceTimersByTimeAsync(4 * M);
    expect(asked).toHaveLength(1);
    expect(asked[0]).toContain("limit=1000");
    // The candle that jumped is closed at 12:05.
    expect(alarmState().log).toEqual([]);
    await vi.advanceTimersByTimeAsync(M);
    expect(asked).toHaveLength(2);
    expect(Number(new URL(asked[1]).searchParams.get("limit"))).toBeLessThan(5);
    expect(alarmState().log).toHaveLength(1);
    expect(alarmState().log[0]).toMatchObject({ at: Date.UTC(2026, 11, 22, 12, 5), what: { kind: "rsi", up: true, level: 50, tf: "5m" } });
    await vi.advanceTimersByTimeAsync(m5);
    expect(asked).toHaveLength(3);
    expect(alarmState().log).toHaveLength(1);
    expect(alarmState().alarms[0].on).toBe(true);
    expect(sockets).toEqual([]);
    w.stop();
    await vi.advanceTimersByTimeAsync(m5);
    expect(asked).toHaveLength(3);
  });

  it("gathers the scanner's hits, also with the window hidden", async () => {
    addAlarm({ market: "", rule: { kind: "scan", group: "coins", tf: "5m", show: "breakout" }, repeat: true });
    const m5 = 5 * M;
    const breaks = new Map<number, number>();
    answer = (u) => {
      if (u.pathname.endsWith("24hr")) return [{ symbol: "AAAUSDT", openPrice: "90", lastPrice: "100", highPrice: "110", lowPrice: "80", quoteVolume: "1000" }];
      const open = Math.floor(Date.now() / m5) * m5;
      const n = Number(u.searchParams.get("limit"));
      return Array.from({ length: n }, (_, i) => {
        const t = open - (n - 1 - i) * m5;
        const c = breaks.get(t) ?? 100;
        return [t, "100", `${Math.max(101, c)}`, `${Math.min(99, c)}`, `${c}`, "10"];
      });
    };
    const base = Math.floor(NOW / m5) * m5;
    [105, 95, 110].forEach((c, k) => breaks.set(base + k * m5, c));
    const w = new AlarmWatch();
    await vi.advanceTimersByTimeAsync(M);
    expect(alarmState().log).toEqual([]);
    await vi.advanceTimersByTimeAsync(m5);
    expect(alarmState().log).toHaveLength(1);
    expect(alarmState().log[0].what).toMatchObject({ kind: "scan", tf: "5m", hits: [{ market: "AAA/USDT", kind: "high", price: 105 }] });
    // The next two within ten minutes come together.
    await vi.advanceTimersByTimeAsync(SCAN_PAUSE + M);
    const [second, ...rest] = alarmState().log;
    expect(rest).toHaveLength(1);
    expect(second.what.kind === "scan" && second.what.hits.map((h) => h.price).sort()).toEqual([110, 95]);
    w.stop();
  });

  it("reads the first long candle of a gap in minutes", async () => {
    const from = NOW - 48 * 60 * M;
    answer = (u) => {
      const ms = u.searchParams.get("interval") === "1m" ? M : 15 * M;
      const end = Number(u.searchParams.get("endTime") ?? NOW);
      const n = Number(u.searchParams.get("limit"));
      const lastOpen = Math.floor(end / ms) * ms;
      return Array.from({ length: n }, (_, i) => [lastOpen - (n - 1 - i) * ms, "1", "1", "1", "1", "1"]);
    };
    const spans = await spansSince({ source: "binance", symbol: "BTCUSDT" }, from, NOW, new AbortController().signal);
    expect(spans[0].b.t + spans[0].ms).toBeGreaterThan(from);
    expect(spans[0].b.t).toBeLessThanOrEqual(from);
    for (let i = 1; i < spans.length; i++) expect(spans[i].b.t).toBe(spans[i - 1].b.t + spans[i - 1].ms);
    expect(spans.at(-1)!.b.t + 15 * M).toBeGreaterThan(NOW);
  });
});

describe("sending", () => {
  const f: Fired = { key: "a:1", at: NOW, market: "binance:BTCUSDT", what: { kind: "price", up: true, level: 1, price: 1 }, sent: "waiting" };
  const server = (...answers: ([number, unknown] | Error)[]) => {
    vi.stubEnv("VITE_PYTHIA_SERVER", "http://127.0.0.1:8787");
    const bodies: string[] = [];
    vi.stubGlobal("fetch", async (url: string, init: RequestInit) => {
      expect(url).toBe("http://127.0.0.1:8787/api/alerts/chart");
      bodies.push(String(init.body));
      const a = answers.shift()!;
      if (a instanceof Error) throw a;
      return { ok: a[0] < 300, status: a[0], json: async () => a[1] };
    });
    return bodies;
  };
  afterEach(() => void vi.unstubAllEnvs());

  it("says what became of it", async () => {
    server([202, { queued: true, quietNow: false, muted: false }], [202, { queued: true, quietNow: true, muted: false }], [202, { queued: true, quietNow: true, muted: true }], [200, { queued: false, reason: "off" }], [409, {}], [429, {}], [404, {}]);
    const got = [];
    for (let i = 0; i < 7; i++) got.push(await sendFired(f));
    expect(got).toEqual(["sent", "quiet", "muted", "off", "none", "limit", "failed"]);
  });

  it("tries again with the same key, a few times", async () => {
    const bodies = server(new TypeError("offline"), [503, {}], [202, { queued: true }]);
    const got = sendFired(f);
    await vi.advanceTimersByTimeAsync(60_000);
    expect(await got).toBe("sent");
    expect(bodies.map((b) => JSON.parse(b).key)).toEqual(["a:1", "a:1", "a:1"]);
  });
});
