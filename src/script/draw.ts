// Lines, labels, boxes, tables and the like that a script draws one by one.
// Here is only what they are made of and how they change; pictures.ts paints.

import { born, def, Dict, List, Obj, type Def, type Field } from "./heap";
import type { Kind, Run, Type, Value } from "./run";

const f = (names: string, t: Type): Field[] => names.split(" ").map((name) => ({ name, kind: { t } }));

export const POINT = def("chart.point", f("time index price", "num"));
const pt: Kind = { t: "obj", def: POINT };
const LINE = def("line", [...f("x1 y1 x2 y2", "num"), ...f("xloc extend", "str"), ...f("color", "color"), ...f("style", "str"), ...f("width", "num")]);
const LABEL = def("label", [...f("x y", "num"), ...f("text xloc yloc", "str"), ...f("color", "color"), ...f("style", "str"), ...f("textcolor", "color"), ...f("size textalign tooltip", "str")]);
const BOX = def("box", [
  ...f("left top right bottom", "num"), ...f("border_color", "color"), ...f("border_width", "num"), ...f("border_style extend xloc", "str"), ...f("bgcolor", "color"),
  ...f("text text_size", "str"), ...f("text_color", "color"), ...f("text_halign text_valign", "str"),
]);
const TABLE = def("table", [...f("position", "str"), ...f("columns rows", "num"), ...f("bgcolor frame_color", "color"), ...f("frame_width", "num"), ...f("border_color", "color"), ...f("border_width", "num"), { name: "cells", kind: { t: "map" } }]);
const FILL = def("linefill", [{ name: "line1", kind: { t: "obj", def: LINE } }, { name: "line2", kind: { t: "obj", def: LINE } }, ...f("color", "color")]);
const POLY = def("polyline", [{ name: "points", kind: { t: "list", of: pt } }, ...f("curved closed", "bool"), ...f("xloc", "str"), ...f("line_color fill_color", "color"), ...f("line_style", "str"), ...f("line_width", "num")]);
export const CELL = def("cell", [...f("text", "str"), ...f("width height", "num"), ...f("text_color", "color"), ...f("text_halign text_valign text_size", "str"), ...f("bgcolor", "color")]);

const BLUE = 0x2962ffff;
const start = (d: Def, given: Record<string, Value>): Value[] => d.fields.map((x) => given[x.name] ?? NaN);

export interface Made {
  def: Def;
  /** What stands in a new one before its own values. */
  start: Value[];
  /** The ways to make one: with single numbers, or with points. */
  make: string[][];
  /** Changes of several values at once, and with points. */
  set: Record<string, string[]>;
}

