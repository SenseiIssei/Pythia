import { describe, expect, it } from "vitest";
import { BarSeries } from "../trading/bars";
import { compile } from "./compile";
import type { Obj } from "./heap";
import { ScriptError } from "./parse";
import { Run } from "./run";

const H = 3_600_000;
const T0 = Date.UTC(2026, 0, 1);
const bars = (n: number) => {
  const s = new BarSeries(n + 20);
  for (let i = 0; i < n; i++) s.push({ t: T0 + i * H, o: 100 + i, h: 106 + i + (i % 3), l: 98 + i - (i % 4), c: 101 + i + (i % 5), v: 10 + i });
  return s;
};
const make = (text: string, s = bars(40)) => {
  const p = compile(`//@version=6\nindicator("t", overlay = true)\n${text}`, new Run(s, H), {}, "BTCUSDT");
  const all = () => {
    for (let i = 0; i < s.n; i++) p.step(i, null);
  };
  return { p, s, all };
};
/** The value of the first line on the newest candle. */
const last = (text: string, k = 0) => {
  const { p, s, all } = make(text);
  all();
  return p.plots[k].v[s.n - 1];
};
const fails = (text: string) => {
  try {
    make(text).all();
  } catch (e) {
    if (e instanceof ScriptError) return `${e.at.line}: ${e.message}`;
    throw e;
  }
  return "";
};
const objects = (p: ReturnType<typeof make>["p"], kind: string) => (p.run.drawn.get(kind)?.a ?? []) as Obj[];

describe("lists", () => {
  it("are filled, read and counted", () => {
    expect(last("a = array.new_float(0)\narray.push(a, close)\nplot(array.size(a))")).toBe(1);
    expect(last("var a = array.new<float>()\na.push(close)\nif a.size() > 5\n    a.shift()\nplot(a.avg())")).toBeCloseTo([35, 36, 37, 38, 39].reduce((t, i) => t + 101 + i + (i % 5), 0) / 5, 9);
    expect(last("a = array.from(3, 1, 2)\na.sort(order.descending)\nplot(a.get(0) * 100 + a.get(1) * 10 + a.get(2))")).toBe(321);
    expect(last("a = array.from(3, 1, 2)\nplot(a.get(-1) + a.max() + a.min() + a.sum() + a.median() + a.indexof(1))")).toBe(2 + 3 + 1 + 6 + 2 + 1);
    expect(last('a = str.split("a,b,c", ",")\nplot(a.size() + (a.includes("b") ? 10 : 0) + str.length(a.join("-")))')).toBe(18);
    expect(last("float[] a = array.new_float(4, 2)\nb = a.copy()\nb.set(0, 9)\nplot(a.sum() * 100 + b.sum())")).toBe(815);
    expect(last("a = array.new<int>(5, 0)\nfor i = 0 to 4\n    a.set(i, i * i)\nt = 0\nfor [i, x] in a\n    if i == 3\n        continue\n    t += x\nplot(t)")).toBe(0 + 1 + 4 + 16);
    expect(last("a = array.from(1.0, 2, 3, 4)\nplot(a.stdev())\nplot(a.stdev(false))\nplot(a.percentile_nearest_rank(50))", 1)).toBeCloseTo(1.2909944487, 9);
  });

  it("go back when the newest candle is worked out again", () => {
    const { p, s, all } = make("var a = array.new<float>()\na.push(close)\nif a.size() > 30\n    a.shift()\nvar m = map.new<string, float>()\nm.put(\"n\", nz(m.get(\"n\")) + 1)\nplot(a.size())\nplot(m.get(\"n\"))\nplot(a.sum())");
    all();
    const first = p.plots.map((x) => x.v[39]);
    expect(first.slice(0, 2)).toEqual([30, 40]);
    for (let k = 0; k < 5; k++) p.step(39, null);
    expect(p.plots.map((x) => x.v[39])).toEqual(first);
    // It closes, is worked out a last time, and the next one follows.
    s.push({ t: T0 + 40 * H, o: 1, h: 2, l: 1, c: 1, v: 1 });
    p.step(39, null);
    p.step(40, null);
    p.step(40, null);
    expect(p.plots[1].v[40]).toBe(41);
    const { p: q, all: again } = make(`var a = array.new<float>()\na.push(close)\nif a.size() > 30\n    a.shift()\nplot(a.sum())`, s);
    again();
    expect(p.plots[2].v[40]).toBeCloseTo(q.plots[0].v[40], 9);
  });

  it("say what is wrong with them", () => {
    expect(fails("a = array.from(1, 2)\nplot(a.get(2))")).toMatch(/^4: The list has 2 values, and number 2/);
    expect(fails("array<float> a = na\nplot(a.get(0))")).toMatch(/no list here yet/);
    expect(fails("var a = array.new<float>()\nfor i = 0 to 200000\n    a.push(i)\nplot(1)")).toMatch(/up to 100000/);
    expect(fails("a = array.from(1)\nplot(a.foo())")).toMatch(/array\.foo is not known/);
    expect(fails("a = array.from(1)\nplot(a[1].size())")).toMatch(/changes in place/);
  });
});

