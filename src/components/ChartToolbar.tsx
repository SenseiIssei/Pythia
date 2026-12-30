// The row above a chart: drawing tools and indicators, the same on the Chart
// page and in practice mode, and what each of them remembers.

import { Suspense, lazy, useCallback, useEffect, useState } from "react";
import { AlignJustify, Crosshair, Minus, MoveUpRight, Ruler, Square, Trash2, TrendingUp, type LucideIcon } from "lucide-react";
import { GROUPINGS, type Grouping } from "../trading/book";
import type { IndicatorId } from "../trading/chartEngine";
import type { Tool } from "../trading/drawings";
import { Menu, MenuRow } from "./Menu";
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
  { id: "ma1", label: "Average 1", help: "An average over as many candles as you like. Set it at the end of this list." },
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

const START: ChartPrefs = { market: "binance:BTCUSDT", tf: "5m", on: ["volume", "vwap", "sma50"], lengths: cleanLengths(null), funding: false, patterns: false, picked: null, events: true, levels: false, filings: true, news: false, hours: false, book: true, bookStep: "medium", bookSize: "1000" };

function load(key: string): ChartPrefs {
  try {
    return cleanPrefs(JSON.parse(localStorage.getItem(key) ?? "{}"));
  } catch {
    return START;
  }
}

/** What was kept, with the usual in place of what is missing or broken. */
export function cleanPrefs(raw: unknown): ChartPrefs {
  const v = (raw && typeof raw === "object" ? raw : {}) as Partial<ChartPrefs>;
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
    book: v.book !== false,
    bookStep: GROUPINGS.includes(v.bookStep as Grouping) ? (v.bookStep as Grouping) : START.bookStep,
    bookSize: typeof v.bookSize === "string" ? v.bookSize.slice(0, 16) : START.bookSize,
  };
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
  extras?: { label: string; help: string; on: boolean; onToggle: () => void; /** It opens a window of its own. */ opens?: boolean }[];
}

/** Two menus: what the chart shows, and what to draw on it. */
export function ChartToolbar({ advanced, tool, onTool, on, onToggle, lengths, onLengths, onClear, extras }: ChartToolbarProps) {
  const [setting, setSetting] = useState(false);
  const inds = advanced ? INDICATORS : INDICATORS.filter((i) => i.simple);
  const drawing = tool === "cursor" ? null : TOOLS.find((t) => t.id === tool);
  const shown = inds.filter((i) => on.includes(i.id)).length + (extras?.filter((x) => x.on).length ?? 0);
  return (
    <>
      <Menu label={shown ? `Indicators ${shown}` : "Indicators"} title="What the chart shows" on={shown > 0}>
        {(close) => (
          <div role="group" aria-label="Indicators">
            {inds.map((i) => (
              <MenuRow key={i.id} on={on.includes(i.id)} onClick={() => onToggle(i.id)} label={nameOf(i.id, lengths) || i.label} help={i.help} />
            ))}
            {advanced && (
              <button
                type="button"
                onClick={() => {
                  close();
                  setSetting(true);
                }}
                className="w-full rounded-control px-2 py-2 text-start text-[13px] font-semibold text-accent hover:bg-surface-2"
              >
                Set how many candles each one looks at
              </button>
            )}
            {extras && extras.length > 0 && <div className="my-1.5 border-t border-line" />}
            {extras?.map((x, i) => (
              <MenuRow
                key={`${x.label} ${i}`}
                on={x.on}
                onClick={() => {
                  if (x.opens) close();
                  x.onToggle();
                }}
                label={x.label}
                help={x.help}
              />
            ))}
          </div>
        )}
      </Menu>
      <Menu label={drawing ? drawing.label : "Draw"} title="Lines and zones on the chart" on={!!drawing}>
        {(close) => (
          <div role="group" aria-label="Drawing tools">
            {toolsFor(advanced).map((t) => {
              const Icon = t.icon;
              return (
                <MenuRow
                  key={t.id}
                  radio
                  on={tool === t.id}
                  onClick={() => {
                    onTool(t.id);
                    close();
                  }}
                  label={
                    <>
                      <Icon size={15} aria-hidden className="text-muted" /> {t.label}
                    </>
                  }
                  hint={t.key}
                />
              );
            })}
            <div className="my-1.5 border-t border-line" />
            <MenuRow
              radio
              onClick={() => {
                close();
                onClear();
              }}
              label={
                <>
                  <Trash2 size={15} aria-hidden className="text-muted" /> Remove all drawings
                </>
              }
            />
          </div>
        )}
      </Menu>
      {setting && (
        <Suspense fallback={null}>
          <LengthsSheet value={lengths} onSave={onLengths} onClose={() => setSetting(false)} />
        </Suspense>
      )}
    </>
  );
}

export function TimeframeChips({ advanced, value, onChange }: { advanced: boolean; value: Timeframe; onChange: (t: Timeframe) => void }) {
  return (
    <div role="group" aria-label="Candle length" className="flex shrink-0 gap-0.5">
      {timeframesFor(advanced).map((t, i) => (
        <button
          key={t}
          type="button"
          aria-pressed={t === value}
          onClick={() => onChange(t)}
          title={`One candle is ${t} (key ${i + 1})`}
          className={`h-9 rounded-control px-2 text-[13px] font-semibold transition-colors sm:h-7 ${t === value ? "bg-surface-2 text-ink" : "text-muted hover:text-ink"}`}
        >
          {t}
        </button>
      ))}
    </div>
  );
}

/** Typing, or a dialog in front: the chart's keys must not act. */
export function keysBlocked(e: KeyboardEvent): boolean {
  const t = e.target as HTMLElement | null;
  return e.ctrlKey || e.metaKey || e.altKey || !!t?.closest?.("input, textarea, select, [contenteditable=true]") || !!document.querySelector("[role=dialog]");
}
