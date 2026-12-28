// The second program of the lab's study ideas_rules: the page's own code on a month of the lab's candles
// has to name the same ideas, with the same numbers and results. Runs only when asked:
//   python -m lab.experiments.ideas_rules --sample 2025-02 sample.json     (where the lab's data are)
//   VITE_IDEAS_SAMPLE=<path of sample.json> npx vitest run src/ideas/lab.study.test.ts

// @ts-expect-error Node types are not part of the app's own set; the tests run in Node.
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { BarSeries } from "../trading/bars";
import { marketKey, type MarketRef } from "../trading/feeds";
import { follow, type Idea, type Log } from "./log";
import { HOLD, HOUR, RULES } from "./rules";
import { newIdeas, seeAll } from "./watch";

type Columns = [ts: number[], o: number[], h: number[], l: number[], c: number[], v: number[]];
type Row = [bar: number, coin: string, e: number, u: number, fits: number, how: number, net: number];
interface Sample {
  from: number;
  to: number;
  bars: Record<string, Columns>;
  top: Record<string, string[]>;
  ideas: Row[];
}

const FILE: string | undefined = import.meta.env.VITE_IDEAS_SAMPLE;
/** What the scanner reads first: 344 closed candles and the running one. */
const READ = 345;
const HOW = ["stop", "target", "time"];

describe.runIf(FILE)("the lab's study and the page", () => {
  it("name the same ideas", { timeout: 110_000 }, () => {
    const d = JSON.parse(readFileSync(FILE!, "utf8")) as Sample;
    const place = new Map(Object.entries(d.bars).map(([k, x]) => [k, new Map(x[0].map((t, i) => [t, i]))]));
    /** The candles as they stand just after the hour `t` began: its own has only an open. */
    const at = (coin: string, t: number): BarSeries | null => {
      const x = d.bars[coin];
      let end = place.get(coin)!.get(t);
      const running = end !== undefined;
      if (end === undefined) end = x[0].findIndex((y) => y > t);
      if (end < 0) end = x[0].length;
      const s = new BarSeries(READ);
      for (let i = Math.max(0, end - READ + 1); i < end; i++) s.push({ t: x[0][i] * HOUR, o: x[1][i], h: x[2][i], l: x[3][i], c: x[4][i], v: x[5][i] });
      if (running) s.push({ t: t * HOUR, o: x[1][end], h: x[1][end], l: x[1][end], c: x[1][end], v: 0 });
      return s.n > 0 ? s : null;
    };
    const ref = (coin: string): MarketRef => ({ source: "binance", symbol: coin.split("~")[0] });
    const coinOf = new Map<string, string>();
    const all = new Map<string, Idea>();
    let log: Log = { open: [], done: [], sums: {}, lost: 0 };
    for (let t = d.from; t <= d.to + HOLD; t++) {
      const now = t * HOUR + 1000;
      if (t < d.to) {
        const held = d.top[t].flatMap((coin) => {
          const s = at(coin, t);
          return s ? [{ ref: ref(coin), s }] : [];
        });
        const fresh = newIdeas(seeAll(held, now), [], log, "binance", now);
        for (const x of fresh) {
          all.set(x.id, x);
          coinOf.set(x.id, d.top[t].find((c) => marketKey(ref(c)) === x.m)!);
        }
        log = { ...log, open: [...log.open, ...fresh] };
      }
      const byKey = new Map(log.open.map((x) => [x.m, coinOf.get(x.id)!]));
      log = follow(log, (m) => (byKey.has(m) ? at(byKey.get(m)!, t) : null), now);
      for (const x of [...log.open, ...log.done]) all.set(x.id, x);
    }
    const mine = [...all.values()].map((x) => ({ x, key: `${x.bar / HOUR} ${coinOf.get(x.id)}` }));
    const lab = new Map(d.ideas.map((r) => [`${r[0]} ${r[1]}`, r]));
    expect(mine.length).toBeGreaterThan(100);
    expect(mine.map((m) => m.key).filter((k) => !lab.has(k)).slice(0, 5)).toEqual([]);
    expect(mine.length).toBe(d.ideas.length);
    let ended = 0;
    const off: string[] = [];
    for (const { x, key } of mine) {
      const [bar, coin, e, u, fits, how, net] = lab.get(key)!;
      const same = (a: number, b: number) => Math.abs(a - b) <= 1e-9 * Math.max(1, Math.abs(b));
      const rules = RULES.filter((_, b) => (fits >> b) & 1).join();
      if (x.p !== e || !same(x.u / e, u / e) || [x.rule, ...x.also].join() !== rules) off.push(`${key}: ${x.p} ${x.u} ${[x.rule, ...x.also].join()} | ${e} ${u} ${rules}`);
      // The page waits for a coin that vanished; the lab counts its last price.
      else if (!x.r && d.bars[coin][0].at(-1)! < bar + HOLD - 1 && how === 2) ended++;
      else if (!x.r || x.r.how !== HOW[how] || !same(x.r.net, net)) off.push(`${key}: ${x.r?.how} ${x.r?.net} | ${HOW[how]} ${net}`);
    }
    console.info(`${mine.length} ideas compared, ${ended} on coins that vanished, ${off.length} different`);
    expect(off.slice(0, 5)).toEqual([]);
  });
});
