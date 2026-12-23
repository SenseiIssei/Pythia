// How the two bots did on real past prices. Not part of the normal tests: it
// reads about 600 pages of candles from Binance.
//
//   VITE_BOT_STUDY=1 npx vitest run src/trading/bots.study.test.ts
//
// Written down before the first run, so nothing was picked afterwards:
// - Coins: ten large ones of early 2021, not those that did well since: BTC,
//   ETH, BNB, XRP, ADA, DOGE, DOT, LTC, LINK, SOL. All hourly candles there are.
// - Costs: Binance spot from config/costs.json.
// - Grid: 90 days per run, 20 steps from 20 % below to 20 % above the first
//   price. This one counts. 10 % and 30 % are shown beside it.
// - Steps: 52 weekly purchases, judged when a year is over. This one counts.
//   90 daily purchases are shown beside it.
// - Compared with putting all the money in at the start, and with half of it.
// Runs of one coin do not overlap. Coins move together, so runs of the same
// time are not independent, and coins that vanished since are missing.

import { describe, it } from "vitest";
import { costPresets } from "./costs";
import { DAY, sumUp, tryPast, type BotPlan, type Stretch } from "./bots";
import { loadHistory } from "./realtest";

const COINS = ["BTC", "ETH", "BNB", "XRP", "ADA", "DOGE", "DOT", "LTC", "LINK", "SOL"];
const pc = (x: number) => `${(x * 100).toFixed(1)} %`;

const grid = (r: number): BotPlan => ({ kind: "grid", budget: 10_000, below: r, above: r, cells: 20, atOnceBps: 0, waitBps: 0 });
const steps = (parts: number, every: number): BotPlan => ({ kind: "steps", budget: 10_000, parts, every, atOnceBps: 0, waitBps: 0 });
const PLANS: Record<string, BotPlan> = {
  "grid 20 %": grid(0.2),
  "grid 10 %": grid(0.1),
  "grid 30 %": grid(0.3),
  "52 weekly": steps(52, 7 * DAY),
  "90 daily": steps(90, DAY),
};

describe.runIf(import.meta.env.VITE_BOT_STUDY)("study", () => {
  it("runs", { timeout: 600_000 }, async () => {
    const all: Record<string, { coin: string; s: Stretch }[]> = {};
    for (const coin of COINS) {
      const cost = costPresets(coin).find((c) => c.id === "binance")!;
      const bars = await loadHistory({ source: "binance", symbol: `${coin}USDT` }, "1h", 90_000, new AbortController().signal, () => undefined);
      console.log(coin, bars.n, "candles from", new Date(bars.t[0]).toISOString().slice(0, 10), "costs", cost.taker + cost.slip, cost.maker);
      for (const [name, plan] of Object.entries(PLANS)) {
        const p = { ...plan, atOnceBps: cost.taker + cost.slip, waitBps: cost.maker };
        (all[name] ??= []).push(...tryPast(p, bars, 3_600_000).map((s) => ({ coin, s })));
      }
    }
    for (const [name, rows] of Object.entries(all)) {
      const u = sumUp(rows.map((r) => r.s))!;
      const mean = (f: (s: Stretch) => number) => rows.reduce((a, r) => a + f(r.s), 0) / rows.length;
      console.log(
        `${name}: ${u.n} runs | gained ${u.gained} | above holding ${u.beatHold}, above half ${u.beatHalf} | middle ${pc(u.net)} vs ${pc(u.hold)} | mean ${pc(mean((s) => s.net))} vs ${pc(mean((s) => s.hold))}, half ${pc(mean((s) => s.hold / 2))} | worst ${pc(u.worst)} vs ${pc(u.worstHold)} | fall ${pc(u.fall)} vs ${pc(u.holdFall)} | steps made ${pc(mean((s) => s.made))}`,
      );
      const split = (up: boolean) => sumUp(rows.filter((r) => r.s.hold > 0 === up).map((r) => r.s));
      for (const up of [true, false]) {
        const x = split(up);
        if (x) console.log(`   coin ${up ? "rose" : "fell"}: ${x.n} runs, middle ${pc(x.net)} vs ${pc(x.hold)}, above holding ${x.beatHold}`);
      }
    }
  });
});
