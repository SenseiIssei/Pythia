// The row above a chart: drawing tools and indicators, the same on the Chart
// page and in practice mode, and what each of them remembers.

import { Suspense, lazy, useCallback, useEffect, useState } from "react";
import { AlignJustify, Crosshair, Minus, MoveUpRight, Ruler, SlidersHorizontal, Square, Trash2, TrendingUp, type LucideIcon } from "lucide-react";
import { Chip } from "../design";
import { GROUPINGS, type Grouping } from "../trading/book";
import type { IndicatorId } from "../trading/chartEngine";
import type { Tool } from "../trading/drawings";
import { cleanLengths, nameOf, type Lengths } from "../trading/lengths";
import { TIMEFRAMES, parseMarketKey, type Timeframe } from "../trading/feeds";

export const INDICATORS: { id: IndicatorId; label: string; help: string; simple?: boolean }[] = [
  { id: "volume", label: "Volume", help: "How much was traded in each candle.", simple: true },
  {
    id: "profile",
    label: "Volume by price",
    help: "At which prices most was traded in the candles in view. The strong bar is the busiest price, the darker ones around it hold 70 % of the volume. Each candle's volume is spread evenly from its low to its high.",
  },
  {
    id: "flow",
    label: "Buyers and sellers",
    help: "Who was in a hurry: what buyers took at once minus what sellers sold at once, per candle. It says what happened, not what comes next. On perps it counts only while this page is open.",
  },
  { id: "vwap", label: "VWAP", help: "The average price paid today, counted by volume, since 00:00 UTC.", simple: true },
  { id: "sma50", label: "SMA 50", help: "The average closing price of the last 50 candles.", simple: true },
  { id: "ema9", label: "EMA 9", help: "A quick average: recent candles count more." },
  { id: "ema21", label: "EMA 21", help: "A slower average: recent candles count more." },
  { id: "ma1", label: "Average 1", help: "An average over as many candles as you like. Set it with the button at the end of this row." },
  { id: "ma2", label: "Average 2", help: "A second average of your own." },
  { id: "bands", label: "Bollinger", help: "An average with a band around it that is wide when prices jump and narrow when they are calm." },
  { id: "stoch", label: "Stochastic", help: "Where the price is between the lowest and the highest of the last 14 candles, 0 to 100, and an average of that." },
  { id: "rsi", label: "RSI", help: "How one-sided the last 14 candles were, 0 to 100. Above 70 is a strong rise, below 30 a strong fall.", simple: true },
  { id: "macd", label: "MACD", help: "The gap between a 12 and a 26 candle average, with its own 9 candle average." },
  { id: "atr", label: "ATR", help: "How far the price usually moves in one candle, over the last 14." },
];

export const TOOLS: { id: Tool; label: string; key: string; icon: LucideIcon; simple?: boolean }[] = [
  { id: "cursor", label: "Move and select", key: "V", icon: Crosshair, simple: true },
  { id: "hline", label: "Price line", key: "H", icon: Minus, simple: true },
  { id: "trend", label: "Trend line", key: "T", icon: TrendingUp, simple: true },
  { id: "ray", label: "Ray (runs on)", key: "R", icon: MoveUpRight },
  { id: "rect", label: "Zone", key: "Z", icon: Square },
  { id: "fib", label: "Fibonacci levels", key: "F", icon: AlignJustify },
  { id: "measure", label: "Measure", key: "M", icon: Ruler, simple: true },
];

const LengthsSheet = lazy(() => import("./LengthsSheet").then((m) => ({ default: m.LengthsSheet })));

const SIMPLE_TF: readonly Timeframe[] = ["1m", "5m", "15m", "1h", "4h", "1d"];

