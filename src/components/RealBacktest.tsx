// A strategy replayed on real past prices of one market. The candles are read
// when Run is pressed, used once and let go; what stays are a few hundred
// numbers. The rules of the replay are in trading/realtest.ts.

import { useEffect, useMemo, useRef, useState } from "react";
import { ChevronDown, FlaskConical, Play } from "lucide-react";
import { Button, Card, Field, Notice, Segmented, inputCls } from "../design";
import { More, Nothing, Section, SwitchRow, plural } from "../pagekit";
import { fmtNumber } from "../lib/intl";
import type { StrategyConfig } from "../types";
import { costPresets, feeNoteFor, presetFor } from "../trading/costs";
import { SOURCE_NAME, SOURCE_URL, TF_MS, baseOf, marketKey, marketLabel, type MarketRef, type Timeframe } from "../trading/feeds";
import { MIN_BARS, RANDOM_RUNS, lengthsFor, loadHistory, reachesAll, realTest, type Exits, type PartResult } from "../trading/realtest";
import { fingerprint, note } from "../trading/testLog";
import { HonestNote } from "./HonestNote";
import { MarketPicker } from "./MarketPicker";
import { NumField } from "./NumField";
import { TestResult } from "./TestResult";

/** The engine's own stop rules (engine/risk.ts), so the test starts from what would really run. */
const ENGINE_EXITS: Exits = { stopAtr: 8, follow: true, targetAtr: 0 };
const TFS: Timeframe[] = ["5m", "15m", "1h", "4h", "1d"];
const DAY = 86_400_000;


/** "about 8 months" for a number of candles. */
function spanText(ms: number): string {
  const d = ms / DAY;
  if (d < 60) return `about ${plural(Math.round(d), "day")}`;
  return d < 730 ? `about ${Math.round(d / 30.4)} months` : `about ${Math.round(d / 365)} years`;
}

interface Done {
  print: number;
  strategy: string;
  title: string;
  first: PartResult;
  later: PartResult;
  tests: number;
  looks: number;
  looked: boolean;
}

