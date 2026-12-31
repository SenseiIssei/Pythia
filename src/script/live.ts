// A script on a living chart. Closed candles are worked through once, the
// newest one again on every price. Long histories are done in short slices, a
// few milliseconds per picture, so the chart never stands still.

import type { Palette } from "../design/tokens";
import type { BarSeries } from "../trading/bars";
import type { ChartScript, ScriptSpec, ScriptValue } from "../trading/chartScripts";
import type { FlowArea } from "../trading/flow";
import { marketLabel, type MarketRef } from "../trading/feeds";
import { ownNumber } from "../trading/formulaDraw";
import { Broker } from "./broker";
import { pictures, span, tables, type Board } from "./pictures";
import { compile, tickOf, type Candles, type InputValues, type Plot, type Program } from "./compile";
import { OtherStore } from "./otherLoad";
import { parse, ScriptError, type Tree } from "./parse";
import { Run } from "./run";

const SLICE_MS = 8;
const WHITE = 0xffffffff;
const BLACK = 0x363a45ff;
/** Lines whose numbers fit into the row over the chart. */
const TOLD = 5;

const shared = new OtherStore();

export type Told = (error: ScriptError | null) => void;

/** The scripts of a page as the chart takes them. */
export function specOf(id: string, source: string, values: InputValues, symbol: string, tell?: Told, market?: MarketRef): ScriptSpec {
  return { key: `${id}\n${symbol}\n${JSON.stringify(values)}\n${source}`, make: (redraw) => new LiveScript(source, values, symbol, tell, market, redraw) };
}

export class LiveScript implements ChartScript {
  title = "";
  strip = false;
  private readonly tree: Tree | null = null;
  private p: Program | null = null;
  private b: Broker | null = null;
  private moved = -1;
  private rev = -1;
  private tf = 0;
  /** Closed candles that are done. */
  private at = 0;
  private broken = false;
  /** Which state of the other candles this was worked out with. */
  private seen = -1;
  private said: string | null = null;

  constructor(
    source: string,
    private readonly chosen: InputValues,
    private readonly symbol: string,
    private readonly tell?: Told,
    private readonly market?: MarketRef,
    private readonly redraw?: () => void,
    private readonly store: OtherStore = shared,
  ) {
    try {
      this.tree = parse(source);
    } catch (e) {
      this.fail(e);
    }
  }

  private fail(e: unknown): void {
    this.broken = true;
    this.p = this.b = null;
    this.strip = false;
    if (!(e instanceof ScriptError)) throw e;
    // Told after the picture is done, never while one is being drawn.
    if (this.tell) setTimeout(this.tell, 0, e);
  }

  ready(s: BarSeries, tfMs: number): boolean {
    if (this.broken || !this.tree || s.n === 0) return true;
    try {
      if (this.p?.wants.length) this.others(this.p, s);
      if (!this.p || s.moved !== this.moved || tfMs !== this.tf || this.at > s.n || (this.p.wants.length && this.seen !== this.store.rev)) {
        this.seen = this.store.rev;
        this.p = compile(this.tree, new Run(s, tfMs), this.chosen, this.symbol, { market: this.market, others: this.store.get });
        if (!this.p.wants.length || this.others(this.p, s)) this.say(null);
        this.title = this.p.title;
        this.strip = !this.p.overlay && (this.p.plots.some((x) => x.kind !== "back" && !x.over) || this.p.levels.length > 0 || this.p.candles.length > 0 || this.p.draws);
        this.b = this.p.strategy
          ? new Broker(s, { from: 0, to: Infinity, start: this.p.start, cost: 0, shorts: true, size: this.p.size, most: this.p.most, tick: tickOf(s.c[s.n - 1]) })
          : null;
        this.moved = s.moved;
        this.tf = tfMs;
        this.at = 0;
        this.rev = -1;
      }
      if (this.rev === s.rev) return true;
      const since = performance.now();
      while (this.at < s.n - 1) {
        this.b?.begin(this.at);
        this.p.step(this.at++, this.b);
        if (this.at % 64 === 0 && performance.now() - since > SLICE_MS) return false;
      }
      // The candle still being made: its lines are drawn, but orders wait until it closes.
      if (this.b) this.b.o.to = 0;
      this.p.step(s.n - 1, this.b);
      if (this.b) this.b.o.to = Infinity;
      this.rev = s.rev;
    } catch (e) {
      this.fail(e);
    }
    return true;
  }

