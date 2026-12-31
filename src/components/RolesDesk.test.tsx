import { renderToStaticMarkup } from "react-dom/server";
import { expect, it, vi } from "vitest";
import type { RolesEntry } from "../roles";
import { Answer, verdictText } from "./RolesDesk";

vi.mock("../store", () => ({ useStorePick: (pick: (s: unknown) => unknown) => pick({ markets: [] }), useStore: () => ({ markets: [] }) }));

const entry: RolesEntry = {
  id: 1,
  market: "binance:BTCUSDT",
  name: "BTC/USDT",
  provider: "x",
  model: "m",
  days: 7,
  at: Date.now(),
  due: Date.now() + 1e9,
  price: 100,
  p: 0.58,
  base: 0.54,
  counts: true,
  report: { pro: ["it <b>rises</b>"], con: ["it [falls](https://evil.example)"], risks: ["both"], summary: "A lean.", changeMind: "A fall.", facts: "LAST PRICE: 100", inputTokens: 10, outputTokens: 2 },
};

it("shows both sides, the risk and the comparison, and what a model wrote only as text", () => {
  const html = renderToStaticMarkup(<Answer e={entry} />);
  for (const s of ["58%", "54%", "A lean.", "A fall.", "both", "What the roles were told", "without AI"]) expect(html).toContain(s);
  expect(html).toContain("&lt;b&gt;rises");
  expect(html).not.toContain("<a ");
  expect(html).not.toContain("Open the order window");
});

it("claims nothing before there are enough answers", () => {
  const s = { model: "m", scored: 3, leaned: 3, right: 3, ruleLeaned: 3, ruleRight: 0, error: 0, ruleError: 1, verdict: "early" as const };
  expect(verdictText(s, 30)).toContain("Too early");
});
