import { useEffect, useMemo, useState } from "react";
import { ScanSearch } from "lucide-react";
import { Card, Change, List, ListRow, Notice, Page, Segmented, changeTone, price } from "../design";
import { FilterChips, LoadingRows, More, Nothing, SwitchRow } from "../pagekit";
import { HonestNote } from "../components/HonestNote";
import { ScanRules } from "../components/ScanRules";
import { setChartMarket } from "../components/ChartToolbar";
import { fmtClock } from "../lib/intl";
import { openPage } from "../navigate";
import { costPresets } from "../trading/costs";
import { SOURCE_NAME, SOURCE_URL, TF_MS, baseOf, marketKey, marketLabel } from "../trading/feeds";
import { addAlarm, switchAlarm, useAlarms, type ScanShow } from "../trading/alarmStore";
import { scanLabel, shows } from "../trading/alarms";
import { conditionText, useScanRules } from "../trading/scanRules";
import { PATTERN_NOTE, patternTitle, stateWord, statsText } from "../trading/patterns";
import { LOOKBACK, hitText } from "../trading/scan";
import { EMPTY_SCAN, SCAN_TFS, SHOWN_CANDLES, scannerFor, type Group, type PatternHit, type ScanState, type ScanTf } from "../trading/scanner";

const GROUPS: { id: Group; label: string }[] = [
  { id: "coins", label: "Coins" },
  { id: "perps", label: "Coin perps" },
  { id: "shares", label: "Shares, more" },
];

/** Chart patterns are a list of their own: they are many, and none held up in our tests. */
type Show = ScanShow | "patterns";

const KEY = "pythia.scanner";
/** Rows drawn at once; a wild hour can bring more than anyone reads. */
const ROWS = 60;

function loadChoice(): { group: Group; tf: ScanTf } {
  try {
    const v = JSON.parse(localStorage.getItem(KEY) ?? "{}") as { group?: unknown; tf?: unknown };
    return { group: GROUPS.find((g) => g.id === v.group)?.id ?? "coins", tf: SCAN_TFS.find((t) => t === v.tf) ?? "15m" };
  } catch {
    return { group: "coins", tf: "15m" };
  }
}

const clock = (t: number) => fmtClock(t, undefined, { hour: "2-digit", minute: "2-digit" });
const pct = (x: number) => `${(x * 100).toFixed(2)} %`;

