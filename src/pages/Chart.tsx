import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { BellPlus, ChevronDown, FileUp, Target } from "lucide-react";
import { Button, Card, ConfirmSheet } from "../design";
import { More } from "../pagekit";
import { AlarmSheet } from "../components/AlarmSheet";
import { CandleChart } from "../components/CandleChart";
import { CHART_KEY, ChartToolbar, TimeframeChips, keysBlocked, shownIndicators, timeframesFor, toolsFor, useChartPrefs } from "../components/ChartToolbar";
import { HonestNote } from "../components/HonestNote";
import { MarketPicker } from "../components/MarketPicker";
import { PositionCalc } from "../components/PositionCalc";
import { useAlarms } from "../trading/alarmStore";
import { isPrice } from "../trading/alarms";
import type { IndicatorId, PlanField } from "../trading/chartEngine";
import { feeNoteFor, presetFor } from "../trading/costs";
import { saveDrawings, type Tool } from "../trading/drawings";
import { SOURCE_NAME, SOURCE_URL, baseOf, marketKey, marketLabel, parseMarketKey, type MarketRef } from "../trading/feeds";
import { drawnPatterns, parsePatterns, shownPatterns, stateWord, statsText, type PatternMark } from "../trading/patterns";
import { dragDraft, draftLines, firstDraft, type LastPrice, type PlanDraft } from "../trading/planState";
import { useAdvanced } from "../uiMode";

const MAX_PATTERN_FILE = 1_000_000;

