// Practice bots: buy in steps, or a grid, with practice money on real prices.
// The rules are in trading/bots.ts. A bot costs nothing while this page is
// closed: when it opens, the candles since the last time are worked through.

import { useEffect, useMemo, useRef, useState } from "react";
import { ChevronDown, History, Play } from "lucide-react";
import { AreaChart, Button, Card, ConfirmSheet, Field, List, Notice, Page, Segmented, changeTone, inputCls, money, signedMoney, signedPct } from "../design";
import { KeyStats, More, Row, Section, pct, plural } from "../pagekit";
import { fmtDateTime, fmtNumber } from "../lib/intl";
import { HonestNote } from "../components/HonestNote";
import { MarketPicker } from "../components/MarketPicker";
import { NumField } from "../components/NumField";
import { LIVE_TF, MAX_BOTS, PAUSES, addBot, catchUp, keepState, loadBots, nextBuy, pastCandles, removeBot, type PracticeBot } from "../trading/botStore";
import { DAY, GRID_SPAN, MAX_CELLS, MAX_PARTS, allBought, gapOf, holdValue, planProblem, rangeOf, spanOf, stepNet, sumUp, tryPast, valueOf, type BotPlan, type PastSummary } from "../trading/bots";
import { priceDigits } from "../trading/chartView";
import { costPresets, feeNoteFor, presetFor } from "../trading/costs";
import { SOURCE_NAME, SOURCE_URL, TF_MS, baseOf, marketKey, marketLabel, parseMarketKey, type MarketRef } from "../trading/feeds";
import { loadHistory } from "../trading/realtest";

type Kind = BotPlan["kind"];
// i18n: words
const NAME: Record<Kind, string> = { grid: "Grid", steps: "Buy in steps" };
/** A little after a candle ends, so the exchange has it. */
const LATE = 4000;

