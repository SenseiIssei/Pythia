// Paints what a script drew one by one: lines, labels, boxes, tables, fillings
// and lines through many points.

import type { FlowArea } from "../trading/flow";
import type { BarSeries } from "../trading/bars";
import { Dict, List, Obj } from "./heap";
import type { Run, Value } from "./run";

export interface Board {
  ctx: CanvasRenderingContext2D;
  a: FlowArea;
  y: (p: number) => number;
  s: BarSeries;
  tfMs: number;
  /** A colour of the script for the screen, null when missing. */
  ink: (c: number) => string | null;
  /** The same for words without a ground of their own: black and white give way to what can be read. */
  plain: (c: number) => string | null;
}

/** Words on a full ground keep their colour. */
const wordsOn = (b: Board, c: number, ground: number) => (ground % 256 >= 100 ? b.ink(c) : b.plain(c));

const SIZE: Record<string, number> = { tiny: 9, small: 10, normal: 12, auto: 11, large: 15, huge: 20 };
const dash = (style: Value): number[] => (/dash/.test(String(style)) ? [6, 4] : /dot/.test(String(style)) ? [2, 3] : []);
const num = (x: Obj, name: string) => x.get(name) as number;
const colorOf = (b: Board, x: Obj, name: string) => b.ink(num(x, name));

/** Where a time falls, also between two candles and beyond the newest. */
function placeOf(b: Board, t: number): number {
  const { s, tfMs } = b;
  const last = s.n - 1;
  if (t >= s.t[last]) return last + (t - s.t[last]) / tfMs;
  if (t <= s.t[0]) return (t - s.t[0]) / tfMs;
  let lo = 0;
  let hi = last;
  while (hi - lo > 1) {
    const m = (lo + hi) >> 1;
    if (s.t[m] <= t) lo = m;
    else hi = m;
  }
  return lo + (t - s.t[lo]) / (s.t[hi] - s.t[lo]);
}
const across = (b: Board, x: Obj, v: Value) => b.a.x(x.get("xloc") === "bar_time" ? placeOf(b, v as number) : (v as number));

const all = (r: Run, kind: string): Obj[] => (r.drawn.get(kind)?.a ?? []) as Obj[];

function font(ctx: CanvasRenderingContext2D, size: Value): number {
  const px = typeof size === "number" ? Math.min(40, Math.max(6, size)) : (SIZE[String(size)] ?? 12);
  ctx.font = ctx.font.replace(/[\d.]+px/, `${px}px`);
  return px;
}

/** The two ends of a line on the screen, drawn on to the edge where wished. */
function ends(b: Board, l: Obj): [number, number, number, number] | null {
  let [x1, y1, x2, y2] = [across(b, l, l.get("x1")), b.y(num(l, "y1")), across(b, l, l.get("x2")), b.y(num(l, "y2"))];
  if (Number.isNaN(x1 + y1 + x2 + y2)) return null;
  const on = String(l.get("extend"));
  if (on !== "none") {
    const W = b.a.W;
    if (x1 === x2) {
      const up = y2 < y1 ? -1 : 1;
      if (on === "right" || on === "both") y2 = up > 0 ? b.a.top + b.a.h : b.a.top;
      if (on === "left" || on === "both") y1 = up > 0 ? b.a.top : b.a.top + b.a.h;
    } else {
      const k = (y2 - y1) / (x2 - x1);
      const reach = (x: number, y: number, to: number): [number, number] => [to, y + (to - x) * k];
      const right = x2 > x1;
      if (on === "both" || on === "right") [x2, y2] = reach(x2, y2, right ? Math.max(W, x2) : Math.min(0, x2));
      if (on === "both" || on === "left") [x1, y1] = reach(x1, y1, right ? Math.min(0, x1) : Math.max(W, x1));
    }
  }
  return [x1, y1, x2, y2];
}

function text(b: Board, words: string, x: number, y: number, w: number, h: number, size: Value, color: string, side: Value, up: Value, clip: boolean): void {
  const { ctx } = b;
  const px = font(ctx, size);
  const lines = words.split("\n").slice(0, 60);
  const wide = clip ? Math.min(px, (h - 2) / lines.length / 1.25, (w - 4) / Math.max(1, ...lines.map((l) => ctx.measureText(l).width / px))) : px;
  if (wide < 6) return;
  if (wide < px) font(ctx, wide);
  const step = Math.min(wide, px) * 1.25;
  const align = String(side);
  ctx.fillStyle = color;
  ctx.textAlign = align.endsWith("left") ? "left" : align.endsWith("right") ? "right" : "center";
  const at = align.endsWith("left") ? x + 4 : align.endsWith("right") ? x + w - 4 : x + w / 2;
  const v = String(up);
  let ty = v.endsWith("top") ? y + step / 2 + 2 : v.endsWith("bottom") ? y + h - step * lines.length + step / 2 - 2 : y + h / 2 - (step * (lines.length - 1)) / 2;
  for (const l of lines) {
    ctx.fillText(l.slice(0, 400), at, ty);
    ty += step;
  }
}