export function Scanner() {
  const [choice, setChoice] = useState(loadChoice);
  const [picked, setShow] = useState<Show>("all");
  const rules = useScanRules();
  // A rule that was removed takes its list with it.
  const show: Show = picked.startsWith("own:") && !rules.some((r) => `own:${r.id}` === picked) ? "all" : picked;
  const [state, setState] = useState<ScanState>(EMPTY_SCAN);
  // Kept while the page is hidden, so coming back reads only what is new.
  const reader = useMemo(() => scannerFor(choice.group, choice.tf), [choice]);

  useEffect(() => {
    setState(reader.state);
    return reader.attach(setState);
  }, [reader]);

  const patterns = show === "patterns";
  useEffect(() => {
    reader.wantPatterns(patterns);
    return () => reader.wantPatterns(false);
  }, [reader, patterns]);

  const choose = (p: Partial<typeof choice>) => {
    const next = { ...choice, ...p };
    if (next.group === choice.group && next.tf === choice.tf) return;
    setChoice(next);
    setState(EMPTY_SCAN);
    // A one hour candle has no first half hour.
    if (next.tf === "1h" && show === "opening") setShow("all");
    try {
      localStorage.setItem(KEY, JSON.stringify(next));
    } catch {
      // Not remembered next time.
    }
  };

  const count = (k: Exclude<ScanShow, "all">) => state.findings.filter((f) => f.hits.some((h) => shows(k, h))).length;
  const rows = useMemo(() => (show === "all" || show === "patterns" ? state.findings : state.findings.filter((f) => f.hits.some((h) => shows(show, h)))), [state.findings, show]);

  const source = choice.group === "coins" ? "binance" : "hyperliquid";
  // From the tightest market to one whose spread was never measured.
  const [low, high] = ["BTC", ""].map((base) => {
    const c = costPresets(base).find((p) => p.id === source)!;
    return (2 * (c.taker + c.slip)) / 10_000;
  });
  const first = state.readAt == null;

  return (
    <Page title="Scanner" subtitle="Looks through the busiest markets each time a candle closes and lists what stands out. A hit is something to look at, not a reason to buy.">
      <div className="space-y-3">
        <Segmented<Group> label="Markets" value={choice.group} onChange={(group) => choose({ group })} options={GROUPS} />
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
          <FilterChips label="Candle length" value={choice.tf} onChange={(tf) => choose({ tf })} options={SCAN_TFS.map((t) => ({ id: t, label: t, help: `One candle is ${t}` }))} />
          <p role="status" className="text-[13px] text-muted">
            {state.reading
              ? first
                ? state.total > 0
                  ? `Reading ${state.done} of ${state.total} markets`
                  : "Looking up the busiest markets"
                : "Reading the new candle"
              : state.nextAt != null && !state.error && `${state.total - state.failed} markets read, next look at ${clock(state.nextAt)}`}
          </p>
        </div>
      </div>

      {state.error && <Notice tone="warning">{state.error} It tries again by itself.</Notice>}

      <Card>
        <FilterChips<Show>
          label="What to show"
          value={show}
          onChange={setShow}
          options={[
            { id: "all", label: "All", count: state.findings.length, help: "Everything but chart patterns, which have their own list" },
            { id: "breakout", label: "Breakouts", count: count("breakout"), help: `Closed beyond the last ${LOOKBACK} candles` },
            { id: "volume", label: "Volume", count: count("volume"), help: "At least five times the usual volume" },
            { id: "move", label: "Big moves", count: count("move"), help: "Moved at least two and a half usual candles" },
            ...(choice.tf === "1h" ? [] : [{ id: "opening" as const, label: "Opening range", count: count("opening"), help: "First close beyond the day's first half hour" }]),
            ...rules.map((r) => ({ id: `own:${r.id}` as const, label: r.name, count: count(`own:${r.id}`), help: r.all.map(conditionText).join(". ") })),
            { id: "patterns", label: "Chart patterns", count: patterns ? state.patterns?.length : undefined, help: "Double bottoms, triangles, trend lines and the like, confirmed in the last candles" },
          ]}
        />
        <div className="mt-2">
          <More title="Your own rules">
            <ScanRules />
          </More>
        </div>
        {patterns && <p className="mt-3 text-[14px] leading-relaxed text-ink">{PATTERN_NOTE}</p>}
        <div className="mt-2">
          {patterns && (first || !state.patterns) ? (
            state.patternsFailed ? (
              <Notice tone="warning">The search for patterns could not run. It tries again with the next candle.</Notice>
            ) : (
              !state.error && <LoadingRows rows={6} label="Looking for patterns" />
            )
          ) : patterns ? (
            <PatternRows hits={state.patterns ?? []} tf={choice.tf} />
          ) : first ? (
            !state.error && <LoadingRows rows={6} label="Reading the markets" />
          ) : rows.length === 0 ? (
            <Nothing icon={ScanSearch} title="Nothing stands out">
              In the last {SHOWN_CANDLES} candles no market did what you are looking for. That is normal in quiet hours.
            </Nothing>
          ) : (
            <List>
              {rows.slice(0, ROWS).map((f) => (
                <ListRow
                  key={f.key}
                  ticker={baseOf(f.market)}
                  title={marketLabel(f.market)}
                  subtitle={
                    <>
                      <span className="text-ink">{f.hits.map(hitText).join(". ")}</span>
                      <span className="block">
                        {clock(f.at)} at {price(f.close)}. A usual candle moves {pct(f.usual)}
                      </span>
                    </>
                  }
                  onClick={() => {
                    setChartMarket(marketKey(f.market), choice.tf);
                    openPage("chart");
                  }}
                  right={<Change pct={f.since * 100} tone={changeTone(f.since * 100)} size="sm" />}
                  rightSub={<span className="text-faint">since then</span>}
                />
              ))}
            </List>
          )}
        </div>
        {!patterns && rows.length > ROWS && <p className="pt-2 text-[13px] text-muted">{rows.length - ROWS} older ones are not shown.</p>}
      </Card>

      {show !== "patterns" && (
        <Card>
          <ScanAlarm group={choice.group} tf={choice.tf} show={show} />
        </Card>
      )}

      <p className="px-1 text-[13px] leading-relaxed text-muted">
        Buying and selling again costs about {low < high ? `${pct(low)} (Bitcoin) to ${pct(high)}` : pct(high)} on {SOURCE_NAME[source]}
        {choice.group === "shares" && ", on some of these markets several times more"}. Where a usual candle is smaller than that, a short trade mostly pays the exchange.
      </p>

      <Card>
        <More title="What it looks for">
          <ul className="list-disc space-y-1.5 ps-5 text-[14px] leading-relaxed text-muted">
            <li>
              <span className="text-ink">Breakouts:</span> the first close above the high, or below the low, of the {LOOKBACK} candles before.
            </li>
            <li>
              <span className="text-ink">Volume:</span> at least five times the middle volume of the {LOOKBACK} candles before, once per busy spell.
            </li>
            <li>
              <span className="text-ink">Big moves:</span> at least two and a half times the average range of the 14 candles before.
            </li>
            <li>
              <span className="text-ink">Opening range</span> (5m and 15m): the day&apos;s first close beyond its first half hour. The day starts at 00:00 UTC, for shares and the rest when the New York
              exchange opens at 9:30 there, Monday to Friday. Its holidays are not known here.
            </li>
            <li>
              <span className="text-ink">Chart patterns:</span> shapes from the textbooks that a close confirmed in the last {SHOWN_CANDLES} candles, searched while you look at them. Where our lab measured one, on 1h
              candles of coins, its hit rate stands next to that of random entries. There is no alert for them.
            </li>
          </ul>
          <p className="mt-3 text-[14px] leading-relaxed text-muted">
            It reads the {choice.group === "coins" ? 60 : 30} markets with the most trading, leaves out those that hardly move, and lists hits from the last {SHOWN_CANDLES} candles ({(SHOWN_CANDLES * TF_MS[choice.tf]) / 3_600_000} h). It
            rests while this page is not open, unless an alert is on. Prices:{" "}
            <a href={SOURCE_URL[source]} target="_blank" rel="noreferrer noopener" className="underline hover:text-ink">
              {SOURCE_NAME[source]}
            </a>
            , for your personal use.
          </p>
        </More>
      </Card>
      <HonestNote />
    </Page>
  );
}

