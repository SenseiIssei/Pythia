// The drawing surface of a chart, without knowing where the candles come from:
// the trading page feeds it live prices, practice mode feeds it a past day.
// The engine (src/trading/chartEngine.ts) draws; this wires it to React.

import { Suspense, lazy, useCallback, useLayoutEffect, useRef, useState, useSyncExternalStore, type ReactNode, type RefObject } from "react";
import { signedPct } from "../design";
import { SERIES } from "../design/tokens";
import { useTheme } from "../design/theme";
import { fmtNumber } from "../lib/intl";
import type { BarSeries } from "../trading/bars";
import { ChartEngine, LINES, type IndicatorId, type PlanField, type PlanLines } from "../trading/chartEngine";
import { priceDigits, shortNumber } from "../trading/chartView";
import { loadDrawings, onDrawings, saveDrawings, type Tool } from "../trading/drawings";
import { TF_MS, type Timeframe } from "../trading/feeds";
import type { EventMark } from "../trading/events";
import { ownNumber } from "../trading/formulaDraw";
import type { ScriptSpec } from "../trading/chartScripts";
import type { FormulaLine } from "../trading/formulaStore";
import type { Level } from "../trading/levels";
import { liveMode } from "../live";
import { USUAL, nameOf, type Lengths } from "../trading/lengths";
import type { MarketRef } from "../trading/feeds";
import type { Moved, OwnLine } from "../trading/ownLines";
import type { PatternMark } from "../trading/patterns";
import { Reading } from "../trading/reading";

/** What both charts take from their page. */
export interface ChartView {
  tf: Timeframe;
  indicators: readonly IndicatorId[];
  /** How many candles each indicator looks at. */
  lengths?: Lengths;
  tool: Tool;
  onToolDone: () => void;
  plan: PlanLines | null;
  onPlan: (field: PlanField, price: number) => void;
  /** Levels with an alert. */
  alerts?: readonly number[];
  /** Official releases to mark. */
  events?: readonly EventMark[];
  /** Yesterday's and last week's prices. */
  levels?: readonly Level[];
  /** Lines a person wrote themself. */
  formulas?: readonly FormulaLine[];
  /** Scripts that draw on it. */
  scripts?: readonly ScriptSpec[];
  /** Lets the page clear the drawings. */
  drawingsRev: number;
}

export interface ChartStatus {
  label: string;
  title: string;
  good: boolean;
}

export interface ChartCanvasProps extends ChartView {
  series: BarSeries;
  /** Whoever fills `series` tells the engine through this. */
  engine: RefObject<ChartEngine | null>;
  /** The drawings kept under this name. */
  drawingsKey: string;
  patterns: PatternMark[];
  onNeedOlder: () => void;
  /** Shows what the person holds and has ordered here. A past day has none of that. */
  own?: MarketRef;
  status: ChartStatus;
  base: string;
  label: string;
  /** Shown over the chart: loading, an error. */
  children?: ReactNode;
}

// Only where orders can be placed.
const OwnOrders = lazy(() => import("./OwnOrders"));

const NONE: readonly number[] = [];
const NO_EVENTS: readonly EventMark[] = [];
const NO_LEVELS: readonly Level[] = [];
const NO_FORMULAS: readonly FormulaLine[] = [];
const NO_SCRIPTS: readonly ScriptSpec[] = [];

