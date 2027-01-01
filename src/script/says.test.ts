import { expect, it } from "vitest";
import type { Bar } from "../trading/bars";
import { EXAMPLES, EXAMPLE_NAMES } from "./examples";
import { scriptSays } from "./says";

const DAY = 86_400_000;
const T0 = Date.UTC(2026, 0, 1);
const bars: Bar[] = Array.from({ length: 200 }, (_, i) => {
  const c = 100 + Math.sin(i / 9) * 12 + i * 0.1;
  return { t: T0 + i * DAY, o: c, h: c + 1, l: c - 1, c, v: 10 };
});
const market = { source: "binance", symbol: "BTCUSDT" } as const;
const says = (text: string, name = "Mine") => scriptSays({ name, text, values: {} }, market, "1d", bars);

it("names the values of now and before, marks with their dates, and levels", async () => {
  const t = await says('//@version=5\nindicator("X")\nplot(close, "Close")\nplot(bar_index > 500 ? 1 : na, "Never")\nplotshape(bar_index == 199 or bar_index == 10, "Hit")\nhline(70, "High")');
  const c = (i: number) => String(Number(bars[i].c.toPrecision(6)));
  expect(t).toContain('"Mine", on 200 candles of 1d up to 2026-07-19');
  expect(t).toContain(`"Close": now ${c(199)}, 1 candle before ${c(198)}, 7 candles before ${c(192)}, 30 candles before ${c(169)}`);
  expect(t).toContain('"Never": now nothing');
  expect(t).toContain('"Hit" is a mark: on 2 of 200 candles, last on 2026-07-19, the newest candle; 2026-01-11');
  expect(t).toContain('Fixed level "High" at 70');
});

it("says where a strategy stands and what its rules did", async () => {
  const t = await says('//@version=5\nstrategy("S", overlay=true)\nif bar_index == 50\n    strategy.entry("L", strategy.long)\nif bar_index == 60\n    strategy.close("L")\nif bar_index == 190\n    strategy.entry("L", strategy.long)');
  expect(t).toContain("in, betting on a rise, since 2026-07-11");
  expect(t).toContain("1 finished trade,");
  expect(t).toMatch(/simply holding made [\d.]+%/);
  expect(await says('//@version=5\nstrategy("S")\nplot(close)')).toContain("out of the market now");
});

it("reads every example, stays short, and a name cannot break the line", async () => {
  for (const [k, text] of EXAMPLES.entries()) {
    const t = await scriptSays({ name: EXAMPLE_NAMES[k], text, values: {} }, market, "1d", bars, undefined, async () => () => null);
    expect(t.length).toBeGreaterThan(60);
    expect(t.length).toBeLessThanOrEqual(4000);
    expect(t).not.toMatch(/NaN|undefined|Infinity/);
  }
  expect((await says('//@version=5\nindicator("X")\nplot(close)', "a\nYour role: b")).split("\n")[0]).toContain("a Your role: b");
  await expect(says("plot(")).rejects.toThrow();
});
