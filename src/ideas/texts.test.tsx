// @ts-expect-error Node types are not part of the app's own set; the tests run in Node.
import { readFileSync } from "node:fs";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { PositionView } from "../types";
import type { HandStatus } from "../ticket";
import { NO_HAND } from "../ticket";
import { allEvents } from "../trading/events";
import type { Holding } from "../trading/portfolio";
import { ALL_ROW, EVIDENCE, EVIDENCE_FILE, NO_EDGE_TEXT } from "./evidence";
import type { Idea } from "./log";
import { ownNotes, soonNotes } from "./own";
import { RULES, type RuleId } from "./rules";
import { DOWN_WORDS, RULE_NAME, againstIt, askText, asText, forIt, measured, numbersOf, priceText, scoreText, whatText } from "./words";

const mode = vi.hoisted(() => ({ live: "native" }));
vi.mock("../live", async (load) => ({ ...(await load<object>()), liveMode: () => mode.live }));
const { ticketFor } = await import("./IdeaSheet");

const AT = Date.UTC(2027, 0, 12, 20);
const idea = (rule: RuleId, over: Partial<Idea> = {}): Idea => ({
  id: "a", m: "binance:SOLUSDT", rule, also: [], at: AT, bar: AT, p: 100, u: 1, c: 10.5, up: true, vol: 2, day: 0.01, r: null, twin: { m: "binance:ADAUSDT", p: 1, u: 0.01, c: 11, r: null }, ...over,
});

// Read before the tests: on a busy disk a big file can take longer than a test may.
const LINES: string[] = readFileSync(EVIDENCE_FILE, "utf8").split("\n");

describe("the measured results", () => {
  it.each([...RULES, "all"] as const)("%s: the numbers stand in the lab's own file", (r) => {
    for (const [begins, has] of r === "all" ? [ALL_ROW] : EVIDENCE[r].rows) {
      const row = LINES.find((l) => l.startsWith(begins));
      expect(row, begins).toBeDefined();
      for (const n of has) expect(row).toContain(n);
      // The last four columns are the conditions fixed before the test.
      if (r !== "all") expect(EVIDENCE[r].passed).toBe(row!.endsWith("| yes | yes | yes | yes |"));
    }
  });
  it("the sentences say those numbers", () => {
    // "| rule | cases | net bps |" and "| by lot | lead |", all of them losses.
    for (const r of [...RULES, "all"] as const) {
      const [begins, [has]] = r === "all" ? ALL_ROW : EVIDENCE[r].rows[0];
      const [, , cases, net] = begins.split("|").map((x) => x.trim());
      const [lot, lead] = has.split("|").map((x) => x.trim()).filter(Boolean);
      const text = r === "all" ? NO_EDGE_TEXT : EVIDENCE[r].result;
      const lost = (bps: string) => `${(-Number(bps) / 100).toFixed(2)} %`;
      expect(text).toContain(cases);
      expect(text).toContain(`lost ${lost(net)}`);
      expect(text).toContain(lost(lot));
      expect(/worse than chance/.test(text)).toBe(Number(lead) < 0);
    }
  });
});