export function ChartCanvas({ series, engine, tf, indicators, lengths = USUAL, tool, onToolDone, plan, onPlan, alerts = NONE, events = NO_EVENTS, levels = NO_LEVELS, formulas = NO_FORMULAS, scripts = NO_SCRIPTS, own, drawingsRev, drawingsKey, patterns, onNeedOlder, status, base, label, children }: ChartCanvasProps) {
  const theme = useTheme();
  const box = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const [reading] = useState(() => new Reading());

  const ownLines = useRef<readonly OwnLine[]>([]);
  const [moved, setMoved] = useState<Moved | null>(null);
  const onLines = useCallback(
    (l: readonly OwnLine[]) => {
      ownLines.current = l;
      engine.current?.setOwn(l);
    },
    [engine],
  );
  const onMoveDone = useCallback(() => {
    setMoved(null);
    engine.current?.setMoved(null);
  }, [engine]);

  // The engine calls these long after the render that made them.
  const now = { onToolDone, onPlan, onNeedOlder, drawingsKey, tf, theme, indicators, lengths, tool, plan, alerts, events, levels, patterns, formulas, scripts };
  const live = useRef(now);
  live.current = now;

  // The canvas: made when shown, given back when hidden.
  useLayoutEffect(() => {
    const el = canvas.current;
    const host = box.current;
    if (!el || !host) return;
    const e = new ChartEngine(el, series, {
      readout: (r) => reading.set(r ? { bar: series.at(r.i), prev: r.i > 0 ? series.c[r.i - 1] : null, r } : null),
      needOlder: () => live.current.onNeedOlder(),
      drawings: (list) => saveDrawings(live.current.drawingsKey, list, live),
      toolDone: () => live.current.onToolDone(),
      plan: (f, p) => live.current.onPlan(f, p),
      own: setMoved,
    });
    engine.current = e;
    // Whoever makes the engine sets it up completely; the effects below only pass on changes.
    const l = live.current;
    e.setTheme(l.theme);
    e.setIndicators(l.indicators);
    e.setLengths(l.lengths);
    e.setTool(l.tool);
    e.setPlan(l.plan);
    e.setAlerts(l.alerts);
    e.setEvents(l.events);
    e.setLevels(l.levels);
    e.setPatterns(l.patterns);
    e.setFormulas(l.formulas);
    e.setScripts(l.scripts);
    e.setOwn(ownLines.current);
    e.setDrawings(loadDrawings(l.drawingsKey));
    e.reset(TF_MS[l.tf]);
    const fit = () => e.resize(host.clientWidth, host.clientHeight, Math.min(2, window.devicePixelRatio || 1));
    const ro = new ResizeObserver(fit);
    ro.observe(host);
    fit();
    return () => {
      ro.disconnect();
      e.destroy();
      reading.stop();
      engine.current = null;
    };
  }, [series, engine, reading]);

  useLayoutEffect(() => engine.current?.setTheme(theme), [theme]);
  useLayoutEffect(() => engine.current?.setIndicators(indicators), [indicators]);
  useLayoutEffect(() => engine.current?.setLengths(lengths), [lengths]);
  useLayoutEffect(() => engine.current?.setTool(tool), [tool]);
  useLayoutEffect(() => engine.current?.setPlan(plan), [plan]);
  useLayoutEffect(() => engine.current?.setAlerts(alerts), [alerts]);
  useLayoutEffect(() => engine.current?.setEvents(events), [events]);
  useLayoutEffect(() => engine.current?.setLevels(levels), [levels]);
  useLayoutEffect(() => engine.current?.setPatterns(patterns), [patterns]);
  useLayoutEffect(() => engine.current?.setFormulas(formulas), [formulas]);
  useLayoutEffect(() => engine.current?.setScripts(scripts), [scripts]);
  useLayoutEffect(() => engine.current?.setDrawings(loadDrawings(drawingsKey)), [drawingsKey, drawingsRev]);
  // Another chart of the same market was drawn on.
  useLayoutEffect(() => onDrawings(drawingsKey, live, () => engine.current?.setDrawings(loadDrawings(drawingsKey))), [drawingsKey, engine]);

  return (
    <div className="flex h-full min-h-0 flex-col">
      <ReadoutLine reading={reading} theme={theme} base={base} status={status} lengths={lengths} />
      <div ref={box} className="relative min-h-0 flex-1 overflow-hidden">
        <canvas
          ref={canvas}
          tabIndex={0}
          role="img"
          aria-label={`${label} Arrow keys move from candle to candle, plus and minus zoom.`}
          className="absolute inset-0 h-full w-full select-none rounded-control !-outline-offset-2"
          style={{ touchAction: "pan-y" }}
        />
        {children}
      </div>
      {own && liveMode() !== "none" && (
        <Suspense fallback={null}>
          <OwnOrders market={own} onLines={onLines} moved={moved} onDone={onMoveDone} />
        </Suspense>
      )}
    </div>
  );
}

