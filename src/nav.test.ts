import { describe, expect, it } from "vitest";
import { NAV, activeTab, isVisible, navFor, resolvePage, tabsFor } from "./nav";

describe("navFor", () => {
  it("keeps simple mode to the beginner destinations", () => {
    expect(navFor("simple").map((n) => n.id)).toEqual(["home", "chart", "trade", "portfolio", "activity", "notifications", "scanner", "ideas", "map", "alarms", "calendar", "position", "tradelog", "tax", "connect", "wallets", "realmoney", "wallet", "pumpfun", "autopilot", "auto", "replay", "bots", "scripts", "research", "predictions", "trends", "cards", "settings", "about"]);
  });

  it("groups simple mode with trading first and practice in a section of its own", () => {
    const sections = [...new Set(navFor("simple").map((n) => n.section))];
    expect(sections).toEqual(["Trade", "Tools", "Accounts", "Automatic", "Practice", "Explore", "Config"]);
    const ids = (s: string) => navFor("simple").filter((n) => n.section === s).map((n) => n.id);
    expect(ids("Trade")).toEqual(["home", "chart", "trade", "portfolio", "activity", "notifications"]);
    expect(ids("Tools")).toEqual(["scanner", "ideas", "map", "alarms", "calendar", "position", "tradelog", "tax"]);
    expect(ids("Practice")).toEqual(["replay", "bots", "scripts"]);
    expect(ids("Explore")).toEqual(["research", "predictions", "trends", "cards"]);
  });

  it("shows everything in advanced mode", () => {
    expect(navFor("advanced")).toEqual(NAV);
  });

  it("never hides the stop-the-money pages from beginners", () => {
    // Home carries the mode banner and the stop button; Settings carries the
    // switch back. Simple mode must always reach both.
    for (const id of ["home", "settings"] as const) {
      expect(navFor("simple").some((n) => n.id === id)).toBe(true);
    }
  });

  it("puts the trading page first after Home; the old Practice page stays merged into Autopilot", () => {
    expect(navFor("simple").slice(0, 2).map((n) => n.id)).toEqual(["home", "chart"]);
    expect(NAV.some((n) => n.id === "practice")).toBe(false);
  });

  it("marks every simple-mode page as not advanced", () => {
    expect(navFor("simple").every((n) => !n.advanced)).toBe(true);
  });

  it("keeps the accounts together, Connect first", () => {
    for (const mode of ["simple", "advanced"] as const) {
      const money = navFor(mode).filter((n) => n.section === "Accounts").map((n) => n.id);
      expect(money).toEqual(["connect", "wallets", "realmoney", "wallet", "pumpfun"]);
    }
    expect(NAV.find((n) => n.id === "realmoney")?.label).toBe("Real money");
  });

  it("tells the two wallets apart by name", () => {
    expect(NAV.find((n) => n.id === "wallet")?.label).toBe("Chartaurus wallet");
    expect(NAV.find((n) => n.id === "wallets")?.label).toBe("Your accounts");
  });
});

describe("isVisible", () => {
  it("hides advanced pages in simple mode and shows them in advanced", () => {
    expect(isVisible("strategies", "simple")).toBe(false);
    expect(isVisible("strategies", "advanced")).toBe(true);
    expect(isVisible("optimizer", "simple")).toBe(false);
  });

  it("shows the always-visible pages in both modes", () => {
    for (const id of ["home", "practice", "autopilot", "realmoney", "activity", "notifications", "predictions", "wallets", "cards", "research", "settings", "about"] as const) {
      expect(isVisible(id, "simple")).toBe(true);
      expect(isVisible(id, "advanced")).toBe(true);
    }
  });
});

describe("resolvePage", () => {
  it("sends the old Practice page to Autopilot", () => {
    expect(resolvePage("practice")).toBe("autopilot");
    expect(resolvePage("home")).toBe("home");
  });
});

describe("bottom tabs", () => {
  it("are the same four short tabs in both modes", () => {
    for (const mode of ["simple", "advanced"] as const) {
      expect(tabsFor(mode).map((t) => t.id)).toEqual(["home", "chart", "trade", "portfolio"]);
    }
    expect(tabsFor("simple").every((t) => t.label.length <= 9)).toBe(true);
  });

  it("light the tab a page belongs to, and More for the rest", () => {
    expect(activeTab("trade")).toBe("trade");
    expect(activeTab("practice")).toBe("more");
    expect(activeTab("settings")).toBe("more");
    expect(activeTab("strategies")).toBe("more");
  });
});