  /** Asks for the candles of other lengths and markets, and says so when they cannot be had. */
  private others(p: Program, s: BarSeries): boolean {
    this.store.ask(p.wants, s.t[0]);
    if (this.redraw) this.store.tell(this.redraw);
    const bad = this.store.trouble(p.wants);
    if (bad) this.say(new ScriptError(`The candles of ${marketLabel(bad.want.market)} could not be read. ${bad.error.message}`, bad.want.at));
    return !bad;
  }

  private say(e: ScriptError | null): void {
    if (e && e.message === this.said) return;
    this.said = e?.message ?? null;
    if (this.tell) setTimeout(this.tell, 0, e);
  }

  private paint(c: number, pal: Palette, ser: readonly string[], k: number): string {
    // Black and white were chosen for one background only.
    if (Number.isNaN(c)) return ser[k % ser.length];
    if (c === WHITE || c === BLACK) return pal.text;
    return `#${Math.round(c).toString(16).padStart(8, "0")}`;
  }

  private colorAt(p: Plot, i: number, pal: Palette, ser: readonly string[], k: number): string | null {
    if (typeof p.color === "number") return this.paint(p.color, pal, ser, k);
    return Number.isNaN(p.color[i]) ? null : this.paint(p.color[i], pal, ser, k);
  }

  onPrice(ctx: CanvasRenderingContext2D, pal: Palette, ser: readonly string[], a: FlowArea, y: (p: number) => number, behind: boolean): void {
    const { p } = this;
    if (!p) return;
    if (!behind && p.tint) this.tinted(ctx, pal, p.tint, a, y);
    if (behind && !this.strip) this.fillings(ctx, pal, a, y);
    if (!behind && !this.strip) for (const c of p.candles) this.candles(ctx, pal, c, a, y);
    p.plots.forEach((x, k) => {
      if ((x.kind === "back") !== behind) return;
      if (x.kind === "back") this.back(ctx, pal, ser, x, k, a);
      else if (this.strip && !x.over) return;
      else if (x.kind === "mark") this.marks(ctx, pal, ser, x, k, a, y);
      else this.series(ctx, pal, ser, x, k, a, y);
    });
    if (behind) return;
    if (!this.strip) for (const l of p.levels) this.level(ctx, pal, l.p, l.color, a, y);
    if (this.b) this.trades(ctx, pal, a, y);
    if (p.draws && !this.strip) this.drawings(ctx, pal, a, y);
  }

  private drawings(ctx: CanvasRenderingContext2D, pal: Palette, a: FlowArea, y: (p: number) => number): void {
    const { run } = this.p!;
    const ink = (c: number) => (Number.isNaN(c) || c % 256 === 0 ? null : `#${Math.round(c).toString(16).padStart(8, "0")}`);
    const b: Board = { ctx, a, y, s: run.s, tfMs: run.tfMs, ink, plain: (c) => (c === WHITE || c === BLACK ? pal.text : ink(c)) };
    ctx.save();
    pictures(run, b);
    tables(run, b, a.W, a.h);
    ctx.restore();
  }

  private pick(c: number | Float64Array, i: number): number {
    return typeof c === "number" ? c : c[i];
  }

  private fillings(ctx: CanvasRenderingContext2D, pal: Palette, a: FlowArea, y: (p: number) => number): void {
    for (const f of this.p!.between) {
      let color: string | null = null;
      let from = -1;
      const end = (last: number) => {
        if (from >= 0 && color && last > from) {
          for (let i = last; i >= from; i--) ctx.lineTo(a.x(i), y(this.pick(f.b, i)));
          ctx.closePath();
          ctx.fillStyle = color;
          ctx.fill();
        }
        from = -1;
      };
      for (let i = a.i0; i <= a.i1; i++) {
        const c = this.pick(f.color, i);
        const gone = Number.isNaN(this.pick(f.a, i) + this.pick(f.b, i));
        // Without a colour a light one, so that something is seen.
        const now = gone || (Number.isNaN(c) && typeof f.color !== "number") ? null : Number.isNaN(c) ? `${pal.accent}22` : this.paint(c, pal, [], 0);
        if (from >= 0 && !gone) ctx.lineTo(a.x(i), y(this.pick(f.a, i)));
        if (now === color && from >= 0) continue;
        end(gone ? i - 1 : i);
        color = now;
        if (!now) continue;
        from = i;
        ctx.beginPath();
        ctx.moveTo(a.x(i), y(this.pick(f.a, i)));
      }
      end(a.i1);
    }
  }