const when = (ms: number) => fmtDateTime(ms, undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
const priceOf = (p: number) => fmtNumber(p, "en-US", { maximumFractionDigits: priceDigits(p) });
const labelOf = (key: string) => {
  const m = parseMarketKey(key);
  return m ? marketLabel(m) : key;
};
const errorText = (e: unknown) => (e instanceof TypeError ? "The exchange cannot be reached. Check your connection." : e instanceof Error ? e.message : String(e));

export function Bots() {
  const [bots, setBots] = useState(loadBots);
  const [error, setError] = useState<string | null>(null);
  const [removing, setRemoving] = useState<PracticeBot | null>(null);
  const count = bots.length;

  // Catches up when shown, and after every 5 minute candle while it stays on screen.
  useEffect(() => {
    if (count === 0) return;
    const ctrl = new AbortController();
    let timer = 0;
    let busy = false;
    const round = async () => {
      if (busy || document.hidden) return;
      busy = true;
      window.clearTimeout(timer);
      let failed: string | null = null;
      for (const b of loadBots()) {
        try {
          const state = await catchUp(b, ctrl.signal);
          if (state !== b.state) setBots(keepState(b.id, state));
        } catch (e) {
          if (ctrl.signal.aborted) return;
          failed = `${labelOf(b.market)}: ${errorText(e)}`;
        }
      }
      busy = false;
      if (ctrl.signal.aborted) return;
      setError(failed);
      timer = window.setTimeout(round, LIVE_TF - (Date.now() % LIVE_TF) + LATE);
    };
    void round();
    document.addEventListener("visibilitychange", round);
    return () => {
      ctrl.abort();
      window.clearTimeout(timer);
      document.removeEventListener("visibilitychange", round);
    };
  }, [count]);

  return (
    <Page title="Practice bots" subtitle="Two simple bots that trade by fixed rules, with practice money on real prices. They never place a real order.">
      {error && (
        <Notice tone="warning" title="Not up to date">
          {error} The bots catch up on their own as soon as prices come again.
        </Notice>
      )}
      {bots.map((b) => (
        <BotCard key={b.id} bot={b} onRemove={() => setRemoving(b)} />
      ))}
      <NewBot full={count >= MAX_BOTS} onStart={setBots} />
      <HonestNote />
      <ConfirmSheet
        open={removing != null}
        title="Remove this bot?"
        body="The bot and its result are deleted from this device. It is practice money, so nothing has to be sold."
        confirm="Remove"
        danger
        onConfirm={() => {
          if (removing) setBots(removeBot(removing.id));
          setRemoving(null);
        }}
        onClose={() => setRemoving(null)}
      />
    </Page>
  );
}

/** What the bot is doing, in one sentence. */
function doing({ plan, state }: PracticeBot): string {
  if (state.first === 0) return `Starts with the first price after ${when(state.startT)}.`;
  if (plan.kind === "steps") {
    const next = nextBuy(plan, state);
    return allBought(plan, state) ? `All ${plan.parts} purchases are done. It holds the coins now.` : `${state.buys} of ${plan.parts} purchases done${next ? `, the next one on ${when(next)}` : ""}.`;
  }
  const range = rangeOf(plan, state);
  if (range === "below") return "The price is below the range. The bot has bought at every line and can only wait: from here it loses like the market does.";
  if (range === "above") return "The price is above the range. The bot has sold everything and does not take part in a further rise.";
  return `Buys and sells between ${priceOf(state.first * (1 - plan.below))} and ${priceOf(state.first * (1 + plan.above))}.`;
}

function BotCard({ bot, onRemove }: { bot: PracticeBot; onRemove: () => void }) {
  const { plan, state } = bot;
  const value = valueOf(plan, state);
  const hold = holdValue(plan, state);
  const net = value - plan.budget;
  const title = `${NAME[plan.kind]} on ${labelOf(bot.market)}`;
  return (
    <section aria-label={title} className="space-y-3">
      <div className="px-1 pt-3">
        <h2 className="text-xl font-semibold tracking-tight text-ink">{title}</h2>
        <p className="mt-0.5 text-sm leading-relaxed text-muted">{doing(bot)}</p>
      </div>
      {state.first > 0 && (
        <KeyStats
          items={[
            { label: "Result after costs", value: signedMoney(net), tone: changeTone(net), sub: `${signedPct((net / plan.budget) * 100, 2)} of ${money(plan.budget, 0)}, if everything were sold now` },
            { label: "Just holding", value: signedMoney(hold - plan.budget), tone: changeTone(hold - plan.budget), sub: "All the money in at the first price" },
            { label: "Paid in costs", value: money(state.costs), sub: `${plural(state.buys, "purchase")}, ${plural(state.sells, "sale")}` },
          ]}
        />
      )}
      <Card>
        <More title="Details">
          {state.curve.length > 2 && <AreaChart data={state.curve} height={150} baseline={plan.budget} tone={changeTone(net)} label="Value of the bot over time" renderTip={(i) => money(state.curve[i])} />}
          <List>
            <Row label="Started" value={when(state.startT)} valueSub={state.first > 0 ? `at ${priceOf(state.first)}` : undefined} />
            {state.first > 0 && (
              <>
                <Row label="Last price" value={priceOf(state.price)} valueSub={when(state.t)} />
                <Row label="Money left" value={money(state.cash)} />
                <Row label="Coins or units held" value={fmtNumber(state.coin, "en-US", { maximumSignificantDigits: 5 })} valueSub={`worth ${money(state.coin * state.price)}`} />
                {plan.kind === "grid" && (
                  <Row
                    label="Made by finished steps"
                    value={signedMoney(state.made)}
                    tone={changeTone(state.made)}
                    help="What bought low and sold one line higher has brought after its fees. Bot services like to show this number. It leaves out what the coins still held have lost, so only the result above counts."
                  />
                )}
                <Row label="Deepest fall" value={pct(state.fall * 100, 1)} valueSub={`holding ${pct(state.holdFall * 100, 1)}`} />
              </>
            )}
          </List>
          <Button variant="secondary" size="sm" className="mt-3" onClick={onRemove}>
            Remove this bot
          </Button>
        </More>
      </Card>
    </section>
  );
}

interface Past {
  print: string;
  title: string;
  sum: PastSummary | null;
  kind: Kind;
  days: number;
  from: number;
}

function NewBot({ full, onStart }: { full: boolean; onStart: (b: PracticeBot[]) => void }) {
  const [kind, setKind] = useState<Kind>("grid");
  const [market, setMarket] = useState<MarketRef>({ source: "binance", symbol: "BTCUSDT" });
  const [picking, setPicking] = useState(false);
  const [venue, setVenue] = useState<string | null>(null);
  const [budget, setBudget] = useState(1000);
  const [below, setBelow] = useState(20);
  const [above, setAbove] = useState(20);
  const [cells, setCells] = useState(20);
  const [parts, setParts] = useState(12);
  const [every, setEvery] = useState("7");

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [past, setPast] = useState<Past | null>(null);
  const [started, setStarted] = useState(false);
  const running = useRef<AbortController | null>(null);
  useEffect(
    () => () => {
      running.current?.abort();
      setBusy(false);
    },
    [],
  );

  const presets = useMemo(() => costPresets(baseOf(market)), [market]);
  const preset = presets.find((p) => p.id === (venue ?? presetFor(market.source))) ?? presets[0];
  const costs = { atOnceBps: preset.taker + preset.slip, waitBps: preset.maker };
  const pause = PAUSES.find((p) => p.id === every) ?? PAUSES[1];
  const plan: BotPlan = kind === "grid" ? { kind, budget, below: below / 100, above: above / 100, cells, ...costs } : { kind, budget, parts, every: pause.ms, ...costs };
  const problem = planProblem(plan);
  const print = JSON.stringify([marketKey(market), plan]);
  const perp = !preset.spot || market.source === "hyperliquid";

  async function look() {
    running.current?.abort();
    const ctrl = new AbortController();
    running.current = ctrl;
    setBusy(true);
    setError(null);
    setPast(null);
    try {
      const { tf, count } = pastCandles(market, plan);
      const bars = await loadHistory(market, tf, count, ctrl.signal, () => undefined);
      const list = tryPast(plan, bars, TF_MS[tf]);
      setPast({ print, title: `${NAME[kind]} on ${marketLabel(market)}, ${tf} candles`, sum: sumUp(list), kind, days: Math.round(spanOf(plan) / DAY), from: list[0]?.from ?? 0 });
    } catch (e) {
      if (ctrl.signal.aborted) return;
      setError(errorText(e));
    }
    if (running.current === ctrl) setBusy(false);
  }

  function start() {
    const next = addBot(marketKey(market), plan);
    setStarted(next != null);
    if (next) onStart(next);
    else setError("The bot could not be stored on this device.");
  }

  return (
    <>
      <Section title="New bot" hint="Try it on past prices first, then let it run with practice money.">
        <Segmented<Kind>
          label="Kind of bot"
          value={kind}
          onChange={setKind}
          options={[
            { id: "grid", label: "Grid" },
            { id: "steps", label: "Buy in steps" },
          ]}
        />
        <p className="mt-3 text-[14px] leading-relaxed text-muted">
          {kind === "grid"
            ? "Splits a price range into steps. In every step it buys at the lower line and sells one line higher, again and again. It earns when the price swings inside the range. When the price falls out below, it sits on its coins; when it rises out above, it has sold too early."
            : "Splits the money into equal purchases at fixed times, whatever the price does. It never sells. That takes away the worry about the right moment, but it is not a way to earn more."}
        </p>

        <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2">
          <Field label="Market" hint={SOURCE_NAME[market.source]}>
            <button type="button" onClick={() => setPicking(true)} className={`${inputCls} flex items-center justify-between gap-2 text-start`}>
              <span className="truncate">{marketLabel(market)}</span>
              <ChevronDown size={16} aria-hidden className="shrink-0 text-muted" />
            </button>
          </Field>
          <NumField label="Practice money in dollars" hint="All of it is planned in, nothing is borrowed." value={budget} min={10} max={10_000_000} onChange={setBudget} />
          {kind === "grid" ? (
            <>
              <NumField label="Lowest line, % below the price" value={below} min={1} max={90} onChange={setBelow} />
              <NumField label="Highest line, % above the price" value={above} min={1} max={500} onChange={setAbove} />
              <NumField
                key="cells"
                label="Steps"
                whole
                hint={`Each step is ${pct(gapOf(plan as BotPlan & { kind: "grid" }) * 100, 2)} high and brings ${signedPct(stepNet(plan as BotPlan & { kind: "grid" }) * 100, 2)} after its two fees.`}
                value={cells}
                min={2}
                max={MAX_CELLS}
                onChange={setCells}
              />
            </>
          ) : (
            <>
              <NumField key="parts" label="Purchases" whole hint={`${money(budget / parts)} each, over ${plural(Math.round((parts * pause.ms) / DAY), "day")}.`} value={parts} min={2} max={MAX_PARTS} onChange={setParts} />
              <div>
                <div className="mb-1.5 text-[13px] font-medium text-muted">One purchase every</div>
                <Segmented label="One purchase every" value={every} onChange={setEvery} options={PAUSES.map(({ id, label }) => ({ id, label }))} />
              </div>
            </>
          )}
          <Field
            label="Costs of"
            hint={`${kind === "grid" ? `${pct(costs.waitBps / 100, 3)} per waiting order, ` : ""}${pct(costs.atOnceBps / 100, 3)} per order at once. ${feeNoteFor(market) ?? ""}`}
          >
            <select value={preset.id} onChange={(e) => setVenue(e.target.value)} className={inputCls}>
              {presets.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.label}
                </option>
              ))}
            </select>
          </Field>
        </div>

        {problem && (
          <Notice tone="warning" className="mt-4" title="This cannot run">
            {problem}
          </Notice>
        )}
        {perp && <p className="mt-3 text-[13px] leading-relaxed text-muted">On a perp, funding is paid or received every hour as well. It is not counted here, and over weeks it can matter.</p>}

        <div className="mt-5 flex flex-wrap items-center gap-3">
          <Button variant="primary" icon={History} onClick={look} disabled={busy || problem != null}>
            {busy ? "Reading prices" : "Try on past prices"}
          </Button>
          <Button variant="secondary" icon={Play} onClick={start} disabled={problem != null || full}>
            Start with practice money
          </Button>
          <span aria-live="polite" className="text-[13px] text-muted">
            {full ? `${MAX_BOTS} bots are the most. Remove one first.` : started ? "Started. It stands at the top of this page." : ""}
          </span>
        </div>
      </Section>

      {error && (
        <Notice tone="warning" title="That did not work">
          {error}
        </Notice>
      )}
      {past && <PastResult past={past} old={past.print !== print} />}
      <Finding kind={kind} />

      <p className="px-1 text-[12px] leading-relaxed text-faint">
        Prices:{" "}
        <a href={SOURCE_URL[market.source]} target="_blank" rel="noreferrer noopener" className="underline hover:text-ink">
          {SOURCE_NAME[market.source]}
        </a>
        , read straight from the exchange to this device, for your personal use. Practice money only, and no advice to buy or sell anything.
      </p>
      <MarketPicker open={picking} onClose={() => setPicking(false)} value={market} onPick={setMarket} money="live" />
    </>
  );
}

