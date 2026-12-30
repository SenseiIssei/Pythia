// Practice trading: a past stretch of a real market, candle by candle, with
// practice money and real costs. The rules of a fill are in trading/practice.ts.
// Nothing here can reach an exchange's order desk; it only reads old candles.

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ChevronDown, Pause, Play, Shuffle, SkipForward, Target } from "lucide-react";
import { Button, Card, ConfirmSheet, List, Notice, Segmented, Spinner, inputCls, money, signedMoney } from "../design";
import { More, Row } from "../pagekit";
import { fmtDateTime, fmtNumber } from "../lib/intl";
import { ChartCanvas } from "../components/ChartCanvas";
import { ChartToolbar, TimeframeChips, keysBlocked, shownIndicators, toolsFor, useChartPrefs } from "../components/ChartToolbar";
import { ChartWords } from "../components/FirstSteps";
import { HonestNote } from "../components/HonestNote";
import { MarketPicker } from "../components/MarketPicker";
import { PositionCalc } from "../components/PositionCalc";
import { BarSeries, type Bar } from "../trading/bars";
import type { ChartEngine, IndicatorId } from "../trading/chartEngine";
import { oneTarget, type PlanField } from "../trading/planLines";
import { priceDigits } from "../trading/chartView";
import { feeNoteFor, presetFor } from "../trading/costs";
import { saveDrawings, type Tool } from "../trading/drawings";
import { SOURCE_NAME, TF_MS, baseOf, marketKey, marketLabel, parseMarketKey, type MarketRef } from "../trading/feeds";
import { dragDraft, draftLines, firstDraft, lastPrice, priceText, type PlanDraft } from "../trading/planState";
import { recordPractice } from "../trading/journal";
import { IDLE, addTrade, balanceOf, cleanBook, loadBook, moveExit, openResult, saveBook, step, summarize, type PracticeBook, type PracticeState, type PracticeTrade } from "../trading/practice";
import { ahead, openPast, startRange, surprise } from "../trading/replay";
import { useKeepOpen } from "../keepOpen";
import { useAdvanced } from "../uiMode";

const SPEEDS = [1, 3, 10] as const;
/** Below this many hidden candles the next ones are fetched. */
const LOW = 100;
const HOW: Record<PracticeTrade["how"], string> = { stop: "stop", target: "target", closed: "closed by you" };

/** A time as the date field wants it, in the person's own time zone. */
function localInput(ms: number): string {
  const d = new Date(ms - new Date(ms).getTimezoneOffset() * 60_000);
  return d.toISOString().slice(0, 16);
}
const when = (ms: number) => fmtDateTime(ms, undefined, { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });
const priceOf = (p: number) => fmtNumber(p, "en-US", { maximumFractionDigits: priceDigits(p) });