  private body(ctx: CanvasRenderingContext2D, a: FlowArea, i: number, o: number, h: number, l: number, c: number, wick: string, color: string, thin: boolean): void {
    const x = Math.round(a.x(i)) + 0.5;
    let w = Math.max(1, Math.floor(a.barW * 0.72));
    if (w > 2 && w % 2 === 0) w -= 1;
    ctx.lineWidth = 1;
    ctx.strokeStyle = wick;
    ctx.beginPath();
    ctx.moveTo(x, h);
    ctx.lineTo(x, l);
    if (thin) {
      ctx.moveTo(x - w / 2, o);
      ctx.lineTo(x, o);
      ctx.moveTo(x, c);
      ctx.lineTo(x + w / 2, c);
    }
    ctx.stroke();
    if (thin || a.barW < 2) return;
    ctx.fillStyle = color;
    ctx.fillRect(x - w / 2, Math.min(o, c), w, Math.max(1, Math.abs(c - o)));
  }

  private candles(ctx: CanvasRenderingContext2D, pal: Palette, k: Candles, a: FlowArea, y: (p: number) => number): void {
    for (let i = a.i0; i <= a.i1; i++) {
      if (Number.isNaN(k.o[i] + k.h[i] + k.l[i] + k.c[i])) continue;
      const c = this.pick(k.color, i);
      if (Number.isNaN(c) && typeof k.color !== "number") continue;
      const color = Number.isNaN(c) ? (k.c[i] >= k.o[i] ? pal.up : pal.down) : this.paint(c, pal, [], 0);
      const w = this.pick(k.wick, i);
      this.body(ctx, a, i, y(k.o[i]), y(k.h[i]), y(k.l[i]), y(k.c[i]), Number.isNaN(w) ? color : this.paint(w, pal, [], 0), color, k.thin);
    }
  }

  /** The candles of the chart once more, in the colours the script wants. */
  private tinted(ctx: CanvasRenderingContext2D, pal: Palette, tint: Float64Array, a: FlowArea, y: (p: number) => number): void {
    const { s } = this.p!.run;
    for (let i = a.i0; i <= a.i1; i++) {
      if (Number.isNaN(tint[i])) continue;
      const color = this.paint(tint[i], pal, [], 0);
      this.body(ctx, a, i, y(s.o[i]), y(s.h[i]), y(s.l[i]), y(s.c[i]), color, color, false);
    }
  }

  under(ctx: CanvasRenderingContext2D, pal: Palette, ser: readonly string[], a: FlowArea): void {
    const { p } = this;
    if (!p) return;
    let lo = Infinity;
    let hi = -Infinity;
    const see = (v: number) => {
      if (v < lo) lo = v;
      if (v > hi) hi = v;
    };
    for (const x of p.plots) {
      if (x.kind === "back" || x.over || (x.kind === "mark" && x.place !== "absolute")) continue;
      for (let i = a.i0; i <= a.i1; i++) see(x.v[i]);
      if (x.kind === "bars" || x.kind === "area") see(x.base);
    }
    for (const k of p.candles)
      for (let i = a.i0; i <= a.i1; i++) {
        see(k.h[i]);
        see(k.l[i]);
      }
    if (p.draws && hi < lo) span(p.run, a.i0, a.i1, see);
    if (hi >= lo) for (const l of p.levels) see(l.p);
    const any = hi >= lo;
    if (!any) [lo, hi] = [0, 1];
    const pad = hi > lo ? 0 : Math.abs(hi) * 0.01 || 1;
    const y = (v: number) => a.top + 8 + (1 - (v - lo + pad) / (hi - lo + 2 * pad)) * (a.h - 16);
    ctx.lineWidth = 1;
    ctx.strokeStyle = pal["line-strong"];
    ctx.beginPath();
    ctx.moveTo(0, Math.round(a.top) + 0.5);
    ctx.lineTo(a.right, Math.round(a.top) + 0.5);
    ctx.stroke();
    ctx.save();
    ctx.beginPath();
    ctx.rect(0, a.top, a.W, a.h);
    ctx.clip();
    this.fillings(ctx, pal, a, y);
    for (const l of p.levels) this.level(ctx, pal, l.p, l.color, a, y);
    for (const c of p.candles) this.candles(ctx, pal, c, a, y);
    p.plots.forEach((x, k) => {
      if (x.kind === "back" || x.over) return;
      if (x.kind === "mark") this.marks(ctx, pal, ser, x, k, a, y);
      else this.series(ctx, pal, ser, x, k, a, y);
    });
    if (p.draws) this.drawings(ctx, pal, a, y);
    ctx.textAlign = "left";
    ctx.globalAlpha = 0.85;
    ctx.fillStyle = pal.surface;
    ctx.fillRect(4, a.top + 6, ctx.measureText(this.title).width + 8, 14);
    ctx.globalAlpha = 1;
    ctx.fillStyle = pal.muted;
    ctx.fillText(this.title, 8, a.top + 13);
    ctx.restore();
    if (!any) return;
    ctx.textAlign = "left";
    ctx.fillStyle = pal.faint;
    ctx.fillText(ownNumber(hi), a.W + 8, a.top + 12);
    ctx.fillText(ownNumber(lo), a.W + 8, a.top + a.h - 10);
  }

