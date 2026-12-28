import { Suspense, lazy, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { BellPlus, ChevronDown, Columns2, Grid2x2, Square, Star, Target } from "lucide-react";
import { Button, Card, ConfirmSheet, price } from "../design";
import { More } from "../pagekit";
import { AlarmSheet } from "../components/AlarmSheet";
import { CandleChart } from "../components/CandleChart";
import { CHART_KEY, ChartToolbar, TimeframeChips, keysBlocked, shownIndicators, timeframesFor, toolsFor, useChartPrefs } from "../components/ChartToolbar";
import { EventLine } from "../components/EventLine";
import { FundingLine } from "../components/FundingLine";
import { ChartWords, FirstSteps } from "../components/FirstSteps";
import { Filings, useFilings } from "../components/Filings";
import { ResultsLine } from "../components/NextResults";
import { HonestNote } from "../components/HonestNote";
import { MarketPicker } from "../components/MarketPicker";
import { OrderBook } from "../components/OrderBook";
import { PositionCalc } from "../components/PositionCalc";
import { SidePane } from "../components/SidePane";
import { WatchStrip } from "../components/WatchStrip";
import { useAlarms } from "../trading/alarmStore";
import { isPrice } from "../trading/alarms";
import type { IndicatorId, PlanField } from "../trading/chartEngine";
import { eventMarks, type EventMark } from "../trading/events";
import { feeNoteFor, presetFor } from "../trading/costs";
import { saveDrawings, type Tool } from "../trading/drawings";
import { SOURCE_NAME, SOURCE_URL, baseOf, marketKey, marketLabel, parseMarketKey, type MarketRef } from "../trading/feeds";
import { ONE_EXCHANGE } from "../trading/stocks";
import { useDayLevels } from "../trading/levels";
import { formulaLines, loadFormulas, saveFormulas, type OwnFormula } from "../trading/formulaStore";
import { companyOf, filingMarks, mergeMarks } from "../trading/filings";
import { PATTERN_NOTE, alive, drawnPatterns, patternTitle, shownPatterns, stateWord, statsText, type PatternMark } from "../trading/patterns";
import { dragDraft, draftLines, firstDraft, type LastPrice, type PlanDraft } from "../trading/planState";
import { COUNTS, changePane, loadSplit, saveSplit, type Pane, type Split } from "../trading/split";
import { MAX_WATCH, loadWatch, saveWatch, toggleWatch } from "../trading/watchlist";
import { liveMode } from "../live";
import type { Side } from "../types";
import { useAdvanced } from "../uiMode";

const NONE: PatternMark[] = [];
const NO_MARKS: readonly EventMark[] = [];
const COUNT_ICON = { 1: Square, 2: Columns2, 4: Grid2x2 };
const FULL = "h-[clamp(340px,62vh,760px)]";
const HALF = "h-[clamp(270px,36vh,460px)]";
// Loaded with the first plan; most visits only look at the chart.
const PlanOrder = lazy(() => import("../components/PlanOrder"));
const ChartOrder = lazy(() => import("../components/ChartOrder"));
const OwnHere = lazy(() => import("../components/OwnHere"));
// Loaded when somebody switches the headlines on.
const MarketNews = lazy(() => import("../components/MarketNews"));
// Loaded when somebody writes an indicator.
const FormulaSheet = lazy(() => import("../components/FormulaSheet"));
const MarketHours = lazy(() => import("../components/MarketHours"));

export function Chart() {
  const advanced = useAdvanced();
  const [prefs, save] = useChartPrefs(CHART_KEY);
  const market = useMemo<MarketRef>(() => parseMarketKey(prefs.market) ?? { source: "binance", symbol: "BTCUSDT" }, [prefs.market]);
  const [tool, setTool] = useState<Tool>("cursor");
  /** Whose market is being chosen: the chart's, one more for the list, or that of a chart beside it. */
  const [picking, setPicking] = useState<"chart" | "list" | number | null>(null);
  const [split, setSplit] = useState(loadSplit);
  const [watch, setWatch] = useState(loadWatch);
  const [draft, setDraft] = useState<PlanDraft | null>(null);
  const [qty, setQty] = useState<number | null>(null);
  /** The order window beside the chart. */
  const [order, setOrder] = useState<Side | null>(null);
  /** What the last search found and where; `list` is null when it could not run. */
  const [found, setFound] = useState<{ on: string; list: PatternMark[] | null } | null>(null);
  const [rev, setRev] = useState(0);
  const [clearing, setClearing] = useState(false);
  const [formulas, setFormulas] = useState(loadFormulas);
  const [writing, setWriting] = useState(false);
  const [alarm, setAlarm] = useState<LastPrice | null>(null);
  const last = useRef<LastPrice | null>(null);
  const chart = useRef<HTMLDivElement>(null);

  const pick = useCallback((m: MarketRef) => save({ market: marketKey(m), picked: null }), [save]);

  const changeWatch = useCallback((list: string[]) => {
    setWatch(list);
    saveWatch(list);
  }, []);
  const watched = watch.includes(prefs.market);
  const watchFull = !watched && watch.length >= MAX_WATCH;
  const star = useCallback(() => changeWatch(toggleWatch(watch, prefs.market)), [changeWatch, watch, prefs.market]);

  const changeSplit = useCallback((s: Split) => {
    setSplit(s);
    saveSplit(s);
  }, []);
  // One chart is what the simple view is for.
  const count = advanced ? split.count : 1;
  const chosen = (m: MarketRef) => {
    const k = marketKey(m);
    if (typeof picking === "number") changeSplit(changePane(split, picking, { market: k }));
    else if (picking === "list") !watch.includes(k) && changeWatch(toggleWatch(watch, k));
    else pick(m);
  };
  const pickingFor = typeof picking === "number" ? (parseMarketKey(split.panes[picking].market ?? "") ?? market) : market;

  // Prices of another market mean nothing here, whoever changed it.
  const [shownMarket, setShownMarket] = useState(prefs.market);
  if (shownMarket !== prefs.market) {
    setShownMarket(prefs.market);
    setDraft(null);
    setOrder(null);
  }
  useEffect(() => () => void (last.current = null), [prefs.market]);

  const startPlan = useCallback(() => {
    if (!last.current) return;
    setOrder(null);
    setDraft(firstDraft(last.current));
  }, []);
  const startOrder = useCallback((side: Side) => {
    if (liveMode() === "none") return;
    setDraft(null);
    setOrder(side);
  }, []);

  const startAlarm = useCallback(() => setAlarm(last.current), []);
  const { alarms } = useAlarms();
  const levels = useMemo(() => alarms.flatMap((a) => (a.on && isPrice(a) && a.market === prefs.market ? [a.rule.level] : [])), [alarms, prefs.market]);

  const here = `${prefs.market}|${prefs.tf}`;
  const onPatterns = useCallback((list: PatternMark[] | null) => setFound({ on: here, list }), [here]);
  const search = prefs.patterns && found?.on === here ? found : null;
  const patterns = useMemo(() => (search?.list ? shownPatterns(search.list, prefs.picked) : NONE), [search, prefs.picked]);
  const drawn = useMemo(() => drawnPatterns(patterns, prefs.picked), [patterns, prefs.picked]);
  const lines = useMemo(() => draftLines(draft), [draft]);
  const onPlan = useCallback((f: PlanField, p: number) => setDraft((d) => d && dragDraft(d, f, p, last.current?.digits)), []);

  const company = useMemo(() => companyOf(market), [market]);
  const reports = prefs.filings ? company : null;
  const filings = useFilings(reports);
  const filed = filings.answer?.state === "ok" ? filings.answer.list : null;
  const releases = prefs.events ? eventMarks() : NO_MARKS;
  const marks = useMemo(() => mergeMarks(releases, filed ? filingMarks(filed) : []), [releases, filed]);

  // A daily candle shows yesterday by itself.
  const wantLevels = prefs.levels && prefs.tf !== "1d";
  const dayLevels = useDayLevels(market, wantLevels || (prefs.levels && count > 1));

  const tfs = timeframesFor(advanced);
  const tools = toolsFor(advanced);
  // The simple view has no switch for it.
  const showBook = advanced && prefs.book;
  const on = useMemo(() => shownIndicators(prefs.on, advanced), [prefs.on, advanced]);
  const own = useMemo(() => (advanced ? formulaLines(formulas) : []), [formulas, advanced]);
  const changeFormulas = (list: OwnFormula[]) => {
    setFormulas(list);
    saveFormulas(list);
  };
  const toggle = (id: IndicatorId) => save((old) => ({ on: old.on.includes(id) ? old.on.filter((x) => x !== id) : [...old.on, id] }));

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (keysBlocked(e)) return;
      const k = e.key.toUpperCase();
      const n = Number(e.key);
      const t = tools.find((x) => x.key === k);
      if (t) setTool(t.id);
      else if (n >= 1 && n <= tfs.length) save({ tf: tfs[n - 1], picked: null });
      else if (k === "S") setPicking("chart");
      else if (k === "P") startPlan();
      else if (k === "A") startAlarm();
      else if (k === "W") star();
      // They only open the order window. Sending needs its check and its button.
      else if (k === "B") startOrder("buy");
      else if (k === "X") startOrder("sell");
      else if (k === "ESCAPE") setTool("cursor");
      else return;
      e.preventDefault();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [tools, tfs, save, startPlan, startAlarm, star, startOrder]);

  return (
    <div className="mx-auto w-full max-w-[1500px] space-y-4 pb-8">
      <WatchStrip list={watch} value={prefs.market} onPick={pick} onList={changeWatch} onAdd={() => setPicking("list")} />
      <header className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <h1 className="sr-only">Chart</h1>
        <button type="button" onClick={() => setPicking("chart")} title="Choose a market (S)" className="flex min-w-0 items-center gap-1.5 rounded-control text-left text-[22px] font-bold tracking-tight text-ink hover:text-accent">
          <span className="truncate">{marketLabel(market)}</span>
          <ChevronDown size={18} aria-hidden className="shrink-0 text-muted" />
        </button>
        <button
          type="button"
          aria-pressed={watched}
          aria-label={watched ? "Remove from my markets" : "Add to my markets"}
          title={watchFull ? `My markets holds ${MAX_WATCH}. Remove one first.` : `${watched ? "Remove from" : "Add to"} my markets (W)`}
          disabled={watchFull}
          onClick={star}
          className={`-ml-2 hidden h-9 w-9 shrink-0 items-center justify-center rounded-control hover:bg-surface-2 disabled:opacity-40 sm:inline-flex ${watched ? "text-accent" : "text-muted hover:text-ink"}`}
        >
          <Star size={18} aria-hidden fill={watched ? "currentColor" : "none"} />
        </button>
        <TimeframeChips advanced={advanced} value={prefs.tf} onChange={(tf) => save({ tf, picked: null })} />
        <div className="ml-auto flex flex-wrap justify-end gap-2">
          {advanced && (
            <div role="group" aria-label="Number of charts" className="flex gap-0.5">
              {COUNTS.map((c) => {
                const Icon = COUNT_ICON[c];
                const name = c === 1 ? "One chart" : `${c} charts at once`;
                return (
                  <button key={c} type="button" aria-pressed={c === count} aria-label={name} title={name} onClick={() => changeSplit({ ...split, count: c })} className={`inline-flex h-9 w-9 items-center justify-center rounded-control ${c === count ? "bg-surface-2 text-ink" : "text-muted hover:bg-surface-2 hover:text-ink"}`}>
                    <Icon size={17} aria-hidden />
                  </button>
                );
              })}
            </div>
          )}
          <Button variant="secondary" size="sm" icon={BellPlus} onClick={startAlarm} title="Tells you when the price gets there (A)">
            Alert
          </Button>
          <Button variant="secondary" size="sm" icon={Target} onClick={startPlan} title="Puts entry, stop and target on the chart (P)">
            {draft ? "Reset plan" : "Plan a trade"}
          </Button>
          {liveMode() !== "none" && (
            <>
              <Button size="sm" onClick={() => startOrder("buy")} title="Opens the order window (B)">
                Buy
              </Button>
              <Button variant="secondary" size="sm" onClick={() => startOrder("sell")} title="Opens the order window (X)">
                Sell
              </Button>
            </>
          )}
        </div>
      </header>

      <div className={`grid gap-4 ${draft || order ? "xl:grid-cols-[minmax(0,1fr)_360px]" : showBook ? "lg:grid-cols-[minmax(0,1fr)_300px]" : ""}`}>
        <div className="min-w-0 space-y-3">
          {prefs.events && <EventLine />}
          {company && <ResultsLine company={company} />}
          <div ref={chart} className="scroll-mt-4">
          <Card padded={false} label="Chart" className="p-2 sm:p-3">
            <ChartToolbar
              advanced={advanced}
              tool={tool}
              onTool={setTool}
              on={on}
              onToggle={toggle}
              lengths={prefs.lengths}
              onLengths={(lengths) => save({ lengths })}
              onClear={() => setClearing(true)}
              extras={[
                ...(advanced
                  ? [
                      ...formulas.map((x) => ({ label: x.name, help: x.text, on: x.on, onToggle: () => changeFormulas(formulas.map((y) => (y.id === x.id ? { ...y, on: !y.on } : y))) })),
                      { label: "Your own", help: "Write an indicator of your own as a short formula, like sma(close, 20).", on: false, onToggle: () => setWriting(true) },
                    ]
                  : []),
                { label: "Events", help: "Marks when inflation, jobs, growth and interest rate decisions come out, up to 4h candles.", on: prefs.events, onToggle: () => save((old) => ({ events: !old.events })) },
                { label: "Day levels", help: "Lines at yesterday's high, low and close, this week's open and last week's high and low. Many people watch these prices.", on: prefs.levels, onToggle: () => save((old) => ({ levels: !old.levels })) },
                {
                  label: "Patterns",
                  help: "Looks for shapes like double bottoms and triangles each time a candle closes. A drawing aid, not a signal.",
                  on: prefs.patterns,
                  onToggle: () => save((old) => ({ patterns: !old.patterns, picked: null })),
                },
                { label: "Funding", help: "What holding the perpetual future of this market costs a day, and how much money is in it. Only perpetual futures have this; coins and shares you own do not.", on: prefs.funding, onToggle: () => save((old) => ({ funding: !old.funding })) },
                ...(company
                  ? [{ label: "Reports", help: "What the company behind this market filed with the US stock market authority: a list below, marks up to 4h candles.", on: prefs.filings, onToggle: () => save((old) => ({ filings: !old.filings })) }]
                  : []),
                {
                  label: "News",
                  help: "Headlines about this market from thousands of sites, a list below. Loads about 6 MB for the last hour, then 1.5 MB every quarter of an hour while this page is open.",
                  on: prefs.news,
                  onToggle: () => save((old) => ({ news: !old.news })),
                },
                { label: "Busy hours", help: "At which hours and on which days this market usually moves, from its last 12 weeks. For planning your day, not a forecast.", on: prefs.hours, onToggle: () => save((old) => ({ hours: !old.hours })) },
                ...(advanced
                  ? [{ label: "Order book", help: "Who wants to buy and sell at which price right now, live from the exchange, and what an order would cost.", on: prefs.book, onToggle: () => save((old) => ({ book: !old.book })) }]
                  : []),
              ]}
            />
            <div className={count > 1 ? "grid gap-3 lg:grid-cols-2" : ""}>
              <div className={`flex min-w-0 flex-col ${count === 4 ? HALF : FULL}`}>
                {count > 1 && (
                  <div className="flex h-9 shrink-0 items-center justify-between px-1 text-[15px] font-semibold text-ink">
                    <span className="truncate">{marketLabel(market)}</span>
                    <span className="text-[13px] text-muted">{prefs.tf}</span>
                  </div>
                )}
                <div className="min-h-0 flex-1">
                  <CandleChart
                    market={market}
                    tf={prefs.tf}
                    indicators={on}
                    lengths={prefs.lengths}
                    tool={tool}
                    onToolDone={() => setTool("cursor")}
                    plan={lines}
                    onPlan={onPlan}
                    alerts={levels}
                    events={marks}
                    levels={dayLevels?.list ?? undefined}
                    formulas={own}
                    patterns={drawn}
                    onPatterns={prefs.patterns ? onPatterns : undefined}
                    onLast={(l) => {
                      last.current = l;
                    }}
                    drawingsRev={rev}
                  />
                </div>
              </div>
              {split.panes.slice(0, count - 1).map((p: Pane, i) => (
                <div key={i} className={`flex min-w-0 flex-col ${count === 4 ? HALF : FULL}`}>
                  <SidePane
                    pane={p}
                    main={prefs.market}
                    mainLevels={dayLevels}
                    wantLevels={prefs.levels}
                    lengths={prefs.lengths}
                    indicators={on}
                    tool={tool}
                    onToolDone={() => setTool("cursor")}
                    plan={lines}
                    onPlan={onPlan}
                    formulas={own}
                    events={(p.market ?? prefs.market) === prefs.market ? marks : releases}
                    drawingsRev={rev}
                    onChange={(c) => changeSplit(changePane(split, i, c))}
                    onChoose={() => setPicking(i)}
                  />
                </div>
              ))}
            </div>
          </Card>
          </div>
          {liveMode() !== "none" && (
            <Suspense fallback={null}>
              <OwnHere key={prefs.market} market={market} last={last} />
            </Suspense>
          )}
          {prefs.funding && <FundingLine market={market} />}
          {wantLevels && (
            <p role="status" className="tabular px-1 text-[13px] leading-relaxed text-muted">
              {!dayLevels ? "Reading the day levels." : !dayLevels.list ? "The day levels could not be read. Trying again in a minute." : dayLevels.list.length === 0 ? "This market is too young for day levels." : <>{dayLevels.list.map((l) => `${l.label} ${price(l.p)}`).join(", ")}. Days end at 00:00 UTC. A line appears when its price is in view.</>}
            </p>
          )}
          {prefs.levels && !wantLevels && <p className="px-1 text-[13px] leading-relaxed text-muted">Day levels are drawn on candles shorter than a day.</p>}
          <p className="px-1 text-[12px] leading-relaxed text-faint">
            Prices:{" "}
            <a href={SOURCE_URL[market.source]} target="_blank" rel="noreferrer noopener" className="underline hover:text-ink">
              {SOURCE_NAME[market.source]}
            </a>
            {market.source === "alpaca" ? `. ${ONE_EXCHANGE}` : ", read straight from the exchange to this device, for your personal use."} Times are your local time. Drag to move, wheel or two fingers to zoom.
          </p>
        </div>

        {(draft || order || showBook) && (
          <div className="min-w-0 space-y-4">
            {order && (
              <Suspense fallback={null}>
                <ChartOrder market={market} side={order} last={last} onClose={() => setOrder(null)} />
              </Suspense>
            )}
            {draft && (
              <>
                <PositionCalc key={market.source} draft={draft} onChange={setDraft} base={baseOf(market)} venue={presetFor(market.source)} feeNote={feeNoteFor(market)} onQty={setQty} action={{ label: "Remove", run: () => setDraft(null) }} />
                <Suspense fallback={null}>
                  <PlanOrder key={prefs.market} market={market} draft={draft} qty={qty} last={last} />
                </Suspense>
              </>
            )}
            {showBook && <OrderBook market={market} step={prefs.bookStep} size={prefs.bookSize} onStep={(bookStep) => save({ bookStep })} onSize={(bookSize) => save({ bookSize })} />}
          </div>
        )}
      </div>

      {prefs.patterns && (
        <Card title="Chart patterns">
          <p className="text-[14px] leading-relaxed text-ink">{PATTERN_NOTE}</p>
          <p role="status" className="mt-1 text-[13px] leading-relaxed text-muted">
            {!search
              ? "Looking through the closed candles."
              : !search.list
                ? "The search could not run. It tries again with the next candle."
                : patterns.length === 0
                  ? "No pattern right now. It looks again when the next candle closes."
                  : patterns.some(alive)
                    ? "Searched again after each closed candle. The chart draws the three newest that are still alive. Pick one to see it alone, pick it again to go back."
                    : "Searched again after each closed candle. These are over, so the chart leaves them out. Pick one to see it."}
          </p>
          {patterns.length > 0 && (
            <ul className="mt-2 text-[13px] leading-snug text-muted">
              {patterns.map((p) => (
                <li key={p.id}>
                  <button
                    type="button"
                    aria-pressed={p.id === prefs.picked}
                    onClick={() => {
                      save({ picked: p.id === prefs.picked ? null : p.id });
                      chart.current?.scrollIntoView({ block: "start" });
                    }}
                    className={`w-full rounded-control px-2 py-2 text-left hover:bg-surface-2 ${p.id === prefs.picked ? "bg-surface-2" : ""}`}
                  >
                    <span className="font-semibold text-ink">{patternTitle(p)}</span>, {stateWord(p)}
                    <span className="block">{statsText(p.stats)}</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </Card>
      )}
      {prefs.hours && (
        <Suspense fallback={null}>
          <MarketHours key={prefs.market} market={market} />
        </Suspense>
      )}
      {prefs.news && (
        <Suspense fallback={null}>
          <MarketNews market={market} />
        </Suspense>
      )}
      {reports && <Filings key={reports.cik} company={reports} state={filings} />}
      <FirstSteps />
      <ChartWords />
      <HonestNote />
      {advanced && (
        <Card>
          <More title="Keyboard">
            <p className="text-[14px] leading-relaxed text-muted">
              {tfs.map((t, i) => `${i + 1} ${t}`).join(", ")}. {tools.map((t) => `${t.key} ${t.label.toLowerCase()}`).join(", ")}. S choose a market, P plan a trade, A set an alert, W add to or remove from my markets{liveMode() !== "none" ? ", B and X open the order window to buy or sell" : ""}, Escape stop drawing. With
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
      {writing && (
        <Suspense fallback={null}>
          <FormulaSheet list={formulas} onChange={changeFormulas} onClose={() => setWriting(false)} />
        </Suspense>
      )}
      <AlarmSheet market={market} tf={prefs.tf} last={alarm} current={() => last.current?.price} onClose={() => setAlarm(null)} />
      <MarketPicker open={picking !== null} onClose={() => setPicking(null)} value={pickingFor} onPick={chosen} />
    </div>
  );
}
