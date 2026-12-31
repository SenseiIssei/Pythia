// The scripts a person keeps: text, settings, and whether the chart on the
// Trade page shows them. On this device only. Small on purpose, so the chart
// can list them without loading what runs them.

import type { InputValues } from "./compile";

const KEY = "pythia.scripts";
export const MAX_SCRIPTS = 20;
/** On one chart at once. */
export const MAX_ON = 4;
const MAX_TEXT = 60_000;
/** Of the few megabytes a browser gives one site. */
const MAX_ALL = 600_000;

export interface OwnScript {
  id: number;
  name: string;
  text: string;
  values: InputValues;
  on: boolean;
}

export function cleanScripts(raw: unknown): OwnScript[] {
  const out: OwnScript[] = [];
  if (!Array.isArray(raw)) return out;
  let all = 0;
  for (const r of raw as Partial<OwnScript>[]) {
    if (out.length === MAX_SCRIPTS || typeof r?.text !== "string" || r.text.length > MAX_TEXT || (all += r.text.length) > MAX_ALL) continue;
    const values: InputValues = {};
    if (r.values && typeof r.values === "object" && !Array.isArray(r.values))
      for (const [k, v] of Object.entries(r.values).slice(0, 100)) if (["number", "boolean", "string"].includes(typeof v) && k !== "__proto__") values[k] = v;
    const id = typeof r.id === "number" && r.id > 0 && Number.isInteger(r.id) && !out.some((x) => x.id === r.id) ? r.id : out.reduce((m, x) => Math.max(m, x.id), 0) + 1;
    out.push({ id, name: (typeof r.name === "string" && r.name.trim().slice(0, 80)) || "My script", text: r.text, values, on: r.on === true && out.filter((x) => x.on).length < MAX_ON });
  }
  return out;
}

export function loadScripts(): OwnScript[] {
  try {
    return cleanScripts(JSON.parse(localStorage.getItem(KEY) ?? "[]"));
  } catch {
    return [];
  }
}

/** False when the browser has no room left. */
export function saveScripts(list: readonly OwnScript[]): boolean {
  try {
    localStorage.setItem(KEY, JSON.stringify(list));
    return true;
  } catch {
    return false;
  }
}

/** What is saved now, or the list given when nothing changed: another page may have switched one. */
export function newest(list: OwnScript[]): OwnScript[] {
  const now = loadScripts();
  return JSON.stringify(now) === JSON.stringify(list) ? list : now;
}

export const nextId = (list: readonly OwnScript[]): number => list.reduce((m, x) => Math.max(m, x.id), 0) + 1;

/** Switched on or off; the oldest one that is on makes room. */
export function switched(list: readonly OwnScript[], id: number): OwnScript[] {
  const turnOn = !list.find((x) => x.id === id)?.on;
  const others = list.filter((x) => x.on && x.id !== id);
  const drop = turnOn && others.length >= MAX_ON ? others[0].id : -1;
  return list.map((x) => (x.id === id ? { ...x, on: turnOn } : x.id === drop ? { ...x, on: false } : x));
}