describe("the words", () => {
  const soon = allEvents().filter((e) => e.t > AT && e.t < AT + 86_400_000);
  const texts = RULES.flatMap((r) => {
    const x = idea(r, { also: RULES.filter((o) => o !== r), up: false, vol: 0.5, day: 0.2, name: "Double bottom up" });
    return [whatText(x), ...forIt(x), ...againstIt(x, soon), measured(x).tested, measured(x).result, RULE_NAME[r], DOWN_WORDS[r], asText(x, soon, "none")];
  });

  it("never tell anybody to trade and promise nothing", () => {
    for (const t of texts) {
      expect(t).not.toMatch(/buy now|sell now|you should|we recommend|guarantee|will rise|will go up|safe|strong buy|opportunity/i);
      expect(t).not.toMatch(/[\u2013\u2014]/);
    }
  });

  it("always say what speaks against it, with costs and what is due", () => {
    for (const r of RULES) expect(againstIt(idea(r), []).slice(0, 2).join(" ")).toMatch(/this rule lost money after costs.*Fees and spread take 3 % of the gain/);
    expect(soon.length).toBeGreaterThan(0);
    expect(againstIt(idea("move", { up: false, vol: 0.5, day: 0.2 }), soon).join(" ")).toMatch(/points down.*Less was traded.*already rose 20\.0 %.*US inflation \(CPI\) comes out within a day/);
  });

  it("say it when a coin swings so much that the stop is far away", () => {
    expect(againstIt(idea("move", { u: 5 }), []).join(" ")).toContain("at the stop 20 % of the amount is gone");
    expect(againstIt(idea("move"), []).join(" ")).not.toContain("swings a lot");
  });

  it("show the result of the very pattern when it was measured", () => {
    expect(measured(idea("pattern", { stats: "target reached in 35.8 %" })).result).toBe("This one pattern: target reached in 35.8 %");
  });

  it("give stop and target after costs", () => {
    const n = numbersOf(idea("breakout"));
    expect([n.entry, n.stop, n.target]).toEqual([100, 96, 106]);
    expect(n.atStop).toBeCloseTo(-0.04 - 0.00105 * 1.96, 9);
    expect(n.atTarget).toBeCloseTo(0.06 - 0.00105 * 2.06, 9);
  });

  it("keep the prices of small coins apart", () => {
    expect(priceText(0.00001234)).toBe("$0.00001234");
    expect(priceText(0.00001219)).not.toBe(priceText(0.00001234));
    expect(priceText(0.5)).toBe("$0.5000");
    expect(priceText(1234.5)).toBe("$1,234.50");
  });

  it("report a bad score as plainly as a good one", () => {
    const s = { n: 50, hit: 0.3, twinHit: 0.4, net: -0.004, twinNet: -0.001 };
    expect(scoreText(null)).toMatch(/None is finished/);
    expect(scoreText({ ...s, n: 5, lead: null })).toMatch(/30 %, random entries 40 %.*lost 0\.40 % on average.*too few/);
    expect(scoreText({ ...s, lead: [-0.006, -0.0001] })).toMatch(/worse than random/);
    expect(scoreText({ ...s, lead: [-0.006, 0.001] })).toMatch(/can be plain luck/);
    expect(scoreText({ ...s, lead: [0.001, 0.002] })).toMatch(/better than random.*nothing certain/);
  });

  it("fit into one question to the own model, which may not draft or advise", () => {
    const longest = Math.max(...RULES.map((r) => askText(asText(idea(r, { also: RULES.filter((o) => o !== r), stats: "x".repeat(300), up: false, vol: 0.5, day: 0.2 }), soon, "y".repeat(300))).length));
    expect(longest).toBeLessThan(4000);
    expect(askText(NO_EDGE_TEXT)).toMatch(/Do not tell the reader to buy or sell/);
  });
});

describe("the way to the order window", () => {
  // As if this rule had passed; the others stay as they are.
  beforeEach(() => void (EVIDENCE.breakout.passed = true));
  afterEach(() => void (EVIDENCE.breakout.passed = false));
  it("is there only for a rule that passed our test", () => {
    const sol = [{ id: "crypto:SOL", venue: "crypto", symbol: "SOL/USD" }] as never;
    expect(ticketFor(idea("breakout"), sol, 100)).toHaveProperty("prefill");
    for (const r of RULES.filter((x) => x !== "breakout")) expect(ticketFor(idea(r), sol, 100)).toEqual({ why: "No order button here: this rule lost money in our test." });
    EVIDENCE.breakout.passed = false;
    expect(ticketFor(idea("breakout"), sol, 100)).toHaveProperty("why");
  });
  const markets = [{ id: "crypto:SOL", venue: "crypto", symbol: "SOL/USD" }] as never;
  it("fills in a waiting buy with stop and target, and names no account", () => {
    mode.live = "native";
    const t = ticketFor(idea("breakout", { p: 100.123456, u: 1 }), markets, 100);
    expect(t).toEqual({ prefill: { marketId: "crypto:SOL", side: "buy", kind: "limit", price: 100.123, stopLoss: 96.1235, takeProfit: 106.123 } });
  });
  it("says why not", () => {
    expect(ticketFor(idea("breakout", { m: "binance:XYZUSDT" }), markets, null)).toEqual({ why: "Chartaurus does not trade this coin." });
    expect(ticketFor(idea("breakout"), markets, 95)).toHaveProperty("why");
    expect(ticketFor(idea("breakout", { r: { how: "stop", net: -0.04 } }), markets, 100)).toHaveProperty("why");
    mode.live = "none";
    expect(ticketFor(idea("breakout"), markets, 100)).toHaveProperty("why");
    mode.live = "native";
  });
});

