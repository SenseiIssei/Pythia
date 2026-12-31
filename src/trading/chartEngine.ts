// The candle chart: one canvas, drawn by hand. It paints only when something
// changed (a new price, a moved pointer, a resize) and never on a timer, and
// it paints only the candles in view, so an idle chart costs nothing and a
// busy one a millisecond or two per price.
//
// React stays outside: components/CandleChart.tsx owns the element and hands
// data and settings in; what the person does comes back through `ChartEvents`.

import { _t } from "../i18n/t";
import { TARGETS, type PlanField, type PlanLines } from "./planLines";
import { FONT_SANS, PALETTES, SERIES, type Palette, type ThemeName } from "../design/tokens";
import { fmtClock, fmtDay, fmtNumber } from "../lib/intl";
import type { BarSeries } from "./bars";
import { indexToTime, niceStep, priceDigits, segmentDistance, stepDigits, timeStep, timeTicks, timeToIndex } from "./chartView";
import { FIB, MAX_PER_MARKET, type Drawing, type Point, type Tool } from "./drawings";
import type { EventMark } from "./events";
import type { Level } from "./levels";
import type { Moved, OwnLine } from "./ownLines";
import { atrLine, bandLines, emaLine, macdLines, rsiLine, smaLine, stochLines, vwapLine } from "./indicators";
import { USUAL, nameOf, type Average, type Lengths } from "./lengths";
import { boughtShare, drawFlow, type FlowArea } from "./flow";
import type { ChartScript, ScriptSpec, ScriptValue } from "./chartScripts";
import { FormulaRun } from "./formula";
import { OWN_DASH, drawFormulaPane } from "./formulaDraw";
import type { FormulaLine } from "./formulaStore";
import { volumeProfile, type VolumeProfile } from "./profile";
import { alive, patternTimes, patternTitle, stateWord, type PatternMark } from "./patterns";

export type LineId = "vwap" | "ema9" | "ema21" | "sma50" | "ma1" | "ma2";
export type PaneId = "flow" | "rsi" | "stoch" | "macd" | "atr";
export type IndicatorId = LineId | PaneId | "volume" | "profile" | "bands";
const PANES: readonly PaneId[] = ["flow", "rsi", "stoch", "macd", "atr"];

/** Colours by fixed slot of the series palette, so a line keeps its colour whatever else is on. */
export const LINES: { id: LineId; label: string; slot: number; width: number }[] = [
  { id: "vwap", label: "VWAP", slot: 2, width: 2 },
  { id: "ema9", label: "EMA 9", slot: 0, width: 1.25 },
  { id: "ema21", label: "EMA 21", slot: 3, width: 1.25 },
  { id: "sma50", label: "SMA 50", slot: 4, width: 1.25 },
  // Their names follow the lengths (lengths.ts).
  { id: "ma1", label: "Average 1", slot: 5, width: 1.5 },
  { id: "ma2", label: "Average 2", slot: 1, width: 1.5 },
];

export type { PlanField, PlanLines };
const PLAN: readonly PlanField[] = [...TARGETS, "stop", "entry"];

export interface Readout {
  i: number;
  /** True while the pointer (or the arrow keys) picks a candle; false for the latest one. */
  picked: boolean;
  values: Partial<Record<LineId | "bandUp" | "bandLow" | "flow" | "rsi" | "stoch" | "stochD" | "macd" | "signal" | "atr", number>>;
  /** The lines a person wrote themself. */
  formulas: { line: FormulaLine; value: number }[];
  scripts: ScriptValue[];
}

export interface ChartEvents {
  readout: (r: Readout | null) => void;
  /** The left edge came near the oldest candle. */
  needOlder: () => void;
  drawings: (list: Drawing[]) => void;
  /** A drawing tool finished its work. */
  toolDone: () => void;
  plan: (field: PlanField, price: number) => void;
  /** A stop or target of a holding was dropped at another price. Nothing has changed yet. */
  own: (moved: Moved) => void;
}

const AXIS_H = 24;
const MIN_BAR = 1;
const MAX_BAR = 60;
const HIT = 7;
/** A finger covers more than a mouse pointer. */
const TOUCH = 14;
/** Empty candles kept free right of the newest one. */
const PAD_RIGHT = 6;

type Drag =
  | { kind: "pan"; x: number; right: number }
  | { kind: "plan"; field: PlanField }
  | { kind: "own"; line: OwnLine; y: number }
  | { kind: "point"; id: number; which: "a" | "b" }
  | { kind: "move"; id: number; t: number; p: number; from: Drawing }
  | { kind: "new"; x: number; y: number }
  | null;

interface PlotScale {
  top: number;
  h: number;
  lo: number;
  hi: number;
}

export class ChartEngine {
  private readonly ctx: CanvasRenderingContext2D;
  private w = 0;
  private h = 0;
  private dpr = 1;
  private frame = 0;
  private pal: Palette = PALETTES.light;
  private ser: string[] = SERIES.light;

  private tf = 60_000;
  private on = new Set<IndicatorId>();
  private len: Lengths = USUAL;
  private cols = new Map<string, Float64Array>();
  private calcRev = -1;
  /** What the readout was last told; empty when it has to hear again. */
  private told = "";

  private barW = 8;
  /** The candle index at the right edge of the plot, fractional. */
  private right = 0;
  private price: PlotScale = { top: 0, h: 1, lo: 0, hi: 1 };
  private axisW = 64;

  private pointer: { x: number; y: number } | null = null;
  private keyIndex: number | null = null;
  private touches = new Map<number, { x: number; y: number }>();
  private pinch = 0;
  private drag: Drag = null;

  private tool: Tool = "cursor";
  private draft: { kind: Tool; a: Point; b: Point } | null = null;
  private drawings: Drawing[] = [];
  private selected: number | null = null;
  private plan: PlanLines | null = null;
  private own: readonly OwnLine[] = [];
  /** The line being dragged, or dropped and not confirmed yet. */
  private moved: Moved | null = null;
  private alerts: readonly number[] = [];
  private events: readonly EventMark[] = [];
  private levels: readonly Level[] = [];
  private bins = new Float64Array(0);
  private patterns: PatternMark[] = [];
  private formulas: { line: FormulaLine; run: FormulaRun }[] = [];
  private scripts: { key: string; run: ChartScript }[] = [];
  private focused: string | null = null;
  /** The pattern names drawn in this frame, so that none covers another. */
  private names: { x: number; y: number; w: number }[] = [];

  constructor(
    private readonly canvas: HTMLCanvasElement,
    private readonly s: BarSeries,
    private readonly ev: ChartEvents,
  ) {
    // Drawn in plain memory, not on the graphics card: 40 to 55 MB less, and still a frame per refresh.
    this.ctx = canvas.getContext("2d", { willReadFrequently: true })!;
    canvas.addEventListener("pointerdown", this.onDown);
    canvas.addEventListener("pointermove", this.onMove);
    canvas.addEventListener("pointerup", this.onUp);
    canvas.addEventListener("pointercancel", this.onCancel);
    canvas.addEventListener("pointerleave", this.onLeave);
    canvas.addEventListener("touchstart", this.onTouch, { passive: false });
    canvas.addEventListener("wheel", this.onWheel, { passive: false });
    canvas.addEventListener("keydown", this.onKey);
    canvas.addEventListener("blur", this.onBlur);
  }

  destroy(): void {
    cancelAnimationFrame(this.frame);
    const c = this.canvas;
    c.removeEventListener("pointerdown", this.onDown);
    c.removeEventListener("pointermove", this.onMove);
    c.removeEventListener("pointerup", this.onUp);
    c.removeEventListener("pointercancel", this.onCancel);
    c.removeEventListener("pointerleave", this.onLeave);
    c.removeEventListener("touchstart", this.onTouch);
    c.removeEventListener("wheel", this.onWheel);
    c.removeEventListener("keydown", this.onKey);
    c.removeEventListener("blur", this.onBlur);
    // Gives the pixels back at once instead of whenever the element is collected.
    c.width = 0;
    c.height = 0;
    this.cols.clear();
    this.formulas = [];
    this.scripts = [];
  }

