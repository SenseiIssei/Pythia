// The language of the app. English is written in the sources; every other language is one file in ./lang, read only
// when it is chosen. While building, scripts/i18n-plugin.ts puts _t and _x around each text such a file knows, so
// nothing in the pages has to be written differently. A text without a translation shows in English.

import { Fragment, createElement, type ReactNode } from "react";

export const LANGUAGES = [
  { id: "en", label: "English" },
  { id: "zh-CN", label: "简体中文" },
  { id: "de", label: "Deutsch" },
] as const;
export type Language = (typeof LANGUAGES)[number]["id"];

const KEY = "pythia.language";
const files = import.meta.glob<Record<string, string>>("./lang/*.json", { import: "default" });

let table: Record<string, string> | null = null;
let current: Language = "en";

export const getLanguage = (): Language => current;

export function savedLanguage(): Language {
  try {
    const v = localStorage.getItem(KEY);
    return LANGUAGES.find((l) => l.id === v)?.id ?? "en";
  } catch {
    return "en";
  }
}

/** Reads the texts of a language. English needs none; a file that does not load leaves the app in English. */
export async function loadLanguage(lang: Language): Promise<void> {
  table = null;
  current = "en";
  parts.clear();
  if (lang !== "en") {
    try {
      table = await files[`./lang/${lang}.json`]();
      current = lang;
    } catch {
      // English it is.
    }
  }
  if (typeof document !== "undefined") document.documentElement.lang = current;
}

/** Texts are looked up while the pages load, so a new language starts the window again. */
export function setLanguage(lang: Language): void {
  if (lang === current) return;
  try {
    if (lang === "en") localStorage.removeItem(KEY);
    else localStorage.setItem(KEY, lang);
  } catch {
    return;
  }
  window.location.reload();
}

/** The text of a key. `Stop|App.tsx` is "Stop" with a translation of its own for that file. */
const look = (key: string): string => table?.[key] ?? (PLACE.test(key) ? key.replace(PLACE, "") : key);
const PLACE = /\|[\w/]+\.tsx?$/;

/** A text cut at its numbered places: [text, place, text, place, text]. */
const parts = new Map<string, (string | number)[]>();
function cut(key: string): (string | number)[] {
  let p = parts.get(key);
  if (!p) {
    p = look(key).split(/\{(\d+)\}/).map((s, i) => (i % 2 ? Number(s) : s));
    parts.set(key, p);
  }
  return p;
}

/** The text in the chosen language, with its values filled in. */
export function _t(key: string, ...values: unknown[]): string {
  if (!values.length) return look(key);
  let out = "";
  for (const p of cut(key)) out += typeof p === "string" ? p : `${values[p]}`;
  return out;
}

/** The same for the children of an element, whose values may be elements too. */
export function _x(key: string, ...values: ReactNode[]): ReactNode {
  return createElement(Fragment, null, ...cut(key).flatMap((p) => (p === "" ? [] : [typeof p === "string" ? p : values[p]])));
}

/** A text in the middle of a sentence. German nouns keep their capital. */
export const lower = (s: string): string => (current === "de" ? s : s.toLowerCase());
