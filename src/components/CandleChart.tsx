// The candle chart as a component: loads the candles of one market, keeps the
// newest one live, and hands everything to the canvas engine (trading/
// chartEngine.ts). While the page or the window is hidden it closes its line
// to the exchange and gives the canvas back; shown again, it reads what it missed.

import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { Button, Spinner, signedPct } from "../design";
import { SERIES } from "../design/tokens";
import { useTheme } from "../design/theme";
import { fmtNumber } from "../lib/intl";
import { BarSeries, type Bar } from "../trading/bars";
import { ChartEngine, LINES, type IndicatorId, type PlanField, type PlanLines, type Readout } from "../trading/chartEngine";
import { priceDigits, shortNumber } from "../trading/chartView";
import { loadDrawings, saveDrawings, type Tool } from "../trading/drawings";
import { PAGE_BARS, SOURCE_NAME, TF_MS, baseOf, fetchBars, marketKey, marketLabel, streamBars, type MarketRef, type StreamState, type Timeframe } from "../trading/feeds";
import type { PatternMark } from "../trading/patterns";
import { quotedDigits } from "../trading/planState";

export interface CandleChartProps {
  market: MarketRef;
  tf: Timeframe;
  indicators: readonly IndicatorId[];
  tool: Tool;
  onToolDone: () => void;
  plan: PlanLines | null;
  onPlan: (field: PlanField, price: number) => void;
  patterns: PatternMark[];
  /** The newest price, the recent average candle height and the decimals the market quotes, at most once a second. */
  onLast: (last: { price: number; range: number; digits: number }) => void;
  /** Lets the page clear the drawings. */
  drawingsRev: number;
}

const HL_KEEP_MS = 1000;

/** The average height of the last 14 candles: how far the price usually moves in one. */
function recentRange(s: BarSeries): number {
  const k = Math.min(14, s.n);
  let sum = 0;
  for (let i = s.n - k; i < s.n; i++) sum += s.h[i] - s.l[i];
  return k > 0 ? sum / k : 0;
}

