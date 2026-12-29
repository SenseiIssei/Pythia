import { describe, expect, it } from "vitest";
import { LEFT_OUT, PARTS, canUndo, collect, compare, readFile, restore, toFile, undoRestore, type Backup } from "./backup";

class Box {
  constructor(public m: Record<string, string> = {}, private room = Infinity) {}
  getItem = (k: string) => this.m[k] ?? null;
  removeItem = (k: string) => void delete this.m[k];
  setItem = (k: string, v: string) => {
    const others = Object.entries(this.m).reduce((n, [x, y]) => n + (x === k ? 0 : y.length), 0);
    if (others + v.length > this.room) throw new Error("full");
    this.m[k] = v;
  };
}

const alarm = { id: "a", market: "binance:BTCUSDT", rule: { kind: "price", up: true, level: 1 }, repeat: false, on: true, since: 5 };
const mine = () =>
  new Box({
    "pythia.alarms": JSON.stringify([alarm]),
    "pythia.chart.drawings": JSON.stringify({ "binance:BTCUSDT": [{ id: 1 }, { id: 2 }], "hyperliquid:ETH": [{ id: 1 }] }),
    "pythia.practice.book": JSON.stringify({ start: 10_000, trades: [1, 2] }),
    "pythia.theme": "dark",
    "pythia.sec.contact": "me@example.com",
    "pythia.account": "real",
    devpanel_token: "secret",
  });
const read = (text: string) => readFile(text) as Backup;

/** Every name the app stores something under, found in the code itself. */
const code = import.meta.glob<string>(["../**/*.{ts,tsx}", "!../**/*.test.*", "!./backup.ts"], { query: "?raw", import: "default", eager: true });
const storedNames = () => Object.values(code).flatMap((text) => [...text.matchAll(/["'`](pythia\.[\w.]+)["'`]/g)].map((m) => m[1]));

describe("backup", () => {
  it("decides about every name the app stores", () => {
    const names = new Set(storedNames());
    const known = [...PARTS.flatMap((p) => p.keys), ...Object.keys(LEFT_OUT)];
    expect(names.size).toBeGreaterThan(30);
    expect([...names].filter((n) => !known.includes(n))).toEqual([]);
    expect(known.filter((n) => !names.has(n))).toEqual([]);
  });

  it("carries what a person made to another device, and nothing private", () => {
    const text = toFile(collect(mine()), 1000);
    expect(text).not.toMatch(/me@example|secret|"real"/);
    const there = new Box({ "pythia.views": "[1]" });
    expect(restore(read(text), there, new Box(), 99)).toBe(true);
    expect(there.m["pythia.theme"]).toBe("dark");
    expect(JSON.parse(there.m["pythia.chart.drawings"])["hyperliquid:ETH"]).toHaveLength(1);
    expect(there.m["pythia.views"]).toBe("[1]");
    // Old price moves do not set off a restored alert.
    expect(JSON.parse(there.m["pythia.alarms"])).toEqual([{ ...alarm, since: 99 }]);
  });

  it("takes only its own names from a file", () => {
    const b = read('{"app":"chartaurus","kind":"backup","version":1,"data":{"pythia.watch":["x"],"pythia.account":"real","devpanel_token":"x","__proto__":{"pythia.views":[1]},"pythia.map":7,"pythia.bots":"text"}}');
    expect(b).toEqual({ saved: null, data: { "pythia.watch": ["x"] } });
  });

  it("says why a file is refused", () => {
    expect(readFile("{")).toMatch(/cannot be read/);
    expect(readFile("[]")).toMatch(/not a Chartaurus backup/);
    expect(readFile(toFile({}))).toMatch(/nothing of yours/);
    expect(readFile(toFile({ "pythia.watch": [] }).replace('"version":1', '"version":2'))).toMatch(/newer version/);
  });

  it("shows what is in the file beside what is here", () => {
    const lines = compare(collect(mine()), { "pythia.practice.book": { trades: [1, 2, 3] } });
    expect(lines.map((l) => [l.id, l.file, l.here])).toEqual([
      ["drawings", 3, 0],
      ["alerts", 1, 0],
      ["practice", 2, 3],
      ["look", null, null],
    ]);
  });

  it("goes back one step, also where there was nothing before", () => {
    const box = new Box({ "pythia.theme": "light" });
    const undo = new Box();
    restore(read(toFile(collect(mine()))), box, undo);
    expect(canUndo(undo)).toBe(true);
    expect(undoRestore(box, undo)).toBe(true);
    expect(box.m).toEqual({ "pythia.theme": "light" });
    expect(canUndo(undo)).toBe(false);
  });

  it("leaves everything as it was when there is no room", () => {
    const before = { "pythia.theme": "light", "pythia.watch": '["a"]' };
    const box = new Box({ ...before }, 60);
    const undo = new Box();
    expect(restore(read(toFile({ "pythia.theme": "dark", "pythia.watch": ["b"], "pythia.views": ["x".repeat(80)] })), box, undo)).toBe(false);
    expect(box.m).toEqual(before);
    expect(canUndo(undo)).toBe(false);
  });

  it("does not offer an older step back when the newest has no room", () => {
    const undo = new Box({ "pythia.backup.undo": "{}" }, 5);
    expect(restore(read(toFile({ "pythia.theme": "dark" })), new Box({ "pythia.theme": "light" }), undo)).toBe(true);
    expect(canUndo(undo)).toBe(false);
  });
});