function PatternRows({ hits, tf }: { hits: PatternHit[]; tf: ScanTf }) {
  if (hits.length === 0)
    return (
      <Nothing icon={ScanSearch} title="No pattern was confirmed">
        In the last {SHOWN_CANDLES} candles no price in these markets crossed the line that completes a pattern.
      </Nothing>
    );
  return (
    <>
      <List>
        {hits.slice(0, ROWS).map((h) => (
          <ListRow
            key={h.key}
            ticker={baseOf(h.market)}
            title={marketLabel(h.market)}
            subtitle={
              <>
                <span className="text-ink">
                  {patternTitle(h.pattern)}, {stateWord(h.pattern)}
                </span>
                {h.pattern.stats && <span className="block whitespace-normal">{statsText(h.pattern.stats)}</span>}
                <span className="block">
                  {clock(h.at)} at {price(h.close)}
                </span>
              </>
            }
            onClick={() => {
              setChartMarket(marketKey(h.market), tf, h.pattern.id);
              openPage("chart");
            }}
            right={<Change pct={h.since * 100} tone={changeTone(h.since * 100)} size="sm" />}
            rightSub={<span className="text-faint">since then</span>}
          />
        ))}
      </List>
      {hits.length > ROWS && <p className="pt-2 text-[13px] text-muted">{hits.length - ROWS} older ones are not shown.</p>}
      {!hits.some((h) => h.pattern.stats) && <p className="pt-2 text-[13px] text-muted">Hit rates were not measured for these markets and this candle length.</p>}
    </>
  );
}

/** One switch for what the page shows right now. */
function ScanAlarm({ group, tf, show }: { group: Group; tf: ScanTf; show: ScanShow }) {
  const { alarms } = useAlarms();
  const [problem, setProblem] = useState<string | null>(null);
  const mine = alarms.find(({ rule: r }) => r.kind === "scan" && r.group === group && r.tf === tf && r.show === show);
  return (
    <>
      <SwitchRow
        label={`Tell me about ${scanLabel(show)} here`}
        on={mine?.on ?? false}
        onChange={(on) => setProblem(mine ? switchAlarm(mine.id, on) : addAlarm({ market: "", rule: { kind: "scan", group, tf, show }, repeat: true }))}
        hint={
          <>
            New hits in these markets, {tf} candles, gathered into at most one message in ten minutes. Works while Chartaurus is open, also in the background.{" "}
            <button type="button" className="underline hover:text-ink" onClick={() => openPage("alarms")}>
              All price alerts
            </button>
          </>
        }
      />
      {problem && (
        <p role="alert" className="pb-2 text-[13px] text-down">
          {problem}
        </p>
      )}
    </>
  );
}