  private level(ctx: CanvasRenderingContext2D, pal: Palette, p: number, color: number, a: FlowArea, y: (p: number) => number): void {
    ctx.strokeStyle = Number.isNaN(color) ? pal.faint : this.paint(color, pal, [], 0);
    ctx.lineWidth = 1;
    ctx.setLineDash([4, 4]);
    ctx.beginPath();
    ctx.moveTo(0, Math.round(y(p)) + 0.5);
    ctx.lineTo(a.W, Math.round(y(p)) + 0.5);
    ctx.stroke();
    ctx.setLineDash([]);
  }

  private back(ctx: CanvasRenderingContext2D, pal: Palette, ser: readonly string[], p: Plot, k: number, a: FlowArea): void {
    ctx.save();
    for (let i = a.i0; i <= a.i1; i++) {
      // bgcolor(up ? color.green : na): the number itself is the colour.
      const c = p.v[i];
      if (!(c > 1)) continue;
      ctx.fillStyle = this.paint(c, pal, ser, k);
      // A full colour would hide everything; the original softens it as well.
      ctx.globalAlpha = c % 256 === 255 ? 0.15 : 1;
      ctx.fillRect(a.x(i) - a.barW / 2, a.top, a.barW + 0.5, a.h);
    }
    ctx.restore();
  }

  private series(ctx: CanvasRenderingContext2D, pal: Palette, ser: readonly string[], p: Plot, k: number, a: FlowArea, y: (p: number) => number): void {
    const { v } = p;
    const { i0, i1, x } = a;
    ctx.lineJoin = "round";
    ctx.lineWidth = p.width + 0.5;
    if (p.kind === "bars" || p.kind === "dots") {
      const w = p.kind === "bars" ? Math.max(1, Math.floor(a.barW * 0.7)) : 0;
      const zero = y(p.base);
      for (let i = i0; i <= i1; i++) {
        if (Number.isNaN(v[i])) continue;
        const c = this.colorAt(p, i, pal, ser, k);
        if (!c) continue;
        ctx.fillStyle = c;
        const at = y(v[i]);
        if (w) ctx.fillRect(Math.round(a.x(i) - w / 2), Math.min(at, zero), w, Math.max(1, Math.abs(at - zero)));
        else {
          ctx.beginPath();
          ctx.arc(x(i), at, p.width + 0.5, 0, 7);
          ctx.fill();
        }
      }
      ctx.lineWidth = 1;
      return;
    }
    // One stroke for each stretch of the same colour.
    let color: string | null = null;
    let from = -1;
    const end = (last: number) => {
      if (from >= 0 && color) {
        ctx.strokeStyle = color;
        ctx.stroke();
        if (p.kind === "area") {
          ctx.lineTo(x(last), y(p.base));
          ctx.lineTo(x(from), y(p.base));
          ctx.globalAlpha = 0.18;
          ctx.fillStyle = color;
          ctx.fill();
          ctx.globalAlpha = 1;
        }
      }
      from = -1;
    };
    for (let i = i0; i <= i1; i++) {
      const c = Number.isNaN(v[i]) ? null : this.colorAt(p, i, pal, ser, k);
      if (c === null) {
        end(i - 1);
        color = null;
        continue;
      }
      if (from >= 0) {
        if (p.kind === "step") ctx.lineTo(x(i), y(v[i - 1]));
        ctx.lineTo(x(i), y(v[i]));
      }
      if (c !== color || from < 0) {
        end(i);
        ctx.beginPath();
        ctx.moveTo(x(i), y(v[i]));
        from = i;
        color = c;
      }
    }
    end(i1);
    ctx.lineWidth = 1;
  }

