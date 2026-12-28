// The indicators a person wrote themself: name, formula, where the line goes
// and whether it is on. On this device only.

import { MAX_TEXT, readFormula, type Formula } from "./formula";

const KEY = "pythia.formulas";
/** As many as the chart has colours; each keeps its own. */
export const MAX_FORMULAS = 6;
export const MAX_NAME = 24;

export interface OwnFormula {
  id: number;
  name: string;
  text: string;
  /** In a strip of its own under the candles, not on them. */
  pane: boolean;
  on: boolean;
  /** Its colour, by slot of the series palette. */
  slot: number;
}

/** One that is on and understood, as the chart draws it. */
export interface FormulaLine {
  id: number;
  name: string;
  text: string;
  pane: boolean;
  slot: number;
  formula: Formula;
}

export function cleanFormulas(raw: unknown): OwnFormula[] {
  const out: OwnFormula[] = [];
  if (!Array.isArray(raw)) return out;
  for (const r of raw as Partial<OwnFormula>[]) {
    if (out.length === MAX_FORMULAS || typeof r?.name !== "string" || typeof r.text !== "string" || !r.text.trim() || r.text.length > MAX_TEXT) continue;
    out.push(put(out, { name: r.name, text: r.text, pane: r.pane === true }, r.on === true, r.slot));
  }
  return out;
}

function put(list: readonly OwnFormula[], f: Pick<OwnFormula, "name" | "text" | "pane">, on: boolean, want?: number): OwnFormula {
  const free = Array.from({ length: MAX_FORMULAS }, (_, i) => i).filter((i) => !list.some((x) => x.slot === i));
  return { id: list.reduce((m, x) => Math.max(m, x.id), 0) + 1, name: f.name.trim().slice(0, MAX_NAME) || "My line", text: f.text.trim(), pane: f.pane, on, slot: free.includes(want!) ? want! : free[0] };
}

export function loadFormulas(): OwnFormula[] {
  try {
    return cleanFormulas(JSON.parse(localStorage.getItem(KEY) ?? "[]"));
  } catch {
    return [];
  }
}

export function saveFormulas(list: readonly OwnFormula[]): void {
  try {
    localStorage.setItem(KEY, JSON.stringify(list));
  } catch {
    // Not remembered next time; the chart still changes.
  }
}

/** With one more, switched on, or with `id` changed. */
export function withFormula(list: readonly OwnFormula[], f: Pick<OwnFormula, "name" | "text" | "pane">, id: number | null): OwnFormula[] {
  if (id !== null) return list.map((x) => (x.id === id ? { ...x, name: f.name.trim().slice(0, MAX_NAME) || x.name, text: f.text.trim(), pane: f.pane, on: true } : x));
  return list.length < MAX_FORMULAS ? [...list, put(list, f, true)] : [...list];
}

/** What the chart has to draw. */
export function formulaLines(list: readonly OwnFormula[]): FormulaLine[] {
  return list.flatMap(({ id, name, text, pane, on, slot }) => {
    const formula = on ? readFormula(text).formula : undefined;
    return formula ? [{ id, name, text, pane, slot, formula }] : [];
  });
}
