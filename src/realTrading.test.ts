import { beforeEach, describe, expect, it, vi } from "vitest";
import type { LiveConfig, Venue } from "./types";

const engine = vi.hoisted(() => ({ calls: [] as unknown[], handFails: false, armFails: false }));
vi.mock("./live", () => ({
  setLiveConfig: async (c: LiveConfig) => {
    if (engine.armFails) throw new Error("cannot arm: wrong key");
    engine.calls.push({ armed: c.armed, paper: c.paper, dryRun: c.dryRun, venues: c.venues, extendedHours: c.extendedHours });
  },
}));
vi.mock("./ticket", () => ({
  HAND_PHRASE: "TRADE BY HAND",
  setHandLive: async (v: Venue, on: boolean) => {
    if (engine.handFails) throw new Error("no");
    engine.calls.push([v, on]);
  },
}));

import { notNow, switchOnReal, wakesUp } from "./realTrading";

const off = { armed: false, paper: true, dryRun: false, venues: ["alpaca"] as Venue[], timeoutSec: 0, extendedHours: true, connected: ["crypto", "alpaca"] as Venue[] };
const on = { ...off, armed: true, paper: false };
const PHRASE = "TRADE BY HAND";

beforeEach(() => Object.assign(engine, { calls: [], handFails: false, armFails: false }));

describe("switching on real orders by hand", () => {
  it("arms only this account, then allows orders by hand", async () => {
    await switchOnReal("crypto", off, PHRASE);
    expect(engine.calls).toEqual([{ armed: true, paper: false, dryRun: false, venues: ["crypto"], extendedHours: false }, ["crypto", true]]);
  });

  it("keeps what is already armed", async () => {
    await switchOnReal("crypto", on, PHRASE);
    expect(engine.calls[0]).toMatchObject({ venues: ["alpaca", "crypto"], extendedHours: true });
    engine.calls = [];
    await switchOnReal("alpaca", on, PHRASE);
    expect(engine.calls).toEqual([["alpaca", true]]);
  });

  it("does nothing without the phrase, an account, or during a test on the paper endpoint", async () => {
    await expect(switchOnReal("crypto", off, "trade")).rejects.toThrow(PHRASE);
    await expect(switchOnReal("crypto", { ...off, connected: [] }, PHRASE)).rejects.toThrow("Connect");
    await expect(switchOnReal("crypto", { ...off, armed: true }, PHRASE)).rejects.toThrow("test");
    await expect(switchOnReal("crypto", { ...on, dryRun: true }, PHRASE)).rejects.toThrow("test");
    expect(engine.calls).toEqual([]);
    expect(notNow(off, "crypto")).toBeNull();
  });

  it("goes back to where it was when the second lock refuses", async () => {
    engine.handFails = true;
    await expect(switchOnReal("crypto", off, PHRASE)).rejects.toThrow("no");
    expect(engine.calls.map((c) => (c as LiveConfig).armed)).toEqual([true, false]);
  });

  it("never allows orders by hand when the key check fails", async () => {
    engine.armFails = true;
    await expect(switchOnReal("crypto", off, PHRASE)).rejects.toThrow("wrong key");
    expect(engine.calls).toEqual([]);
  });
});

describe("what else would start", () => {
  const strategies = [
    { name: "Trend", state: "live", venueClass: "crypto" },
    { name: "Shares", state: "live", venueClass: "alpaca" },
    { name: "Quiet", state: "paper", venueClass: "crypto" },
  ] as Parameters<typeof wakesUp>[0];
  const pilot = (name: string, mode: string, venue: string, state = "paused", assetClass?: string) => ({ config: { name, mode, venue, assetClass }, state });
  const pilots = [pilot("Real", "live", "kraken"), pilot("Done", "live", "kraken", "finished"), pilot("Paper", "paper", "kraken"), pilot("US", "live", "alpaca"), pilot("Coins there", "live", "alpaca", "running", "crypto")] as unknown as Parameters<typeof wakesUp>[1];

  it("names what was set to real money for this account, and nothing else", () => {
    expect(wakesUp(strategies, pilots, off, "crypto")).toEqual(["Trend", "Real", "Coins there"]);
    expect(wakesUp(strategies, pilots, off, "alpaca")).toEqual(["Shares", "US"]);
  });

  it("names nothing where the account is armed already", () => {
    expect(wakesUp(strategies, pilots, on, "alpaca")).toEqual([]);
  });
});
