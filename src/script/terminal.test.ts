import { expect, it } from "vitest";
import { EXAMPLES, EXAMPLE_NAMES } from "./examples";
import { answer, work, type Job } from "./terminal";

const H4 = 14_400_000;
const T0 = Math.floor(Date.UTC(2025, 0, 1) / H4) * H4;
const bars: Job["bars"] = Array.from({ length: 900 }, (_, i) => {
  const c = 100 + Math.sin(i / 11) * 9 + i * 0.02;
  return [T0 + i * H4, c, c + 1, c - 1, c, 10];
});
const job = (text: string, more: Partial<Job> = {}): Job => ({ name: "Mine", text, set: [], market: "BTCUSDT", tf: "4h", bars, file: false, test: true, record: false, costBps: 15, shorts: false, ...more });
const none = () => {
  throw new Error("asked for candles");
};

it("says the same as the app, for every example", async () => {
  for (const [k, text] of EXAMPLES.entries()) {
    const asked: string[] = [];
    const r = await work(job(text), (symbol, tf) => {
      asked.push(`${symbol} ${tf}`);
      return JSON.stringify(Array.from({ length: 300 }, (_, i) => [Math.floor(T0 / 86_400_000 - 100 + i) * 86_400_000, 50, 51, 49, 50 + (i % 3), 1]));
    });
    expect(r.says, EXAMPLE_NAMES[k]).toContain("on 900 candles of 4h");
    expect(r.says).not.toContain("finished trade");
    expect(!!r.first, EXAMPLE_NAMES[k]).toBe(r.strategy);
    expect(JSON.stringify(r)).not.toMatch(/curve|"list"/);
  }
});

it("changes settings by their name, and reads a script without a market", async () => {
  const text = '//@version=5\nindicator("X")\nn = input.int(20, "Length", minval=2)\nk = input.string("sma", "Kind", options=["sma", "ema"])\non = input.bool(true, "Show")\nplot(on ? n : na, "N")';
  const r = await work(job(text, { set: [["length", "7"], ["Kind", "EMA"], ["show", "true"]] }), none);
  expect(r.says).toContain('"N": now 7');
  expect(r.inputs.map((i) => i.value)).toEqual([7, "ema", true]);
  for (const set of [["Length", "1"], ["Length", "x"], ["Length", ""], ["Kind", "wma"], ["Show", "yes"], ["Size", "1"]] as [string, string][])
    expect(JSON.parse(await answer(JSON.stringify(job(text, { set: [set] })), none)).error).toMatch(/Length|Kind|Show/);
  const read = await work(job(text, { market: undefined, bars: [] }), none);
  expect([read.title, read.says, read.first]).toEqual(["X", "", null]);
  expect(JSON.parse(await answer(JSON.stringify(job(text, { tf: "2h" as Job["tf"] })), none)).error).toContain("no candles of 2h");
});