export function CandleChart({ market, tf, indicators, tool, onToolDone, plan, onPlan, patterns, onLast, drawingsRev }: CandleChartProps) {
  const theme = useTheme();
  const box = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const engine = useRef<ChartEngine | null>(null);
  const [series] = useState(() => new BarSeries());
  const [read, setRead] = useState<{ bar: Bar; prev: number | null; r: Readout } | null>(null);
  const [stream, setStream] = useState<StreamState>("connecting");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [attempt, setAttempt] = useState(0);
  const key = marketKey(market);
  const loaded = useRef("");
  const older = useRef<{ busy: boolean; end: boolean }>({ busy: false, end: false });

  // The engine calls these long after the render that made them.
  const now = { onToolDone, onPlan, onLast, key, market, tf, theme, indicators, tool, plan, patterns };
  const live = useRef(now);
  live.current = now;

  const needOlder = useCallback(() => {
    const o = older.current;
    if (o.busy || o.end || series.n === 0) return;
    o.busy = true;
    const at = loaded.current;
    const { market: m, tf: f } = live.current;
    fetchBars(m, f, series.t[0])
      .then((rows) => {
        if (loaded.current !== at) return;
        const got = series.prepend(rows);
        if (got === 0) o.end = true;
        else engine.current?.shifted({ front: got });
      })
      // Scrolling on asks again, but not in a tight loop.
      .catch(() => new Promise((r) => setTimeout(r, 5000)))
      .finally(() => {
        if (loaded.current === at) o.busy = false;
      });
  }, [series]);

  // The canvas: made when shown, given back when hidden.
  useLayoutEffect(() => {
    const el = canvas.current;
    const host = box.current;
    if (!el || !host) return;
    const e = new ChartEngine(el, series, {
      readout: (r) => setRead(r ? { bar: series.at(r.i), prev: r.i > 0 ? series.c[r.i - 1] : null, r } : null),
      needOlder,
      drawings: (list) => saveDrawings(live.current.key, list),
      toolDone: () => live.current.onToolDone(),
      plan: (f, p) => live.current.onPlan(f, p),
    });
    engine.current = e;
    // Whoever makes the engine sets it up completely; the effects below only pass on changes.
    const l = live.current;
    e.setTheme(l.theme);
    e.setIndicators(l.indicators);
    e.setTool(l.tool);
    e.setPlan(l.plan);
    e.setPatterns(l.patterns);
    e.setDrawings(loadDrawings(l.key));
    e.reset(TF_MS[l.tf]);
    const fit = () => e.resize(host.clientWidth, host.clientHeight, Math.min(2, window.devicePixelRatio || 1));
    const ro = new ResizeObserver(fit);
    ro.observe(host);
    fit();
    return () => {
      ro.disconnect();
      e.destroy();
      engine.current = null;
    };
  }, [series, needOlder]);

  useLayoutEffect(() => engine.current?.setTheme(theme), [theme]);
  useLayoutEffect(() => engine.current?.setIndicators(indicators), [indicators]);
  useLayoutEffect(() => engine.current?.setTool(tool), [tool]);
  useLayoutEffect(() => engine.current?.setPlan(plan), [plan]);
  useLayoutEffect(() => engine.current?.setPatterns(patterns), [patterns]);
  useLayoutEffect(() => engine.current?.setDrawings(loadDrawings(key)), [key, drawingsRev]);

  // The candles: a read, then the exchange's own pushes.
  useEffect(() => {
    const id = `${key}|${tf}`;
    let stop: (() => void) | null = null;
    let ctrl = new AbortController();
    let told = 0;

    const tell = (force = false) => {
      const now = performance.now();
      if (series.n === 0 || (!force && now - told < HL_KEEP_MS)) return;
      told = now;
      live.current.onLast({ price: series.c[series.n - 1], range: recentRange(series), digits: quotedDigits(series.c.subarray(Math.max(0, series.n - 30), series.n)) });
    };

    const load = async () => {
      const fresh = loaded.current !== id || series.n === 0 || Date.now() - series.t[series.n - 1] > (PAGE_BARS - 10) * TF_MS[tf];
      if (fresh) {
        loaded.current = id;
        older.current = { busy: false, end: false };
        series.clear();
        setLoading(true);
        engine.current?.reset(TF_MS[tf]);
      }
      const rows = await fetchBars(market, tf, null, ctrl.signal);
      if (ctrl.signal.aborted) return;
      const before = series.n;
      const dropped = series.merge(rows);
      if (series.n === 0) throw new Error("The exchange has no candles for this market.");
      if (fresh) engine.current?.reset(TF_MS[tf]);
      else engine.current?.shifted({ front: -dropped, appended: series.n > before });
      setError(null);
      setLoading(false);
      tell(true);
    };

    const start = () => {
      ctrl = new AbortController();
      const run = () =>
        load().catch((e: unknown) => {
          if (ctrl.signal.aborted) return;
          setLoading(false);
          if (series.n === 0) setError(e instanceof TypeError ? "The exchange cannot be reached. Check your connection." : e instanceof Error ? e.message : String(e));
        });
      void run().then(() => {
        if (ctrl.signal.aborted || series.n === 0) return;
        stop = streamBars(market, tf, {
          state: setStream,
          gap: () => void run(),
          bar: (b) => {
            const { change, shifted } = series.push(b);
            if (change === "none") return;
            engine.current?.shifted({ front: -shifted, appended: change === "append" });
            tell(change === "append");
          },
        });
      });
    };
    const end = () => {
      ctrl.abort();
      stop?.();
      stop = null;
    };
    const onVisible = () => {
      end();
      if (document.visibilityState !== "hidden") start();
    };
    if (document.visibilityState !== "hidden") start();
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      end();
      document.removeEventListener("visibilitychange", onVisible);
    };
    // `market` is described by `key`.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, tf, series, attempt]);

  return (
    <div className="flex h-full min-h-0 flex-col">
      <ReadoutLine read={read} theme={theme} base={baseOf(market)} stream={stream} />
      <div ref={box} className="relative min-h-0 flex-1 overflow-hidden">
        <canvas
          ref={canvas}
          tabIndex={0}
          role="img"
          aria-label={`Candle chart of ${marketLabel(market)}, ${tf} candles from ${SOURCE_NAME[market.source]}. Arrow keys move from candle to candle, plus and minus zoom.`}
          className="absolute inset-0 h-full w-full select-none rounded-control !-outline-offset-2"
          style={{ touchAction: "pan-y" }}
        />
        {loading && !error && (
          <div className="pointer-events-none absolute inset-0 flex items-center justify-center">
            <Spinner />
          </div>
        )}
        {error && (
          <div role="alert" className="absolute inset-0 flex flex-col items-center justify-center gap-3 px-6 text-center">
            <p className="text-[15px] text-muted">{error}</p>
            <Button
              variant="secondary"
              size="sm"
              onClick={() => {
                setError(null);
                setAttempt((n) => n + 1);
              }}
            >
              Try again
            </Button>
          </div>
        )}
      </div>
    </div>
  );
}

/** The numbers of the candle under the pointer, or of the newest one. */
function ReadoutLine({ read, theme, base, stream }: { read: { bar: Bar; prev: number | null; r: Readout } | null; theme: "light" | "dark"; base: string; stream: StreamState }) {
  if (!read) return <div className="h-11 shrink-0 sm:h-6" />;
  const { bar, prev, r } = read;
  const d = priceDigits(bar.c);
  const f = (x: number | undefined, k = d) => (x == null || !Number.isFinite(x) ? "n/a" : fmtNumber(x, "en-US", { minimumFractionDigits: k, maximumFractionDigits: k }));
  const chg = prev ? (bar.c / prev - 1) * 100 : null;
  const small = Math.min(d + 1, 8);
  return (
    <div className="tabular flex h-11 shrink-0 flex-wrap content-start gap-x-3 gap-y-0.5 overflow-hidden px-1 text-[12px] leading-5 text-muted sm:h-6">
      <span title={stream === "live" ? "Prices arrive as they happen" : "The line to the exchange is being opened again"} className="inline-flex items-center gap-1.5">
        <span aria-hidden className={`h-1.5 w-1.5 rounded-full ${stream === "live" ? "bg-up" : "bg-warn"}`} />
        {stream === "live" ? "Live" : "Connecting"}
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
          {l.label} <span className="text-ink">{f(r.values[l.id])}</span>
        </span>
      ))}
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
