import { describe, expect, it } from "vitest";
import { fundingText } from "../components/FundingLine";
import { averageRate, dailyCost, perpOf } from "./funding";
import { parsePush } from "./line";

describe("funding and open interest", () => {
  it("looks at the coin's own perp, by the name it has there", () => {
    expect(perpOf({ source: "binance", symbol: "BTCUSDT" }).symbol).toBe("BTC");
    expect(perpOf({ source: "binance", symbol: "PEPEUSDT" }).symbol).toBe("kPEPE");
    expect(perpOf({ source: "hyperliquid", symbol: "xyz:NVDA" }).symbol).toBe("xyz:NVDA");
  });
  it("says who pays, what it costs a day and how big the market is", () => {
    // 0.00125 % an hour are 0.03 % a day.
    expect(dailyCost(0.0000125, 1000)).toBeCloseTo(0.3);
    const [f, o] = fundingText({ funding: 0.0000125, open: 2_100_000_000 }, { rate: -0.0000125, hours: 168 });
    expect(f).toBe("Funding +0.030% a day, buyers pay sellers: $0.30 a day for each $1,000 held. Average of the last 7 days \u22120.030%");
    expect(o).toContain("$2.1B");
    expect(fundingText({ funding: -0.0000125 }, null)[0]).toContain("sellers pay buyers");
    // A perp of a few hours has no week to speak of.
    expect(fundingText({ funding: 0.0000125 }, { rate: 1, hours: 5 })[0]).not.toContain("Average");
    expect(fundingText({}, null)).toEqual([]);
  });
  it("reads only what is a number", () => {
    expect(averageRate([{ fundingRate: "0.1" }, { fundingRate: "0.3" }, null, {}])).toEqual({ rate: 0.2, hours: 2 });
    expect(averageRate({ error: 1 })).toBeNull();
    const p = parsePush("hyperliquid", '{"channel":"activeAssetCtx","data":{"coin":"BTC","ctx":{"prevDayPx":"1","markPx":"2","funding":null}}}');
    expect(p).toEqual({ key: "day|BTC", day: { price: 2, change: 1 } });
  });
});