export interface ChartPrefs {
  market: string;
  tf: Timeframe;
  on: IndicatorId[];
  lengths: Lengths;
  /** What holding the perpetual future costs, and how much money is in it. */
  funding: boolean;
  /** Search and show chart patterns, and the one picked from the list. */
  patterns: boolean;
  picked: string | null;
  /** Mark official releases and say when the next one comes. */
  events: boolean;
  /** Lines for yesterday's and last week's prices. */
  levels: boolean;
  /** Reports of the company behind a share market. */
  filings: boolean;
  /** Read headlines for the market. Off at first: it loads several MB an hour. */
  news: boolean;
  /** Show at which hours and on which days this market usually moves. */
  hours: boolean;
  /** Show the live order book beside the chart, in which price steps, and the order size to work out the cost for. */
  book: boolean;
  bookStep: Grouping;
  bookSize: string;
}

export const CHART_KEY = "pythia.chart";

const START: ChartPrefs = { market: "binance:BTCUSDT", tf: "5m", on: ["volume", "vwap", "sma50"], lengths: cleanLengths(null), funding: false, patterns: false, picked: null, events: true, levels: false, filings: true, news: false, hours: false, book: false, bookStep: "medium", bookSize: "1000" };

function load(key: string): ChartPrefs {
  try {
    const v = JSON.parse(localStorage.getItem(key) ?? "{}") as Partial<ChartPrefs>;
    return {
      market: typeof v.market === "string" && parseMarketKey(v.market) ? v.market : START.market,
      tf: TIMEFRAMES.includes(v.tf as Timeframe) ? (v.tf as Timeframe) : START.tf,
      on: Array.isArray(v.on) ? INDICATORS.map((i) => i.id).filter((id) => v.on!.includes(id)) : START.on,
      lengths: cleanLengths(v.lengths),
      funding: v.funding === true,
      patterns: v.patterns === true,
      picked: typeof v.picked === "string" ? v.picked : null,
      events: v.events !== false,
      levels: v.levels === true,
      filings: v.filings !== false,
      news: v.news === true,
      hours: v.hours === true,
      book: v.book === true,
      bookStep: GROUPINGS.includes(v.bookStep as Grouping) ? (v.bookStep as Grouping) : START.bookStep,
      bookSize: typeof v.bookSize === "string" ? v.bookSize.slice(0, 16) : START.bookSize,
    };
  } catch {
    return START;
  }
}

type Change = Partial<ChartPrefs> | ((old: ChartPrefs) => Partial<ChartPrefs>);

/** Market, candle length and indicators of one page, kept on this device under `key`. */
export function useChartPrefs(key: string): [ChartPrefs, (p: Change) => void] {
  const [prefs, setPrefs] = useState(() => load(key));
  // Shown again: the scanner may have picked another market meanwhile.
  useEffect(() => setPrefs((old) => ({ ...old, ...load(key) })), [key]);
  const save = useCallback(
    (p: Change) =>
      setPrefs((old) => {
        const next = { ...old, ...(typeof p === "function" ? p(old) : p) };
        try {
          localStorage.setItem(key, JSON.stringify(next));
        } catch {
          // Not remembered next time; the chart still changes.
        }
        return next;
      }),
    [key],
  );
  return [prefs, save];
}

/** The chart page's next market, with a pattern on it if one is named; it reads this when it is shown. */
export function setChartMarket(market: string, tf: Timeframe, pattern: string | null = null): void {
  try {
    localStorage.setItem(CHART_KEY, JSON.stringify({ ...load(CHART_KEY), market, tf, picked: pattern, ...(pattern && { patterns: true }) }));
  } catch {
    // The chart then opens where it was.
  }
}

/** What the simple view offers, or everything. */
export const timeframesFor = (advanced: boolean) => (advanced ? TIMEFRAMES : SIMPLE_TF);
export const toolsFor = (advanced: boolean) => (advanced ? TOOLS : TOOLS.filter((t) => t.simple));
/** Simple view hides what it has no button for, and brings it back in advanced. */
export const shownIndicators = (on: IndicatorId[], advanced: boolean) => on.filter((id) => advanced || INDICATORS.find((i) => i.id === id)?.simple);