function label(b: Board, x: Obj): void {
  const { ctx, s, a } = b;
  const words = String(x.get("text") ?? "");
  const style = String(x.get("style")).replace(/^style_/, "");
  const cx = across(b, x, x.get("x"));
  if (Number.isNaN(cx) || cx < -400 || cx > a.W + 400) return;
  const i = Math.round(x.get("xloc") === "bar_time" ? placeOf(b, num(x, "x")) : num(x, "x"));
  const at = String(x.get("yloc"));
  const bar = i >= 0 && i < s.n;
  const cy = at === "abovebar" ? (bar ? b.y(s.h[i]) - 4 : NaN) : at === "belowbar" ? (bar ? b.y(s.l[i]) + 4 : NaN) : b.y(num(x, "y"));
  if (Number.isNaN(cy)) return;
  const fill = colorOf(b, x, "color");
  const ground = /^(style_)?(label|$)/.test(style) && style !== "none" ? num(x, "color") : NaN;
  const ink = wordsOn(b, num(x, "textcolor"), ground);
  const px = font(ctx, x.get("size"));
  const lines = words.split("\n");
  const w = words ? Math.max(...lines.map((l) => ctx.measureText(l).width)) + 10 : 10;
  const h = lines.length * px * 1.25 + 6;
  const way = /^label_?(.*)$/.exec(style)?.[1];
  if (way === undefined && style !== "none" && style !== "text_outline") {
    if (fill) {
      ctx.fillStyle = ctx.strokeStyle = fill;
      const r = px / 2;
      ctx.beginPath();
      if (/circle/.test(style)) ctx.arc(cx, cy, r, 0, 7);
      else if (/square|flag/.test(style)) ctx.rect(cx - r, cy - r, 2 * r, 2 * r);
      else if (/diamond/.test(style)) {
        ctx.moveTo(cx, cy - r);
        ctx.lineTo(cx + r, cy);
        ctx.lineTo(cx, cy + r);
        ctx.lineTo(cx - r, cy);
      } else if (/cross/.test(style)) {
        ctx.rect(cx - r, cy - 1, 2 * r, 2);
        ctx.rect(cx - 1, cy - r, 2, 2 * r);
      } else {
        const up = /down/.test(style) ? -1 : 1;
        ctx.moveTo(cx, cy - r * up);
        ctx.lineTo(cx + r, cy + r * up);
        ctx.lineTo(cx - r, cy + r * up);
      }
      ctx.fill();
    }
    if (words && ink) text(b, words, cx - w / 2, cy - px - h, w, h, x.get("size"), ink, "center", "center", false);
    return;
  }
  // Where the small tip points: a label "down" sits above its price.
  const tip = 5;
  let [bx, by] = [cx - w / 2, cy - h / 2];
  if (way === "down" || way === "lower_left" || way === "lower_right") by = cy - h - tip;
  if (way === "up" || way === "upper_left" || way === "upper_right") by = cy + tip;
  if (way === "left" || way?.endsWith("_left")) bx = way === "left" ? cx + tip : cx;
  if (way === "right" || way?.endsWith("_right")) bx = way === "right" ? cx - w - tip : cx - w;
  if (fill && way !== undefined) {
    ctx.fillStyle = fill;
    ctx.beginPath();
    ctx.roundRect(bx, by, w, h, 3);
    if (way && way !== "center") {
      const mx = way === "left" ? bx : way === "right" ? bx + w : Math.min(bx + w - tip, Math.max(bx + tip, cx));
      const my = way === "left" || way === "right" ? cy : by + (cy > by ? h : 0);
      const flat = way === "left" || way === "right";
      ctx.moveTo(cx, cy);
      ctx.lineTo(flat ? mx : mx - tip, flat ? my - tip : my);
      ctx.lineTo(flat ? mx : mx + tip, flat ? my + tip : my);
    }
    ctx.fill();
  }
  if (words && ink) text(b, words, bx, by, w, h, x.get("size"), ink, x.get("textalign"), "center", false);
}

