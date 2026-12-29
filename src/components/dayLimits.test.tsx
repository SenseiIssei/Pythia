import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { TicketPreview, TicketRequest } from "../ticket";
import { MAX_ITEMS, MAX_TEXT, STARTER, allTicked, checklist, cleanList, saveChecklist } from "../trading/checklist";
import { dayText, readRules } from "./DayLimits";
import { PreviewSheet } from "./OrderTicket";

// A sheet is drawn into the page itself; here it stays where it is written.
vi.mock("react-dom", async (load) => ({ ...(await load<object>()), createPortal: (x: unknown) => x }));

describe("limits for a day", () => {
  it("read an empty field as no limit and refuse what is no number", () => {
    expect(readRules("50", "3")).toEqual({ maxLossUsd: 50, maxBuys: 3 });
    expect(readRules("", " ")).toEqual({ maxLossUsd: undefined, maxBuys: undefined });
    for (const [a, b] of [["abc", ""], ["-5", ""], ["0", ""], ["", "2.5"], ["", "0"], ["", "x"]]) expect(typeof readRules(a, b), `${a}|${b}`).toBe("string");
  });
  it("are named in words", () => {
    expect(dayText({})).toBe("none");
    expect(dayText({ maxLossUsd: 50, maxBuys: 1 })).toBe("stop after a loss of $50, at most 1 buy");
  });
});

describe("the checklist", () => {
  beforeEach(() => {
    const kept = new Map<string, string>();
    vi.stubGlobal("localStorage", { getItem: (k: string) => kept.get(k) ?? null, setItem: (k: string, v: string) => kept.set(k, v) });
    vi.stubGlobal("document", { body: null });
    saveChecklist([]);
  });
  afterEach(() => void vi.unstubAllGlobals());
  it("keeps short, different lines and not too many", () => {
    expect(cleanList(["a", " a ", "", 7, "x".repeat(500)])).toEqual(["a", "x".repeat(MAX_TEXT)]);
    expect(cleanList(Array.from({ length: 40 }, (_, i) => `${i}`))).toHaveLength(MAX_ITEMS);
    expect(cleanList("no list")).toEqual([]);
    saveChecklist(STARTER);
    expect(checklist()).toEqual(STARTER);
  });
  it("is done when every line is ticked", () => {
    expect(allTicked([], new Set())).toBe(true);
    expect(allTicked(["a", "b"], new Set(["a"]))).toBe(false);
    expect(allTicked(["a", "b"], new Set(["a", "b", "old line"]))).toBe(true);
  });

  const p: TicketPreview = { token: "t", expiresMs: 1, symbol: "BTC/USD", venue: "kraken", qty: 1, price: 1, estPrice: 1, notional: 1, fee: 0, slippage: 0, total: 1, checks: [], warnings: [], needsKeyConsent: false };
  const r: TicketRequest = { marketId: "crypto:BTC/USD", side: "buy", kind: "market", route: "live" };
  const sheet = (request: TicketRequest, ticked: ReadonlySet<string>, more: Partial<TicketPreview> = {}) =>
    renderToStaticMarkup(<PreviewSheet p={{ ...p, ...more }} request={request} busy={false} ticked={ticked} onTick={() => {}} onAgain={() => {}} onClose={() => {}} onSent={() => {}} />);
  const send = (html: string) => html.match(/<button[^>]*>(?:Buy|Sell) for real<\/button>/)![0];

  it("holds the button of a buy until it is ticked, and never that of a sale", () => {
    saveChecklist(["my line"]);
    expect(send(sheet(r, new Set()))).toContain("disabled=");
    expect(send(sheet(r, new Set(["my line"])))).not.toContain("disabled=");
    const sale = sheet({ ...r, side: "sell" }, new Set());
    expect(sale).not.toContain("my line");
    expect(send(sale)).not.toContain("disabled=");
  });
  it("cannot send several targets the engine did not answer for", () => {
    const targets = [{ price: 2, pct: 50 }, { price: 3, pct: 50 }];
    const lost = sheet({ ...r, targets }, new Set());
    expect(lost).toContain("they would be lost");
    expect(lost).not.toContain("Buy for real");
    const known = targets.map((t) => ({ ...t, qty: 0.5, fee: 0, result: 1 }));
    expect(send(sheet({ ...r, targets }, new Set(), { atTargets: known }))).not.toContain("disabled=");
    // One target for all of it comes back as the ordinary one.
    expect(send(sheet({ ...r, targets: [{ price: 2, pct: 100 }] }, new Set(), { atTarget: 1 }))).not.toContain("disabled=");
  });
});
