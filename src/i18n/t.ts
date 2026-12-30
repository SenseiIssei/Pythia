// The language of the app. English is written in the sources; every other language is one file in ./lang, read only
// when it is chosen (built with short names for the English texts, hash.ts). While building, scripts/i18n-plugin.ts puts _t and _x around each text such a file knows, so
// nothing in the pages has to be written differently. A text without a translation shows in English.

import { Fragment, createElement, type ReactNode } from "react";
import { hash } from "./hash";

const NAMES = {
  en: "English",
  "zh-CN": "简体中文",
  "zh-TW": "繁體中文",
  es: "Español",
  "pt-BR": "Português (Brasil)",
  "pt-PT": "Português (Portugal)",
  fr: "Français",
  de: "Deutsch",
  it: "Italiano",
  nl: "Nederlands",
  pl: "Polski",
  ru: "Русский",
  uk: "Українська",
  tr: "Türkçe",
  ja: "日本語",
  ko: "한국어",
  vi: "Tiếng Việt",
  id: "Bahasa Indonesia",
  ms: "Bahasa Melayu",
  fil: "Filipino",
  th: "ไทย",
  hi: "हिन्दी",
  bn: "বাংলা",
  mr: "मराठी",
  ta: "தமிழ்",
  te: "తెలుగు",
  ur: "اردو",
  ar: "العربية",
  fa: "فارسی",
  he: "עברית",
  sv: "Svenska",
  nb: "Norsk bokmål",
  da: "Dansk",
  fi: "Suomi",
  et: "Eesti",
  lv: "Latviešu",
  lt: "Lietuvių",
  cs: "Čeština",
  sk: "Slovenčina",
  sl: "Slovenščina",
  hu: "Magyar",
  ro: "Română",
  bg: "Български",
  hr: "Hrvatski",
  "sr-Latn": "Srpski (latinica)",
  "sr-Cyrl": "Српски (ћирилица)",
  el: "Ελληνικά",
  ca: "Català",
} as const;
export type Language = keyof typeof NAMES;

const KEY = "pythia.language";
const files = import.meta.glob<Record<string, string>>("./lang/*.json", { import: "default" });

/** Those a file is there for, each by its own name. */
export const LANGUAGES = (Object.keys(NAMES) as Language[]).filter((id) => id === "en" || files[`./lang/${id}.json`]).map((id) => ({ id, label: NAMES[id] }));
const known = (id: string | null | undefined) => LANGUAGES.find((l) => l.id === id)?.id;

/** Written from right to left. */
const RTL = new Set<Language>(["ar", "fa", "he", "ur"]);

let table: Record<string, string> | null = null;
let current: Language = "en";

export const getLanguage = (): Language => current;

/** The nearest language to what the browser asks for: "de-AT" is de, "pt" is pt-BR, "zh-HK" is zh-TW. */
export function matchLanguage(wanted: readonly string[]): Language {
  for (const w of wanted) {
    const [base, ...rest] = w.split("-");
    const near = { zh: rest.some((r) => /^(hant|tw|hk|mo)$/i.test(r)) ? "zh-TW" : "zh-CN", pt: "pt-BR", no: "nb", nn: "nb", tl: "fil", iw: "he", in: "id", sr: rest.some((r) => /^latn$/i.test(r)) ? "sr-Latn" : "sr-Cyrl" }[base.toLowerCase()];
    const hit = known(w) ?? known(near) ?? known(base.toLowerCase());
    if (hit) return hit;
  }
  return "en";
}

/** The chosen language. Without a choice the browser's counts before the first start is confirmed, and for a page embedded elsewhere. */
export function savedLanguage(): Language {
  try {
    const v = localStorage.getItem(KEY);
    if (v !== null) return known(v) ?? "en";
    const offered = localStorage.getItem("pythia.legal.ack.v1") === null || /[?&]embed=1\b/.test(location.search);
    return offered ? matchLanguage(navigator.languages) : "en";
  } catch {
    return "en";
  }
}

/** Reads the texts of a language. English needs none; a file that does not load leaves the app in English. */
export async function loadLanguage(lang: Language, read = files[`./lang/${lang}.json`]): Promise<void> {
  table = null;
  current = "en";
  rules = null;
  parts.clear();
  if (lang !== "en") {
    try {
      table = await read();
      current = lang;
    } catch {
      // English it is.
    }
  }
  if (typeof document === "undefined") return;
  document.documentElement.lang = current;
  document.documentElement.dir = RTL.has(current) ? "rtl" : "ltr";
}

/** Keeps the language the first start was confirmed in. */
export function keepLanguage(lang: Language = current): void {
  try {
    localStorage.setItem(KEY, lang);
  } catch {
    // It is asked for again next time.
  }
}

/** Texts are looked up while the pages load, so a new language starts the window again. */
export function setLanguage(lang: Language): void {
  if (lang === current) return;
  keepLanguage(lang);
  window.location.reload();
}

/** The text of a key. `Stop|App.tsx` is "Stop" with a translation of its own for that file. */
const look = (key: string): string => table?.[hash(key)] ?? (PLACE.test(key) ? key.replace(PLACE, "") : key);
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

/** A value stands for itself in a text from right to left: without this "-5 %" would read "5-%". */
const own = (v: unknown): string => (RTL.has(current) && `${v}` !== "" ? `\u2068${v}\u2069` : `${v}`);

/** The text in the chosen language, with its values filled in. */
export function _t(key: string, ...values: unknown[]): string {
  if (!values.length) return look(key);
  let out = "";
  for (const p of cut(key)) out += typeof p === "string" ? p : own(values[p]);
  return out;
}

/** The same for the children of an element, whose values may be elements too. */
export function _x(key: string, ...values: ReactNode[]): ReactNode {
  return createElement(Fragment, null, ...cut(key).flatMap((p) => (p === "" ? [] : [typeof p === "string" ? p : typeof values[p] === "string" || typeof values[p] === "number" ? own(values[p]) : values[p]])));
}

/** A text in the middle of a sentence. German nouns keep their capital. */
export const lower = (s: string): string => (current === "de" ? s : s.toLocaleLowerCase(current));
/** A text at the start of a sentence. */
export const upperFirst = (s: string): string => s.charAt(0).toLocaleUpperCase(current) + s.slice(1);

const FORMS = ["two", "few", "many", "other"] as const;
let rules: Intl.PluralRules | null = null;

/** "coin" or "coins" for a number. A language with more forms has them in the text for several: "монеты¦монет" for few and many. */
export function _n(n: number, one: string, many: string): string {
  if (current === "en") return n === 1 ? one : many;
  rules ??= new Intl.PluralRules(current);
  const form = rules.select(n);
  if (form === "one") return look(one);
  const all = look(many).split("\u00a6");
  if (all.length === 1) return all[0];
  const has = FORMS.filter((f) => rules!.resolvedOptions().pluralCategories.includes(f));
  const at = has.indexOf(form as (typeof FORMS)[number]);
  return all[at < 0 ? all.length - 1 : Math.min(all.length - 1, at)];
}
