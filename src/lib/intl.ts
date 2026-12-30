// Reused Intl formatters. `n.toLocaleString(locale, options)` and its date
// siblings build a fresh Intl formatter on every call, and that was more than
// half of the window's script time: every amount on every page is formatted
// on every engine push. These give the same text from a formatter built once
// per locale and options.

import { getLanguage } from "../i18n/t";

type Locales = string | string[] | undefined;
type DateKind = "any" | "date" | "time";

/** A handful of distinct locale and option sets exist; the cap only guards against a bug minting endless keys. */
const CAP = 128;
const numbers = new Map<string, Intl.NumberFormat>();
const dates = new Map<string, Intl.DateTimeFormat>();

function cached<T>(map: Map<string, T>, key: string, make: () => T): T {
  let f = map.get(key);
  if (f === undefined) {
    if (map.size >= CAP) map.clear();
    f = make();
    map.set(key, f);
  }
  return f;
}

/** The formatter `n.toLocaleString(locales, options)` would use. */
export function numberFormat(locales?: Locales, options?: Intl.NumberFormatOptions): Intl.NumberFormat {
  return cached(numbers, JSON.stringify([locales ?? null, options ?? null]), () => new Intl.NumberFormat(locales, options));
}

/** `n.toLocaleString(locales, options)`, from a reused formatter. */
export function fmtNumber(n: number, locales?: Locales, options?: Intl.NumberFormatOptions): string {
  return numberFormat(locales, options).format(n);
}

const DATE_FIELDS = ["weekday", "year", "month", "day"] as const;
const TIME_FIELDS = ["dayPeriod", "hour", "minute", "second", "fractionalSecondDigits"] as const;

/**
 * The options Date's toLocaleString (`any`), toLocaleDateString (`date`) and
 * toLocaleTimeString (`time`) hand to Intl.DateTimeFormat: when none of the
 * fields the method needs is given (and no dateStyle or timeStyle), it adds
 * numeric year, month and day and/or hour, minute and second (ECMA-402).
 */
export function dateOptions(kind: DateKind, options?: Intl.DateTimeFormatOptions): Intl.DateTimeFormatOptions {
  const o: Intl.DateTimeFormatOptions = { ...(options ?? {}) };
  const has = (fields: readonly string[]) => fields.some((f) => (o as Record<string, unknown>)[f] !== undefined);
  if (o.dateStyle !== undefined || o.timeStyle !== undefined) return o;
  const need =
    kind === "date" ? !has(DATE_FIELDS) : kind === "time" ? !has(TIME_FIELDS) : !has(DATE_FIELDS) && !has(TIME_FIELDS);
  if (!need) return o;
  if (kind !== "time") Object.assign(o, { year: "numeric", month: "numeric", day: "numeric" });
  if (kind !== "date") Object.assign(o, { hour: "numeric", minute: "numeric", second: "numeric" });
  return o;
}

function fmtDate(kind: DateKind, d: Date | number, locales?: Locales, options?: Intl.DateTimeFormatOptions): string {
  const t = typeof d === "number" ? d : d.getTime();
  // Date's own methods read "Invalid Date" where Intl would throw.
  if (!Number.isFinite(t)) return "Invalid Date";
  // In another language the day and the month are written its way, whatever the page asked for, with the year and the digits used everywhere else.
  if (getLanguage() !== "en") locales = `${getLanguage()}-u-ca-gregory-nu-latn`;
  const key = JSON.stringify([kind, locales ?? null, options ?? null]);
  return cached(dates, key, () => new Intl.DateTimeFormat(locales, dateOptions(kind, options))).format(t);
}

/** `new Date(d).toLocaleString(locales, options)`, from a reused formatter. */
export function fmtDateTime(d: Date | number, locales?: Locales, options?: Intl.DateTimeFormatOptions): string {
  return fmtDate("any", d, locales, options);
}

/** `new Date(d).toLocaleDateString(locales, options)`, from a reused formatter. */
export function fmtDay(d: Date | number, locales?: Locales, options?: Intl.DateTimeFormatOptions): string {
  // Digits follow the computer's own order; a month or weekday in words is English like the page around it.
  if (!locales && (options?.weekday || (options?.month && options.month !== "numeric" && options.month !== "2-digit"))) locales = "en-GB";
  return fmtDate("date", d, locales, options);
}

/** `new Date(d).toLocaleTimeString(locales, options)`, from a reused formatter. */
export function fmtClock(d: Date | number, locales?: Locales, options?: Intl.DateTimeFormatOptions): string {
  return fmtDate("time", d, locales, options);
}