export const DRAWN: Record<string, Made> = {
  line: {
    def: LINE,
    start: start(LINE, { xloc: "bar_index", extend: "none", color: BLUE, style: "style_solid", width: 1 }),
    make: [["x1", "y1", "x2", "y2", "xloc?", "extend?", "color?", "style?", "width?", "force_overlay?"], ["@first_point", "@second_point", "xloc?", "extend?", "color?", "style?", "width?", "force_overlay?"]],
    set: { xy1: ["x1", "y1"], xy2: ["x2", "y2"], xloc: ["x1", "x2", "xloc"], first_point: ["@first_point"], second_point: ["@second_point"] },
  },
  label: {
    def: LABEL,
    start: start(LABEL, { text: "", xloc: "bar_index", yloc: "price", color: BLUE, style: "style_label_down", textcolor: 0xffffffff, size: "normal", textalign: "align_center", tooltip: "" }),
    make: [["x", "y", "text?", "xloc?", "yloc?", "color?", "style?", "textcolor?", "size?", "textalign?", "tooltip?", "text_font_family?", "force_overlay?"], ["@point", "text?", "xloc?", "yloc?", "color?", "style?", "textcolor?", "size?", "textalign?", "tooltip?", "text_font_family?", "force_overlay?"]],
    set: { xy: ["x", "y"], xloc: ["x", "xloc"], point: ["@point"] },
  },
  box: {
    def: BOX,
    start: start(BOX, { border_color: BLUE, border_width: 1, border_style: "style_solid", extend: "none", xloc: "bar_index", bgcolor: BLUE, text: "", text_size: "auto", text_color: 0x363a45ff, text_halign: "align_center", text_valign: "align_center" }),
    make: [
      ["left", "top", "right", "bottom", "border_color?", "border_width?", "border_style?", "extend?", "xloc?", "bgcolor?", "text?", "text_size?", "text_color?", "text_halign?", "text_valign?", "text_wrap?", "text_font_family?", "force_overlay?"],
      ["@top_left", "@bottom_right", "border_color?", "border_width?", "border_style?", "extend?", "xloc?", "bgcolor?", "text?", "text_size?", "text_color?", "text_halign?", "text_valign?", "text_wrap?", "text_font_family?", "force_overlay?"],
    ],
    set: { lefttop: ["left", "top"], rightbottom: ["right", "bottom"], xloc: ["left", "right", "xloc"], top_left_point: ["@top_left"], bottom_right_point: ["@bottom_right"] },
  },
  table: {
    def: TABLE,
    start: start(TABLE, { position: "top_right", columns: 1, rows: 1, frame_width: 0, border_width: 0 }),
    make: [["position", "columns", "rows", "bgcolor?", "frame_color?", "frame_width?", "border_color?", "border_width?", "force_overlay?"]],
    set: {},
  },
  linefill: { def: FILL, start: start(FILL, {}), make: [["line1", "line2", "color"]], set: {} },
  polyline: {
    def: POLY,
    start: start(POLY, { curved: false, closed: false, xloc: "bar_index", line_color: BLUE, line_style: "style_solid", line_width: 1 }),
    make: [["points", "curved?", "closed?", "xloc?", "line_color?", "fill_color?", "line_style?", "line_width?", "force_overlay?"]],
    set: {},
  },
};

/** Which fields a point fills. */
export const POINTS: Record<string, [string, string]> = { "@first_point": ["x1", "y1"], "@second_point": ["x2", "y2"], "@point": ["x", "y"], "@top_left": ["left", "top"], "@bottom_right": ["right", "bottom"] };

/** All drawn things of one sort, oldest first. */
export function drawn(r: Run, kind: string): List {
  let l = r.drawn.get(kind);
  if (!l) r.drawn.set(kind, (l = new List([])));
  return l;
}

/** Puts a new one with the others; when there are too many the oldest goes. */
export function add(r: Run, x: Obj, most: number): Obj {
  const l = drawn(r, x.def.name);
  r.touch(l);
  born(r, x);
  if (x.def === FILL) {
    // Between two lines is only one filling: a new one takes the place of the old one.
    const [a, b] = x.f;
    for (let i = l.a.length - 1; i >= 0; i--) {
      const f = (l.a[i] as Obj).f;
      if ((f[0] === a && f[1] === b) || (f[0] === b && f[1] === a)) {
        r.touch(l.a[i] as Obj);
        (l.a[i] as Obj).gone = true;
        l.a.splice(i, 1);
      }
    }
  }
  l.a.push(x);
  if (l.a.length > most) {
    const old = l.a.shift() as Obj;
    r.touch(old);
    old.gone = true;
  }
  return x;
}

export function remove(r: Run, x: Value): void {
  if (!(x instanceof Obj) || x.gone) return;
  const l = drawn(r, x.def.name);
  const i = l.a.lastIndexOf(x);
  if (i < 0) return;
  r.touch(l);
  l.a.splice(i, 1);
  r.touch(x);
  x.gone = true;
}

export function put(r: Run, x: Value, field: string, v: Value): void {
  if (!(x instanceof Obj)) return;
  r.touch(x);
  x.f[x.def.index.get(field)!] = v;
}

export function putPoint(r: Run, x: Value, name: string, p: Value): void {
  if (!(x instanceof Obj) || !(p instanceof Obj)) return;
  const [a, b] = POINTS[name];
  put(r, x, a, p.get(x.get("xloc") === "bar_time" ? "time" : "index"));
  put(r, x, b, p.get("price"));
}

export const cellKey = (col: Value, row: Value) => (row as number) * 1000 + (col as number);
export const cellsOf = (r: Run, t: Obj): Dict => {
  const k = t.def.index.get("cells")!;
  if (!(t.f[k] instanceof Dict)) t.f[k] = born(r, new Dict());
  return t.f[k] as Dict;
};