export interface ChartToolbarProps {
  advanced: boolean;
  tool: Tool;
  onTool: (t: Tool) => void;
  on: IndicatorId[];
  onToggle: (id: IndicatorId) => void;
  lengths: Lengths;
  onLengths: (l: Lengths) => void;
  onClear: () => void;
  /** More switches of the page, after the indicators. */
  extras?: { label: string; help: string; on: boolean; onToggle: () => void }[];
}

export function ChartToolbar({ advanced, tool, onTool, on, onToggle, lengths, onLengths, onClear, extras }: ChartToolbarProps) {
  const tools = toolsFor(advanced);
  const [setting, setSetting] = useState(false);
  const inds = advanced ? INDICATORS : INDICATORS.filter((i) => i.simple);
  return (
    <div className="mb-2 flex flex-wrap items-center gap-x-4 gap-y-2">
      <div role="group" aria-label="Drawing tools" className="pt-noscrollbar flex max-w-full gap-1 overflow-x-auto sm:flex-wrap sm:overflow-visible">
        {tools.map((t) => {
          const Icon = t.icon;
          return (
            <button
              key={t.id}
              type="button"
              aria-pressed={tool === t.id}
              aria-label={t.label}
              title={`${t.label} (${t.key})`}
              onClick={() => onTool(t.id)}
              className={`inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-control transition-colors ${tool === t.id ? "bg-primary text-on-primary" : "text-muted hover:bg-surface-2 hover:text-ink"}`}
            >
              <Icon size={17} aria-hidden />
            </button>
          );
        })}
        <button
          type="button"
          aria-label="Remove all drawings of this market"
          title="Remove all drawings of this market"
          onClick={onClear}
          className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-control text-muted transition-colors hover:bg-surface-2 hover:text-down"
        >
          <Trash2 size={16} aria-hidden />
        </button>
      </div>
      <div role="group" aria-label="Indicators" className="pt-noscrollbar flex max-w-full gap-1.5 overflow-x-auto sm:flex-wrap sm:overflow-visible">
        {inds.map((i) => (
          <Chip key={i.id} selected={on.includes(i.id)} onClick={() => onToggle(i.id)} title={i.help}>
            {(on.includes(i.id) && nameOf(i.id, lengths)) || i.label}
          </Chip>
        ))}
        {extras?.map((x, i) => (
          <Chip key={`${x.label} ${i}`} selected={x.on} onClick={x.onToggle} title={x.help}>
            {x.label}
          </Chip>
        ))}
        {advanced && (
          <button type="button" aria-label="Indicator lengths" title="Indicator lengths" onClick={() => setSetting(true)} className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-control text-muted transition-colors hover:bg-surface-2 hover:text-ink">
            <SlidersHorizontal size={16} aria-hidden />
          </button>
        )}
      </div>
      {setting && (
        <Suspense fallback={null}>
          <LengthsSheet value={lengths} onSave={onLengths} onClose={() => setSetting(false)} />
        </Suspense>
      )}
    </div>
  );
}

export function TimeframeChips({ advanced, value, onChange }: { advanced: boolean; value: Timeframe; onChange: (t: Timeframe) => void }) {
  return (
    <div role="group" aria-label="Candle length" className="order-last w-full sm:order-none sm:w-auto pt-noscrollbar flex max-w-full gap-1.5 overflow-x-auto sm:flex-wrap sm:overflow-visible">
      {timeframesFor(advanced).map((t, i) => (
        <Chip key={t} selected={t === value} onClick={() => onChange(t)} title={`One candle is ${t} (key ${i + 1})`}>
          {t}
        </Chip>
      ))}
    </div>
  );
}

/** Typing, or a dialog in front: the chart's keys must not act. */
export function keysBlocked(e: KeyboardEvent): boolean {
  const t = e.target as HTMLElement | null;
  return e.ctrlKey || e.metaKey || e.altKey || !!t?.closest?.("input, textarea, select, [contenteditable=true]") || !!document.querySelector("[role=dialog]");
}
