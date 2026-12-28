import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import examples from "../../crates/pythia-core/src/engine/alarms_examples.json";
import { addBoth, readAway, removeBoth, switchBoth, whyNotAway, type AwayServer } from "./alarmAway";
import { sendFired } from "./alarmSend";
import { alarmState, switchAlarm, type AlarmWhat } from "./alarmStore";
import { crossing, type CandleRule } from "./alarms";
import { BarSeries } from "./bars";

const NOW = Date.parse("2026-12-28T10:00:30Z");
const M = 60_000;
const BTC = "binance:BTCUSDT";
const price = { kind: "price", up: true, level: 110 } as const;
const what: AlarmWhat = { ...price, price: 111 };

const store = new Map<string, string>();
let asked: { path: string; body: unknown }[] = [];
let answers: Record<string, [number, unknown] | Error> = {};
const view = (p: Partial<AwayServer> = {}): AwayServer => ({ missing: null, max: 30, candleMin: 5, markets: [BTC], frames: { rsi: ["5m", "1h"], vwap: [] }, alarms: [], ...p });

beforeEach(() => {
  vi.useFakeTimers({ now: NOW });
  store.clear();
  asked = [];
  answers = { "": [200, view()], "POST ": [200, { set: true }], "POST /remove": [200, { removed: true }] };
  vi.stubEnv("VITE_PYTHIA_SERVER", "http://127.0.0.1:8787");
  vi.stubGlobal("localStorage", { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => void store.set(k, v) });
  vi.stubGlobal("window", { addEventListener: () => {}, removeEventListener: () => {}, dispatchEvent: () => true });
  vi.stubGlobal("fetch", async (url: string, init: RequestInit) => {
    const path = url.replace("http://127.0.0.1:8787/api/alerts/watch", "");
    asked.push({ path, body: init.body ? JSON.parse(String(init.body)) : null });
    const a = answers[init.method === "POST" ? `POST ${path}` : path];
    if (!a || a instanceof Error) throw a ?? new Error(`not expected: ${path}`);
    return { ok: a[0] < 300, status: a[0], json: async () => a[1] };
  });
  switchAlarm("none", false);
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

const only = () => alarmState().alarms[0];

describe("the same rules as the server", () => {
  it("go off on the same candle (the engine's own tests read the same examples)", () => {
    const s = new BarSeries(1000);
    s.merge(examples.candles.map(([t, h, l, c, v]) => ({ t, o: c, h, l, c, v })));
    for (const x of examples.cases) {
      const got = crossing(x.rule as CandleRule, s, s.n, 5 * M, x.after, x.repeat);
      expect(got && s.t[got.i] + 5 * M).toBe(x.hit?.at ?? null);
      if (got) expect([got.value, got.level]).toEqual([expect.closeTo(x.hit!.value, 5), expect.closeTo(x.hit!.level, 5)]);
    }
  });
});

describe("an alarm the server watches too", () => {
  it("is set on both, and says so when the server does not take it", async () => {
    expect(await addBoth({ market: BTC, rule: price, repeat: false })).toBeNull();
    expect(asked).toEqual([{ path: "", body: { id: only().id, market: BTC, rule: price, repeat: false } }]);
    expect(only()).toMatchObject({ on: true, away: true });

    answers["POST "] = [400, { error: "at most 30 alerts on this server" }];
    expect(await addBoth({ market: BTC, rule: price, repeat: false })).toBe("Your server says: at most 30 alerts on this server. The alert is set on this device only.");
    expect(alarmState().alarms[1]).toMatchObject({ on: true });
    expect(alarmState().alarms[1].away).toBeFalsy();
  });

  it("stays as it is when the server cannot be told that it was switched off or deleted", async () => {
    await addBoth({ market: BTC, rule: price, repeat: false });
    answers["POST /remove"] = new TypeError("offline");
    expect(await switchBoth(only(), false)).toContain("nothing was changed");
    expect(await removeBoth(only())).toContain("nothing was changed");
    expect(only()).toMatchObject({ on: true, away: true });

    answers["POST /remove"] = [200, { removed: true }];
    expect(await switchBoth(only(), false)).toBeNull();
    expect(only().on).toBe(false);
    // Off here means gone there; that is no reason to forget it when it is switched on again.
    await readAway();
    expect(only().away).toBe(true);
    asked = [];
    expect(await switchBoth(only(), true)).toBeNull();
    expect(asked[0].body).toMatchObject({ id: only().id });
    expect(await removeBoth(only())).toBeNull();
    expect(alarmState().alarms).toEqual([]);
  });

  it("asks again when the answer to setting it never came", async () => {
    // It has it, only its answer was lost.
    answers["POST "] = new DOMException("too slow", "TimeoutError");
    const body = () => asked.find((a) => a.body)!.body as AwayServer["alarms"][0];
    Object.defineProperty(answers, "", { get: () => [200, view({ alarms: [{ ...body(), on: true, last: null }] })], configurable: true });
    expect(await addBoth({ market: BTC, rule: price, repeat: false })).toBeNull();
    expect(only().away).toBe(true);
  });

  it("does not promise anything when the server stays silent, and finds out later", async () => {
    answers["POST "] = answers[""] = new TypeError("offline");
    expect(await addBoth({ market: BTC, rule: price, repeat: false })).toContain("shows later whether the server has it");
    expect(only().away).toBeFalsy();
    answers[""] = [200, view({ alarms: [{ id: only().id, market: BTC, rule: price, repeat: false, on: true, last: null }] })];
    await readAway();
    expect(only().away).toBe(true);
  });

  it("takes over once what the server told meanwhile", async () => {
    await addBoth({ market: BTC, rule: price, repeat: false });
    const { id } = only();
    const at = NOW + 60 * M;
    const told = { id, market: BTC, rule: price, repeat: false, on: false, last: { at, what, sent: "quiet" as const } };
    answers[""] = [200, view({ alarms: [told] })];
    await readAway();
    await readAway();
    expect(only().on).toBe(false);
    expect(alarmState().log).toEqual([{ key: `${id}:${Math.floor(at / M)}`, at, market: BTC, what, sent: "quiet" }]);
  });

  it("no longer promises it when another device removed it", async () => {
    await addBoth({ market: BTC, rule: price, repeat: false });
    await readAway();
    expect(only().on).toBe(true);
    expect(only().away).toBeFalsy();
  });

  it("is sent through the route that tells it once", async () => {
    await addBoth({ market: BTC, rule: price, repeat: false });
    asked = [];
    answers["POST /fired"] = [200, { queued: true, already: true, quietNow: true, muted: false }];
    expect(await sendFired({ key: `${only().id}:1`, at: NOW, market: BTC, what, sent: "waiting" })).toBe("quiet");
    expect(asked.map((a) => a.path)).toEqual(["/fired"]);

    // An older server has only the route for all alerts.
    answers["POST /fired"] = [404, null];
    answers["POST http://127.0.0.1:8787/api/alerts/chart"] = [202, { queued: true }];
    expect(await sendFired({ key: `${only().id}:1`, at: NOW, market: BTC, what, sent: "waiting" })).toBe("sent");
  });

  it("is not offered where the server cannot", () => {
    const rsi = (tf: "5m" | "4h") => ({ kind: "rsi", up: true, level: 30, tf }) as const;
    expect(whyNotAway(view(), BTC, price)).toBeNull();
    expect(whyNotAway(view(), BTC, rsi("5m"))).toBeNull();
    expect(whyNotAway(view(), BTC, rsi("4h"))).toContain("only 5m, 1h");
    expect(whyNotAway(view(), "hyperliquid:BTC", price)).toContain("no prices for this market");
    expect(whyNotAway(view({ missing: "chat" }), BTC, price)).toContain("no chat");
  });

  it("says when the server is too old", async () => {
    answers[""] = [404, null];
    await expect(readAway()).rejects.toThrow("older version");
  });
});
