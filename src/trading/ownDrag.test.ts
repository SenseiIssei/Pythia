import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { BarSeries } from "./bars";
import { ChartEngine } from "./chartEngine";
import type { Moved, OwnLine } from "./ownLines";

// The engine with a canvas that draws nowhere: what a pointer does to a line.
const STOP: OwnLine = { id: "s:k", kind: "stop", price: 98, label: "Stop", key: "k" };
const HELD: OwnLine = { id: "p:k", kind: "position", price: 100, label: "1 held" };

function chart() {
  const on = new Map<string, (e: unknown) => void>();
  const ctx = new Proxy({} as Record<string, unknown>, { get: (o, k: string) => (k in o ? o[k] : k === "measureText" ? () => ({ width: 40 }) : () => {}) });
  const canvas = {
    style: {},
    width: 0,
    height: 0,
    getContext: () => ctx,
    addEventListener: (n: string, f: (e: unknown) => void) => on.set(n, f),
    removeEventListener: () => {},
    getBoundingClientRect: () => ({ left: 0, top: 0 }),
    setPointerCapture: () => {},
  } as unknown as HTMLCanvasElement;
  const s = new BarSeries(100);
  s.merge(Array.from({ length: 50 }, (_, i) => ({ t: i * 60_000, o: 100, h: 104, l: 96, c: 101, v: 1 })));
  const own = vi.fn<(m: Moved) => void>();
  const readout = vi.fn();
  const e = new ChartEngine(canvas, s, { readout, needOlder: () => {}, drawings: () => {}, toolDone: () => {}, plan: () => {}, own });
  e.reset(60_000);
  e.setOwn([HELD, STOP]);
  e.resize(800, 400, 1);
  const inner = e as unknown as { y(p: number): number; priceAt(y: number): number; right: number; moved: Moved | null };
  const at = (y: number, over = {}) => ({ button: 0, pointerId: 1, pointerType: "mouse", clientX: 300, clientY: y, ...over });
  const fire = (n: string, ev: unknown) => on.get(n)!(ev);
  return { e, s, readout, own, inner, at, fire };
}

describe("dragging a stop on the chart", () => {
  beforeEach(() => {
    vi.stubGlobal("requestAnimationFrame", () => 1);
    vi.stubGlobal("cancelAnimationFrame", () => {});
  });
  afterEach(() => void vi.unstubAllGlobals());

  it("tells the line of numbers above the chart only what changed", () => {
    const { e, s, readout } = chart();
    readout.mockClear();
    const draw = () => (e as unknown as { draw(): void }).draw();
    draw();
    expect(readout).not.toHaveBeenCalled();
    s.push({ t: 49 * 60_000, o: 100, h: 104, l: 96, c: 102, v: 2 });
    draw();
    expect(readout).toHaveBeenCalledTimes(1);
    e.setIndicators(["rsi"]);
    draw();
    expect(readout.mock.lastCall![0].values).toHaveProperty("rsi");
  });

  it("asks once, when it is dropped, with the price it was dropped at", () => {
    const { own, inner, at, fire } = chart();
    const y = inner.y(98);
    fire("pointerdown", at(y));
    fire("pointermove", at(y + 20));
    expect(own).not.toHaveBeenCalled();
    fire("pointerup", at(y + 20));
    expect(own).toHaveBeenCalledTimes(1);
    const m = own.mock.calls[0][0];
    expect(m.line).toBe(STOP);
    expect(m.price).toBeCloseTo(inner.priceAt(y + 20), 2);
  });

  it("a click on it, or a drag of the price paid, asks nothing", () => {
    const { own, inner, at, fire } = chart();
    fire("pointerdown", at(inner.y(98)));
    fire("pointermove", at(inner.y(98) + 2));
    fire("pointerup", at(inner.y(98) + 2));
    fire("pointerdown", at(inner.y(100)));
    fire("pointermove", at(inner.y(100) + 30));
    fire("pointerup", at(inner.y(100) + 30));
    expect(own).not.toHaveBeenCalled();
    expect(inner.moved).toBeNull();
  });

  it("an interrupted drag, and a holding that is sold meanwhile, put it back", () => {
    const { e, own, inner, at, fire } = chart();
    const y = inner.y(98);
    fire("pointerdown", at(y));
    fire("pointermove", at(y + 20));
    fire("pointercancel", at(y + 20));
    expect(inner.moved).toBeNull();
    fire("pointerdown", at(y));
    fire("pointermove", at(y + 20));
    e.setOwn([]);
    fire("pointerup", at(y + 20));
    expect(inner.moved).toBeNull();
    expect(own).not.toHaveBeenCalled();
  });

  it("a finger on the line does not scroll the page, a finger elsewhere does", () => {
    const { inner, fire } = chart();
    const touch = (y: number) => {
      const preventDefault = vi.fn();
      fire("touchstart", { touches: [{ clientX: 300, clientY: y }], preventDefault });
      return preventDefault.mock.calls.length;
    };
    expect(touch(inner.y(98) + 10)).toBe(1);
    expect(touch(inner.y(103))).toBe(0);
  });
});
