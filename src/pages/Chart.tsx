// The page people trade on: the chart, the order window beside it, and what is
// held and waiting under it. On a wide screen it fills the window and nothing
// scrolls but the lists; on a phone the same parts stand one below the other.

import { lower } from "../i18n/t";
import { Suspense, lazy, useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { ChevronDown, ChevronUp, Columns2, Grid2x2, Square } from "lucide-react";
import { Button, Card, ConfirmSheet, Tabs } from "../design";
import { accountFor, useChosenAccount } from "../account";
import { More } from "../pagekit";
import { AlarmSheet } from "../components/AlarmSheet";
import { CandleChart } from "../components/CandleChart";
import { CHART_KEY, ChartToolbar, TimeframeChips, keysBlocked, shownIndicators, timeframesFor, toolsFor, useChartPrefs } from "../components/ChartToolbar";
import { EventLine } from "../components/EventLine";
import { FundingLine } from "../components/FundingLine";
import { ChartWords, FirstSteps, stepsClosed } from "../components/FirstSteps";
import { Filings, useFilings } from "../components/Filings";
import { ResultsLine } from "../components/NextResults";
import { HandHistory, OpenOrders, Positions, useHandCounts } from "../components/HandTables";
import { HonestNote } from "../components/HonestNote";
import { MarketBar } from "../components/MarketBar";
import { MarketPicker } from "../components/MarketPicker";
import { Menu, MenuRow } from "../components/Menu";
import { OrderBook } from "../components/OrderBook";
import { OrderTicket, type SizerContext, type TicketHandle } from "../components/OrderTicket";
import { PositionCalc } from "../components/PositionCalc";
import { SidePane } from "../components/SidePane";
import { useAlarms } from "../trading/alarmStore";
import { isPrice } from "../trading/alarms";
import type { IndicatorId } from "../trading/chartEngine";
import { oneTarget, type PlanField, type PlanLines } from "../trading/planLines";
import { eventMarks, type EventMark } from "../trading/events";
import { feeNoteFor, presetFor } from "../trading/costs";
import { saveDrawings, type Tool } from "../trading/drawings";
import { SOURCE_NAME, SOURCE_URL, baseOf, marketKey, marketLabel, parseMarketKey, type MarketRef } from "../trading/feeds";
import { tradedAs } from "../trading/ownLines";
import { inDollars, priceIn } from "../trading/quote";
import { ONE_EXCHANGE } from "../trading/stocks";
import { isWorld } from "../trading/world";
import { chartFor, shareIdIn, useShareMarket } from "../trading/shareMarket";
import { useDayLevels } from "../trading/levels";
import { loadScripts, newest, saveScripts, switched } from "../script/store";
import { formulaLines, loadFormulas, saveFormulas, type OwnFormula } from "../trading/formulaStore";
import { companyOf, filingMarks, mergeMarks } from "../trading/filings";
import { PATTERN_NOTE, alive, drawnPatterns, patternTitle, shownPatterns, stateWord, statsText, type PatternMark } from "../trading/patterns";
import { dragDraft, draftLines, firstDraft, parseAmount, type LastPrice, type PlanDraft } from "../trading/planState";
import { COUNTS, changePane, loadSplit, saveSplit, type Pane, type Split } from "../trading/split";
import { formulasIn, loadViews, sameView, saveViews, viewOf, withView, type View } from "../trading/views";
import { loadWatch, saveWatch, toggleWatch } from "../trading/watchlist";
import { liveMode } from "../live";
import { getEngine } from "../engine";
import { useStorePick } from "../store";
import { marketIdFor, type TicketPrefill } from "../ticket";
import type { Side } from "../types";
import { useAdvanced } from "../uiMode";

const NONE: PatternMark[] = [];
const NO_MARKS: readonly EventMark[] = [];
const COUNT_ICON = { 1: Square, 2: Columns2, 4: Grid2x2 };
const FULL = "h-[clamp(320px,52vh,760px)]";
// Loaded when somebody asks how much to buy.
const SizerSheet = lazy(() => import("../components/SizerSheet"));
const OwnHere = lazy(() => import("../components/OwnHere"));
// Loaded when somebody switches the headlines on.
const MarketNews = lazy(() => import("../components/MarketNews"));
// Loaded when somebody writes an indicator.
const FormulaSheet = lazy(() => import("../components/FormulaSheet"));
const ViewsSheet = lazy(() => import("../components/ViewsSheet"));
const MarketHours = lazy(() => import("../components/MarketHours"));

type Panel = "held" | "waiting" | "done" | "patterns" | "news" | "reports" | "hours" | "market" | "help";
/** Short lists, and the help that is open for somebody new; the others are for reading and get more room. */
const TABLES: readonly Panel[] = ["held", "waiting", "done", "market", "help"];

/** From this width on everything fits beside each other. */
const WIDE = "(min-width: 1024px)";
function useWide(): boolean {
  const [wide, setWide] = useState(() => window.matchMedia?.(WIDE).matches ?? true);
  useEffect(() => {
    const mq = window.matchMedia?.(WIDE);
    if (!mq) return;
    const on = () => setWide(mq.matches);
    on();
    mq.addEventListener("change", on);
    return () => mq.removeEventListener("change", on);
  }, []);
  return wide;
}

export function Chart() {
  const wide = useWide();
  /** The room for the market in the window's top bar; not there when the page is embedded. */
  const [slot, setSlot] = useState<HTMLElement | null>(null);
  useEffect(() => setSlot(document.getElementById("topbar-slot")), []);
  const advanced = useAdvanced();
  const [prefs, save] = useChartPrefs(CHART_KEY);
  const market = useMemo<MarketRef>(() => parseMarketKey(prefs.market) ?? { source: "binance", symbol: "BTCUSDT" }, [prefs.market]);
  const [tool, setTool] = useState<Tool>("cursor");
  /** Whose market is being chosen: the chart's, one more for the list, or that of a chart beside it. */
  const [picking, setPicking] = useState<"chart" | "list" | number | null>(null);
  const [split, setSplit] = useState(loadSplit);
  const [watch, setWatch] = useState(loadWatch);
  const [draft, setDraft] = useState<PlanDraft | null>(null);
  /** The prices typed in the order window, as lines. */
  const [orderLines, setOrderLines] = useState<PlanLines | null>(null);
  const [sizing, setSizing] = useState<SizerContext | null>(null);
  /** What the calculator worked out, for the market it was asked about. */
  const [sized, setSized] = useState<{ on: string; p: TicketPrefill } | null>(null);
  const ticket = useRef<TicketHandle>(null);
  const [panel, setPanel] = useState<Panel>(() => (advanced || stepsClosed() ? "held" : "help"));
  const [tall, setTall] = useState<boolean | null>(null);
  /** What the last search found and where; `list` is null when it could not run. */
  const [found, setFound] = useState<{ on: string; list: PatternMark[] | null } | null>(null);
  const [rev, setRev] = useState(0);
  const [clearing, setClearing] = useState(false);
  const [formulas, setFormulas] = useState(loadFormulas);
  const [scripts, setScripts] = useState(loadScripts);
  // Runs again each time this page is shown.
  useEffect(() => setScripts(newest), []);
  const [writing, setWriting] = useState(false);
  const [views, setViews] = useState(loadViews);
  const [naming, setNaming] = useState(false);
  const [alarm, setAlarm] = useState<LastPrice | null>(null);
  const last = useRef<LastPrice | null>(null);

  // Where only days exist, the days are shown.
  const pick = useCallback((m: MarketRef) => save({ market: marketKey(m), picked: null, ...(m.source === "alphavantage" ? { tf: "1d" as const } : {}) }), [save]);

  const changeWatch = useCallback((list: string[]) => {
    setWatch(list);
    saveWatch(list);
  }, []);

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
    setSizing(null);
    setSized(null);
  }
  useEffect(() => () => void (last.current = null), [prefs.market]);

  // Only what this page itself needs: it must not draw again on every price of every market.
  const picked = useChosenAccount();
  const account = useStorePick((s) => accountFor(picked, s.live));
  const cryptoCostVenue = useStorePick((s) => s.cryptoCostVenue);
  const counts = useHandCounts();
  const traded = useStorePick((s) => (market.source === "alpaca" ? shareIdIn(s.markets, market) : tradedAs(market, s.markets)));
  const id = liveMode() !== "none" ? traded : null;
  /** The plan, the calculator and the orders count in dollars. */
  const dollars = inDollars(market);
  const world = isWorld(market.source) ? market.source : null;
  const shareWhy = useShareMarket(market, traded != null, liveMode() !== "none");
  const tradable = id != null;
  /** Until the markets have arrived nobody can say whether this one is among them. */
  const some = useStorePick((s) => s.markets.length > 0);
  const ready = liveMode() === "none" || some;
  const prefill = useMemo<TicketPrefill | null>(() => (sized?.on === prefs.market ? sized.p : id ? { marketId: id } : null), [id, sized, prefs.market]);
  const pickSymbol = useCallback(
    (symbol: string) => {
      const base = symbol.split("/")[0];
      const share = chartFor(getEngine().markets(), symbol);
      if (share) pick(share);
      else if (marketIdFor(getEngine().markets(), base)) pick({ source: "binance", symbol: `${base}USDT` });
    },
    [pick],
  );

  const startPlan = useCallback(() => {
    if (!last.current || !dollars) return;
    const d = firstDraft(last.current);
    if (tradable) ticket.current?.plan({ stop: parseAmount(d.stop), target: parseAmount(d.target) });
    else setDraft(d);
  }, [tradable, dollars]);
  // Only the side and the cursor. Sending needs the check and its button.
  const startOrder = useCallback((side: Side) => ticket.current?.start(side), []);
  const pickPrice = useCallback((usd: number) => ticket.current?.limit(usd), []);

  const startAlarm = useCallback(() => !world && setAlarm(last.current), [world]);
  const { alarms } = useAlarms();
  const levels = useMemo(() => alarms.flatMap((a) => (a.on && isPrice(a) && a.market === prefs.market ? [a.rule.level] : [])), [alarms, prefs.market]);

  const here = `${prefs.market}|${prefs.tf}`;
  const onPatterns = useCallback((list: PatternMark[] | null) => setFound({ on: here, list }), [here]);
  const search = prefs.patterns && found?.on === here ? found : null;
  const patterns = useMemo(() => (search?.list ? shownPatterns(search.list, prefs.picked) : NONE), [search, prefs.picked]);
  const drawn = useMemo(() => drawnPatterns(patterns, prefs.picked), [patterns, prefs.picked]);
  const drawnPlan = useMemo(() => draftLines(draft), [draft]);
  const shownPlan = tradable ? orderLines : drawnPlan;
  const onPlan = useCallback(
    (f: PlanField, p: number) => (tradable ? ticket.current?.drag(f, p) : setDraft((d) => d && dragDraft(d, oneTarget(f), p, last.current?.digits))),
    [tradable],
  );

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
  const on = useMemo(() => shownIndicators(prefs.on, advanced), [prefs.on, advanced]);
  const own = useMemo(() => (advanced ? formulaLines(formulas) : []), [formulas, advanced]);
  const drawing = useMemo(() => scripts.filter((x) => x.on), [scripts]);
  const switchScript = (id: number) => {
    const list = switched(scripts, id);
    setScripts(list);
    saveScripts(list);
  };
  const changeFormulas = (list: OwnFormula[]) => {
    setFormulas(list);
    saveFormulas(list);
  };
  const now = viewOf("", prefs, split, formulas);
  const current = views.find((v) => sameView(v, now));
  const changeViews = (list: View[]) => {
    setViews(list);
    saveViews(list);
  };
  const showView = (v: View) => {
    save({ ...v.prefs, picked: null });
    changeSplit(v.split);
    changeFormulas(formulasIn(v, formulas));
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
      else if (k === "B") startOrder("buy");
      else if (k === "X") startOrder("sell");
      else if (k === "ESCAPE") setTool("cursor");
      else return;
      e.preventDefault();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [tools, tfs, save, startPlan, startAlarm, star, startOrder]);

  const bar = (
    <MarketBar market={market} watch={watch} onWatch={changeWatch} onStar={star} onPick={pick} onChoose={() => setPicking("chart")} onAdd={() => setPicking("list")} />
  );
  const tool_ = "h-9 rounded-control px-2.5 text-[13px] font-semibold text-muted hover:bg-surface-2 hover:text-ink sm:h-7";
  const pane = `flex min-h-0 min-w-0 flex-col ${wide ? "" : FULL}`;

  const chartArea = (
    <section aria-label="Chart" className="flex min-h-0 min-w-0 flex-col">
      <div className="flex shrink-0 flex-wrap items-center gap-x-1 gap-y-1 border-line py-1 lg:min-h-9 lg:border-b lg:px-2 lg:py-0">
        <TimeframeChips advanced={advanced} value={prefs.tf} onChange={(tf) => save({ tf, picked: null })} />
        <span aria-hidden className="mx-1.5 h-4 w-px bg-line-strong max-lg:hidden" />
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
            ...scripts.map((x) => ({ label: x.name, help: "A script of your own, from the Scripts page.", on: x.on, onToggle: () => switchScript(x.id) })),
            ...(advanced
              ? [
                  ...formulas.map((x) => ({ label: x.name, help: x.text, on: x.on, onToggle: () => changeFormulas(formulas.map((y) => (y.id === x.id ? { ...y, on: !y.on } : y))) })),
                  { label: "Your own", help: "Write an indicator of your own as a short formula, like sma(close, 20).", on: false, opens: true, onToggle: () => setWriting(true) },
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
            { label: "Order book", help: "Who wants to buy and sell at which price right now, live from the exchange, and what an order would cost.", on: prefs.book, onToggle: () => save((old) => ({ book: !old.book })) },
          ]}
        />
        {!world && (
          <button type="button" onClick={startAlarm} title="Tells you when the price gets there (A)" className={tool_}>
            Alert
          </button>
        )}
        {dollars && (
          <button type="button" onClick={startPlan} title="Puts a stop and a target on the chart, to drag (P)" className={tool_}>
            Plan
          </button>
        )}
        {advanced && (
          <Menu label={<span className="max-w-[110px] truncate">{current?.name ?? "Views"}</span>} title="What the chart shows, kept under a name" on={!!current}>
            {(close) => (
              <div role="group" aria-label="Chart views">
                {views.map((v) => (
                  <MenuRow
                    key={v.name}
                    radio
                    on={v === current}
                    label={v.name}
                    onClick={() => {
                      showView(v);
                      close();
                    }}
                  />
                ))}
                {views.length > 0 && <div className="my-1.5 border-t border-line" />}
                <button
                  type="button"
                  onClick={() => {
                    close();
                    setNaming(true);
                  }}
                  className="w-full rounded-control px-2 py-2 text-start text-[13px] font-semibold text-accent hover:bg-surface-2"
                >
                  {views.length > 0 ? "Save or remove a view" : "Save what the chart shows now"}
                </button>
              </div>
            )}
          </Menu>
        )}
        {advanced && wide && (
          <div className="ms-auto">
            <div role="group" aria-label="Number of charts" className="flex gap-0.5">
              {COUNTS.map((c) => {
                const Icon = COUNT_ICON[c];
                const name = c === 1 ? "One chart" : `${c} charts at once`;
                return (
                  <button key={c} type="button" aria-pressed={c === count} aria-label={name} title={name} onClick={() => changeSplit({ ...split, count: c })} className={`inline-flex h-9 w-9 items-center justify-center rounded-control sm:h-7 sm:w-7 ${c === count ? "bg-surface-2 text-ink" : "text-muted hover:bg-surface-2 hover:text-ink"}`}>
                    <Icon size={15} aria-hidden />
                  </button>
                );
              })}
            </div>
          </div>
        )}
      </div>
      <div className={`min-h-0 flex-1 ${count > 1 ? `grid gap-px bg-line ${count === 4 ? "lg:grid-cols-2 lg:grid-rows-2" : "lg:grid-cols-2"} [&>*]:bg-canvas` : "flex flex-col"}`}>
        <div className={`${pane} ${wide && count === 1 ? "flex-1" : ""}`}>
          {count > 1 && (
            <div className="flex h-9 shrink-0 items-center justify-between px-3 text-[13px] font-semibold text-ink">
              <span className="truncate">{marketLabel(market)}</span>
              <span className="text-muted">{prefs.tf}</span>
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
                    plan={shownPlan}
                    onPlan={onPlan}
                    alerts={levels}
                    events={marks}
                    levels={dayLevels?.list ?? undefined}
                    formulas={own}
                    scripts={drawing}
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
          <div key={i} className={pane}>
                  <SidePane
                    pane={p}
                    main={prefs.market}
                    mainLevels={dayLevels}
                    wantLevels={prefs.levels}
                    lengths={prefs.lengths}
                    indicators={on}
                    tool={tool}
                    onToolDone={() => setTool("cursor")}
                    plan={shownPlan}
                    onPlan={onPlan}
                    formulas={own}
                    scripts={drawing}
                    events={(p.market ?? prefs.market) === prefs.market ? marks : releases}
                    drawingsRev={rev}
                    onChange={(c) => changeSplit(changePane(split, i, c))}
                    onChoose={() => setPicking(i)}
                  />
          </div>
        ))}
      </div>
    </section>
  );

  const side = (
    <aside aria-label="Order" className="space-y-4 border-line lg:row-span-2 lg:min-h-0 lg:overflow-y-auto lg:border-s lg:p-3">
      {market.source === "alpaca" && <p className="text-[12px] leading-snug text-faint">{ONE_EXCHANGE}</p>}
      {tradable ? (
        <>
          <OrderTicket
            ref={ticket}
            desk
            prefill={prefill}
            onLines={setOrderLines}
            sizer={(ctx) =>
              ctx.side === "buy" && (
                <button type="button" onClick={() => setSizing(ctx)} className="block w-full rounded-control py-1 text-start text-[13px] font-semibold text-accent hover:underline">
                  Work out how much to buy
                </button>
              )
            }
          />
          <Suspense fallback={null}>
            <OwnHere market={market} last={last} always={account !== "paper"} />
          </Suspense>
        </>
      ) : (
        ready && (
          <>
            <p className="text-[13px] leading-relaxed text-muted">
              {liveMode() === "none"
                ? "Orders by hand need the desktop app or a backend of your own. This browser version calculates and practises."
                : market.source === "alpaca"
                  ? (shareWhy ?? `Getting ${market.symbol} ready for orders.`)
                  : dollars
                    ? "Chartaurus places no orders in this market. It trades coins at your exchange and US shares. You can still plan here."
                    : world
                      ? "Chartaurus places no orders in this market, and plans count in dollars, so this chart is for reading."
                      : "This market is not priced in dollars, so this chart is for reading. To plan or trade a coin, choose its pair in USDT or USDC; your order can still be in euros."}
            </p>
            {world && <p className="text-[13px] leading-relaxed text-muted">Prices come from {SOURCE_NAME[world]} with your own key. They are not live, so there are no alerts here.</p>}
            {!dollars ? null : draft ? (
              <PositionCalc key={market.source} draft={draft} onChange={setDraft} base={baseOf(market)} venue={presetFor(market.source)} feeNote={feeNoteFor(market)} action={{ label: "Remove", run: () => setDraft(null) }} />
            ) : (
              <Button full variant="secondary" onClick={startPlan}>
                Plan a trade on the chart
              </Button>
            )}
          </>
        )
      )}
      {prefs.book && !world && (
        <div className="border-t border-line pt-3">
          <OrderBook market={market} step={prefs.bookStep} size={prefs.bookSize} onStep={(bookStep) => save({ bookStep })} onSize={(bookSize) => save({ bookSize })} onPrice={tradable ? pickPrice : undefined} />
        </div>
      )}
    </aside>
  );

  const panels: { id: Panel; label: string; body: ReactNode; /** Kept while another one is shown: it has read something. */ keep?: boolean }[] = [
    ...(liveMode() !== "none"
      ? [
          { id: "held" as const, label: `Positions ${counts.held || ""}`.trim(), body: <Positions onPick={pickSymbol} /> },
          { id: "waiting" as const, label: `Open orders ${counts.waiting || ""}`.trim(), body: <OpenOrders onPick={pickSymbol} /> },
          { id: "done" as const, label: "History", body: <HandHistory onPick={pickSymbol} /> },
        ]
      : []),
    ...(prefs.patterns ? [{ id: "patterns" as const, label: "Patterns", body: patternList() }] : []),
    ...(prefs.news ? [{ id: "news" as const, label: "News", keep: true, body: <MarketNews market={market} /> }] : []),
    ...(reports ? [{ id: "reports" as const, label: "Reports", keep: true, body: <Filings key={reports.cik} company={reports} state={filings} /> }] : []),
    ...(prefs.hours ? [{ id: "hours" as const, label: "Busy hours", keep: true, body: <MarketHours key={prefs.market} market={market} /> }] : []),
    {
      id: "market",
      label: "Market",
      body: (
        <div className="space-y-2 py-2">
          {prefs.events && <EventLine />}
          {company && <ResultsLine company={company} />}
          {prefs.funding && <FundingLine market={market} />}
          {wantLevels && (
            <p role="status" className="tabular px-1 text-[13px] leading-relaxed text-muted">
              {!dayLevels ? "Reading the day levels." : !dayLevels.list ? "The day levels could not be read. Trying again in a minute." : dayLevels.list.length === 0 ? "This market is too young for day levels." : <>{dayLevels.list.map((l) => `${l.label} ${priceIn(market, l.p)}`).join(", ")}. Days end at 00:00 UTC. A line appears when its price is in view.</>}
            </p>
          )}
          {prefs.levels && !wantLevels && <p className="px-1 text-[13px] leading-relaxed text-muted">Day levels are drawn on candles shorter than a day.</p>}
          <p className="px-1 text-[12px] leading-relaxed text-faint">
            Prices:{" "}
            <a href={SOURCE_URL[market.source]} target="_blank" rel="noreferrer noopener" className="underline hover:text-ink">
              {SOURCE_NAME[market.source]}
            </a>
            {market.source === "alpaca" ? `. ${ONE_EXCHANGE}` : world ? ", read with your own key, for your personal use." : ", read straight from the exchange to this device, for your personal use."} Times are your local time. Drag to move, wheel or two fingers to zoom.
          </p>
        </div>
      ),
    },
    {
      id: "help",
      label: "Help",
      body: (
        <div className="space-y-3 py-2">
          <FirstSteps />
          <ChartWords />
          <HonestNote />
          <Card>
            <More title="Keyboard">
            <p className="text-[14px] leading-relaxed text-muted">
              {tfs.map((t, i) => `${i + 1} ${t}`).join(", ")}. {tools.map((t) => `${t.key} ${lower(t.label)}`).join(", ")}. S choose a market, P plan a trade, A set an alert, W add to or remove from my markets{liveMode() !== "none" ? ", B and X go to the order window to buy or sell" : ""}, Escape stop drawing. With
              the chart selected: arrow keys go from candle to candle (with Shift ten at a time), + and - zoom, Home and End jump to the oldest and newest, Delete removes the selected drawing.
            </p>
            </More>
          </Card>
        </div>
      ),
    },
  ];
  const shownPanel = panels.some((p) => p.id === panel) ? panel : panels[0].id;
  const reading = !TABLES.includes(shownPanel);
  const bottom = (
    <section aria-label="Positions and more" className={`flex min-h-0 min-w-0 flex-col border-line lg:border-t ${tall ?? reading ? "lg:h-[45vh]" : "lg:h-[clamp(130px,22vh,240px)]"}`}>
      <div className="flex shrink-0 items-end gap-2 lg:px-3 lg:pt-1.5">
        <div className="min-w-0 flex-1">
          <Tabs<Panel>
            label="Under the chart"
            value={shownPanel}
            onChange={(id) => {
              setPanel(id);
              setTall(null);
            }}
            options={panels.map(({ id, label }) => ({ id, label }))}
          />
        </div>
        <button type="button" onClick={() => setTall(!(tall ?? reading))} aria-label={tall ?? reading ? "Make this smaller" : "Make this taller"} title={tall ?? reading ? "Smaller" : "Taller"} className="mb-1 inline-flex h-7 w-7 items-center justify-center rounded-control text-muted hover:bg-surface-2 hover:text-ink max-lg:hidden">
          {tall ?? reading ? <ChevronDown size={16} aria-hidden /> : <ChevronUp size={16} aria-hidden />}
        </button>
      </div>
      <div className="min-h-0 flex-1 overflow-x-auto lg:overflow-y-auto lg:px-3">
        <Suspense fallback={null}>
          {panels.map(({ id, body, keep }) =>
            id === shownPanel || keep ? (
              <div key={id} role="tabpanel" aria-label={id} hidden={id !== shownPanel}>
                {body}
              </div>
            ) : null,
          )}
        </Suspense>
      </div>
    </section>
  );

  return (
    <div className={wide ? "grid h-full grid-cols-[minmax(0,1fr)_292px] grid-rows-[minmax(0,1fr)_auto] 2xl:grid-cols-[minmax(0,1fr)_320px]" : "space-y-4"}>
      <h1 className="sr-only">Trade</h1>
      {wide && slot ? createPortal(bar, slot) : <div className={wide ? "col-span-2 border-b border-line px-2" : ""}>{bar}</div>}
      {chartArea}
      {side}
      {bottom}
      {sizing && (
        <Suspense fallback={null}>
          <SizerSheet
            ctx={sizing}
            venue={cryptoCostVenue}
            onUse={(p) => {
              setSized({ on: prefs.market, p });
              setSizing(null);
            }}
            onClose={() => setSizing(null)}
          />
        </Suspense>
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
      {naming && (
        <Suspense fallback={null}>
          <ViewsSheet
            list={views}
            onSave={(name) => {
              changeViews(withView(views, viewOf(name, prefs, split, formulas)));
              setNaming(false);
            }}
            onChange={changeViews}
            onClose={() => setNaming(false)}
          />
        </Suspense>
      )}
      <AlarmSheet market={market} tf={prefs.tf} last={alarm} current={() => last.current?.price} onClose={() => setAlarm(null)} />
      <MarketPicker open={picking !== null} onClose={() => setPicking(null)} value={pickingFor} onPick={chosen} money="any" />
    </div>
  );

  function patternList() {
    return (
      <div className="py-2">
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
                    }}
                    className={`w-full rounded-control px-2 py-2 text-start hover:bg-surface-2 ${p.id === prefs.picked ? "bg-surface-2" : ""}`}
                  >
                    <span className="font-semibold text-ink">{patternTitle(p)}</span>, {stateWord(p)}
                    <span className="block">{statsText(p.stats)}</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
      </div>
    );
  }
}