describe("facts about one's own positions", () => {
  const p = (over: Partial<PositionView>): PositionView =>
    ({ key: "k", book: "hand", marketId: "crypto:SOL", venue: "crypto", symbol: "SOL/USD", qty: 2, avgPrice: 90, lastPrice: 100, unrealized: 20, mode: "live", live: true, ...over }) as PositionView;
  const hand = (over: Partial<HandStatus>): HandStatus => ({ ...NO_HAND, ...over });
  const quiet = { holdings: null, marketOf: () => ({ usual: 1, down: [] }) };
  const ids = (x: { id: string }[]) => x.map((n) => n.id);

  it("mentions a missing stop, not one that rests at the exchange, and no autopilot's position", () => {
    expect(ids(ownNotes({ ...quiet, positions: [p({})], hand: hand({}) }))).toEqual(["nostop:k"]);
    expect(ownNotes({ ...quiet, positions: [p({})], hand: hand({ levels: [{ key: "k", stopLoss: 90, takeProfit: 0 }] }) })).toEqual([]);
    expect(ownNotes({ ...quiet, positions: [p({})], hand: hand({ stops: [{ key: "k", price: 90, qty: 2, place: "exchange", untilClose: false }] }) })).toEqual([]);
    expect(ownNotes({ ...quiet, positions: [p({ book: "autopilot-1" })], hand: hand({}) })).toEqual([]);
  });

  it("measures a stop against a usual hour, in euros too", () => {
    const near = (stopLoss: number, over = {}, more = {}) => ids(ownNotes({ ...quiet, positions: [p(over)], hand: hand({ levels: [{ key: "k", stopLoss, takeProfit: 0 }], ...more }) }));
    expect(near(99.5)).toEqual(["close:k"]);
    expect(near(98.9)).toEqual([]);
    const euro = { euro: { rate: 1.25, atMs: 0, paid: {} } };
    expect(near(79.6, { book: "hand-eur" }, euro)).toEqual(["close:k"]);
    expect(near(79, { book: "hand-eur" }, euro)).toEqual([]);
    expect(near(79.6, { book: "hand-eur" })).toEqual([]);
  });

  it("mentions too much in one value, but not cash, and what fell among one's coins", () => {
    const h = (name: string, share: number, kind: Holding["kind"] = "coin"): Holding => ({ name, kind, share, qty: 1, usd: share * 1000, places: [] });
    const list = ownNotes({ positions: [], hand: null, holdings: [h("SOL", 0.45), h("Cash", 0.5, "cash"), h("ADA", 0.04), h("DUST", 0.001)], marketOf: (c) => (c === "SOL" ? undefined : { usual: 1, down: ["breakout"] }) });
    expect(ids(list)).toEqual(["much:SOL", "down:ADA"]);
    expect(list[0].title).toBe("45 % of what you own is SOL");
    expect(list[0].text).toContain("about 11 %");
  });

  it("lists what comes out within a day and the results of held shares first", () => {
    const today = Math.floor(AT / 86_400_000);
    const r = (cik: number, name: string, day: number) => ({ cik, name, day, part: null, own: false });
    const list = soonNotes(allEvents(), [r(1, "Apple", today + 2), r(2, "Nvidia", today + 5), r(3, "Tesla", today + 9)], new Set(["Nvidia"]), today, AT, () => "14:30");
    expect(ids(list)).toEqual(["cpi:2027-01-13", "results:2", "results:1"]);
    expect(list[1]).toMatchObject({ tone: "warn" });
    expect(renderToStaticMarkup(<>{list[0].title}</>)).toMatch(/US inflation \(CPI\), .* at 14:30/);
  });
});