function box(b: Board, x: Obj): void {
  const { ctx, a } = b;
  let x1 = across(b, x, x.get("left"));
  let x2 = across(b, x, x.get("right"));
  const y1 = b.y(num(x, "top"));
  const y2 = b.y(num(x, "bottom"));
  if (Number.isNaN(x1 + x2 + y1 + y2)) return;
  if (x1 > x2) [x1, x2] = [x2, x1];
  const on = String(x.get("extend"));
  if (on === "right" || on === "both") x2 = a.W + 2;
  if (on === "left" || on === "both") x1 = -2;
  if (x2 < 0 || x1 > a.W) return;
  // Half a candle to each side, and never outside of what can be seen: huge shapes are slow.
  x1 = Math.max(-10, x1);
  x2 = Math.min(a.W + 10, x2);
  const [top, h] = [Math.min(y1, y2), Math.abs(y2 - y1)];
  const back = colorOf(b, x, "bgcolor");
  if (back) {
    ctx.fillStyle = back;
    ctx.fillRect(x1, top, x2 - x1, h);
  }
  const edge = colorOf(b, x, "border_color");
  const width = num(x, "border_width");
  if (edge && width > 0) {
    ctx.strokeStyle = edge;
    ctx.lineWidth = Math.min(10, width);
    ctx.setLineDash(dash(x.get("border_style")));
    ctx.strokeRect(x1, top, x2 - x1, h);
    ctx.setLineDash([]);
  }
  const ink = wordsOn(b, num(x, "text_color"), num(x, "bgcolor"));
  const words = x.get("text");
  if (ink && typeof words === "string" && words) text(b, words, x1, top, x2 - x1, h, x.get("text_size"), ink, x.get("text_halign"), x.get("text_valign"), true);
}

function poly(b: Board, x: Obj): void {
  const { ctx } = b;
  const list = x.get("points");
  if (!(list instanceof List)) return;
  const byTime = x.get("xloc") === "bar_time";
  const at = (list.a as Value[]).flatMap((p) => {
    if (!(p instanceof Obj)) return [];
    const px = b.a.x(byTime ? placeOf(b, num(p, "time")) : num(p, "index"));
    const py = b.y(num(p, "price"));
    return Number.isNaN(px + py) ? [] : [[px, py] as const];
  });
  if (at.length < 2) return;
  const closed = x.get("closed") === true;
  ctx.beginPath();
  ctx.moveTo(...at[0]);
  if (x.get("curved") === true && at.length > 2) {
    const n = at.length;
    const p = (i: number) => (closed ? at[(i + n) % n] : at[Math.min(n - 1, Math.max(0, i))]);
    for (let i = 0; i < (closed ? n : n - 1); i++) {
      const [a, c, d, e] = [p(i - 1), p(i), p(i + 1), p(i + 2)];
      ctx.bezierCurveTo(c[0] + (d[0] - a[0]) / 6, c[1] + (d[1] - a[1]) / 6, d[0] - (e[0] - c[0]) / 6, d[1] - (e[1] - c[1]) / 6, d[0], d[1]);
    }
  } else for (let i = 1; i < at.length; i++) ctx.lineTo(...at[i]);
  if (closed) ctx.closePath();
  const fill = colorOf(b, x, "fill_color");
  if (fill) {
    ctx.fillStyle = fill;
    ctx.fill();
  }
  const edge = colorOf(b, x, "line_color");
  if (!edge) return;
  ctx.strokeStyle = edge;
  ctx.lineWidth = Math.min(10, Math.max(0.5, num(x, "line_width") || 1));
  ctx.setLineDash(dash(x.get("line_style")));
  ctx.stroke();
  ctx.setLineDash([]);
}

/** Everything but tables, in the order the original has: areas below, words on top. */
export function pictures(r: Run, b: Board): void {
  const { ctx, a } = b;
  ctx.save();
  ctx.beginPath();
  ctx.rect(0, a.top, a.W, a.h);
  ctx.clip();
  ctx.lineCap = "butt";
  for (const x of all(r, "box")) box(b, x);
  for (const x of all(r, "linefill")) {
    const [l, m] = [x.get("line1"), x.get("line2")];
    const c = colorOf(b, x, "color");
    if (!(l instanceof Obj) || !(m instanceof Obj) || l.gone || m.gone || !c) continue;
    const [p, q] = [ends(b, l), ends(b, m)];
    if (!p || !q) continue;
    ctx.fillStyle = c;
    ctx.beginPath();
    ctx.moveTo(p[0], p[1]);
    ctx.lineTo(p[2], p[3]);
    ctx.lineTo(q[2], q[3]);
    ctx.lineTo(q[0], q[1]);
    ctx.closePath();
    ctx.fill();
  }
  for (const x of all(r, "polyline")) poly(b, x);
  for (const l of all(r, "line")) {
    const c = colorOf(b, l, "color");
    const p = c && ends(b, l);
    if (!p || Math.max(p[0], p[2]) < 0 || Math.min(p[0], p[2]) > a.W) continue;
    ctx.strokeStyle = ctx.fillStyle = c!;
    ctx.lineWidth = Math.min(10, Math.max(0.5, num(l, "width") || 1));
    ctx.setLineDash(dash(l.get("style")));
    ctx.beginPath();
    ctx.moveTo(p[0], p[1]);
    ctx.lineTo(p[2], p[3]);
    ctx.stroke();
    ctx.setLineDash([]);
    const style = String(l.get("style"));
    if (!style.includes("arrow")) continue;
    const way = Math.atan2(p[3] - p[1], p[2] - p[0]);
    const head = (x: number, y: number, w: number) => {
      ctx.beginPath();
      ctx.moveTo(x, y);
      ctx.lineTo(x - 9 * Math.cos(w - 0.4), y - 9 * Math.sin(w - 0.4));
      ctx.lineTo(x - 9 * Math.cos(w + 0.4), y - 9 * Math.sin(w + 0.4));
      ctx.fill();
    };
    if (/right|both/.test(style)) head(p[2], p[3], way);
    if (/left|both/.test(style)) head(p[0], p[1], way + Math.PI);
  }
  for (const x of all(r, "label")) label(b, x);
  ctx.restore();
}