  // ── what the outside sets ──

  resize(w: number, h: number, dpr: number): void {
    if (w === this.w && h === this.h && dpr === this.dpr) return;
    this.w = w;
    this.h = h;
    this.dpr = dpr;
    this.canvas.width = Math.round(w * dpr);
    this.canvas.height = Math.round(h * dpr);
    // Drawn now, not next frame: setting the size cleared the canvas.
    cancelAnimationFrame(this.frame);
    this.frame = 0;
    this.draw();
  }

  setTheme(t: ThemeName): void {
    this.pal = PALETTES[t];
    this.ser = SERIES[t];
    this.invalidate();
  }

  setIndicators(ids: Iterable<IndicatorId>): void {
    this.on = new Set(ids);
    this.cols.clear();
    this.calcRev = -1;
    this.told = "";
    this.invalidate();
  }

  setLengths(l: Lengths): void {
    this.len = l;
    this.calcRev = -1;
    this.told = "";
    this.invalidate();
  }

  setTool(t: Tool): void {
    this.tool = t;
    this.draft = null;
    if (t !== "cursor") this.selected = null;
    // A drawing finger must not scroll the page; a panning one may.
    this.canvas.style.touchAction = t === "cursor" ? "pan-y" : "none";
    this.canvas.style.cursor = "crosshair";
    this.invalidate();
  }

  setDrawings(list: Drawing[]): void {
    this.drawings = list;
    if (!list.some((d) => d.id === this.selected)) this.selected = null;
    this.invalidate();
  }

  setPlan(p: PlanLines | null): void {
    this.plan = p;
    this.invalidate();
  }

  /** What the person holds and has ordered. */
  setOwn(list: readonly OwnLine[]): void {
    this.own = list;
    // Sold or taken back meanwhile: there is nothing left to move.
    if (this.moved && !list.some((l) => l.id === this.moved!.line.id)) {
      this.moved = null;
      if (this.drag?.kind === "own") this.drag = null;
    }
    this.invalidate();
  }

  /** Null puts a dropped line back where it was. */
  setMoved(m: Moved | null): void {
    if (this.drag?.kind === "own") return;
    this.moved = m;
    this.invalidate();
  }

  /** Levels a person wants to hear about. */
  setAlerts(levels: readonly number[]): void {
    this.alerts = levels;
    this.invalidate();
  }

  /** Moments at which official numbers come out. */
  setEvents(list: readonly EventMark[]): void {
    this.events = list;
    this.invalidate();
  }

  /** Yesterday's and last week's prices. */
  setLevels(list: readonly Level[]): void {
    this.levels = list;
    this.invalidate();
  }

  /** Lines a person wrote themself. One that stays keeps what it has computed. */
  setFormulas(list: readonly FormulaLine[]): void {
    this.formulas = list.map((line) => ({ line, run: this.formulas.find((f) => f.line.text === line.text)?.run ?? new FormulaRun(line.formula, this.s) }));
    this.invalidate();
  }

  /** Scripts of a person's own. One that did not change goes on where it is. */
  setScripts(list: readonly ScriptSpec[]): void {
    this.scripts = list.map(({ key, make }) => this.scripts.find((s) => s.key === key) ?? { key, run: make(() => this.invalidate()) });
    this.told = "";
    this.invalidate();
  }

  setPatterns(list: PatternMark[]): void {
    this.patterns = list;
    // One pattern alone was picked by a person: bring it into view, once.
    const id = list.length === 1 ? list[0].id : null;
    if (id && id !== this.focused) this.focus(list[0]);
    this.focused = id;
    this.invalidate();
  }

  private focus(p: PatternMark): void {
    if (this.w === 0 || this.s.n === 0) return;
    const at = patternTimes(p).map((t) => timeToIndex(this.s, t, this.tf));
    const from = Math.min(...at);
    const to = Math.max(...at);
    const span = this.plotW() / this.barW;
    if (from >= this.right - span && to <= this.right) return;
    this.barW = Math.max(MIN_BAR, Math.min(this.barW, this.plotW() / ((to - from) * 1.3 + 4)));
    this.right = to + Math.max(3, (this.plotW() / this.barW - (to - from)) / 2);
    this.clampRight();
  }

  /** A new market or timeframe: show the newest candles. */
  reset(tfMs: number): void {
    this.tf = tfMs;
    this.pointer = null;
    this.keyIndex = null;
    this.draft = null;
    this.drag = null;
    this.toLatest();
  }

  toLatest(): void {
    this.right = this.s.n - 1 + PAD_RIGHT;
    this.invalidate();
  }

  /** Candles were added in front, at the end, or dropped from the front. */
  shifted(by: { front?: number; appended?: boolean }): void {
    const front = by.front ?? 0;
    this.right += front;
    if (this.keyIndex != null) this.keyIndex += front;
    // Follow the newest candle only while it is in view; someone reading the past stays there.
    if (by.appended && this.right >= this.s.n - 1.5) this.right += 1;
    this.invalidate();
  }

  zoom(k: number): void {
    this.zoomAt(k, this.plotW());
  }

  deleteSelected(): boolean {
    if (this.selected == null) return false;
    this.change(this.drawings.filter((d) => d.id !== this.selected));
    this.selected = null;
    return true;
  }

  invalidate(): void {
    if (this.frame === 0 && this.w > 0) {
      this.frame = requestAnimationFrame(() => {
        this.frame = 0;
        this.draw();
      });
    }
  }

  // ── geometry ──

  private plotW(): number {
    return Math.max(10, this.w - this.axisW);
  }
  private x(i: number): number {
    return this.plotW() - (this.right - i) * this.barW;
  }
  private index(x: number): number {
    return this.right - (this.plotW() - x) / this.barW;
  }
  private y(p: number): number {
    const s = this.price;
    return s.top + (1 - (p - s.lo) / (s.hi - s.lo)) * s.h;
  }
  private priceAt(y: number): number {
    const s = this.price;
    return s.lo + (1 - (y - s.top) / s.h) * (s.hi - s.lo);
  }
  private pointAt(x: number, y: number): Point {
    return { t: Math.round(indexToTime(this.s, this.index(x), this.tf)), p: Math.max(1e-12, this.priceAt(y)) };
  }
  private px(p: Point): [number, number] {
    return [this.x(timeToIndex(this.s, p.t, this.tf)), this.y(p.p)];
  }

  private clampRight(): void {
    const span = this.plotW() / this.barW;
    // At least a few candles stay in view on either side.
    this.right = Math.max(Math.min(4, this.s.n), Math.min(this.s.n - 1 + span * 0.8, this.right));
  }

  private zoomAt(k: number, x: number): void {
    const i = this.index(x);
    this.barW = Math.max(MIN_BAR, Math.min(MAX_BAR, this.barW * k));
    this.right = i + (this.plotW() - x) / this.barW;
    this.clampRight();
    this.invalidate();
  }

  // ── input ──

  private local(e: PointerEvent | WheelEvent): { x: number; y: number } {
    const r = this.canvas.getBoundingClientRect();
    return { x: e.clientX - r.left, y: e.clientY - r.top };
  }

  private change(list: Drawing[]): void {
    this.drawings = list;
    this.ev.drawings(list);
    this.invalidate();
  }

  private planAt(y: number, within = HIT): PlanField | null {
    if (!this.plan) return null;
    let best: PlanField | null = null;
    let near = within;
    for (const f of PLAN) {
      const p = this.plan[f];
      if (p == null) continue;
      const d = Math.abs(this.y(p) - y);
      if (d < near) {
        near = d;
        best = f;
      }
    }
    return best;
  }

  private ownPrice(l: OwnLine): number {
    return this.moved?.line.id === l.id ? this.moved.price : l.price;
  }

