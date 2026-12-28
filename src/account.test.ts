import { afterEach, describe, expect, it, vi } from "vitest";
import { accountFor, accountState } from "./account";

const live = (connected: string[], demoVenues: string[] = []) => ({ connected, demoVenues }) as Parameters<typeof accountFor>[1];
afterEach(() => {
  vi.unstubAllGlobals();
  vi.resetModules();
});

describe("the account in use", () => {
  it("is the chosen one, whatever is connected", () => {
    expect(accountFor("paper", live(["crypto"]))).toBe("paper");
    expect(accountFor("live", live([]))).toBe("live");
  });

  it("is the own account once one is connected, then a demo, then practice", () => {
    expect(accountFor(null, live(["alpaca"], ["crypto"]))).toBe("live");
    expect(accountFor(null, live([], ["crypto"]))).toBe("demo");
    expect(accountFor(null, live([]))).toBe("paper");
  });

  it("does not take a venue without real orders for an account", () => {
    expect(accountFor(null, live(["polymarket"], ["perps"]))).toBe("paper");
  });

  it("says that real orders are possible only when they are", () => {
    expect(accountState("live", live([]), [])).toMatchObject({ on: false, label: "Not connected" });
    expect(accountState("live", live(["crypto"]), [])).toMatchObject({ on: false, label: "Real account: off" });
    expect(accountState("live", live(["crypto"]), ["crypto"])).toMatchObject({ on: true });
    expect(accountState("paper", live(["crypto"]), ["crypto"]).on).toBe(false);
  });

  it("remembers the choice and ignores nonsense in the store", async () => {
    const kept: Record<string, string> = { "pythia.account": "everything" };
    vi.stubGlobal("localStorage", { getItem: (k: string) => kept[k] ?? null, setItem: (k: string, v: string) => void (kept[k] = v) });
    const a = await import("./account");
    expect(a.chosenAccount()).toBeNull();
    a.chooseAccount("live");
    expect(a.chosenAccount()).toBe("live");
    expect(kept["pythia.account"]).toBe("live");
  });
});
