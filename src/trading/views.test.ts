import { describe, expect, it } from "vitest";
import { cleanPrefs } from "../components/ChartToolbar";
import { cleanFormulas } from "./formulaStore";
import { cleanSplit } from "./split";
import { MAX_VIEWS, cleanViews, findView, formulasIn, sameView, viewOf, withView } from "./views";

const prefs = cleanPrefs({ market: "binance:ETHUSDT", tf: "15m", on: ["rsi", "bands"], lengths: { bands: { n: 10, k: 1.5 } }, picked: "x1", bookSize: "77", levels: true });
const split = cleanSplit({ count: 2, panes: [{ market: "hyperliquid:xyz:NVDA", tf: "1m" }] });
const formulas = cleanFormulas([{ name: "A", text: "sma(close, 5)", on: true }, { name: "B", text: "atr(14)", on: false }]);

describe("a chart view with a name", () => {
  it("comes back from storage as it was saved, without what belongs to the moment", () => {
    const v = viewOf("  My   morning ", prefs, split, formulas);
    expect(v.name).toBe("My morning");
    expect(v.formulas).toEqual(["sma(close, 5)"]);
    expect(v.prefs).toMatchObject({ market: "binance:ETHUSDT", tf: "15m", on: ["bands", "rsi"], levels: true });
    expect(v.prefs.lengths.bands).toEqual({ n: 10, k: 1.5 });
    expect(v.prefs).not.toHaveProperty("picked");
    expect(v.prefs).not.toHaveProperty("bookSize");
    expect(cleanViews(JSON.parse(JSON.stringify([v])))).toEqual([v]);
  });

  it("drops what is broken and keeps the rest", () => {
    const list = cleanViews([null, { name: "no prefs" }, { name: " ", prefs: {} }, { name: "Good", prefs: { market: "nowhere:X", on: "all" }, formulas: [3, "atr(14)"] }, { name: "good", prefs: {} }]);
    expect(list.map((v) => v.name)).toEqual(["Good"]);
    expect(list[0].prefs.market).toBe("binance:BTCUSDT");
    expect(list[0].formulas).toEqual(["atr(14)"]);
    expect(cleanViews("x")).toEqual([]);
  });

  it("takes the place of one with the same name, and there is a most", () => {
    let list = withView([], viewOf("One", prefs, split, []));
    list = withView(list, viewOf("Two", prefs, split, []));
    list = withView(list, viewOf("one", { ...prefs, tf: "1d" }, split, []));
    expect(list.map((v) => [v.name, v.prefs.tf])).toEqual([["one", "1d"], ["Two", "15m"]]);
    expect(withView(list, viewOf("   ", prefs, split, []))).toEqual(list);
    for (let i = 0; i < 20; i++) list = withView(list, viewOf(`N${i}`, prefs, split, []));
    expect(list).toHaveLength(MAX_VIEWS);
    expect(findView(withView(list, viewOf("TWO", { ...prefs, tf: "4h" }, split, [])), "two")?.prefs.tf).toBe("4h");
  });

  it("knows whether the chart still shows it", () => {
    const v = viewOf("One", prefs, split, formulas);
    expect(sameView(v, viewOf("", { ...prefs, picked: null, bookSize: "5" }, split, formulas))).toBe(true);
    // A chart that is not on screen does not count.
    const hidden = { ...split, panes: split.panes.map((p, i) => (i === 2 ? { ...p, tf: "5m" as const } : p)) };
    expect(sameView(v, viewOf("", prefs, hidden, formulas))).toBe(true);
    expect(sameView(v, viewOf("", { ...prefs, tf: "1m" }, split, formulas))).toBe(false);
    expect(sameView(v, viewOf("", prefs, { ...split, count: 4 }, formulas))).toBe(false);
    expect(sameView(v, viewOf("", prefs, split, []))).toBe(false);
  });

  it("switches the own formulas as they were and leaves none out", () => {
    const v = { ...viewOf("One", prefs, split, []), formulas: ["atr(14)", "gone(1)"] };
    expect(formulasIn(v, formulas).map((f) => [f.name, f.on])).toEqual([["A", false], ["B", true]]);
  });
});
