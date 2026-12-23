import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  AlignJustify,
  ChevronDown,
  Crosshair,
  FileUp,
  Minus,
  MoveUpRight,
  Ruler,
  Square,
  Target,
  Trash2,
  TrendingUp,
  type LucideIcon,
} from "lucide-react";
import { Button, Card, Chip, ConfirmSheet, Notice } from "../design";
import { More } from "../pagekit";
import { CandleChart } from "../components/CandleChart";
import { HonestNote } from "../components/HonestNote";
import { MarketPicker } from "../components/MarketPicker";
import { PositionCalc, type PlanDraft } from "../components/PositionCalc";
import type { IndicatorId, PlanField, PlanLines } from "../trading/chartEngine";
import { presetFor } from "../trading/costs";
import { saveDrawings, type Tool } from "../trading/drawings";
import { SOURCE_NAME, SOURCE_URL, TIMEFRAMES, baseOf, marketKey, marketLabel, parseMarketKey, type MarketRef, type Timeframe } from "../trading/feeds";
import { parsePatterns, type PatternMark } from "../trading/patterns";
import { parseAmount, priceText } from "../trading/planState";
import { otherSide } from "../trading/risk";
import { useAdvanced } from "../uiMode";

interface ChartPrefs {
  market: string;
  tf: Timeframe;
  on: IndicatorId[];
}

const KEY = "pythia.chart";
const START: ChartPrefs = { market: "binance:BTCUSDT", tf: "5m", on: ["volume", "vwap", "sma50"] };

const INDICATORS: { id: IndicatorId; label: string; help: string; simple?: boolean }[] = [
  { id: "volume", label: "Volume", help: "How much was traded in each candle.", simple: true },
  { id: "vwap", label: "VWAP", help: "The average price paid today, counted by volume, since 00:00 UTC.", simple: true },
  { id: "sma50", label: "SMA 50", help: "The average closing price of the last 50 candles.", simple: true },
  { id: "ema9", label: "EMA 9", help: "A quick average: recent candles count more." },
  { id: "ema21", label: "EMA 21", help: "A slower average: recent candles count more." },
  { id: "rsi", label: "RSI", help: "How one-sided the last 14 candles were, 0 to 100. Above 70 is a strong rise, below 30 a strong fall.", simple: true },
  { id: "macd", label: "MACD", help: "The gap between a 12 and a 26 candle average, with its own 9 candle average." },
  { id: "atr", label: "ATR", help: "How far the price usually moves in one candle, over the last 14." },
];

const TOOLS: { id: Tool; label: string; key: string; icon: LucideIcon; simple?: boolean }[] = [
  { id: "cursor", label: "Move and select", key: "V", icon: Crosshair, simple: true },
  { id: "hline", label: "Price line", key: "H", icon: Minus, simple: true },
  { id: "trend", label: "Trend line", key: "T", icon: TrendingUp, simple: true },
  { id: "ray", label: "Ray (runs on)", key: "R", icon: MoveUpRight },
  { id: "rect", label: "Zone", key: "Z", icon: Square },
  { id: "fib", label: "Fibonacci levels", key: "F", icon: AlignJustify },
  { id: "measure", label: "Measure", key: "M", icon: Ruler, simple: true },
];

const SIMPLE_TF: readonly Timeframe[] = ["1m", "5m", "15m", "1h", "4h", "1d"];
const MAX_PATTERN_FILE = 1_000_000;

function loadPrefs(): ChartPrefs {
  try {
    const v = JSON.parse(localStorage.getItem(KEY) ?? "{}") as Partial<ChartPrefs>;
    return {
      market: typeof v.market === "string" && parseMarketKey(v.market) ? v.market : START.market,
      tf: TIMEFRAMES.includes(v.tf as Timeframe) ? (v.tf as Timeframe) : START.tf,
      on: Array.isArray(v.on) ? INDICATORS.map((i) => i.id).filter((id) => v.on!.includes(id)) : START.on,
    };
  } catch {
    return START;
  }
}

/** Typing, or a dialog in front: the chart's keys must not act. */
// hyperliquid.gitbook.io/hyperliquid-docs/trading/fees, read 2026-12-23: whoever runs such a market sets part of its fee.
const SHARE_FEES = "On markets for shares, indices and metals the fee differs per market, lower or up to several times higher. Look it up there and type it in under My own numbers.";

function typing(e: KeyboardEvent): boolean {
  const t = e.target as HTMLElement | null;
  return !!t?.closest?.("input, textarea, select, [contenteditable=true], [role=dialog]") || !!document.querySelector("[role=dialog]");
}