export function Practice() {
  const advanced = useAdvanced();
  const [prefs, save] = useChartPrefs("pythia.practice.view");
  const market = useMemo<MarketRef>(() => parseMarketKey(prefs.market) ?? { source: "binance", symbol: "BTCUSDT" }, [prefs.market]);
  const { tf } = prefs;
  const [series] = useState(() => new BarSeries(undefined, true));
  const engine = useRef<ChartEngine | null>(null);
  /** Candles that have not happened yet, for the person. */
  const hidden = useRef<{ rows: Bar[]; next: number; busy: boolean; end: boolean }>({ rows: [], next: 0, busy: false, end: false });
  const [start, setStart] = useState<{ at: number } | null>(null);
  /** The start whose candles are in the chart: coming back to this page must not begin again. */
  const opened = useRef<object | null>(null);
  const [field, setField] = useState("");
  const [load, setLoad] = useState<"none" | "loading" | "ready" | "ended">("none");
  const [error, setError] = useState<string | null>(null);
  const [clock, setClock] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState<(typeof SPEEDS)[number]>(1);

  const [sim, setSim] = useState<PracticeState>(IDLE);
  const [book, setBook] = useState<PracticeBook>(loadBook);
  const [news, setNews] = useState<PracticeTrade | null>(null);
  const [draft, setDraft] = useState<PlanDraft | null>(null);
  const [waiting, setWaiting] = useState(false);

  const [tool, setTool] = useState<Tool>("cursor");
  const [picking, setPicking] = useState(false);
  const [clearing, setClearing] = useState(false);
  const [resetting, setResetting] = useState(false);
  const [rev, setRev] = useState(0);

  // The day lives in this page's memory; only finished trades are saved.
  useKeepOpen(load !== "none");

  const drawKey = `practice:${marketKey(market)}`;
  const busy = sim.position != null || sim.order != null;
  const balance = balanceOf(book);
  const now = { sim, book, market, tf, waiting };
  const live = useRef(now);
  live.current = now;

  // ── the past stretch ──
  useEffect(() => {
    if (start == null || opened.current === start) return;
    const ctrl = new AbortController();
    setLoad("loading");
    setError(null);
    setPlaying(false);
    openPast(market, tf, start.at, ctrl.signal).then(
      (got) => {
        if (ctrl.signal.aborted) return;
        opened.current = start;
        if (got.shown.length < 20 || got.hidden.length === 0) {
          setLoad("none");
          setError(market.source === "hyperliquid" ? "No candles for that time. Hyperliquid gives away only the last 5000 candles of each length; choose a later start or longer candles." : "No candles for that time. Choose a later start.");
          return;
        }
        series.clear();
        series.merge(got.shown);
        hidden.current = { rows: got.hidden, next: 0, busy: false, end: false };
        setDraft(null);
        setNews(null);
        setClock(series.t[series.n - 1] + TF_MS[tf]);
        setLoad("ready");
        engine.current?.reset(TF_MS[tf]);
      },
      (e: unknown) => {
        if (ctrl.signal.aborted) return;
        setLoad("none");
        setError(e instanceof TypeError ? "The exchange cannot be reached. Check your connection." : e instanceof Error ? e.message : String(e));
      },
    );
    return () => ctrl.abort();
    // `start` alone begins a new stretch; market and length are changed together with it.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [start]);

  const begin = (at: number, change?: { market?: string; tf?: typeof tf }) => {
    if (change) save(change);
    setField(localInput(at));
    setStart({ at });
  };

  const refill = useCallback(() => {
    const h = hidden.current;
    if (h.busy || h.end || h.rows.length === 0) return;
    h.busy = true;
    const { market: m, tf: f } = live.current;
    ahead(m, f, h.rows[h.rows.length - 1].t + TF_MS[f])
      .then((rows) => {
        if (hidden.current !== h) return;
        if (rows.length === 0) h.end = true;
        // The ones already shown live in the chart; here they can go.
        else {
          h.rows = [...h.rows.slice(h.next), ...rows];
          h.next = 0;
        }
      })
      .catch(() => undefined) // Asked again with the next candle.
      .finally(() => {
        h.busy = false;
      });
  }, []);

  const advance = useCallback(() => {
    const h = hidden.current;
    if (h.rows.length - h.next < LOW) refill();
    const b = h.rows[h.next];
    if (!b) {
      if (h.end) {
        setLoad("ended");
        setPlaying(false);
      }
      return;
    }
    h.next++;
    const { change, shifted } = series.push(b);
    if (change === "none") return;
    engine.current?.shifted({ front: -shifted, appended: true });
    const { sim: s, book: k, market: m, tf: f, waiting: w } = live.current;
    const r = step(s, b);
    live.current = { ...live.current, sim: r.state };
    setSim(r.state);
    setClock(b.t + TF_MS[f]);
    if (r.done) {
      const t: PracticeTrade = { ...r.done, market: marketKey(m), tf: f };
      const next = addTrade(k, t);
      live.current.book = next;
      setBook(next);
      saveBook(next);
      recordPractice(t);
      setNews(t);
      setPlaying(false);
      setDraft(null);
    } else if (!w && !r.state.position && !r.state.order) {
      // An order at once follows the price until it is sent.
      setDraft((d) => d && { ...d, entry: priceText(b.c, lastPrice(series).digits) });
    }
  }, [series, refill]);

  useEffect(() => {
    if (!playing) return;
    const id = window.setInterval(() => document.visibilityState !== "hidden" && advance(), 1000 / speed);
    return () => window.clearInterval(id);
  }, [playing, speed, advance]);

  // ── the trade ──
  const plan = useCallback(() => {
    if (series.n > 0 && !live.current.sim.position && !live.current.sim.order) setDraft(firstDraft(lastPrice(series)));
  }, [series]);
  const p = sim.position;
  const lines = useMemo(() => {
    const x = sim.position ? { ...sim.position, entry: sim.position.fill } : sim.order;
    return x ? { entry: x.entry, stop: x.stop, target: x.target } : draftLines(draft);
  }, [sim, draft]);
  const onPlan = useCallback(
    (line: PlanField, to: number) => {
      const f = oneTarget(line);
      const s = live.current.sim;
      const l = lastPrice(series);
      if (s.position && f !== "entry") setSim({ ...s, position: moveExit(s.position, f, Number(priceText(to, l.digits)), l.price) });
      else if (!s.position && !s.order && (f !== "entry" || live.current.waiting)) setDraft((d) => d && dragDraft(d, f, to, l.digits));
    },
    [series],
  );
  const setKind = (w: boolean) => {
    setWaiting(w);
    if (!w && series.n > 0) setDraft((d) => d && { ...d, entry: priceText(series.c[series.n - 1], lastPrice(series).digits) });
  };

  const on = useMemo(() => shownIndicators(prefs.on, advanced), [prefs.on, advanced]);
  const toggle = (id: IndicatorId) => save((old) => ({ on: old.on.includes(id) ? old.on.filter((x) => x !== id) : [...old.on, id] }));
  const tools = toolsFor(advanced);
  const ready = load === "ready";

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (keysBlocked(e)) return;
      const k = e.key.toUpperCase();
      const t = tools.find((x) => x.key === k);
      if (t) setTool(t.id);
      else if (k === "N" && ready) advance();
      else if (k === " " && ready && !(e.target as HTMLElement | null)?.closest?.("button, a, summary")) setPlaying((x) => !x);
      else if (k === "P") plan();
      else if (k === "ESCAPE") setTool("cursor");
      else return;
      e.preventDefault();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [tools, ready, advance, plan]);

  const price = series.n > 0 ? series.c[series.n - 1] : 0;
  const sum = useMemo(() => summarize(book.trades), [book]);
  const range = startRange(market, tf, Date.now());

  return (
    <div className="mx-auto w-full max-w-[1500px] space-y-4 pb-8">
      <header className="space-y-3">
        <div>
          <h1 className="text-[28px] font-bold leading-tight tracking-tight">Practice trading</h1>
          <p className="mt-1 text-[15px] text-muted">A real day from the past, candle by candle, with practice money and real costs.</p>
        </div>
        <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
          <button
            type="button"
            disabled={busy}
            onClick={() => setPicking(true)}
            className="flex min-w-0 items-center gap-1.5 rounded-control text-start text-[20px] font-bold tracking-tight text-ink hover:text-accent disabled:cursor-not-allowed disabled:opacity-50"
          >
            <span className="truncate">{marketLabel(market)}</span>
            <ChevronDown size={18} aria-hidden className="shrink-0 text-muted" />
          </button>
          {/* A trade belongs to its candles: neither changes while one is open. */}
          <div className={busy ? "pointer-events-none opacity-50" : "contents"} inert={busy}>
            <TimeframeChips advanced={advanced} value={tf} onChange={(x) => (load === "none" ? save({ tf: x }) : begin(clock, { tf: x }))} />
          </div>
        </div>
        <form
          className="flex flex-wrap items-center gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            const at = new Date(field).getTime();
            if (Number.isFinite(at)) begin(at);
          }}
        >
          <Button size="sm" icon={Shuffle} disabled={busy} onClick={() => begin(surprise(market, tf, Date.now()))}>
            Surprise me
          </Button>
          <span className="text-[13px] text-muted">or from</span>
          <input
            type="datetime-local"
            aria-label="Start of practice"
            value={field}
            min={localInput(range.min)}
            max={localInput(range.max)}
            onChange={(e) => setField(e.target.value)}
            className={`${inputCls} !w-auto`}
          />
          <Button type="submit" variant="secondary" size="sm" disabled={busy || !field}>
            Go there
          </Button>
        </form>
      </header>

      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_360px]">
        <div className="min-w-0 space-y-3">
          <Card padded={false} label="Chart" className="p-2 sm:p-3">
            <div className="mb-1 flex flex-wrap items-center gap-1">
              <ChartToolbar advanced={advanced} tool={tool} onTool={setTool} on={on} onToggle={toggle} lengths={prefs.lengths} onLengths={(lengths) => save({ lengths })} onClear={() => setClearing(true)} />
            </div>
            <div className="h-[clamp(320px,54vh,680px)]">
              <ChartCanvas
                series={series}
                engine={engine}
                tf={tf}
                indicators={on}
                lengths={prefs.lengths}
                tool={tool}
                onToolDone={() => setTool("cursor")}
                plan={ready || load === "ended" ? lines : null}
                onPlan={onPlan}
                drawingsKey={drawKey}
                drawingsRev={rev}
                patterns={NO_PATTERNS}
                onNeedOlder={nothing}
                base={baseOf(market)}
                label={`Practice chart of ${marketLabel(market)}, ${tf} candles from ${SOURCE_NAME[market.source]}.`}
                status={{ label: when(clock), title: "The time in this practice run", good: true }}
              >
                {load === "loading" && (
                  <div className="pointer-events-none absolute inset-0 flex items-center justify-center">
                    <Spinner />
                  </div>
                )}
                {load === "none" && series.n === 0 && !error && (
                  <div className="absolute inset-0 flex flex-col items-center justify-center gap-3 px-6 text-center">
                    <p className="text-[17px] font-semibold text-ink">Trade a day that is already over</p>
                    <ol className="max-w-md list-decimal space-y-1 ps-5 text-start text-[14px] leading-relaxed text-muted">
                      <li>Take a random day. You see the prices up to that moment, not what came after.</li>
                      <li>Plan a trade: where you get in, where you give up, where you take the profit.</li>
                      <li>Press Next candle, or Play, and see what happened.</li>
                    </ol>
                    <Button size="sm" icon={Shuffle} disabled={busy} onClick={() => begin(surprise(market, tf, Date.now()))}>
                      Take a random day
                    </Button>
                  </div>
                )}
              </ChartCanvas>
            </div>
            <div className="mt-2 flex flex-wrap items-center gap-2">
              <Button size="sm" icon={SkipForward} disabled={!ready} onClick={advance} title="Key N">
                Next candle
              </Button>
              <Button size="sm" variant="secondary" icon={playing ? Pause : Play} disabled={!ready} onClick={() => setPlaying((x) => !x)} title="Space bar">
                {playing ? "Pause" : "Play"}
              </Button>
              <Segmented<string> label="Candles per second" value={String(speed)} onChange={(x) => setSpeed(Number(x) as (typeof SPEEDS)[number])} options={SPEEDS.map((x) => ({ id: String(x), label: `${x} per s` }))} />
            </div>
          </Card>
          {error && (
            <Notice tone="warning">
              {error}
            </Notice>
          )}
          {load === "ended" && <Notice tone="info">You reached the present. Start another day to go on.</Notice>}
        </div>

        <div className="space-y-4">
          {news && !busy && (
            <Notice tone={news.net > 0 ? "success" : "info"}>
              {news.how === "stop" ? "The stop was hit" : news.how === "target" ? "The target was reached" : "Closed"} at {priceOf(news.exit)}: {signedMoney(news.net)} after {money(news.costs)} costs.
            </Notice>
          )}
          {p ? (
            <Card title={`${p.side === "long" ? "Bought" : "Short"} ${fmtNumber(p.qty, "en-US", { maximumSignificantDigits: 4 })} ${baseOf(market)}`}>
              <List>
                <Row label="If closed now" value={signedMoney(openResult(p, price))} tone={openResult(p, price) >= 0 ? "up" : "down"} sub="All costs included" />
                <Row label="Filled at" value={priceOf(p.fill)} sub={when(p.since)} />
                <Row label="Stop-loss" value={priceOf(p.stop)} sub="Drag the line to move it" />
                {p.target != null && <Row label="Target" value={priceOf(p.target)} />}
              </List>
              <Button full className="mt-3" variant="secondary" disabled={sim.closing || !ready} onClick={() => setSim({ ...sim, closing: true })}>
                {sim.closing ? "Closes at the next candle" : "Close at the next candle"}
              </Button>
            </Card>
          ) : sim.order ? (
            <Card title={sim.order.waiting ? `Waiting at ${priceOf(sim.order.entry)}` : "Order sent"}>
              <p className="text-[14px] text-muted">{sim.order.waiting ? "It fills when the price goes through your level." : "It fills at the opening price of the next candle."}</p>
              <Button full className="mt-3" variant="secondary" onClick={() => setSim(IDLE)}>
                Cancel order
              </Button>
            </Card>
          ) : draft && balance > 0 ? (
            <div className="space-y-3">
              <Segmented<string>
                label="Kind of order"
                value={waiting ? "wait" : "now"}
                onChange={(x) => setKind(x === "wait")}
                options={[
                  { id: "now", label: "At once" },
                  { id: "wait", label: "Wait at my price" },
                ]}
              />
              <PositionCalc
                key={market.source}
                draft={draft}
                onChange={setDraft}
                base={baseOf(market)}
                venue={presetFor(market.source)}
                title="Your trade"
                feeNote={feeNoteFor(market)}
                action={{ label: "Remove", run: () => setDraft(null) }}
                practice={{
                  account: balance,
                  waiting,
                  ticket: (t) => (
                    <Button
                      full
                      className="mt-3"
                      disabled={!ready}
                      onClick={() => {
                        setNews(null);
                        setSim({ ...IDLE, order: t });
                      }}
                    >
                      {t.side === "long" ? "Buy" : "Sell short"} with practice money
                    </Button>
                  ),
                }}
              />
            </div>
          ) : (
            <Button full icon={Target} disabled={!ready || balance <= 0} onClick={plan} title="Key P">
              Plan a trade
            </Button>
          )}

          <Card title="Practice account" right={<Button variant="ghost" size="sm" disabled={busy || book.trades.length === 0} onClick={() => setResetting(true)}>Start over</Button>}>
            <List>
              <Row label="Balance" value={money(balance)} sub={`Started with ${money(book.start)}`} />
              {sum.n > 0 && <Row label="Trades" value={String(sum.n)} sub={`${sum.wins} won, ${sum.n - sum.wins} lost`} valueSub={sum.avgR != null ? `${sum.avgR.toFixed(2).replace("-", "\u2212")} x the risk on average` : undefined} />}
              {sum.n > 0 && <Row label="Before costs" value={signedMoney(sum.gross)} tone={sum.gross >= 0 ? "up" : "down"} sub="What the prices alone did" />}
              {sum.n > 0 && <Row label="Costs" value={money(-sum.costs)} tone="down" sub="Fees and spread of all trades" />}
              {sum.n > 0 && <Row label="After costs" value={signedMoney(sum.net)} tone={sum.net >= 0 ? "up" : "down"} sub="The number that counts" />}
              {sum.drop > 0 && <Row label="Deepest fall" value={money(-sum.drop)} sub="From the best balance in between" />}
            </List>
            {balance <= 0 && <Notice tone="warning" className="mt-3">The practice account is empty. Start over to go on.</Notice>}
            {sum.n > 0 && sum.n < 100 && <p className="mt-3 text-[13px] leading-snug text-muted">With fewer than about 100 trades this is mostly luck, good or bad.</p>}
            {sum.n > 0 && (
              <More title="Last trades">
                <List>
                  {book.trades
                    .slice(-20)
                    .reverse()
                    .map((t, i) => (
                      <Row
                        key={book.trades.length - i}
                        label={`${t.side === "long" ? "Buy" : "Short"} ${marketLabel(parseMarketKey(t.market) ?? market)}`}
                        sub={`${when(t.entryT)}, ${HOW[t.how]}`}
                        value={signedMoney(t.net)}
                        tone={t.net >= 0 ? "up" : "down"}
                        valueSub={`${priceOf(t.entry)} to ${priceOf(t.exit)}`}
                      />
                    ))}
                </List>
              </More>
            )}
          </Card>
        </div>
      </div>

      <Card>
        <More title="How orders fill here">
          <ul className="list-disc space-y-1.5 ps-5 text-[14px] leading-relaxed text-muted">
            <li>An order at once fills at the opening price of the next candle, never at a price you have already seen.</li>
            <li>A waiting order fills only when the price goes through it, not when it just touches it.</li>
            <li>A stop fills at its price, or worse when the market jumps past it.</li>
            <li>When one candle holds both stop and target, it counts as the stop: nobody can know which came first.</li>
            <li>Keys: N next candle, space bar play and pause, P plan a trade.</li>
          </ul>
        </More>
      </Card>
      <ChartWords chart={false} />
      <HonestNote />

      <ConfirmSheet
        open={clearing}
        danger
        title="Remove all drawings?"
        body={`Every line and level you drew on ${marketLabel(market)} in practice mode goes away. This cannot be undone.`}
        confirm="Remove"
        onConfirm={() => {
          saveDrawings(drawKey, []);
          setRev((n) => n + 1);
          setClearing(false);
        }}
        onClose={() => setClearing(false)}
      />
      <ConfirmSheet
        open={resetting}
        danger
        title="Start over?"
        body={`Your ${book.trades.length} practice trades are deleted and the account starts again. This cannot be undone.`}
        confirm="Start over"
        onConfirm={() => {
          const fresh = cleanBook(null);
          setBook(fresh);
          saveBook(fresh);
          setNews(null);
          setResetting(false);
        }}
        onClose={() => setResetting(false)}
      />
      <MarketPicker
        open={picking}
        onClose={() => setPicking(false)}
        value={market}
        onPick={(m) => {
          const at = load === "none" ? null : clock;
          save({ market: marketKey(m) });
          if (at != null) begin(at);
        }}
      />
    </div>
  );
}

const NO_PATTERNS: never[] = [];
const nothing = () => undefined;