  private marks(ctx: CanvasRenderingContext2D, pal: Palette, ser: readonly string[], p: Plot, k: number, a: FlowArea, y: (p: number) => number): void {
    const s = this.p!.run.s;
    const r = Math.min(6, Math.max(3, a.barW * 0.5));
    ctx.textAlign = "center";
    for (let i = a.i0; i <= a.i1; i++) {
      if (Number.isNaN(p.v[i])) continue;
      const c = this.colorAt(p, i, pal, ser, k);
      if (!c) continue;
      const x = a.x(i);
      const below = p.place === "belowbar" || p.place === "bottom";
      const at = p.place === "absolute" ? y(p.v[i]) : p.place === "top" ? a.top + 12 : p.place === "bottom" ? a.top + a.h - 12 : this.strip && !p.over ? (below ? a.top + a.h - 12 : a.top + 12) : below ? y(s.l[i]) + r + 5 : y(s.h[i]) - r - 5;
      ctx.fillStyle = ctx.strokeStyle = c;
      if (p.shape !== "char") shape(ctx, p.shape!, x, at, r);
      if (p.text && (p.shape === "char" || a.barW > 4)) ctx.fillText(p.text, x, p.shape === "char" ? at : below ? at + r + 9 : at - r - 9);
    }
  }

  /** Where the strategy went in and out. */
  private trades(ctx: CanvasRenderingContext2D, pal: Palette, a: FlowArea, y: (p: number) => number): void {
    const { s } = this.p!.run;
    const r = Math.min(6, Math.max(3.5, a.barW * 0.5));
    ctx.textAlign = "center";
    for (const m of this.b!.marks) {
      if (m.i < a.i0 || m.i > a.i1) continue;
      const buys = m.in === m.d > 0;
      const x = a.x(m.i);
      const at = buys ? y(s.l[m.i]) + r + 6 : y(s.h[m.i]) - r - 6;
      ctx.fillStyle = ctx.strokeStyle = m.in ? (m.d > 0 ? pal.up : pal.down) : pal.muted;
      shape(ctx, buys ? "triangleup" : "triangledown", x, at, r);
      ctx.beginPath();
      ctx.moveTo(x - r, y(m.p));
      ctx.lineTo(x + r, y(m.p));
      ctx.stroke();
      if (a.barW > 5 && m.id) ctx.fillText(m.id.slice(0, 12), x, buys ? at + r + 9 : at - r - 9);
    }
  }

  values(i: number, pal: Palette, ser: readonly string[]): ScriptValue[] {
    const out: ScriptValue[] = [];
    this.p?.plots.forEach((p, k) => {
      if (out.length < TOLD && p.kind !== "mark" && p.kind !== "back") out.push({ name: p.title || this.title, value: p.v[i], color: this.colorAt(p, i, pal, ser, k) ?? pal.muted });
    });
    return out;
  }
}

function shape(ctx: CanvasRenderingContext2D, kind: string, x: number, y: number, r: number): void {
  ctx.beginPath();
  if (kind === "circle") ctx.arc(x, y, r * 0.8, 0, 7);
  else if (kind === "square" || kind === "flag") ctx.rect(x - r * 0.8, y - r * 0.8, r * 1.6, r * 1.6);
  else if (kind === "diamond") {
    ctx.moveTo(x, y - r);
    ctx.lineTo(x + r, y);
    ctx.lineTo(x, y + r);
    ctx.lineTo(x - r, y);
  } else if (kind === "cross" || kind === "xcross") {
    const d = kind === "cross" ? 0 : r * 0.7;
    const e = kind === "cross" ? r : r * 0.7;
    ctx.moveTo(x - e, y - d);
    ctx.lineTo(x + e, y + d);
    ctx.moveTo(x - d, y + e);
    ctx.lineTo(x + d, y - e);
    ctx.lineWidth = 2;
    ctx.stroke();
    ctx.lineWidth = 1;
    return;
  } else {
    const up = /up$/.test(kind) ? 1 : -1;
    ctx.moveTo(x, y - r * up);
    ctx.lineTo(x + r, y + r * 0.8 * up);
    ctx.lineTo(x - r, y + r * 0.8 * up);
  }
  ctx.closePath();
  ctx.fill();
}
