import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { loadDrawings, onDrawings, saveDrawings } from "./drawings";
import { changePane, cleanSplit } from "./split";

describe("several charts", () => {
  it("start as one, the others following its market", () => {
    const s = cleanSplit(null);
    expect(s.count).toBe(1);
    expect(s.panes).toEqual([{ market: null, tf: "1h" }, { market: null, tf: "4h" }, { market: null, tf: "1d" }]);
  });
  it("keep what was chosen and drop what is broken", () => {
    const s = cleanSplit({ count: 4, panes: [{ market: "hyperliquid:xyz:NVDA", tf: "5m" }, { market: "nowhere:X", tf: "7m" }] });
    expect(s).toEqual({ count: 4, panes: [{ market: "hyperliquid:xyz:NVDA", tf: "5m" }, { market: null, tf: "4h" }, { market: null, tf: "1d" }] });
    expect(cleanSplit({ count: 3, panes: "x" }).count).toBe(1);
    expect(cleanSplit({ count: 2, panes: [null] }).panes[0]).toEqual({ market: null, tf: "1h" });
  });
  it("change one at a time", () => {
    const s = changePane(cleanSplit({ count: 2 }), 1, { tf: "1m" });
    expect(s.panes.map((p) => p.tf)).toEqual(["1h", "1m", "1d"]);
    expect(s.count).toBe(2);
  });
});

describe("a drawing made on one chart", () => {
  const store = new Map<string, string>();
  beforeEach(() => {
    store.clear();
    vi.stubGlobal("localStorage", { getItem: (k: string) => store.get(k) ?? null, setItem: (k: string, v: string) => void store.set(k, v) });
  });
  afterEach(() => void vi.unstubAllGlobals());

  it("is told to the others showing that market, not to the one that made it", () => {
    const heard: string[] = [];
    const a = {};
    const b = {};
    const offs = [onDrawings("m1", a, () => heard.push("a")), onDrawings("m1", b, () => heard.push(`b ${loadDrawings("m1").length}`)), onDrawings("m2", {}, () => heard.push("other"))];
    const p = { t: 1, p: 2 };
    saveDrawings("m1", [{ id: 1, kind: "hline", a: p, b: p }], a);
    expect(heard).toEqual(["b 1"]);
    offs[1]();
    saveDrawings("m1", [], a);
    expect(heard).toEqual(["b 1"]);
    saveDrawings("m1", []);
    expect(heard).toEqual(["b 1", "a"]);
  });
});