/** A table stands still at an edge, whatever the chart shows. */
export function tables(r: Run, b: Board, W: number, H: number): void {
  const { ctx, a } = b;
  const last = new Map<string, Obj>();
  for (const t of all(r, "table")) last.set(String(t.get("position")), t);
  for (const [where, t] of last) {
    const cells = t.get("cells");
    if (!(cells instanceof Dict) || !cells.m.size) continue;
    ctx.save();
    const wide: number[] = [];
    const high: number[] = [];
    for (const [k, c] of cells.m as Map<number, Obj>) {
      const [x, y] = [k % 1000, Math.floor(k / 1000)];
      const px = font(ctx, c.get("text_size"));
      const lines = String(c.get("text") ?? "").split("\n");
      wide[x] = Math.max(wide[x] ?? 0, (num(c, "width") / 100) * W || 0, ...lines.map((l) => ctx.measureText(l).width + 10));
      high[y] = Math.max(high[y] ?? 0, (num(c, "height") / 100) * H || 0, lines.length * px * 1.25 + 5);
    }
    const sum = (v: number[]) => v.reduce((n, x) => n + (x || 0), 0);
    const [w, h] = [sum(wide), sum(high)];
    const x0 = where.endsWith("left") ? 8 : where.endsWith("right") ? W - w - 8 : (W - w) / 2;
    const y0 = a.top + (where.startsWith("top") ? 8 : where.startsWith("bottom") ? H - h - 8 : (H - h) / 2);
    const back = colorOf(b, t, "bgcolor");
    if (back) {
      ctx.fillStyle = back;
      ctx.fillRect(x0, y0, w, h);
    }
    const edge = num(t, "border_width") > 0 ? colorOf(b, t, "border_color") : null;
    for (const [k, c] of cells.m as Map<number, Obj>) {
      const [x, y] = [k % 1000, Math.floor(k / 1000)];
      const [cx, cy, cw, ch] = [x0 + sum(wide.slice(0, x)), y0 + sum(high.slice(0, y)), wide[x], high[y]];
      const own = colorOf(b, c, "bgcolor");
      if (own) {
        ctx.fillStyle = own;
        ctx.fillRect(cx, cy, cw, ch);
      }
      if (edge) {
        ctx.strokeStyle = edge;
        ctx.lineWidth = Math.min(6, num(t, "border_width"));
        ctx.strokeRect(cx, cy, cw, ch);
      }
      text(b, String(c.get("text") ?? ""), cx, cy, cw, ch, c.get("text_size"), wordsOn(b, Number.isNaN(num(c, "text_color")) ? 0x363a45ff : num(c, "text_color"), num(c, "bgcolor") % 256 >= 100 ? num(c, "bgcolor") : num(t, "bgcolor"))!, c.get("text_halign"), c.get("text_valign"), false);
    }
    const frame = num(t, "frame_width") > 0 ? colorOf(b, t, "frame_color") : null;
    if (frame) {
      ctx.strokeStyle = frame;
      ctx.lineWidth = Math.min(8, num(t, "frame_width"));
      ctx.strokeRect(x0, y0, w, h);
    }
    ctx.restore();
  }
}

/** Highest and lowest price of what is drawn in view, for a strip that has to fit it. */
export function span(r: Run, i0: number, i1: number, see: (v: number) => void): void {
  for (const [kind, x, y] of [["line", ["x1", "x2"], ["y1", "y2"]], ["box", ["left", "right"], ["top", "bottom"]], ["label", ["x", "x"], ["y", "y"]]] as const)
    for (const o of all(r, kind)) {
      const [a, b] = [num(o, x[0]), num(o, x[1])];
      if (o.get("xloc") !== "bar_time" && (Math.max(a, b) < i0 || Math.min(a, b) > i1)) continue;
      see(num(o, y[0]));
      see(num(o, y[1]));
    }
}