export function Chart() {
  const advanced = useAdvanced();
  const [prefs, save] = useChartPrefs(CHART_KEY);
  const market = useMemo<MarketRef>(() => parseMarketKey(prefs.market) ?? { source: "binance", symbol: "BTCUSDT" }, [prefs.market]);
  const [tool, setTool] = useState<Tool>("cursor");
  const [picking, setPicking] = useState(false);
  const [draft, setDraft] = useState<PlanDraft | null>(null);
  const [patterns, setPatterns] = useState<PatternMark[]>([]);
  const [pickedPattern, setPickedPattern] = useState<string | null>(null);
  const [patternNote, setPatternNote] = useState<string | null>(null);
  const [rev, setRev] = useState(0);
  const [clearing, setClearing] = useState(false);
  const [alarm, setAlarm] = useState<LastPrice | null>(null);
  const last = useRef<LastPrice | null>(null);
  const file = useRef<HTMLInputElement>(null);
  const chart = useRef<HTMLDivElement>(null);

  const pick = useCallback((m: MarketRef) => save({ market: marketKey(m) }), [save]);

  // Prices of another market mean nothing here, whoever changed it.
  const [shownMarket, setShownMarket] = useState(prefs.market);
  if (shownMarket !== prefs.market) {
    setShownMarket(prefs.market);
    setDraft(null);
    setPatterns([]);
    setPatternNote(null);
  }
  useEffect(() => () => void (last.current = null), [prefs.market]);

  const startPlan = useCallback(() => {
    if (last.current) setDraft(firstDraft(last.current));
  }, []);

  const startAlarm = useCallback(() => setAlarm(last.current), []);
  const { alarms } = useAlarms();
  const levels = useMemo(() => alarms.flatMap((a) => (a.on && isPrice(a) && a.market === prefs.market ? [a.rule.level] : [])), [alarms, prefs.market]);

  const drawn = useMemo(() => drawnPatterns(patterns, pickedPattern), [patterns, pickedPattern]);
  const lines = useMemo(() => draftLines(draft), [draft]);
  const onPlan = useCallback((f: PlanField, p: number) => setDraft((d) => d && dragDraft(d, f, p, last.current?.digits)), []);

  const tfs = timeframesFor(advanced);
  const tools = toolsFor(advanced);
  const on = useMemo(() => shownIndicators(prefs.on, advanced), [prefs.on, advanced]);
  const toggle = (id: IndicatorId) => save((old) => ({ on: old.on.includes(id) ? old.on.filter((x) => x !== id) : [...old.on, id] }));

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (keysBlocked(e)) return;
      const k = e.key.toUpperCase();
      const n = Number(e.key);
      const t = tools.find((x) => x.key === k);
      if (t) setTool(t.id);
      else if (n >= 1 && n <= tfs.length) save({ tf: tfs[n - 1] });
      else if (k === "S") setPicking(true);
      else if (k === "P") startPlan();
      else if (k === "A") startAlarm();
      else if (k === "ESCAPE") setTool("cursor");
      else return;
      e.preventDefault();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [tools, tfs, save, startPlan, startAlarm]);

  const readPatterns = async (f: File | undefined) => {
    if (!f) return;
    try {
      if (f.size > MAX_PATTERN_FILE) throw new Error();
      const got = shownPatterns(parsePatterns(JSON.parse(await f.text())));
      setPatterns(got);
      setPickedPattern(null);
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
        <TimeframeChips advanced={advanced} value={prefs.tf} onChange={(tf) => save({ tf })} />
        <div className="ml-auto flex gap-2">
          <Button variant="secondary" size="sm" icon={BellPlus} onClick={startAlarm} title="Tells you when the price gets there (A)">
            Alert
          </Button>
          <Button variant={draft ? "secondary" : "primary"} size="sm" icon={Target} onClick={startPlan} title="Puts entry, stop and target on the chart (P)">
            {draft ? "Reset plan" : "Plan a trade"}
          </Button>
        </div>
      </header>

      <div className={`grid gap-4 ${draft ? "xl:grid-cols-[minmax(0,1fr)_360px]" : ""}`}>
        <div className="min-w-0 space-y-3">
          <div ref={chart} className="scroll-mt-4">
          <Card padded={false} label="Chart" className="p-2 sm:p-3">
            <ChartToolbar advanced={advanced} tool={tool} onTool={setTool} on={on} onToggle={toggle} onClear={() => setClearing(true)} />
            <div className="h-[clamp(340px,62vh,760px)]">
              <CandleChart
                market={market}
                tf={prefs.tf}
                indicators={on}
                tool={tool}
                onToolDone={() => setTool("cursor")}
                plan={lines}
                onPlan={onPlan}
                alerts={levels}
                patterns={drawn}
                onLast={(l) => {
                  last.current = l;
                }}
                drawingsRev={rev}
              />
            </div>
          </Card>
          </div>
          <p className="px-1 text-[12px] leading-relaxed text-faint">
            Prices:{" "}
            <a href={SOURCE_URL[market.source]} target="_blank" rel="noreferrer noopener" className="underline hover:text-ink">
              {SOURCE_NAME[market.source]}
            </a>
            , read straight from the exchange to this device, for your personal use. Times are your local time. Drag to move, wheel or two fingers to zoom.
          </p>
        </div>

        {draft && (
          <div className="space-y-4">
            {/* The order window goes here, below the plan it takes its prices from. This page itself never orders. */}
            <PositionCalc key={market.source} draft={draft} onChange={setDraft} base={baseOf(market)} venue={presetFor(market.source)} feeNote={feeNoteFor(market)} action={{ label: "Remove", run: () => setDraft(null) }} />
          </div>
        )}
      </div>

      <HonestNote />
      {advanced && (
        <Card>
          <More title="Patterns from a file">
            <p className="text-[14px] leading-relaxed text-muted">Shows chart patterns found by Pythia&apos;s engine or lab, saved as a file: those still alive and the last five that ended. The chart draws them; it does not search for them.</p>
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
            {patterns.length > 0 && (
              <>
                <p className="mt-3 text-[14px] leading-relaxed text-ink">In our own tests no chart pattern made money after costs in a way that held up, also where a single average looks good. They are drawing aids, not signals.</p>
                <p className="mt-1 text-[13px] text-muted">The chart draws the three newest that are still alive. Pick one to see it alone, pick it again to go back.</p>
                <ul className="mt-2 text-[13px] leading-snug text-muted">
                  {patterns.map((p) => (
                    <li key={p.id}>
                      <button
                        type="button"
                        aria-pressed={p.id === pickedPattern}
                        onClick={() => {
                          setPickedPattern(p.id === pickedPattern ? null : p.id);
                          chart.current?.scrollIntoView({ block: "start" });
                        }}
                        className={`w-full rounded-control px-2 py-2 text-left hover:bg-surface-2 ${p.id === pickedPattern ? "bg-surface-2" : ""}`}
                      >
                        <span className="font-semibold text-ink">{p.name}</span>, {stateWord(p)}: {p.stats ? statsText(p.stats) : "not measured for this market and candle length."}
                      </button>
                    </li>
                  ))}
                </ul>
              </>
            )}
          </More>
          <More title="Keyboard">
            <p className="text-[14px] leading-relaxed text-muted">
              {tfs.map((t, i) => `${i + 1} ${t}`).join(", ")}. {tools.map((t) => `${t.key} ${t.label.toLowerCase()}`).join(", ")}. S choose a market, P plan a trade, A set an alert, Escape stop drawing. With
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
      <AlarmSheet market={market} tf={prefs.tf} last={alarm} current={() => last.current?.price} onClose={() => setAlarm(null)} />
      <MarketPicker open={picking} onClose={() => setPicking(false)} value={market} onPick={pick} />
    </div>
  );
}
