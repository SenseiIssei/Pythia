// A person's own list to go through before they buy. It is theirs, on this
// device only, and Chartaurus never judges an answer; it only waits for the ticks.

import { useSyncExternalStore } from "react";

export const MAX_ITEMS = 10;
export const MAX_TEXT = 120;
const KEY = "pythia.checklist";

/** A list to begin with. No line in it says what to buy. */
export const STARTER: readonly string[] = [
  "I know at which price I am wrong, and my stop is there.",
  "I can afford the loss at the stop.",
  "I am not trying to win back an earlier loss.",
  "I know which news is due today.",
];

const NONE: readonly string[] = [];
const subs = new Set<() => void>();
let list: readonly string[] | undefined;

export function cleanList(v: unknown): readonly string[] {
  if (!Array.isArray(v)) return NONE;
  const out: string[] = [];
  for (const x of v) {
    const t = typeof x === "string" ? x.trim().slice(0, MAX_TEXT) : "";
    if (t && !out.includes(t)) out.push(t);
  }
  return out.length ? out.slice(0, MAX_ITEMS) : NONE;
}

export function checklist(): readonly string[] {
  if (list === undefined) {
    try {
      list = cleanList(JSON.parse(localStorage.getItem(KEY) ?? "[]"));
    } catch {
      list = NONE;
    }
  }
  return list;
}

export function saveChecklist(v: readonly string[]): void {
  list = cleanList(v);
  try {
    localStorage.setItem(KEY, JSON.stringify(list));
  } catch {
    // Private window: the list lasts as long as the page.
  }
  subs.forEach((f) => f());
}

const subscribe = (f: () => void) => {
  subs.add(f);
  return () => void subs.delete(f);
};
export const useChecklist = () => useSyncExternalStore(subscribe, checklist, checklist);

/** Every line of the list is ticked. An empty list asks nothing. */
export const allTicked = (items: readonly string[], ticked: ReadonlySet<string>) => items.every((i) => ticked.has(i));