/** The numbers of the candle under the pointer, or of the newest one. */
function ReadoutLine({ reading, theme, base, status, lengths }: { lengths: Lengths; reading: Reading; theme: "light" | "dark"; base: string; status: ChartStatus }) {
  const read = useSyncExternalStore(reading.subscribe, reading.get, reading.get);
  if (!read) return <div className="h-11 shrink-0 sm:h-6" />;
  const { bar, prev, r } = read;
  const d = priceDigits(bar.c);
  const f = (x: number | undefined, k = d) => (x == null || !Number.isFinite(x) ? "n/a" : fmtNumber(x, "en-US", { minimumFractionDigits: k, maximumFractionDigits: k }));
  const chg = prev ? (bar.c / prev - 1) * 100 : null;
  const small = Math.min(d + 1, 8);
  return (
    <div className="tabular flex h-11 shrink-0 flex-wrap content-start gap-x-3 gap-y-0.5 overflow-hidden px-1 text-[12px] leading-5 text-muted sm:h-6">
      <span title={status.title} className="inline-flex items-center gap-1.5">
        <span aria-hidden className={`h-1.5 w-1.5 rounded-full ${status.good ? "bg-up" : "bg-warn"}`} />
        {status.label}
      </span>
      {(["o", "h", "l", "c"] as const).map((k) => (
        <span key={k}>
          {k.toUpperCase()} <span className="text-ink">{f(bar[k])}</span>
        </span>
      ))}
      {chg != null && <span className={chg > 0 ? "text-up" : chg < 0 ? "text-down" : ""}>{signedPct(chg)}</span>}
      <span>
        Vol <span className="text-ink">{shortNumber(bar.v)}</span> {base}
      </span>
      {LINES.filter((l) => l.id in r.values).map((l) => (
        <span key={l.id} className="inline-flex items-center gap-1">
          <span aria-hidden className="h-0.5 w-3 rounded-full" style={{ background: SERIES[theme][l.slot] }} />
          {nameOf(l.id, lengths) ?? l.label} <span className="text-ink">{f(r.values[l.id])}</span>
        </span>
      ))}
      {r.formulas.map(({ line, value }) => (
        <span key={line.id} className="inline-flex items-center gap-1">
          <span aria-hidden className={`w-4 border-t-2 ${line.pane ? "" : "border-dashed"}`} style={{ borderColor: SERIES[theme][line.slot] }} />
          {line.name} <span className="text-ink">{line.pane ? ownNumber(value) : f(value)}</span>
        </span>
      ))}
      {r.scripts.map((x, k) => (
        <span key={k} className="inline-flex max-w-48 items-center gap-1">
          <span aria-hidden className="h-0.5 w-3 shrink-0 rounded-full" style={{ background: x.color }} />
          <span className="truncate">{x.name}</span> <span className="text-ink">{ownNumber(x.value)}</span>
        </span>
      ))}
      {r.values.flow != null && Number.isFinite(r.values.flow) && (
        <span>
          Bought <span className="text-ink">{Math.round(r.values.flow * 100)} %</span>
        </span>
      )}
      {r.values.bandUp != null && (
        <span>
          Bands <span className="text-ink">{f(r.values.bandLow)}</span> to <span className="text-ink">{f(r.values.bandUp)}</span>
        </span>
      )}
      {r.values.stoch != null && (
        <span>
          Stochastic <span className="text-ink">{f(r.values.stoch, 1)}</span> / <span className="text-ink">{f(r.values.stochD, 1)}</span>
        </span>
      )}
      {r.values.rsi != null && (
        <span>
          RSI <span className="text-ink">{f(r.values.rsi, 1)}</span>
        </span>
      )}
      {r.values.macd != null && (
        <span>
          MACD <span className="text-ink">{f(r.values.macd, small)}</span> / <span className="text-ink">{f(r.values.signal, small)}</span>
        </span>
      )}
      {r.values.atr != null && (
        <span>
          ATR <span className="text-ink">{f(r.values.atr, small)}</span>
        </span>
      )}
    </div>
  );
}
