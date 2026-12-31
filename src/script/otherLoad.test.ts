import { afterEach, describe, expect, it, vi } from "vitest";
import { PALETTES, SERIES } from "../design/tokens";
import { BarSeries } from "../trading/bars";
import type { MarketRef } from "../trading/feeds";
import { LiveScript } from "./live";
import { OtherStore } from "./otherLoad";
import { tryScript } from "./trial";

const H = 3_600_000;
const BTC: MarketRef = { source: "binance", symbol: "BTCUSDT" };
const price = (t: number) => 100 + Math.sin(t / H / 9) * 10;
let now = Date.UTC(2026, 5, 10, 12, 30);
let asked: string[] = [];
let broken = false;

/** An exchange that knows every candle up to `now`. */
function exchange(url: string) {
  asked.push(url);
  if (broken) return Promise.reject(new TypeError("offline"));
  const q = new URL(url).searchParams;
  const ms = { "1h": H, "1d": 24 * H }[q.get("interval")!]!;
  const last = Math.floor(Math.min(now, Number(q.get("endTime") ?? now)) / ms) * ms;
  const rows = [];
  for (let k = Number(q.get("limit")) - 1; k >= 0; k--) {
    const t = last - k * ms;
    const c = price(Math.min(now, t + ms));
    rows.push([t, price(t), Math.max(price(t), c) + 1, Math.min(price(t), c) - 1, c, 5, 0, 0, 0, 2]);
  }
  return Promise.resolve(new Response(JSON.stringify(rows)));
}
const chart = (n: number) => {
  const s = new BarSeries(n + 50);
  const last = Math.floor(now / H) * H;
  for (let k = n - 1; k >= 0; k--) {
    const t = last - k * H;
    s.push({ t, o: price(t), h: price(t) + 2, l: price(t) - 2, c: price(Math.min(now, t + H)), v: 5 });
  }
  return s;
};
const settle = () => vi.waitFor(() => undefined, { timeout: 50 }).then(() => new Promise((r) => setTimeout(r, 20)));

afterEach(() => {
  vi.unstubAllGlobals();
  asked = [];
  broken = false;
  now = Date.UTC(2026, 5, 10, 12, 30);
});

describe("candles a script asks for", () => {
  const TEXT = '//@version=6\nindicator("d", overlay = true)\nplot(request.security("ETHUSDT", "D", close))\nplot(request.security("ETHUSDT", "D", close[1]))';
  it("are read once, drawn when here, and read again when a day is over", async () => {
    vi.stubGlobal("fetch", exchange);
    const store = new OtherStore(() => now);
    const redraw = vi.fn();
    const x = new LiveScript(TEXT, {}, "BTC/USDT", undefined, BTC, redraw, store);
    const s = chart(200);
    const see = () => {
      while (!x.ready(s, H));
      return x.values(s.n - 1, PALETTES.light, SERIES.light).map((v) => v.value);
    };
    expect(see()).toEqual([NaN, NaN]);
    await settle();
    expect(redraw).toHaveBeenCalled();
    const today = Date.UTC(2026, 5, 10);
    expect(see()[0]).toBeCloseTo(price(today), 9);
    expect(see()[1]).toBeCloseTo(price(today - 24 * H), 9);
    const reads = asked.length;
    for (let k = 0; k < 20; k++) see();
    await settle();
    expect(asked.length).toBe(reads);

    now = today + 24 * H + 60_000;
    for (let t = today + 13 * H; t <= today + 24 * H; t += H) s.push({ t, o: price(t), h: price(t) + 2, l: price(t) - 2, c: price(t + H), v: 5 });
    see();
    await settle();
    expect(see()[0]).toBeCloseTo(price(today + 24 * H), 9);
    expect(asked.length).toBe(reads + 1);
  });

  it("says when they cannot be had, once, and goes on by itself later", async () => {
    vi.stubGlobal("fetch", exchange);
    broken = true;
    const store = new OtherStore(() => now);
    const told: (string | null)[] = [];
    const x = new LiveScript(TEXT, {}, "BTC/USDT", (e) => told.push(e?.message ?? null), BTC, undefined, store);
    const s = chart(100);
    const go = async () => {
      while (!x.ready(s, H));
      await settle();
      while (!x.ready(s, H));
      await settle();
    };
    await go();
    await go();
    expect(told.filter(Boolean)).toEqual(["The candles of ETH/USDT could not be read. The exchange cannot be reached. Check your connection."]);
    broken = false;
    now += 31_000;
    await go();
    expect(told.at(-1)).toBeNull();
  });

  it("are there in a test on past prices", async () => {
    vi.stubGlobal("fetch", exchange);
    const s = chart(3000);
    const got = await tryScript(
      '//@version=6\nstrategy("two lengths")\nd = request.security(syminfo.tickerid, "D", ta.sma(close, 3))\nif close > d\n    strategy.entry("L", strategy.long)\nelse\n    strategy.close("L")',
      {},
      "BTC/USDT",
      s,
      "1h",
      { costBps: 10, shorts: false, market: BTC },
      undefined,
      20,
    );
    expect(got!.first.trades).toBeGreaterThan(5);
    expect(asked.every((u) => u.includes("interval=1d"))).toBe(true);
  });
});