function PastResult({ past, old }: { past: Past; old: boolean }) {
  const { sum: u, days } = past;
  if (!u)
    return (
      <Notice title="Too little history">
        One run takes {plural(days, "day")}, and this market has no candles that far back. Choose a shorter plan or another market.
      </Notice>
    );
  const of = (n: number) => `${n} of ${u.n}`;
  return (
    <Section title="On past prices" hint={`${past.title}. ${plural(u.n, "run")} of ${plural(days, "day")} each, one after the other, since ${fmtDateTime(past.from, undefined, { month: "short", year: "numeric" })}.`}>
      {old && <p className="mb-3 text-[13px] text-muted">The settings changed since this result.</p>}
      <List>
        <Row label="Ended with a gain" value={of(u.gained)} />
        <Row label="Ended above holding" value={of(u.beatHold)} help="Holding means: all the money goes in at the start of the run." />
        {past.kind === "grid" && (
          <Row
            label="Ended above half and half"
            value={of(u.beatHalf)}
            help="Half the money in the coin from the start, half kept. A grid also has about half its money in the market, so this is the fair comparison."
          />
        )}
        <Row label="Middle result" value={signedPct(u.net * 100, 1)} tone={changeTone(u.net)} valueSub={`holding ${signedPct(u.hold * 100, 1)}`} />
        <Row label="Worst result" value={signedPct(u.worst * 100, 1)} tone={changeTone(u.worst)} valueSub={`holding ${signedPct(u.worstHold * 100, 1)}`} />
        <Row label="Usual deepest fall" value={pct(u.fall * 100, 1)} valueSub={`holding ${pct(u.holdFall * 100, 1)}`} />
      </List>
      <p className="mt-3 text-[13px] leading-relaxed text-muted">
        {u.n < 10 ? `Only ${plural(u.n, "run")}: that says little, whatever came out. ` : ""}After costs. Settings changed until the past looks good usually disappoint afterwards. A coin that is traded today
        has survived, so the past looks kinder than it was.
      </p>
    </Section>
  );
}

/** What our own measurement said; numbers from docs/DAYTRADING.md, section Practice bots. */
function Finding({ kind }: { kind: Kind }) {
  return (
    <Notice title={kind === "grid" ? "Our test: many small wins, a few large losses" : "Our test: a calmer way in, not a better one"}>
      {kind === "grid"
        ? `Ten large coins, 2017 to 2026, 328 runs of ${GRID_SPAN / DAY} days with 20 steps from 20 % below to 20 % above, after costs. 211 runs ended with a gain, yet the average run lost 1.8 %. Holding made 28.7 % on average, half and half 14.4 %. The grid did better than holding whenever the coin fell, and worse in most runs in which it rose.`
        : "Ten large coins, 2017 to 2026, 78 runs of one purchase a week for a year, after costs. All the money in at the start ended higher in 42 of the 78. In steps, the usual deepest fall was 46 % instead of 64 %, and the worst year lost 73 % instead of 94 %."}
    </Notice>
  );
}