export function RealBacktest({ strategies }: { strategies: StrategyConfig[] }) {
  const [stratId, setStratId] = useState("");
  const strat = strategies.find((s) => s.id === stratId) ?? strategies[0];
  const [market, setMarket] = useState<MarketRef>({ source: "binance", symbol: "BTCUSDT" });
  const [picking, setPicking] = useState(false);
  const [tf, setTf] = useState<Timeframe>("1h");
  const [length, setLength] = useState(20_000);
  const [venue, setVenue] = useState<string | null>(null);
  const [exits, setExits] = useState<Exits>(ENGINE_EXITS);
  const [shortsPick, setShorts] = useState<boolean | null>(null);
  const [changed, setChanged] = useState<Record<string, number>>({});

  const [busy, setBusy] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<Done | null>(null);
  const running = useRef<AbortController | null>(null);

  // Leaving the page ends a run that is still loading.
  useEffect(
    () => () => {
      running.current?.abort();
      setBusy(null);
    },
    [],
  );

  const lengths = lengthsFor(market, tf);
  const count = lengths.includes(length) ? length : lengths[lengths.length - 1];
  const presets = useMemo(() => costPresets(baseOf(market)), [market]);
  const preset = presets.find((p) => p.id === (venue ?? presetFor(market.source))) ?? presets[0];
  const costBps = preset.taker + preset.slip;
  const shorts = shortsPick ?? !preset.spot;
  const cfg = useMemo(() => strat && { ...strat, params: strat.params.map((p) => ({ ...p, value: changed[p.key] ?? p.value })) }, [strat, changed]);
  const print = fingerprint([marketKey(market), tf, count, costBps, exits, shorts, cfg?.kind, cfg?.params.map((p) => [p.key, p.value]), cfg?.rules]);
  const feeNote = feeNoteFor(market);

  async function run() {
    if (!cfg) return;
    running.current?.abort();
    const ctrl = new AbortController();
    running.current = ctrl;
    setBusy(0);
    setError(null);
    setDone(null);
    try {
      const bars = await loadHistory(market, tf, count, ctrl.signal, setBusy);
      const got = realTest(cfg, bars, tf, { costBps, exits, shorts });
      if (!got) setError(`This market has only ${plural(bars.n, "finished candle")} of this length. A test needs at least ${MIN_BARS}; choose shorter candles or another market.`);
      else {
        const log = note(cfg.id, "tests", print)[cfg.id];
        setDone({ ...got, print, strategy: cfg.id, title: `${cfg.name} on ${marketLabel(market)}, ${tf} candles`, tests: log.tests.length, looks: log.looks.length, looked: false });
      }
    } catch (e) {
      if (ctrl.signal.aborted) return;
      setError(e instanceof TypeError ? "The exchange cannot be reached. Check your connection." : e instanceof Error ? e.message : String(e));
    }
    if (running.current === ctrl) setBusy(null);
  }

  const look = () => {
    if (!done) return;
    const log = note(done.strategy, "looks", done.print)[done.strategy];
    setDone({ ...done, looked: true, looks: log.looks.length });
  };

  return (
    <>
      <Section title="Settings" hint="Pick a strategy and a market. The past prices are read straight from the exchange.">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <Field label="Strategy" hint="Pairs, Prob-Edge and candle patterns need more than one price line, so they are left out.">
            <select
              value={strat?.id ?? ""}
              onChange={(e) => {
                setStratId(e.target.value);
                setChanged({});
              }}
              className={inputCls}
            >
              {strategies.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Market" hint={SOURCE_NAME[market.source]}>
            <button type="button" onClick={() => setPicking(true)} className={`${inputCls} flex items-center justify-between gap-2 text-left`}>
              <span className="truncate">{marketLabel(market)}</span>
              <ChevronDown size={16} aria-hidden className="shrink-0 text-muted" />
            </button>
          </Field>
          <div>
            <div className="mb-1.5 text-[13px] font-medium text-muted">Candle length</div>
            <Segmented<Timeframe> label="Candle length" value={tf} onChange={setTf} options={TFS.map((id) => ({ id, label: id }))} />
          </div>
          <Field label="How far back" hint="More history says more, if the market has existed that long.">
            <select value={count} onChange={(e) => setLength(Number(e.target.value))} className={inputCls}>
              {lengths.map((n) => (
                <option key={n} value={n}>
                  {fmtNumber(n, "en-US")} candles, {reachesAll(tf, n) ? "everything there is" : spanText(n * TF_MS[tf])}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Costs of" className="sm:col-span-2" hint={`${fmtNumber((costBps * 2) / 100, "en-US", { maximumFractionDigits: 3 })} % for buying and selling again. ${feeNote ?? ""}`}>
            <select value={preset.id} onChange={(e) => setVenue(e.target.value)} className={inputCls}>
              {presets.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.label}
                </option>
              ))}
            </select>
          </Field>
        </div>

        <div className="mt-4">
          <More title="Change the rule for this test">
            <p className="mb-3 text-[13px] leading-relaxed text-muted">Only this test changes, not the strategy itself. Every new setting counts as one more try.</p>
            <div className="grid grid-cols-2 gap-4 sm:grid-cols-3">
              {cfg?.params.map((p) => (
                <NumField key={`${cfg.id}:${p.key}`} label={p.label} value={p.value} min={p.min} max={p.max} onChange={(v) => setChanged((c) => ({ ...c, [p.key]: v }))} />
              ))}
              <NumField label="Stop distance" hint="In typical candle moves (ATR), 0 is none" value={exits.stopAtr} min={0} max={20} onChange={(stopAtr) => setExits((x) => ({ ...x, stopAtr }))} />
              <NumField label="Target distance" hint="In typical candle moves (ATR), 0 is none" value={exits.targetAtr} min={0} max={40} onChange={(targetAtr) => setExits((x) => ({ ...x, targetAtr }))} />
            </div>
            <div className="mt-2 divide-y divide-line">
              <SwitchRow label="The stop follows the price" on={exits.follow} onChange={(follow) => setExits((x) => ({ ...x, follow }))} />
              <SwitchRow
                label="Also bet on falling prices"
                hint={preset.spot ? "On a spot market this needs borrowing first; what that costs is not counted." : "Short trades. The funding a perp pays or receives every hour is not counted."}
                on={shorts}
                onChange={setShorts}
              />
            </div>
          </More>
        </div>

        <div className="mt-5 flex flex-wrap items-center gap-3">
          <Button variant="primary" icon={Play} onClick={run} disabled={!cfg || busy != null}>
            {busy != null ? "Reading prices" : "Run on real prices"}
          </Button>
          <span aria-live="polite" className="tabular text-[13px] text-muted">
            {busy != null ? `${fmtNumber(busy, "en-US")} of ${fmtNumber(count, "en-US")} candles` : done && done.print !== print ? "The settings changed since this result." : ""}
          </span>
        </div>
      </Section>

      {error && (
        <Notice tone="warning" title="No test possible">
          {error}
        </Notice>
      )}

      {!done && !error && (
        <Card>
          <Nothing icon={FlaskConical} title={busy != null ? "Reading the past prices" : "No test run yet"}>
            {busy != null ? "This takes a few seconds." : "Press Run on real prices. The newest 30 % of the history stay hidden until you ask for them."}
          </Nothing>
        </Card>
      )}

      {done && (
        <>
          <TestResult first={done.first} later={done.later} title={done.title} tests={done.tests} looks={done.looks} looked={done.looked} onLook={look} />

          <Card>
            <More title="How this is calculated">
              <ul className="list-disc space-y-1.5 pl-5 text-[14px] leading-relaxed text-muted">
                <li>The signals come from the same code that runs your strategies, including its rule not to trade against the trend of the last 60 candles.</li>
                <li>A signal at the end of a candle is filled at the start of the next one. When a candle touches both the stop and the target, it counts as the stop.</li>
                <li>Every trade uses the whole account, without borrowing. One trade at a time, and every one is closed at the end of its part.</li>
                <li>
                  Fee and half the spread are paid when entering and when leaving, the same amount throughout. In a fast market, or with an order that is large for a small coin, real costs are
                  higher. Funding and borrowing are not counted.
                </li>
                <li>
                  Random entries: {RANDOM_RUNS} runs with about as many trades at random moments, the same exits, costs and share of short trades. If they do as well, the market or the exits made the
                  result, not the rule.
                </li>
                <li>A coin that is traded today has survived. Those that disappeared cannot be chosen here, which makes the past look kinder than it was.</li>
              </ul>
            </More>
          </Card>

          <HonestNote />
        </>
      )}

      <p className="px-1 text-[12px] leading-relaxed text-faint">
        Prices:{" "}
        <a href={SOURCE_URL[market.source]} target="_blank" rel="noreferrer noopener" className="underline hover:text-ink">
          {SOURCE_NAME[market.source]}
        </a>
        , read straight from the exchange to this device, for your personal use. Practice money only, and no advice to buy or sell anything.
      </p>

      <MarketPicker open={picking} onClose={() => setPicking(false)} value={market} onPick={setMarket} />
    </>
  );
}