  /** The stop or target of a holding under the pointer. */
  private ownAt(y: number, within = HIT): OwnLine | null {
    let best: OwnLine | null = null;
    let near = within;
    for (const l of this.own) {
      if (!l.key) continue;
      const d = Math.abs(this.y(this.ownPrice(l)) - y);
      if (d < near) {
        near = d;
        best = l;
      }
    }
    return best;
  }

  private drawingAt(x: number, y: number): { d: Drawing; part: "a" | "b" | "body" } | null {
    for (let k = this.drawings.length - 1; k >= 0; k--) {
      const d = this.drawings[k];
      const [ax, ay] = this.px(d.a);
      const [bx, by] = this.px(d.b);
      if (d.kind === "hline") {
        if (Math.abs(y - ay) < HIT) return { d, part: "body" };
        continue;
      }
      if (Math.hypot(x - bx, y - by) < HIT + 2) return { d, part: "b" };
      if (Math.hypot(x - ax, y - ay) < HIT + 2) return { d, part: "a" };
      if (d.kind === "trend" && segmentDistance(x, y, ax, ay, bx, by) < HIT) return { d, part: "body" };
      if (d.kind === "ray") {
        const [ex, ey] = this.rayEnd(ax, ay, bx, by);
        if (segmentDistance(x, y, ax, ay, ex, ey) < HIT) return { d, part: "body" };
      }
      if (d.kind === "rect" || d.kind === "fib") {
        const l = Math.min(ax, bx);
        const r = Math.max(ax, bx);
        const t = Math.min(ay, by);
        const b = Math.max(ay, by);
        const inside = x > l - HIT && x < r + HIT && y > t - HIT && y < b + HIT;
        const edge = Math.min(Math.abs(x - l), Math.abs(x - r), Math.abs(y - t), Math.abs(y - b)) < HIT;
        const level = d.kind === "fib" && FIB.some((f) => Math.abs(by + (ay - by) * f - y) < HIT);
        if (inside && (edge || level)) return { d, part: "body" };
      }
    }
    return null;
  }

  private rayEnd(ax: number, ay: number, bx: number, by: number): [number, number] {
    if (bx === ax) return [bx, by > ay ? this.price.top + this.price.h : this.price.top];
    const ex = bx > ax ? this.plotW() : 0;
    return [ex, ay + ((by - ay) * (ex - ax)) / (bx - ax)];
  }

  /** A finger on a line moves the line. Without this the browser takes the same finger to scroll the page. */
  private onTouch = (e: TouchEvent) => {
    if (e.touches.length !== 1 || this.tool !== "cursor" || this.s.n === 0) return;
    const y = e.touches[0].clientY - this.canvas.getBoundingClientRect().top;
    if (this.planAt(y, TOUCH) || this.ownAt(y, TOUCH)) e.preventDefault();
  };

  private onDown = (e: PointerEvent) => {
    if (e.button !== 0 || this.s.n === 0) return;
    const p = this.local(e);
    this.touches.set(e.pointerId, p);
    this.keyIndex = null;
    this.canvas.setPointerCapture(e.pointerId);
    if (this.touches.size === 2) {
      const [a, b] = [...this.touches.values()];
      this.pinch = Math.hypot(a.x - b.x, a.y - b.y);
      if (this.drag?.kind === "own") this.moved = null;
      this.drag = null;
      return;
    }
    this.pointer = p;
    if (this.tool !== "cursor") {
      if (this.tool === "hline") {
        const a = this.pointAt(p.x, p.y);
        this.finish({ kind: "hline", a, b: a });
        return;
      }
      if (this.draft && this.draft.kind === this.tool && this.tool !== "measure") {
        // The second click of a click-and-click drawing.
        this.finish({ ...this.draft, b: this.pointAt(p.x, p.y) });
        return;
      }
      const a = this.pointAt(p.x, p.y);
      this.draft = { kind: this.tool, a, b: a };
      this.drag = { kind: "new", x: p.x, y: p.y };
      this.invalidate();
      return;
    }
    this.draft = null;
    const within = e.pointerType === "touch" ? TOUCH : HIT;
    const f = this.planAt(p.y, within);
    const o = f ? null : this.ownAt(p.y, within);
    const hit = f || o ? null : this.drawingAt(p.x, p.y);
    if (f) this.drag = { kind: "plan", field: f };
    else if (o) this.drag = { kind: "own", line: o, y: p.y };
    else if (hit) {
      this.selected = hit.d.id;
      const at = this.pointAt(p.x, p.y);
      this.drag = hit.part === "body" ? { kind: "move", id: hit.d.id, t: at.t, p: at.p, from: hit.d } : { kind: "point", id: hit.d.id, which: hit.part };
    } else {
      this.selected = null;
      this.drag = { kind: "pan", x: p.x, right: this.right };
    }
    this.invalidate();
  };

  private onMove = (e: PointerEvent) => {
    const p = this.local(e);
    if (this.touches.has(e.pointerId)) this.touches.set(e.pointerId, p);
    if (this.touches.size === 2) {
      const [a, b] = [...this.touches.values()];
      const d = Math.hypot(a.x - b.x, a.y - b.y);
      if (this.pinch > 0 && d > 0) this.zoomAt(d / this.pinch, (a.x + b.x) / 2);
      this.pinch = d;
      return;
    }
    this.pointer = p;
    this.keyIndex = null;
    const g = this.drag;
    if (!g) {
      if (this.draft && this.tool !== "cursor" && this.tool !== "measure") this.draft.b = this.pointAt(p.x, p.y);
      if (this.tool === "cursor") this.canvas.style.cursor = this.planAt(p.y) || this.ownAt(p.y) ? "ns-resize" : this.drawingAt(p.x, p.y) ? "pointer" : "crosshair";
    } else if (g.kind === "pan") {
      this.right = g.right - (p.x - g.x) / this.barW;
      this.clampRight();
    } else if (g.kind === "plan") {
      this.ev.plan(g.field, Number(this.priceAt(p.y).toPrecision(6)));
    } else if (g.kind === "own") {
      // A click alone moves nothing.
      if (this.moved?.line.id === g.line.id || Math.abs(p.y - g.y) > 3) this.moved = { line: g.line, price: Number(this.priceAt(p.y).toPrecision(6)) };
    } else if (g.kind === "new") {
      if (this.draft) this.draft.b = this.pointAt(p.x, p.y);
    } else {
      const at = this.pointAt(p.x, p.y);
      this.drawings = this.drawings.map((d) => {
        if (d.id !== g.id) return d;
        if (g.kind === "point") return { ...d, [g.which]: at };
        const dt = at.t - g.t;
        const dp = at.p - g.p;
        const mv = (q: Point): Point => ({ t: q.t + dt, p: Math.max(1e-12, q.p + dp) });
        return { ...d, a: mv(g.from.a), b: mv(g.from.b) };
      });
    }
    this.invalidate();
  };

  private onUp = (e: PointerEvent) => {
    this.touches.delete(e.pointerId);
    this.pinch = 0;
    const g = this.drag;
    this.drag = null;
    if (g?.kind === "new" && this.draft) {
      const p = this.local(e);
      const dragged = Math.hypot(p.x - g.x, p.y - g.y) > 5;
      // A plain click waits for the second one; a drag is already complete.
      if (dragged && this.draft.kind !== "measure") this.finish(this.draft);
      else if (dragged) this.ev.toolDone();
    } else if (g?.kind === "move" || g?.kind === "point") this.ev.drawings(this.drawings);
    else if (g?.kind === "own" && this.moved) this.ev.own(this.moved);
    if (e.pointerType !== "mouse") this.pointer = null;
    this.invalidate();
  };

  private onCancel = (e: PointerEvent) => {
    this.touches.delete(e.pointerId);
    this.pinch = 0;
    if (this.drag?.kind === "own") this.moved = null;
    this.drag = null;
    this.pointer = null;
    this.invalidate();
  };

  private onLeave = () => {
    if (this.drag) return;
    this.pointer = null;
    this.invalidate();
  };

  private onBlur = () => {
    this.keyIndex = null;
    this.invalidate();
  };