export function Chart() {
  const advanced = useAdvanced();
  const [prefs, setPrefs] = useState(loadPrefs);
  const market = useMemo<MarketRef>(() => parseMarketKey(prefs.market) ?? { source: "binance", symbol: "BTCUSDT" }, [prefs.market]);
  const [tool, setTool] = useState<Tool>("cursor");
  const [picking, setPicking] = useState(false);
  const [draft, setDraft] = useState<PlanDraft | null>(null);
  const [patterns, setPatterns] = useState<PatternMark[]>([]);
  const [patternNote, setPatternNote] = useState<string | null>(null);
  const [rev, setRev] = useState(0);
  const [clearing, setClearing] = useState(false);
  const last = useRef<{ price: number; range: number; digits: number } | null>(null);
  const file = useRef<HTMLInputElement>(null);

  const save = useCallback((p: Partial<ChartPrefs> | ((old: ChartPrefs) => Partial<ChartPrefs>)) => {
    setPrefs((old) => {
      const next = { ...old, ...(typeof p === "function" ? p(old) : p) };
      try {
        localStorage.setItem(KEY, JSON.stringify(next));
      } catch {
        // Not remembered next time; the chart still changes.
      }
      return next;
    });
  }, []);

  const pick = useCallback(
    (m: MarketRef) => {
      save({ market: marketKey(m) });
      // Prices of another market mean nothing here.
      setDraft(null);
      setPatterns([]);
      setPatternNote(null);
      last.current = null;
    },
    [save],
  );

  const startPlan = useCallback(() => {
    const l = last.current;
    if (!l) return;
    // Lines to begin with, a few candles apart so they can be grabbed; the person moves them.
    const gap = Math.max(l.range * 3, l.price * 0.001);
    const text = (p: number) => priceText(p, l.digits);
    setDraft({ side: "long", entry: text(l.price), stop: text(l.price - gap), target: text(l.price + 2 * gap) });
  }, []);

  const lines = useMemo<PlanLines | null>(() => {
    if (!draft) return null;
    const entry = parseAmount(draft.entry);
    const stop = parseAmount(draft.stop);
    const target = parseAmount(draft.target);
    return entry > 0 && stop > 0 ? { entry, stop, target: target > 0 ? target : null } : null;
  }, [draft]);
  const onPlan = useCallback((f: PlanField, p: number) => {
    setDraft((d) => {
      if (!d) return d;
      const next = { ...d, [f]: priceText(p, last.current?.digits) };
      // Stop pulled across the entry: the person means the other direction, so the target changes sides too.
      if (f === "stop") {
        const entry = parseAmount(d.entry);
        const target = parseAmount(d.target);
        next.side = p < entry ? "long" : "short";
        const flipped = otherSide(entry, target);
        if (flipped != null && target > entry !== (next.side === "long")) next.target = priceText(flipped, last.current?.digits);
      }
      return next;
    });
  }, []);

  const tfs = advanced ? TIMEFRAMES : SIMPLE_TF;
  const tools = advanced ? TOOLS : TOOLS.filter((t) => t.simple);
  const inds = advanced ? INDICATORS : INDICATORS.filter((i) => i.simple);
  // Simple mode hides what it has no button for, and brings it back in advanced.
  const on = useMemo(() => prefs.on.filter((id) => advanced || INDICATORS.find((i) => i.id === id)?.simple), [prefs.on, advanced]);
  const toggle = (id: IndicatorId) => save((old) => ({ on: old.on.includes(id) ? old.on.filter((x) => x !== id) : [...old.on, id] }));

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.ctrlKey || e.metaKey || e.altKey || typing(e) || document.querySelector('[aria-modal="true"]')) return;
      const k = e.key.toUpperCase();
      const n = Number(e.key);
      const t = tools.find((x) => x.key === k);
      if (t) setTool(t.id);
      else if (n >= 1 && n <= tfs.length) save({ tf: tfs[n - 1] });
      else if (k === "S") setPicking(true);
      else if (k === "P") startPlan();
      else if (k === "ESCAPE") setTool("cursor");
      else return;
      e.preventDefault();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [tools, tfs, save, startPlan]);

  const readPatterns = async (f: File | undefined) => {
    if (!f) return;
    try {
      if (f.size > MAX_PATTERN_FILE) throw new Error();
      const got = parsePatterns(JSON.parse(await f.text()));
      setPatterns(got);
      setPatternNote(got.length ? `${got.length} from ${f.name}` : "No readable pattern in that file.");
    } catch {
      setPatternNote("That file could not be read as patterns.");
    }
  };

  return (
    <div className="mx-auto w-full max-w-[1500px] space-y-4 pb-8">
      <header className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <h1 className="sr-only">Chart</h1>
        <button type="button" onClick={() => setPicking(true)} title="Choose a market (S)" className="flex min-w-0 items-center gap-1.5 rounded-control text-left text-[22px] font-bold tracking-tight text-ink hover:text-accent">
          <span className="truncate">{marketLabel(market)}</span>
          <ChevronDown size={18} aria-hidden className="shrink-0 text-muted" />
        </button>
        <div role="group" aria-label="Candle length" className="order-last w-full sm:order-none sm:w-auto pt-noscrollbar flex max-w-full gap-1.5 overflow-x-auto sm:flex-wrap sm:overflow-visible">
          {tfs.map((t, i) => (
            <Chip key={t} selected={t === prefs.tf} onClick={() => save({ tf: t })} title={`One candle is ${t} (key ${i + 1})`}>
              {t}
            </Chip>
          ))}
        </div>
        <div className="ml-auto">
          <Button variant={draft ? "secondary" : "primary"} size="sm" icon={Target} onClick={startPlan} title="Puts entry, stop and target on the chart (P)">
            {draft ? "Reset plan" : "Plan a trade"}
          </Button>
        </div>
      </header>

      <div className={`grid gap-4 ${draft ? "xl:grid-cols-[minmax(0,1fr)_360px]" : ""}`}>
        <div className="min-w-0 space-y-3">
          <Card padded={false} label="Chart" className="p-2 sm:p-3">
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
                      onClick={() => setTool(t.id)}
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
                  onClick={() => setClearing(true)}
                  className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-control text-muted transition-colors hover:bg-surface-2 hover:text-down"
                >
                  <Trash2 size={16} aria-hidden />
                </button>
              </div>
              <div role="group" aria-label="Indicators" className="pt-noscrollbar flex max-w-full gap-1.5 overflow-x-auto sm:flex-wrap sm:overflow-visible">
                {inds.map((i) => (
                  <Chip key={i.id} selected={on.includes(i.id)} onClick={() => toggle(i.id)} title={i.help}>
                    {i.label}
                  </Chip>
                ))}
              </div>
            </div>
            <div className="h-[clamp(340px,62vh,760px)]">
              <CandleChart
                market={market}
                tf={prefs.tf}
                indicators={on}
                tool={tool}
                onToolDone={() => setTool("cursor")}
                plan={lines}
                onPlan={onPlan}
                patterns={patterns}
                onLast={(l) => {
                  last.current = l;
                }}
                drawingsRev={rev}
              />
            </div>
          </Card>
          <p className="px-1 text-[12px] leading-relaxed text-faint">
            Prices:{" "}
            <a href={SOURCE_URL[market.source]} target="_blank" rel="noreferrer noopener" className="underline hover:text-ink">
              {SOURCE_NAME[market.source]}
            </a>
            , read straight from the exchange to this device, for your personal use. Times are your local time. Drag to move, wheel or two fingers to zoom.
          </p>
        </div>

        {draft && (
          <PositionCalc key={market.source} draft={draft} onChange={setDraft} base={baseOf(market)} venue={presetFor(market.source)} feeNote={market.symbol.includes(":") ? SHARE_FEES : undefined} action={{ label: "Remove", run: () => setDraft(null) }} />
        )}
      </div>

      <HonestNote />
      {advanced && (
        <Card>
          <More title="Patterns from a file">
            <p className="text-[14px] leading-relaxed text-muted">Shows chart patterns found by another program, for example Pythia&apos;s lab. The chart draws them; it does not search for them.</p>
            <div className="mt-3 flex flex-wrap items-center gap-2">
              <Button variant="secondary" size="sm" icon={FileUp} onClick={() => file.current?.click()}>
                Open file
              </Button>
              {patterns.length > 0 && (
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => {
                    setPatterns([]);
                    setPatternNote(null);
                  }}
                >
                  Hide them
                </Button>
              )}
              {patternNote && <span className="text-[13px] text-muted">{patternNote}</span>}
              <input
                ref={file}
                type="file"
                accept=".json,application/json"
                className="hidden"
                onChange={(e) => {
                  void readPatterns(e.target.files?.[0]);
                  e.target.value = "";
                }}
              />
            </div>
            {patterns.some((p) => p.tested) && (
              <Notice tone="info" className="mt-3">
                {patterns
                  .filter((p) => p.tested)
                  .slice(0, 5)
                  .map((p) => (
                    <span key={p.id} className="block">
                      {p.name}: {p.tested!.cases} cases tested{p.tested!.hitRate != null ? `, right ${(p.tested!.hitRate * 100).toFixed(0)} % of the time` : ""}
                      {p.tested!.note ? `. ${p.tested!.note}` : ""}
                    </span>
                  ))}
              </Notice>
            )}
          </More>
          <More title="Keyboard">
            <p className="text-[14px] leading-relaxed text-muted">
              {tfs.map((t, i) => `${i + 1} ${t}`).join(", ")}. {tools.map((t) => `${t.key} ${t.label.toLowerCase()}`).join(", ")}. S choose a market, P plan a trade, Escape stop drawing. With
              the chart selected: arrow keys go from candle to candle (with Shift ten at a time), + and - zoom, Home and End jump to the oldest and newest, Delete removes the selected drawing.
            </p>
          </More>
        </Card>
      )}
      <ConfirmSheet
        open={clearing}
        danger
        title="Remove all drawings?"
        body={`Every line and level you drew on ${marketLabel(market)} goes away. This cannot be undone.`}
        confirm="Remove"
        onConfirm={() => {
          saveDrawings(marketKey(market), []);
          setRev((n) => n + 1);
          setClearing(false);
        }}
        onClose={() => setClearing(false)}
      />
      <MarketPicker open={picking} onClose={() => setPicking(false)} value={market} onPick={pick} />
    </div>
  );
}
