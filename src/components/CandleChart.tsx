// The candle chart as a component: loads the candles of one market, keeps the
// newest one live, and hands everything to the canvas engine (trading/
// chartEngine.ts). While the page or the window is hidden it closes its line
// to the exchange and gives the canvas back; shown again, it reads what it missed.

import { useCallback, useEffect, useRef, useState } from "react";
import { Button, Spinner } from "../design";
import { BarSeries } from "../trading/bars";
import type { ChartEngine } from "../trading/chartEngine";
import { PAGE_BARS, SOURCE_NAME, TF_MS, baseOf, fetchBars, marketKey, marketLabel, type MarketRef, type StreamState } from "../trading/feeds";
import { useBought } from "../trading/flow";
import { streamBars } from "../trading/line";
import { findPatterns } from "../trading/patternScan";
import { freshness, isWorld } from "../trading/world";
import type { PatternMark } from "../trading/patterns";
import type { ScriptError } from "../script/parse";
import { useScriptSpecs } from "../script/use";
import type { OwnScript } from "../script/store";
import { lastPrice, type LastPrice } from "../trading/planState";
import { ChartCanvas, type ChartView } from "./ChartCanvas";

export interface CandleChartProps extends Omit<ChartView, "scripts"> {
  market: MarketRef;
  patterns: PatternMark[];
  /** Scripts that draw on it, and what goes wrong with the first of them. */
  scripts?: readonly OwnScript[];
  onScript?: (error: ScriptError | null) => void;
  /** The newest price and what a plan needs around it, at most once a second. */
  onLast: (last: LastPrice) => void;
  /** The most candles kept, when fewer than usual will do. */
  cap?: number;
  /** Given, chart patterns are searched after each closed candle; null when the search could not run. */
  onPatterns?: (found: PatternMark[] | null) => void;
}

const HL_KEEP_MS = 1000;

export function CandleChart({ market, onLast, onPatterns, patterns, cap, scripts, onScript, ...view }: CandleChartProps) {
  const { tf } = view;
  const engine = useRef<ChartEngine | null>(null);
  const [series] = useState(() => new BarSeries(cap, true));
  const [stream, setStream] = useState<StreamState>("connecting");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [attempt, setAttempt] = useState(0);
  /** Market, candle length and open time of the newest candle: when it changes, the one before has closed. */
  const [newest, setNewest] = useState("");
  const key = marketKey(market);
  const loaded = useRef("");
  const specs = useScriptSpecs(scripts, marketLabel(market), market, onScript);
  const older = useRef<{ busy: boolean; end: boolean }>({ busy: false, end: false });

  const bought = useBought(market, tf, series, view.indicators.includes("flow"), () => engine.current?.invalidate());

  // Used long after the render that made them.
  const now = { onLast, market, tf };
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
      live.current.onLast(lastPrice(series));
    };

    const closed = () => setNewest(`${id}|${series.t[series.n - 1]}`);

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
      closed();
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
            const { change, shifted } = series.push(bought(b));
            if (change === "none") return;
            engine.current?.shifted({ front: -shifted, appended: change === "append" });
            tell(change === "append");
            if (change === "append") closed();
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

  useEffect(() => {
    if (!onPatterns || !newest.startsWith(`${key}|${tf}|`)) return;
    let gone = false;
    findPatterns(series, live.current.market, tf).then(
      (found) => !gone && onPatterns(found),
      () => !gone && onPatterns(null),
    );
    return () => {
      gone = true;
    };
  }, [newest, onPatterns, key, tf, series]);

  return (
    <ChartCanvas
      {...view}
      scripts={specs}
      series={series}
      engine={engine}
      drawingsKey={key}
      own={market}
      patterns={patterns}
      onNeedOlder={needOlder}
      base={baseOf(market)}
      label={`Candle chart of ${marketLabel(market)}, ${tf} candles from ${SOURCE_NAME[market.source]}.`}
      status={
        stream === "live" && isWorld(market.source)
          ? { ...freshness(market.source, tf), good: true }
          : stream === "live"
          ? { label: "Live", title: "Prices arrive as they happen", good: true }
          : { label: "Connecting", title: "The line to the exchange is being opened again", good: false }
      }
    >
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
    </ChartCanvas>
  );
}
