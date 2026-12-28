// Chart views with a name: market, candle length, indicators and how many
// charts, brought back with one click. On this device only.

import { cleanPrefs, type ChartPrefs } from "../components/ChartToolbar";
import type { OwnFormula } from "./formulaStore";
import { cleanSplit, type Split } from "./split";

const KEY = "pythia.views";
export const MAX_VIEWS = 12;
export const MAX_VIEW_NAME = 24;

/** The pattern picked from a list and the amount typed in the order book are of the moment. */
export type ViewPrefs = Omit<ChartPrefs, "picked" | "bookSize">;

export interface View {
  name: string;
  prefs: ViewPrefs;
  split: Split;
  /** The person's own formulas that were on, by their text: one that is gone is left out. */
  formulas: string[];
}

function lasting(raw: unknown): ViewPrefs {
  const { picked: _picked, bookSize: _size, ...rest } = cleanPrefs(raw);
  return rest;
}

const tidy = (name: string) => name.trim().replace(/\s+/g, " ").slice(0, MAX_VIEW_NAME).trim();
const same = (a: string, b: string) => tidy(a).toLowerCase() === tidy(b).toLowerCase();

export const viewOf = (name: string, prefs: ChartPrefs, split: Split, formulas: readonly OwnFormula[]): View => ({
  name: tidy(name),
  prefs: lasting(prefs),
  split: cleanSplit(split),
  formulas: formulas.filter((f) => f.on).map((f) => f.text),
});

export const findView = (list: readonly View[], name: string) => list.find((v) => same(v.name, name));

export function cleanViews(raw: unknown): View[] {
  const out: View[] = [];
  if (!Array.isArray(raw)) return out;
  for (const r of raw as (Partial<View> | null)[]) {
    if (out.length === MAX_VIEWS) break;
    if (typeof r?.name !== "string" || !tidy(r.name) || findView(out, r.name) || !r.prefs || typeof r.prefs !== "object") continue;
    out.push({ name: tidy(r.name), prefs: lasting(r.prefs), split: cleanSplit(r.split), formulas: Array.isArray(r.formulas) ? r.formulas.filter((f) => typeof f === "string") : [] });
  }
  return out;
}

export function loadViews(): View[] {
  try {
    return cleanViews(JSON.parse(localStorage.getItem(KEY) ?? "[]"));
  } catch {
    return [];
  }
}

export function saveViews(list: readonly View[]): void {
  try {
    localStorage.setItem(KEY, JSON.stringify(list));
  } catch {
    // Not remembered next time.
  }
}

/** With this one, in the place of one with the same name if there is one. */
export function withView(list: readonly View[], v: View): View[] {
  if (!v.name) return [...list];
  if (findView(list, v.name)) return list.map((x) => (same(x.name, v.name) ? v : x));
  return list.length < MAX_VIEWS ? [...list, v] : [...list];
}

/** The own formulas as this view had them. */
export const formulasIn = (v: View, list: readonly OwnFormula[]): OwnFormula[] => list.map((f) => ({ ...f, on: v.formulas.includes(f.text) }));

/** Do both show the same? Charts that are not on screen do not count. */
export function sameView(a: View, b: View): boolean {
  const seen = (v: View) => JSON.stringify([v.prefs, v.split.count, v.split.panes.slice(0, v.split.count - 1), [...v.formulas].sort()]);
  return seen(a) === seen(b);
}