  private onWheel = (e: WheelEvent) => {
    if (this.s.n === 0) return;
    e.preventDefault();
    const unit = e.deltaMode === 1 ? 16 : 1;
    if (e.shiftKey || Math.abs(e.deltaX) > Math.abs(e.deltaY)) {
      this.right += ((e.deltaX || e.deltaY) * unit) / this.barW;
      this.clampRight();
      this.invalidate();
    } else this.zoomAt(Math.exp(-e.deltaY * unit * 0.0015), Math.min(this.local(e).x, this.plotW()));
  };

  private onKey = (e: KeyboardEvent) => {
    if (e.ctrlKey || e.metaKey || e.altKey || this.s.n === 0) return;
    const step = e.shiftKey ? 10 : 1;
    const cur = this.keyIndex ?? this.s.n - 1;
    if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
      this.keyIndex = Math.max(0, Math.min(this.s.n - 1, this.keyIndex == null ? cur : cur + (e.key === "ArrowLeft" ? -step : step)));
      this.pointer = null;
      const span = this.plotW() / this.barW;
      if (this.keyIndex > this.right - 1) this.right = this.keyIndex + 2;
      if (this.keyIndex < this.right - span + 1) this.right = this.keyIndex + span - 2;
    } else if (e.key === "+" || e.key === "=") this.zoom(1.25);
    else if (e.key === "-") this.zoom(0.8);
    else if (e.key === "End") this.toLatest();
    else if (e.key === "Home") {
      this.right = this.plotW() / this.barW;
      this.clampRight();
    } else if (e.key === "Delete" || e.key === "Backspace") {
      if (!this.deleteSelected()) return;
    } else if (e.key === "Escape") {
      if (this.drag?.kind === "own") {
        this.drag = null;
        this.moved = null;
      } else if (!this.draft && this.selected == null && this.keyIndex == null && this.tool === "cursor") return;
      this.draft = null;
      this.selected = null;
      this.keyIndex = null;
      this.ev.toolDone();
    } else return;
    e.preventDefault();
    this.invalidate();
  };

  private finish(d: { kind: Tool; a: Point; b: Point }): void {
    this.draft = null;
    if (d.kind === "cursor" || d.kind === "measure") return;
    const id = this.drawings.reduce((m, x) => Math.max(m, x.id), 0) + 1;
    this.selected = id;
    this.change([...this.drawings, { id, kind: d.kind, a: d.a, b: d.b }].slice(-MAX_PER_MARKET));
    this.ev.toolDone();
  }

  // ── computing ──

  private col(k: string): Float64Array {
    let c = this.cols.get(k);
    if (!c) {
      c = new Float64Array(this.s.cap);
      this.cols.set(k, c);
    }
    return c;
  }

  private compute(): void {
    const s = this.s;
    if (this.calcRev === s.rev) return;
    this.calcRev = s.rev;
    if (this.on.has("vwap") && this.tf < 86_400_000) vwapLine(s.t, s.h, s.l, s.c, s.v, s.n, this.col("vwap"));
    if (this.on.has("ema9")) emaLine(s.c, s.n, 9, this.col("ema9"));
    if (this.on.has("ema21")) emaLine(s.c, s.n, 21, this.col("ema21"));
    if (this.on.has("sma50")) smaLine(s.c, s.n, 50, this.col("sma50"));
    const { ma1, ma2, bands, stoch, macd } = this.len;
    const average = (id: LineId, a: Average) => this.on.has(id) && (a.kind === "ema" ? emaLine : smaLine)(s.c, s.n, a.n, this.col(id));
    average("ma1", ma1);
    average("ma2", ma2);
    if (this.on.has("bands")) bandLines(s.c, s.n, bands.n, bands.k, this.col("bandMid"), this.col("bandUp"), this.col("bandLow"));
    if (this.on.has("rsi")) rsiLine(s.c, s.n, this.len.rsi, this.col("rsi"));
    if (this.on.has("stoch")) stochLines(s.h, s.l, s.c, s.n, stoch.n, stoch.smooth, stoch.d, this.col("stoch"), this.col("stochD"));
    if (this.on.has("atr")) atrLine(s.h, s.l, s.c, s.n, this.len.atr, this.col("atr"));
    if (this.on.has("macd")) macdLines(s.c, s.n, this.col("macd"), this.col("signal"), this.col("hist"), macd.fast, macd.slow, macd.signal);
  }

  /** The lines on now; the day's VWAP has no meaning on daily candles. */
  private lines() {
    return LINES.filter((l) => this.on.has(l.id) && (l.id !== "vwap" || this.tf < 86_400_000));
  }

  // ── painting ──

  private draw(): void {
    const { ctx, s, pal } = this;
    ctx.setTransform(this.dpr, 0, 0, this.dpr, 0, 0);
    ctx.fillStyle = pal.surface;
    ctx.fillRect(0, 0, this.w, this.h);
    if (s.n === 0) {
      this.told = "";
      this.ev.readout(null);
      return;
    }
    this.compute();
    this.clampRight();
    ctx.font = `11px ${FONT_SANS}`;
    ctx.textBaseline = "middle";

    const panes = PANES.filter((p) => this.on.has(p));
    const strips = this.formulas.filter((f) => f.line.pane);
    // Each goes on for a moment; what is left is done in the next picture.
    let more = false;
    for (const x of this.scripts) if (!x.run.ready(s, this.tf)) more = true;
    if (more) this.told = "";
    const under = this.scripts.filter((x) => x.run.strip);
    const below = panes.length + strips.length + under.length;
    // However many there are, the price keeps at least half of the height.
    const room = this.h - AXIS_H;
    const paneH = below ? Math.min((room * 0.5) / below, Math.max(52, Math.min(110, room * (below > 1 ? 0.16 : 0.2)))) : 0;
    const priceH = room - below * paneH;

    // The candles in view, and the price range they span.
    let i0 = Math.max(0, Math.floor(this.index(0)));
    const i1 = Math.min(s.n - 1, Math.ceil(this.index(this.plotW())));
    let lo = Infinity;
    let hi = -Infinity;
    let vMax = 0;
    for (let i = i0; i <= i1; i++) {
      if (s.l[i] < lo) lo = s.l[i];
      if (s.h[i] > hi) hi = s.h[i];
      if (s.v[i] > vMax) vMax = s.v[i];
    }
    if (!(hi >= lo)) {
      lo = s.l[s.n - 1];
      hi = s.h[s.n - 1];
    }
    // A plan or an order close by is brought into view; one far away must not flatten the candles.
    if (this.plan || this.own.length) {
      const span = hi - lo || hi * 0.01;
      // The line in hand never pulls the view along with it.
      const own = this.own.map((l) => (this.moved?.line.id === l.id ? null : l.price));
      for (const p of [...PLAN.map((f) => this.plan?.[f]), ...own]) {
        if (p != null && p > lo - span && p < hi + span) {
          lo = Math.min(lo, p);
          hi = Math.max(hi, p);
        }
      }
    }
    const span = hi - lo || hi * 0.002;
    const vol = this.on.has("volume");
    this.price = { top: 10, h: priceH - 20, lo: lo - span * (vol ? 0.2 : 0.04), hi: hi + span * 0.05 };

    const step = niceStep(this.price.hi - this.price.lo, Math.max(3, this.price.h / 56));
    const digits = Math.max(stepDigits(step), priceDigits(s.c[s.n - 1]));
    const num = (p: number, d = digits) => fmtNumber(p, "en-US", { minimumFractionDigits: d, maximumFractionDigits: d });
    const want = Math.ceil(ctx.measureText(num(this.price.hi)).width) + 16;
    if (Math.abs(want - this.axisW) > 1) {
      this.axisW = want;
      i0 = Math.max(0, Math.floor(this.index(0)));
    }
    const W = this.plotW();

    const prof = this.on.has("profile") ? this.profile(i0, i1) : null;
    const busiest = prof && prof.top >= 0 ? this.price.lo + ((prof.top + 0.5) / prof.vol.length) * (this.price.hi - this.price.lo) : null;

    // Grid and axes.
    const tags = [s.c[s.n - 1], busiest ?? NaN, ...PLAN.map((f) => this.plan?.[f] ?? NaN), ...this.own.map((l) => this.ownPrice(l)), ...this.alerts];
    ctx.strokeStyle = pal.line;
    ctx.lineWidth = 1;
    ctx.fillStyle = pal.faint;
    ctx.textAlign = "left";
    ctx.beginPath();
    for (let p = Math.ceil(this.price.lo / step) * step; p <= this.price.hi; p += step) {
      const y = Math.round(this.y(p)) + 0.5;
      ctx.moveTo(0, y);
      ctx.lineTo(W, y);
      // A label under a price tag would only show as smudges at its edges.
      if (y > 8 && y < priceH - 6 && !tags.some((t) => Math.abs(this.y(t) - y) < 15)) ctx.fillText(num(p), W + 8, y);
    }
    ctx.stroke();
    const tstep = timeStep(this.tf, this.barW, 76);
    ctx.textAlign = "center";
    const ticks = timeTicks(s, i0, i1, tstep, (t) => -new Date(t).getTimezoneOffset() * 60_000);
    let lastX = -Infinity;
    ctx.beginPath();
    for (const k of ticks) {
      const x = Math.round(this.x(k.i)) + 0.5;
      ctx.moveTo(x, 0);
      ctx.lineTo(x, this.h - AXIS_H);
      if (x - lastX < 56 || x < 24 || x > W - 20) continue;
      lastX = x;
      const day = tstep >= 86_400_000 || k.major;
      ctx.fillStyle = k.major ? pal.text : pal.faint;
      ctx.fillText(
        day ? fmtDay(k.t, undefined, tstep >= 30 * 86_400_000 ? { month: "short", year: "2-digit" } : { day: "numeric", month: "short" }) : fmtClock(k.t, undefined, { hour: "2-digit", minute: "2-digit" }),
        x,
        this.h - AXIS_H / 2,
      );
    }
    ctx.stroke();

    ctx.save();
    ctx.beginPath();
    ctx.rect(0, 0, W, priceH);
    ctx.clip();
    const onPrice = this.area(0, priceH, i0, i1);
    for (const x of this.scripts) x.run.onPrice(ctx, pal, this.ser, onPrice, (v) => this.y(v), true);
    if (prof) this.drawProfile(prof);
    this.drawEvents(priceH);
    const seen = this.levelsInView();
    this.drawLevels(seen);
    if (vol && vMax > 0) this.drawVolume(i0, i1, vMax, priceH);
    if (this.on.has("bands")) this.drawBands(i0, i1);
    this.drawCandles(i0, i1);
    for (const l of this.lines()) this.polyline(this.col(l.id), i0, i1, (v) => this.y(v), this.ser[l.slot], l.width);
    ctx.setLineDash(OWN_DASH);
    for (const { line, run } of this.formulas) if (!line.pane) this.polyline(run.line(), i0, i1, (v) => this.y(v), this.ser[line.slot], 1.5);
    ctx.setLineDash([]);
    for (const x of this.scripts) x.run.onPrice(ctx, pal, this.ser, onPrice, (v) => this.y(v), false);
    ctx.textAlign = "left";
    this.nameLevels(seen, num);
    this.names.length = 0;
    for (const p of this.patterns) this.drawPattern(p);
    for (const d of this.drawings) this.drawDrawing(d, d.id === this.selected, num);
    if (this.draft) this.drawDraft(this.draft, num);
    ctx.restore();

    panes.forEach((p, k) => this.drawPane(p, priceH + k * paneH, paneH, i0, i1));
    strips.forEach(({ line, run }, k) => drawFormulaPane(ctx, pal, this.ser[line.slot], line.name, run.line(), this.area(priceH + (panes.length + k) * paneH, paneH, i0, i1)));

    under.forEach((x, k) => x.run.under(ctx, pal, this.ser, this.area(priceH + (panes.length + strips.length + k) * paneH, paneH, i0, i1)));

    for (const p of this.alerts) if (p > this.price.lo && p < this.price.hi) this.level(p, pal.warn, num(p), [2, 4], _t("Alert"));
    // Under the other tags: where most was traded.
    if (busiest != null) this.tag(W, Math.round(this.y(busiest)) + 0.5, num(busiest), pal.line, pal.accent);
    this.drawOwn(num);
    // The newest price, and the plan's lines.
    const last = s.c[s.n - 1];
    const up = last >= s.o[s.n - 1];
    this.level(last, up ? pal.up : pal.down, num(last), [2, 3], null);
    if (this.plan) {
      const { entry, stop, notes } = this.plan;
      const name = (word: string, note?: string) => (note ? `${word}  ${note}` : word);
      if (entry != null) this.level(entry, pal.accent, num(entry), [], _t("Entry"));
      if (stop != null) this.level(stop, pal.down, num(stop), [6, 4], name(_t("Stop-loss"), notes?.stop));
      const parts = this.plan.target2 != null || this.plan.target3 != null;
      TARGETS.forEach((f, i) => {
        const target = this.plan?.[f];
        if (target != null) this.level(target, pal.up, num(target), [6, 4], name(parts ? `Target ${i + 1}` : _t("Target"), notes?.[f]));
      });
    }
    this.drawCross(num, priceH);
    this.report();

    if (this.index(0) < 40 && s.n < s.cap) this.ev.needOlder();
    if (more) this.invalidate();
  }

  /** A thin line through the candle in which a release falls, also ahead of the newest one, with its name at the top. */
  private drawEvents(priceH: number): void {
    // On daily candles every week would have its lines.
    if (this.events.length === 0 || this.tf >= 86_400_000) return;
    const { ctx, s, pal } = this;
    const W = this.plotW();
    ctx.strokeStyle = pal.muted;
    ctx.fillStyle = pal.muted;
    ctx.lineWidth = 1;
    ctx.textAlign = "center";
    let free = -Infinity;
    let free2 = -Infinity;
    for (const e of this.events) {
      const x = Math.round(this.x(Math.floor(timeToIndex(s, e.t, this.tf)))) + 0.5;
      if (x < 0) continue;
      if (x > W) break;
      ctx.setLineDash([2, 4]);
      this.line(x, 18, x, priceH);
      ctx.setLineDash([]);
      const w = ctx.measureText(e.label).width;
      const at = Math.max(w / 2 + 2, Math.min(W - w / 2 - 2, x));
      if (at - w / 2 >= free) {
        ctx.fillText(e.label, at, 9);
        free = at + w / 2 + 8;
        continue;
      }
      // No room beside its neighbour: a second row, next to its own line.
      const from = x + 4 + w <= W ? x + 4 : x - 4 - w;
      if (from < free2) continue;
      ctx.fillText(e.label, from + w / 2, 24);
      free2 = from + w + 8;
    }
  }

  /** The levels in view, the highest first. They never stretch the view: one far away is simply not there. */
  private levelsInView(): Level[] {
    // A day's own candle says it on a daily chart.
    return this.tf >= 86_400_000 ? [] : this.levels.filter((l) => l.p > this.price.lo && l.p < this.price.hi).sort((a, b) => b.p - a.p);
  }

  private drawLevels(seen: readonly Level[]): void {
    const { ctx } = this;
    const W = this.plotW();
    ctx.strokeStyle = this.pal.muted;
    ctx.lineWidth = 1;
    ctx.setLineDash([8, 4]);
    for (const l of seen) {
      const y = Math.round(this.y(l.p)) + 0.5;
      this.line(0, y, W, y);
    }
    ctx.setLineDash([]);
  }

  /** Their names at the right, over the candles. */
  private nameLevels(seen: readonly Level[], num: (p: number) => string): void {
    const { ctx, pal } = this;
    const x = this.plotW() - 6;
    ctx.textAlign = "right";
    let free = -Infinity;
    for (let i = 0; i < seen.length; i++) {
      const y = this.y(seen[i].p);
      let text = `${seen[i].label}  ${num(seen[i].p)}`;
      // Prices next to each other share one line of text; the page below has each number.
      if (i + 1 < seen.length && this.y(seen[i + 1].p) - y < 14) {
        text = seen[i].label;
        while (i + 1 < seen.length && this.y(seen[i + 1].p) - y < 14) text += `, ${seen[++i].label}`;
      }
      const at = Math.max(free, y - 8);
      const w = ctx.measureText(text).width;
      ctx.globalAlpha = 0.85;
      ctx.fillStyle = pal.surface;
      ctx.fillRect(x - w - 3, at - 6.5, w + 6, 13);
      ctx.globalAlpha = 1;
      ctx.fillStyle = pal.muted;
      ctx.fillText(text, x, at);
      free = at + 14;
    }
  }

  /** How much was traded at which price in the candles in view. */
  private profile(i0: number, i1: number): VolumeProfile {
    const { h, lo, hi } = this.price;
    const n = Math.max(8, Math.round(h / 6));
    if (this.bins.length !== n) this.bins = new Float64Array(n);
    return volumeProfile(this.s, i0, i1, lo, hi, this.bins);
  }

  /** Bars from the left edge, behind the candles. */
  private drawProfile(p: VolumeProfile): void {
    if (p.top < 0) return;
    const { ctx, pal } = this;
    const { top, h } = this.price;
    const n = p.vol.length;
    const W = this.plotW() * 0.22;
    const max = p.vol[p.top];
    const row = h / n;
    const edge = (k: number) => Math.round(top + h - k * row);
    ctx.fillStyle = pal.accent;
    for (const inside of [false, true]) {
      ctx.globalAlpha = inside ? 0.24 : 0.1;
      ctx.beginPath();
      for (let k = 0; k < n; k++) {
        if (p.vol[k] === 0 || k === p.top || (k >= p.from && k <= p.to) !== inside) continue;
        ctx.rect(0, edge(k + 1), (p.vol[k] / max) * W, edge(k) - edge(k + 1) - 1);
      }
      ctx.fill();
    }
    ctx.globalAlpha = 0.6;
    ctx.fillRect(0, edge(p.top + 1), W, edge(p.top) - edge(p.top + 1) - 1);
    ctx.globalAlpha = 1;
  }

  private drawVolume(i0: number, i1: number, vMax: number, priceH: number): void {
    const { ctx, s, pal } = this;
    const H = priceH * 0.16;
    const w = Math.max(1, Math.floor(this.barW * 0.7));
    ctx.globalAlpha = 0.28;
    for (const up of [true, false]) {
      ctx.fillStyle = up ? pal.up : pal.down;
      ctx.beginPath();
      for (let i = i0; i <= i1; i++) {
        if (s.c[i] >= s.o[i] !== up) continue;
        const h = Math.max(1, (s.v[i] / vMax) * H);
        ctx.rect(Math.round(this.x(i) - w / 2), priceH - h, w, h);
      }
      ctx.fill();
    }
    ctx.globalAlpha = 1;
  }

  private drawCandles(i0: number, i1: number): void {
    const { ctx, s, pal } = this;
    if (this.barW < 2) {
      // Too tight for bodies: high to low per candle still shows the shape.
      ctx.strokeStyle = pal.muted;
      ctx.beginPath();
      for (let i = i0; i <= i1; i++) {
        const x = Math.round(this.x(i)) + 0.5;
        ctx.moveTo(x, this.y(s.h[i]));
        ctx.lineTo(x, Math.max(this.y(s.l[i]), this.y(s.h[i]) + 1));
      }
      ctx.stroke();
      return;
    }
    let w = Math.max(1, Math.floor(this.barW * 0.72));
    // An odd width centres the wick on the body.
    if (w > 2 && w % 2 === 0) w -= 1;
    for (const up of [true, false]) {
      const color = up ? pal.up : pal.down;
      ctx.strokeStyle = color;
      ctx.fillStyle = color;
      ctx.lineWidth = 1;
      ctx.beginPath();
      for (let i = i0; i <= i1; i++) {
        if (s.c[i] >= s.o[i] !== up) continue;
        const x = Math.round(this.x(i)) + 0.5;
        ctx.moveTo(x, this.y(s.h[i]));
        ctx.lineTo(x, this.y(s.l[i]));
      }
      ctx.stroke();
      ctx.beginPath();
      for (let i = i0; i <= i1; i++) {
        if (s.c[i] >= s.o[i] !== up) continue;
        const a = Math.round(this.y(Math.max(s.o[i], s.c[i])));
        const b = Math.round(this.y(Math.min(s.o[i], s.c[i])));
        ctx.rect(Math.round(this.x(i)) + 0.5 - w / 2, a, w, Math.max(1, b - a));
      }
      ctx.fill();
      // Hollow rising candles: the direction reads without colour too.
      if (up && w >= 5) {
        ctx.fillStyle = pal.surface;
        ctx.beginPath();
        for (let i = i0; i <= i1; i++) {
          if (s.c[i] < s.o[i]) continue;
          const a = Math.round(this.y(s.c[i]));
          const b = Math.round(this.y(s.o[i]));
          if (b - a > 3) ctx.rect(Math.round(this.x(i)) + 0.5 - w / 2 + 1, a + 1, w - 2, b - a - 2);
        }
        ctx.fill();
      }
    }
  }

  private polyline(v: Float64Array, i0: number, i1: number, y: (v: number) => number, color: string, width: number): void {
    const { ctx } = this;
    ctx.strokeStyle = color;
    ctx.lineWidth = width;
    ctx.lineJoin = "round";
    ctx.beginPath();
    let pen = false;
    for (let i = i0; i <= i1; i++) {
      if (Number.isNaN(v[i])) {
        pen = false;
        continue;
      }
      if (pen) ctx.lineTo(this.x(i), y(v[i]));
      else ctx.moveTo(this.x(i), y(v[i]));
      pen = true;
    }
    ctx.stroke();
    ctx.lineWidth = 1;
  }

  private area(top: number, h: number, i0: number, i1: number): FlowArea {
    return { top, h, W: this.plotW(), right: this.w, i0, i1, x: (i) => this.x(i), barW: this.barW };
  }

  /** Behind the candles, in a quiet colour: three lines more must not hide the price. */
  private drawBands(i0: number, i1: number): void {
    const { ctx, pal } = this;
    const [up, low] = [this.col("bandUp"), this.col("bandLow")];
    let from = i0;
    while (from <= i1 && Number.isNaN(up[from])) from++;
    if (from > i1) return;
    ctx.fillStyle = pal.muted;
    ctx.globalAlpha = 0.07;
    ctx.beginPath();
    for (let i = from; i <= i1; i++) ctx.lineTo(this.x(i), this.y(up[i]));
    for (let i = i1; i >= from; i--) ctx.lineTo(this.x(i), this.y(low[i]));
    ctx.fill();
    ctx.globalAlpha = 1;
    const y = (v: number) => this.y(v);
    this.polyline(up, i0, i1, y, pal.muted, 1);
    this.polyline(low, i0, i1, y, pal.muted, 1);
    ctx.setLineDash([4, 4]);
    this.polyline(this.col("bandMid"), i0, i1, y, pal.muted, 1);
    ctx.setLineDash([]);
  }

  private drawPane(id: PaneId, top: number, h: number, i0: number, i1: number): void {
    const { ctx, pal } = this;
    const W = this.plotW();
    if (id === "flow") return drawFlow(ctx, pal, this.s, this.area(top, h, i0, i1));
    let lo: number;
    let hi: number;
    const main = this.col(id);
    const percent = id === "rsi" || id === "stoch";
    const [high, low] = id === "rsi" ? [70, 30] : [80, 20];
    if (percent) {
      lo = 0;
      hi = 100;
    } else {
      lo = Infinity;
      hi = -Infinity;
      for (const k of id === "macd" ? ["macd", "signal", "hist"] : ["atr"]) {
        const c = this.col(k);
        for (let i = i0; i <= i1; i++) {
          if (c[i] < lo) lo = c[i];
          if (c[i] > hi) hi = c[i];
        }
      }
      if (id === "macd") {
        const m = Math.max(Math.abs(lo), Math.abs(hi));
        lo = -m;
        hi = m;
      }
      if (!(hi > lo)) {
        const at = Number.isFinite(lo) ? lo : 0;
        lo = at - 1;
        hi = at + 1;
      }
    }
    const y = (v: number) => top + 6 + (1 - (v - lo) / (hi - lo)) * (h - 12);
    ctx.strokeStyle = pal["line-strong"];
    ctx.beginPath();
    ctx.moveTo(0, Math.round(top) + 0.5);
    ctx.lineTo(this.w, Math.round(top) + 0.5);
    ctx.stroke();

    ctx.save();
    ctx.beginPath();
    ctx.rect(0, top, W, h);
    ctx.clip();
    const guide = (v: number) => {
      ctx.strokeStyle = pal["line-strong"];
      ctx.setLineDash([3, 4]);
      ctx.beginPath();
      ctx.moveTo(0, Math.round(y(v)) + 0.5);
      ctx.lineTo(W, Math.round(y(v)) + 0.5);
      ctx.stroke();
      ctx.setLineDash([]);
    };
    if (percent) {
      guide(high);
      guide(low);
    }
    if (id === "stoch") this.polyline(this.col("stochD"), i0, i1, y, this.ser[2], 1.25);
    if (id === "macd") {
      guide(0);
      const hist = this.col("hist");
      const w = Math.max(1, Math.floor(this.barW * 0.6));
      ctx.fillStyle = pal["line-strong"];
      ctx.beginPath();
      for (let i = i0; i <= i1; i++) {
        if (Number.isNaN(hist[i])) continue;
        const a = y(Math.max(0, hist[i]));
        ctx.rect(Math.round(this.x(i) - w / 2), a, w, Math.max(1, y(Math.min(0, hist[i])) - a));
      }
      ctx.fill();
      this.polyline(this.col("signal"), i0, i1, y, this.ser[2], 1.25);
    }
    this.polyline(main, i0, i1, y, this.ser[0], 1.5);
    ctx.fillStyle = pal.muted;
    ctx.textAlign = "left";
    ctx.fillText(nameOf(id, this.len) ?? id, 8, top + 13);
    ctx.restore();

    ctx.fillStyle = pal.faint;
    ctx.textAlign = "left";
    if (percent) {
      ctx.fillText(String(high), W + 8, y(high));
      ctx.fillText(String(low), W + 8, y(low));
    } else {
      const d = Math.min(8, Math.max(0, 2 - Math.floor(Math.log10(Math.max(Math.abs(hi), Math.abs(lo)) || 1))));
      ctx.fillText(hi.toFixed(d), W + 8, y(hi) + 5);
      ctx.fillText(lo.toFixed(d), W + 8, y(lo) - 5);
    }
  }

  /** What the person holds and has ordered; the one that was moved also shows where it still is. */
  private drawOwn(num: (p: number) => string): void {
    const { ctx, pal } = this;
    // Beside the plan's names, and one below the other where prices are close.
    const x = this.plan ? 72 : 8;
    let free = -Infinity;
    const list = this.own.map((l) => ({ l, p: this.ownPrice(l) })).sort((a, b) => b.p - a.p);
    for (const { l, p } of list) {
      const color = l.kind === "stop" ? pal.down : l.kind === "target" ? pal.up : l.kind === "order" ? pal.warn : pal.accent;
      if (p !== l.price) {
        ctx.globalAlpha = 0.35;
        this.level(l.price, color, num(l.price), [6, 4], null);
        ctx.globalAlpha = 1;
      }
      const y = this.y(p);
      if (y < 0 || y > this.price.top + this.price.h + 10) continue;
      const at = Math.max(y, free);
      this.level(p, color, num(p), l.kind === "position" ? [] : [6, 4], l.key ? `\u2195 ${l.label}` : l.label, x, at);
      free = at + 19;
    }
  }

  /** A price across the chart with its tag on the axis. */
  private level(p: number, color: string, text: string, dash: number[], label: string | null, x = 8, labelY?: number): void {
    const { ctx } = this;
    const s = this.price;
    const y = Math.round(this.y(p)) + 0.5;
    if (y < 0 || y > s.top + s.h + 10) return;
    const W = this.plotW();
    ctx.strokeStyle = color;
    ctx.setLineDash(dash);
    ctx.beginPath();
    ctx.moveTo(0, y);
    ctx.lineTo(W, y);
    ctx.stroke();
    ctx.setLineDash([]);
    this.tag(W, y, text, color, this.pal.surface);
    if (label) {
      const w = ctx.measureText(label).width + 12;
      ctx.fillStyle = color;
      ctx.beginPath();
      const at = labelY == null ? y : Math.round(labelY) + 0.5;
      ctx.roundRect(x, at - 9, w, 18, 6);
      ctx.fill();
      ctx.fillStyle = this.pal.surface;
      ctx.textAlign = "left";
      ctx.fillText(label, x + 6, at + 0.5);
    }
  }

  private tag(x: number, y: number, text: string, bg: string, fg: string): void {
    const { ctx } = this;
    ctx.fillStyle = bg;
    ctx.beginPath();
    ctx.roundRect(x + 2, y - 9, this.axisW - 4, 18, 5);
    ctx.fill();
    ctx.fillStyle = fg;
    ctx.textAlign = "left";
    ctx.fillText(text, x + 8, y + 0.5);
  }

  private line(ax: number, ay: number, bx: number, by: number): void {
    this.ctx.beginPath();
    this.ctx.moveTo(ax, ay);
    this.ctx.lineTo(bx, by);
    this.ctx.stroke();
  }

  private drawDrawing(d: Omit<Drawing, "id">, selected: boolean, num: (p: number) => string): void {
    const { ctx, pal } = this;
    const [ax, ay] = this.px(d.a);
    const [bx, by] = this.px(d.b);
    ctx.strokeStyle = pal.accent;
    ctx.fillStyle = pal.accent;
    ctx.lineWidth = selected ? 2 : 1.5;
    if (d.kind === "hline") {
      this.line(0, ay, this.plotW(), ay);
      ctx.textAlign = "right";
      ctx.fillText(num(d.a.p), this.plotW() - 6, ay - 8);
    } else if (d.kind === "trend") this.line(ax, ay, bx, by);
    else if (d.kind === "ray") this.line(ax, ay, ...this.rayEnd(ax, ay, bx, by));
    else {
      const l = Math.min(ax, bx);
      const w = Math.abs(bx - ax);
      ctx.globalAlpha = 0.08;
      ctx.fillRect(l, Math.min(ay, by), w, Math.abs(by - ay));
      ctx.globalAlpha = 1;
      if (d.kind === "rect") ctx.strokeRect(l, Math.min(ay, by), w, Math.abs(by - ay));
      else {
        ctx.textAlign = "left";
        ctx.lineWidth = 1;
        let labelled = -Infinity;
        for (const f of FIB) {
          // 0 sits at the end of the swing, 1 at its start: how much was given back.
          const y = by + (ay - by) * f;
          this.line(l, y, l + w, y);
          if (Math.abs(y - labelled) < 13) continue; // two levels too close to label both
          labelled = y;
          ctx.fillText(`${(f * 100).toFixed(1)} %  ${num(d.b.p + (d.a.p - d.b.p) * f)}`, l + w + 5, y);
        }
      }
    }
    ctx.lineWidth = 1;
    if (selected && d.kind !== "hline") {
      for (const [x, y] of [
        [ax, ay],
        [bx, by],
      ]) {
        ctx.beginPath();
        ctx.arc(x, y, 5, 0, Math.PI * 2);
        ctx.fillStyle = pal.surface;
        ctx.fill();
        ctx.strokeStyle = pal.accent;
        ctx.stroke();
      }
    }
  }

  private drawDraft(d: { kind: Tool; a: Point; b: Point }, num: (p: number) => string): void {
    if (d.kind === "cursor") return;
    if (d.kind !== "measure") {
      this.drawDrawing({ kind: d.kind, a: d.a, b: d.b }, true, num);
      return;
    }
    const { ctx, pal } = this;
    const [ax, ay] = this.px(d.a);
    const [bx, by] = this.px(d.b);
    const up = d.b.p >= d.a.p;
    const color = up ? pal.up : pal.down;
    ctx.fillStyle = color;
    ctx.globalAlpha = 0.1;
    ctx.fillRect(Math.min(ax, bx), Math.min(ay, by), Math.abs(bx - ax), Math.abs(by - ay));
    ctx.globalAlpha = 1;
    const bars = Math.round(timeToIndex(this.s, d.b.t, this.tf) - timeToIndex(this.s, d.a.t, this.tf));
    const pct = (d.b.p / d.a.p - 1) * 100;
    const text = `${up ? "+" : "−"}${num(Math.abs(d.b.p - d.a.p))}  (${up ? "+" : "−"}${Math.abs(pct).toFixed(2)} %)  ${Math.abs(bars)} candles`;
    const w = ctx.measureText(text).width + 16;
    const x = Math.max(4, Math.min(this.plotW() - w - 4, (ax + bx) / 2 - w / 2));
    const y = Math.max(4, Math.min(ay, by) - 28);
    ctx.beginPath();
    ctx.roundRect(x, y, w, 22, 7);
    ctx.fill();
    ctx.fillStyle = pal.surface;
    ctx.textAlign = "left";
    ctx.fillText(text, x + 8, y + 11.5);
  }

  private drawPattern(p: PatternMark): void {
    const { ctx, pal } = this;
    const at = patternTimes(p).map((t) => this.x(timeToIndex(this.s, t, this.tf)));
    const from = Math.min(...at);
    const to = Math.max(...at);
    if (to < 0 || from > this.plotW()) return;
    const color = this.ser[5];
    // What is over stays faint: it is there to learn from, not to act on.
    const over = !alive(p);
    ctx.globalAlpha = over ? 0.4 : 1;
    ctx.strokeStyle = color;
    ctx.fillStyle = color;
    if (p.zone) {
      const hi = this.y(p.zone[1]);
      ctx.globalAlpha = over ? 0.06 : 0.14;
      ctx.fillRect(from, hi, to - from, Math.max(1, this.y(p.zone[0]) - hi));
      ctx.globalAlpha = over ? 0.4 : 1;
    }
    ctx.lineWidth = 1.75;
    ctx.setLineDash(p.state === "forming" ? [5, 4] : []);
    ctx.beginPath();
    p.points.forEach((q, k) => {
      const [x, y] = this.px(q);
      if (!p.joined) {
        ctx.moveTo(x + 3, y);
        ctx.arc(x, y, 3, 0, 2 * Math.PI);
      } else if (k === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    if (p.joined) ctx.stroke();
    else ctx.fill();
    ctx.lineWidth = p.joined ? 1 : 1.75;
    for (const l of p.lines) this.line(...this.px(l.a), ...this.px(l.b));
    ctx.setLineDash([]);
    ctx.lineWidth = 1;
    const xs = p.points.map((q) => this.px(q));
    ctx.textAlign = "center";
    // Corners with names of their own (X A B C D, LS H RS); plain numbers say nothing.
    p.points.forEach((q, k) => {
      if (!q.label || /^\d+$/.test(q.label)) return;
      const before = p.points[k - 1] ?? p.points[k + 1];
      ctx.fillText(q.label, xs[k][0], xs[k][1] + (before && before.p > q.p ? 11 : -10));
    });
    const text = `${patternTitle(p)}, ${stateWord(p)}`;
    const w = ctx.measureText(text).width + 14;
    // The name stays inside the chart while any of the pattern is, and moves down past names already there.
    const mid = xs.reduce((a, q) => a + q[0], 0) / xs.length;
    const x = Math.max(w / 2 + 2, Math.min(this.plotW() - w / 2 - 2, mid));
    let y = Math.max(2, Math.min(...xs.map((q) => q[1])) - 40);
    for (let k = 0; k < this.names.length; k++) {
      const n = this.names[k];
      if (Math.abs(n.y - y) >= 21 || Math.abs(n.x - x) >= (n.w + w) / 2 + 2) continue;
      y = n.y + 21;
      k = -1;
    }
    this.names.push({ x, y, w });
    ctx.beginPath();
    ctx.roundRect(x - w / 2, y, w, 19, 6);
    ctx.fill();
    ctx.globalAlpha = 1;
    ctx.fillStyle = pal.surface;
    ctx.fillText(text, x, y + 10);
  }

  private pickedIndex(): number | null {
    if (this.keyIndex != null) return this.keyIndex;
    if (!this.pointer || this.pointer.x > this.plotW()) return null;
    return Math.max(0, Math.min(this.s.n - 1, Math.round(this.index(this.pointer.x))));
  }

  private drawCross(num: (p: number) => string, priceH: number): void {
    const i = this.pickedIndex();
    if (i == null || this.drag?.kind === "pan") return;
    const { ctx, pal, s } = this;
    const W = this.plotW();
    ctx.strokeStyle = pal.faint;
    ctx.setLineDash([3, 3]);
    const x = Math.round(this.x(i)) + 0.5;
    this.line(x, 0, x, this.h - AXIS_H);
    const y = this.keyIndex != null ? this.y(s.c[i]) : this.pointer!.y;
    if (y < priceH) this.line(0, Math.round(y) + 0.5, W, Math.round(y) + 0.5);
    ctx.setLineDash([]);
    if (y < priceH) this.tag(W, y, num(this.keyIndex != null ? s.c[i] : this.priceAt(y)), pal.text, pal.surface);
    const text = this.tf >= 86_400_000 ? fmtDay(s.t[i], undefined, { day: "numeric", month: "short", year: "numeric" }) : `${fmtDay(s.t[i], undefined, { day: "numeric", month: "short" })} ${fmtClock(s.t[i], undefined, { hour: "2-digit", minute: "2-digit" })}`;
    const w = ctx.measureText(text).width + 14;
    const tx = Math.max(0, Math.min(W - w, x - w / 2));
    ctx.fillStyle = pal.text;
    ctx.beginPath();
    ctx.roundRect(tx, this.h - AXIS_H + 2, w, AXIS_H - 4, 5);
    ctx.fill();
    ctx.fillStyle = pal.surface;
    ctx.textAlign = "left";
    ctx.fillText(text, tx + 7, this.h - AXIS_H / 2 + 0.5);
  }

  private report(): void {
    const at = this.pickedIndex();
    const i = at ?? this.s.n - 1;
    // Dragging draws every frame, and mostly nothing in the line above changes.
    const now = `${i} ${at != null} ${this.s.rev}`;
    if (now === this.told) return;
    this.told = now;
    const values: Readout["values"] = {};
    for (const l of this.lines()) values[l.id] = this.col(l.id)[i];
    for (const k of ["rsi", "atr"] as const) if (this.on.has(k)) values[k] = this.col(k)[i];
    if (this.on.has("bands")) {
      values.bandUp = this.col("bandUp")[i];
      values.bandLow = this.col("bandLow")[i];
    }
    if (this.on.has("stoch")) {
      values.stoch = this.col("stoch")[i];
      values.stochD = this.col("stochD")[i];
    }
    if (this.on.has("macd")) {
      values.macd = this.col("macd")[i];
      values.signal = this.col("signal")[i];
    }
    if (this.on.has("flow")) values.flow = boughtShare(this.s, i);
    this.ev.readout({ i, picked: at != null, values, formulas: this.formulas.map(({ line, run }) => ({ line, value: run.line()[i] })), scripts: this.scripts.flatMap((x) => x.run.values(i, this.pal, this.ser)) });
  }
}
