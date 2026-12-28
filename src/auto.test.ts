import { describe, expect, it } from "vitest";
import { binanceSymbol, capsFor, closesOf, draftProblem, forecastLines, pastOf, planWords, whyNotLive, type Forecast, type PlanKind } from "./auto";
import { marketLabel } from "./ticket";
import type { Gate, Passport } from "./types";

const sym = (id: string) => id.replace("crypto:", "");
const caps = capsFor(25, "week");

describe("auto plans", () => {
  it("words a plan in one line", () => {
    expect(planWords({ kind: "buy", marketId: "crypto:BTC/USD", usd: 25, every: "week" }, sym)).toBe("Buy $25.00 of BTC/USD every week");
    expect(planWords({ kind: "trail", marketId: "crypto:ETH/USD", pct: 10 }, sym)).toBe("Stop 10% under the highest price of ETH/USD");
    const mix: PlanKind = { kind: "mix", targets: [{ marketId: "crypto:BTC/USD", pct: 60 }, { marketId: "crypto:ETH/USD", pct: 40 }], bandPct: 5, every: "month" };
    expect(planWords(mix, sym)).toContain("60% BTC/USD, 40% ETH/USD");
  });

  it("fits the caps to the schedule and finds what a draft lacks", () => {
    expect(caps).toEqual({ perOrderUsd: 25, perDayUsd: 25, perMonthUsd: 125 });
    expect(draftProblem({ kind: "buy", marketId: "x", usd: 25, every: "week" }, caps)).toBeNull();
    expect(draftProblem({ kind: "buy", marketId: "x", usd: 30, every: "week" }, caps)).toMatch(/cap per order/);
    expect(draftProblem({ kind: "buy", marketId: "x", usd: Number.NaN, every: "week" }, caps)).toMatch(/amount/);
    expect(draftProblem({ kind: "buy", marketId: "x", usd: 25, every: "week" }, { ...caps, perDayUsd: 10 })).toMatch(/grow/);
    const mix = (a: number, b: number, idB = "y"): PlanKind => ({ kind: "mix", targets: [{ marketId: "x", pct: a }, { marketId: idB, pct: b }], bandPct: 5, every: "week" });
    expect(draftProblem(mix(60, 30), caps)).toMatch(/90%/);
    expect(draftProblem(mix(50, 50, "x"), caps)).toMatch(/twice/);
    expect(draftProblem(mix(50, 50), caps)).toBeNull();
    expect(draftProblem({ kind: "trail", marketId: "x", pct: 0.5 }, { perOrderUsd: 0, perDayUsd: 0, perMonthUsd: 0 })).toMatch(/1% to 50%/);
    expect(draftProblem({ kind: "trail", marketId: "x", pct: 10 }, { perOrderUsd: 0, perDayUsd: 0, perMonthUsd: 0 })).toBeNull();
  });

  it("reads past daily prices from Binance and keeps only real ones", () => {
    expect(binanceSymbol("BTC/USD")).toBe("BTCUSDT");
    expect(pastOf("crypto:BTC/USD", "BTC/USD")).toEqual({ source: "binance", symbol: "BTCUSDT" });
    expect(pastOf("alpaca:AAPL", "AAPL")).toEqual({ source: "alpaca", symbol: "AAPL" });
    expect(pastOf("alpaca:BTC/USD", "BTC/USD")).toEqual({ source: "binance", symbol: "BTCUSDT" });
    expect(marketLabel({ venue: "alpaca", symbol: "BTC/USD" })).toBe("BTC/USD (Alpaca)");
    expect(marketLabel({ venue: "alpaca", symbol: "AAPL" })).toBe("AAPL");
    expect(marketLabel({ venue: "crypto", symbol: "BTC/USD" })).toBe("BTC/USD");
    expect(closesOf([1, 2, 3, 4], [10, 0, Number.NaN, 12], 4)).toEqual([
      [1, 10],
      [4, 12],
    ]);
  });

  it("shows costs, the worst moment and the worst year, and says it is the past", () => {
    const f: Forecast = {
      runsPerYear: 52,
      costBps: 30,
      costYearUsd: 3.9,
      sim: { fromMs: 0, toMs: 86_400_000 * 400, paidUsd: 1_000, valueUsd: 900, trades: 40, costsUsd: 3, worstPct: -30, worstMs: 86_400_000 * 100, maxFallPct: -45 },
      worstYear: { fromMs: 0, toMs: 86_400_000 * 365, resultPct: -38 },
    };
    const lines = forecastLines(f, { kind: "buy", marketId: "x", usd: 25, every: "week" });
    expect(lines[0]).toBe("About $3.90 a year in fees and spread (0.30% an order, up to 52 runs a year).");
    expect(lines.join(" ")).toMatch(/worth \$900\.00/);
    expect(lines.some((l) => l.startsWith("Worst moment"))).toBe(true);
    expect(lines.some((l) => l.startsWith("Worst year to have started"))).toBe(true);
    expect(lines[lines.length - 1]).toMatch(/not a forecast/);
    expect(forecastLines({ runsPerYear: 12, costBps: 10, costYearUsd: 1 }, { kind: "buy", marketId: "x", usd: 10, every: "month" })).toContain("No past prices to try it on.");
  });

  it("says in one sentence why a strategy does not trade real money yet", () => {
    const p = (o: Partial<Passport>): Passport => ({ strategyId: "s", gates: [], liveReady: false, stale: false, ...o });
    expect(whyNotLive(p({ liveReady: true }))).toBeNull();
    expect(whyNotLive(undefined)).toMatch(/have not run/);
    expect(whyNotLive(p({ stale: true }))).toMatch(/other settings/);
    expect(whyNotLive(p({ blockedReason: "Gate 3 failed: fewer than 30 trades." }))).toBe("Not with real money yet: gate 3 failed: fewer than 30 trades.");
    const gates: Gate[] = [
      { id: 1, name: "a", status: "pass", reason: "", measure: "", unit: "count" },
      { id: 2, name: "b", status: "fail", reason: "", measure: "", unit: "count" },
    ];
    expect(whyNotLive(p({ gates }))).toBe("Not with real money yet: 1 of its 2 checks are not passed.");
  });
});