describe("maps and matrices", () => {
  it("work", () => {
    expect(last('m = map.new<string, int>()\nm.put("a", 1)\nm.put("b", 2)\nt = 0\nfor [k, v] in m\n    t += v * (k == "b" ? 10 : 1)\nplot(t + (m.contains("c") ? 1000 : 0) + m.keys().size() * 100)')).toBe(221);
    expect(last("m = matrix.new<float>(2, 2, 0)\nm.set(0, 0, 1)\nm.set(0, 1, 2)\nm.set(1, 0, 3)\nm.set(1, 1, 4)\ni = m.inv()\nplot(m.det())\nplot(m.mult(i).get(0, 0) + m.mult(i).get(0, 1))\nplot(m.transpose().get(0, 1))")).toBeCloseTo(-2, 9);
    expect(last("m = matrix.new<float>()\nm.add_row(0, array.from(1.0, 2))\nm.add_row(1, array.from(3.0, 4))\nm.add_col(2, array.from(5.0, 6))\nplot(m.row(1).sum() * 100 + m.columns() * 10 + m.rows())")).toBe(1332);
  });
});

describe("own types and methods", () => {
  it("keep their values, and methods find their type", () => {
    const text = `enum Side
    long = "Long side"
    short
type Point
    float price
    int bar = 0
    Side side = Side.long
type Zone
    Point top
    Point bottom
    array<float> hits
method mid(Zone z) => (z.top.price + z.bottom.price) / 2
method add(Zone this, float x) =>
    this.hits.push(x)
    this
method add(Point this, float x) =>
    this.price += x
    this
var Zone z = Zone.new(Point.new(high, bar_index), Point.new(low), array.new<float>())
z.add(close).add(open)
z.top.bar := bar_index
z.bottom.add(1)
q = z.bottom.copy()
q.price := 0
plot(z.mid())
plot(z.hits.size())
plot(z.top.bar)
plot(z.top.side == Side.long ? 1 : 0)`;
    expect(last(text)).toBeCloseTo((106 + 98 + 40) / 2, 9);
    expect(last(text, 1)).toBe(80);
    expect(last(text, 2)).toBe(39);
    expect(last(text, 3)).toBe(1);
  });
  it("tell functions of one name apart", () => {
    expect(last("f(float x) => x * 2\nf(string s) => str.length(s)\nf(float x, float y) => x + y\nplot(f(3.0) * 100 + f(\"abcd\") * 10 + f(1, 2))")).toBe(643);
    // One line inside a function that is used twice.
    expect(last("g(string s) => 1\ng(float x) => x\nh(y) => g(y) + 1\nplot(h(5.0) * 10 + h(7.0))")).toBe(68);
  });
  it("hold objects of the candle before", () => {
    expect(last("type P\n    float v\np = P.new(close)\nplot(nz(p[1].v))")).toBe(101 + 38 + 3);
  });
  it("say what is missing", () => {
    expect(fails("type P\n    float v\nP p = na\np.v := 1\nplot(1)")).toMatch(/^6: There is no object here yet/);
    expect(fails("type P\n    float v\np = P.new(1)\nplot(p.w)")).toMatch(/P has no field w/);
    expect(fails("Foo p = na\nplot(1)")).toMatch(/Foo is not a type/);
  });
});

describe("things drawn one by one", () => {
  it("are kept up to the wished number, moved and removed", () => {
    const { p, all } = make("l = line.new(bar_index, low, bar_index + 1, high, color = color.red, width = 2)\nif bar_index % 2 == 0\n    line.delete(l)\nvar label t = na\nlabel.delete(t)\nt := label.new(bar_index, high, \"now \" + str.tostring(bar_index), style = label.style_label_left)\nt.set_y(5)\nl.set_xy2(bar_index + 5, close)");
    all();
    p.step(39, null);
    p.step(39, null);
    expect(objects(p, "line")).toHaveLength(20);
    expect(objects(p, "line")[19].get("x2")).toBe(44);
    expect(objects(p, "label")).toHaveLength(1);
    expect(objects(p, "label")[0].get("text")).toBe("now 39");
    expect(objects(p, "label")[0].get("y")).toBe(5);
    const { p: q, all: go } = make("line.new(bar_index, low, bar_index + 1, high)\nbox.new(chart.point.from_index(bar_index, 5), chart.point.now(3), bgcolor = color.new(color.blue, 80))\nplot(line.all.size())\nplot(box.all.last().get_bottom())");
    go();
    q.step(39, null);
    expect(objects(q, "line")).toHaveLength(40);
    expect(q.plots[0].v[39]).toBe(40);
    expect(q.plots[1].v[39]).toBe(3);
  });
  it("tables, fillings between lines and own candles", () => {
    const { p, all } = make('var t = table.new(position.top_right, 2, 2, bgcolor = color.black)\nif barstate.islast\n    t.cell(0, 0, "RSI", text_color = color.white)\n    table.cell(t, 1, 0, str.tostring(close, "#.##"))\n    t.cell_set_bgcolor(1, 0, color.green)\na = plot(high, display = display.none)\nb = plot(low)\nfill(a, b, color.new(color.blue, 80))\nh1 = hline(100)\nh2 = hline(50)\nfill(h1, h2, color = color.red)\nbarcolor(close > 120 ? color.green : na)\nplotcandle(open, high, low, close, color = close > open ? color.green : color.red)');
    all();
    p.step(39, null);
    expect(p.plots).toHaveLength(1);
    expect(p.between).toHaveLength(2);
    expect(p.between[1]).toMatchObject({ a: 100, b: 50 });
    expect(p.tint![39]).toBeGreaterThan(0);
    expect(p.candles[0].c[39]).toBe(144);
    const cells = objects(p, "table")[0].get("cells") as unknown as { m: Map<number, Obj> };
    expect(cells.m.get(1)!.get("text")).toBe("144");
    expect(p.notes).toEqual([]);
  });
});
