// Everything together: what the connected accounts hold now, per coin over all
// places, its value day by day, and what it brought after costs according to
// the exchanges' files. Reads only. The maths is in trading/portfolio.ts.

import { _t } from "../i18n/t";
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { ChartPie, RefreshCw } from "lucide-react";
import { AreaChart, Button, Card, List, Notice, Page, Segmented, changeTone } from "../design";
import { HoldingRow, SellNote } from "../components/HoldingRow";
import { ordersFor } from "../holdingOrder";
import { useStorePick } from "../store";
import { KeyStats, LoadingRows, More, Nothing, Row, Section, plural, useUndoNote } from "../pagekit";
import { FileList, FileProblems, OpenFiles, WhichFiles, day, useTaxFiles } from "../components/OpenTaxFiles";
import { fmtClock, fmtNumber } from "../lib/intl";
import { holdingsNow } from "../holdingsNow";
import { liveMode } from "../live";
import { openPage } from "../navigate";
import { DAY, clearDays, coinsIn, everyDay, firstDay, loadDays, noteDay, restoreDays, whatItBrought, type DailyPrices, type DayValue, type Holding, type Now } from "../trading/portfolio";
import { MAX_COINS, pricesBetween } from "../trading/portfolioPrices";
import { checkFiles } from "../trading/taxCheck";

type Unit = "USD" | "EUR";
/** Lines shown of a long list. */
const LINES = 12;
/** A fresh look at the accounts is not needed more often when the page is opened again. */
const FRESH = 60_000;

const cash = (n: number, unit: Unit = "USD") => (Number.isFinite(n) ? fmtNumber(Math.abs(n) < 0.005 ? 0 : n, "en-US", { style: "currency", currency: unit }).replace("-", "−") : "n/a");
const signed = (n: number, unit: Unit) => (n >= 0.005 ? `+${cash(n, unit)}` : cash(n, unit));
const qty = (x: number) => fmtNumber(x, "en-US", { maximumSignificantDigits: 6 });
const pct = (x: number) => (x > 0 && x < 0.01 ? "under 1%" : `${Math.round(x * 100)}%`);
const names = (list: string[]) => `${list.slice(0, 8).join(", ")}${list.length > 8 ? ` and ${list.length - 8} more` : ""}`;
const oneWord = (e: unknown) => (e instanceof Error ? e.message : String(e));

export function Portfolio() {
  // A fresh desk lets go of every row; emptying the list would keep the last one in memory.
  const [desk, setDesk] = useState(0);
  return (
    <Page title="Portfolio" subtitle="All your accounts together: what you hold, how its value moved, and what is left after all costs.">
      <Held />
      <Brought key={desk} onClear={() => setDesk(desk + 1)} />
      <Card>
        <More title="How this is worked out">
          <div className="space-y-2.5 text-[14px] leading-relaxed text-muted">
            <p>Coins are valued at Binance's prices, one closing price a day for the past. For days before a coin was listed there, the price of your own last trade counts. Dollar coins such as USDT count as one dollar. Currencies use the reference rates of the European Central Bank. Shares are valued by your broker. Only the names of coins and dates are asked for, never your amounts.</p>
            <p>Your accounts report what is in them now, not what you once paid. That is why the result after costs comes from the files.</p>
            <p>Not included: perps, futures and margin, and tokens at a watched address (there only the chain's own coin is read).</p>
            <p>This is no tax calculation and no advice. A tax tool counts gains per purchase; this page compares what went in with what is there.</p>
          </div>
        </More>
      </Card>
    </Page>
  );
}

// ── what the accounts hold now ──

function Held() {
  const mode = liveMode();
  const [now, setNow] = useState<Now | null>(null);
  const [days, setDays] = useState<DayValue[]>(loadDays);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  const [all, setAll] = useState(false);
  const [undo, showUndo] = useUndoNote();
  const list = now ? (all ? now.holdings : now.holdings.slice(0, LINES)) : [];
  const orders = useStorePick((s) => list.map((h) => ordersFor(h, s.markets, s.positions)));
  const readAt = useRef(0);

  const refresh = useCallback(async () => {
    setBusy(true);
    setErr("");
    try {
      const next = await holdingsNow();
      readAt.current = Date.now();
      setNow(next);
      setDays(noteDay(next, readAt.current));
    } catch (e) {
      setErr(oneWord(e));
    }
    setBusy(false);
  }, []);

  useEffect(() => {
    if (mode !== "none" && Date.now() - readAt.current > FRESH) void refresh();
  }, [mode, refresh]);

  if (mode === "none") {
    return (
      <Notice title="Connected accounts need the desktop app">
        The browser version never sees a real account. With the files of your exchanges you can still see below how your money did.
      </Notice>
    );
  }
  const top = now?.holdings.find((h) => h.kind !== "cash" && h.usd != null);
  return (
    <Section
      title="Held now"
      bare
      right={
        <Button variant="secondary" size="sm" icon={RefreshCw} disabled={busy} onClick={() => void refresh()}>
          {busy ? "Reading" : "Refresh"}
        </Button>
      }
    >
      <div className="space-y-3">
        {err && (
          <Notice tone="warning" title="The accounts could not be read">
            {err}
          </Notice>
        )}
        {!now && busy && <LoadingRows rows={3} label="Reading your accounts" />}
        {now && now.real === 0 && (
          <Nothing icon={ChartPie} title="No account with real money connected" action={<Button size="sm" onClick={() => openPage("connect")}>Connect an account</Button>}>
            A key that may only read is enough for this page. Watched addresses are set under Your accounts.
          </Nothing>
        )}
        {now && now.silent.length > 0 && (
          <Notice tone="warning" title={`${plural(now.silent.length, "account")} did not answer`}>
            {now.silent.map((a) => a.label).join(", ")}: missing in every number here, so the sum is too low.
          </Notice>
        )}
        {now && now.unpriced.length > 0 && (
          <Notice tone="warning" title="Some coins have no price">
            {names(now.unpriced)}: listed below, but not in the sum.
          </Notice>
        )}
        {now && now.real > 0 && (
          <>
            <KeyStats
              items={[
                { label: "Worth now", value: cash(now.usd), sub: `${plural(now.real - now.silent.length, "account")}, read at ${fmtClock(new Date(readAt.current))}` },
                { label: "Largest holding", value: top ? pct(top.share) : _t("None"), sub: top ? top.name : "Only cash", help: "How much of everything is in one coin or share. The more, the more its price alone decides." },
                { label: "Cash", value: pct(now.holdings.filter((h) => h.kind === "cash").reduce((s, h) => s + h.share, 0)), sub: "dollars, dollar coins, currencies" },
              ]}
            />
            <Card>
              <List>
                {list.map((h, i) => (
                  <HoldingRow
                    key={`${h.kind}${h.name}`}
                    name={h.name}
                    subtitle={whereIs(h)}
                    right={h.usd != null ? cash(h.usd) : "No price"}
                    rightSub={<span className="text-muted">{[h.kind !== "cash" && qty(h.qty), h.usd != null && h.usd > 0 && pct(h.share)].filter(Boolean).join(" · ")}</span>}
                    orders={orders[i]}
                  />
                ))}
              </List>
              <SellNote orders={orders} />
              {now.holdings.length > LINES && (
                <Button variant="ghost" size="sm" onClick={() => setAll(!all)}>
                  {all ? "Show fewer" : `Show all ${now.holdings.length}`}
                </Button>
              )}
            </Card>
          </>
        )}
        {now && now.practice.length > 0 && <p className="px-1 text-[14px] text-muted">{now.practice.map((a) => a.label).join(", ")}: practice money, not counted here.</p>}
        {days.length > 0 && (
          <Card label="Value day by day">
            <h3 className="mb-1 text-[15px] font-semibold text-ink">Value day by day</h3>
            <Days days={days} />
            <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
              <p className="min-w-0 flex-1 basis-56 text-[13px] leading-snug text-muted">
                One value for each day you open this page, kept only on this device. Money you pay in or out and newly connected accounts move this line too, so it is not your result.
              </p>
              <Button
                variant="ghost"
                size="sm"
                onClick={() => {
                  clearDays();
                  setDays([]);
                  showUndo("The noted values are removed.", () => {
                    restoreDays(days);
                    setDays(days);
                  });
                }}
              >
                Remove
              </Button>
            </div>
          </Card>
        )}
        {undo}
      </div>
    </Section>
  );
}

const whereIs = (h: Holding) => (h.places.length === 1 ? h.places[0].place : h.places.map((p) => `${p.place}${p.usd != null ? ` ${cash(p.usd)}` : ""}`).join(", "));

function Days({ days }: { days: DayValue[] }) {
  const [at, setAt] = useState<number | null>(null);
  const { usd: line, looked } = useMemo(() => everyDay(days), [days]);
  const i = at ?? line.length - 1;
  return (
    <>
      <p className="mb-2 text-[14px] text-muted">
        {day((days[0].day + i) * DAY + DAY / 2)}: <span className="tabular font-semibold text-ink">{cash(line[i])}</span>
        {!looked[i] && ", not looked that day, the value before"}
      </p>
      <AreaChart data={line} height={120} tone="accent" label="Value of your accounts day by day" onScrub={(s) => setAt(s?.index ?? null)} empty="The line starts with the second day." />
    </>
  );
}

// ── what it brought, from the files ──

function Brought({ onClear }: { onClear: () => void }) {
  const desk = useTaxFiles();
  const { files } = desk;
  const check = useMemo(() => (files.length ? checkFiles(files) : null), [files]);
  const [prices, setPrices] = useState<{ of: typeof check; p: DailyPrices } | null>(null);
  const [progress, setProgress] = useState("");
  const [err, setErr] = useState("");
  const [again, setAgain] = useState(0);
  const [chosen, setChosen] = useState<Unit | null>(null);
  // The currency the person pays in, unless they choose.
  const usual = useMemo<Unit>(() => {
    const n = { USD: 0, EUR: 0 };
    for (const r of check?.rows ?? []) for (const c of [r.gotCoin, r.gaveCoin]) if (c === "USD" || c === "EUR") n[c]++;
    return n.EUR > n.USD ? "EUR" : "USD";
  }, [check]);
  const unit = chosen ?? usual;
  const coins = useMemo(() => (check ? coinsIn(check.rows) : []), [check]);

  useEffect(() => {
    if (!check?.rows.length) return;
    const stop = new AbortController();
    setErr("");
    setProgress("Getting the prices");
    pricesBetween(coins, firstDay(check.rows), Date.now(), stop.signal, (n, of) => setProgress(`Getting the prices, ${n} of ${of}`))
      .then((p) => setPrices({ of: check, p }))
      .catch((e) => {
        if (!stop.signal.aborted) setErr(oneWord(e));
      })
      .finally(() => {
        if (!stop.signal.aborted) setProgress("");
      });
    return () => stop.abort();
  }, [check, coins, again]);

  const b = useMemo(() => (check && prices?.of === check ? whatItBrought(check.rows, check.pairs, prices.p, unit) : null), [check, prices, unit]);
  const gaps = check ? check.doubled.length + check.short.length + check.jumps.length + check.unclear.length + files.reduce((n, f) => n + f.unreadable, 0) : 0;

  return (
    <Section title="What it brought, after costs" bare>
      <div className="space-y-3">
        <Card>
          <div className="space-y-3">
            <p className="text-[15px] leading-relaxed text-muted">
              Open the full history of all your exchanges as CSV files, the same ones as for Tax files. They stay on this device and are forgotten when you close Chartaurus.
            </p>
            <OpenFiles desk={desk} />
            <WhichFiles />
          </div>
        </Card>
        <FileProblems problems={desk.problems} />
        {progress && <LoadingRows rows={2} label={progress} />}
        {progress && <p className="px-1 text-[14px] text-muted" role="status">{progress}</p>}
        {err && (
          <Notice tone="warning" title="The prices could not be read" action={<Button size="sm" variant="secondary" onClick={() => setAgain(again + 1)}>Try again</Button>}>
            {err}
          </Notice>
        )}
        {b && gaps > 0 && (
          <Notice tone="warning" title="The files do not fit together" action={<Button size="sm" variant="secondary" onClick={() => openPage("tax")}>Open Tax files</Button>}>
            {check!.doubled.length > 0 ? "Some trades are counted twice. " : ""}Something is missing or unclear, so the numbers below can be wrong. Open the same files under Tax files to see what.
          </Notice>
        )}
        {b && (
          <>
            <Segmented<Unit> label="Currency" value={unit} onChange={setChosen} options={[{ id: "EUR", label: "Euro" }, { id: "USD", label: "Dollar" }]} />
            <KeyStats
              items={[
                {
                  label: "Result after costs",
                  value: signed(b.result, unit),
                  tone: changeTone(b.result),
                  sub: `since ${day(b.first * DAY + DAY / 2)}`,
                  help: "Worth now, plus everything taken out, minus everything paid in. Fees are already in it. Tax is not.",
                },
                { label: "Costs in it", value: cash(b.costs, unit), sub: b.result + b.costs > 0 ? `${pct(b.costs / (b.result + b.costs))} of the gain before costs` : "fees at the exchanges and networks", help: "Fees the files name, and what networks kept of transfers. The gap between buying and selling price is in no file." },
                {
                  label: "Same money in Bitcoin",
                  value: b.bitcoin == null ? "n/a" : signed(b.bitcoin, unit),
                  sub: b.bitcoin == null ? "more was taken out than that would have held" : "paid in and out on the same days, without costs",
                  help: "What the same payments would have brought in Bitcoin alone. A yardstick for looking back, not a tip.",
                },
              ]}
            />
            <Card label="Value and money put in">
              <h3 className="mb-1 text-[15px] font-semibold text-ink">Value and money put in</h3>
              <Worth b={b} unit={unit} />
            </Card>
            <Card>
              <Row label="Paid in" sub="Money and coins that came from outside" value={cash(b.paidIn, unit)} />
              <Row label="Taken out" sub="Money and coins sent away, at that day's price" value={cash(b.takenOut, unit)} />
              <Row label="Still there" sub="By the files, at the latest price" value={cash(b.now, unit)} />
              {b.earned > 0 && <Row label="Rewards and interest" sub="Already in the result" value={cash(b.earned, unit)} />}
            </Card>
            <Doubts b={b} coins={coins} />
            {b.held.length > 0 && (
              <Card>
                <More title={`What should be left, ${plural(b.held.length, "coin")}`}>
                  <p className="mb-1 text-[14px] leading-relaxed text-muted">Compare this with your accounts. If it differs, a file is missing.</p>
                  <List>
                    {b.held.slice(0, 60).map((h) => (
                      <Row key={h.coin} label={h.coin} value={cash(h.value, unit)} valueSub={qty(h.qty)} />
                    ))}
                  </List>
                </More>
              </Card>
            )}
            <Section title="Files" right={<Button variant="secondary" size="sm" onClick={onClear}>Remove all</Button>}>
              <FileList desk={desk} onEmpty={onClear} />
            </Section>
          </>
        )}
      </div>
    </Section>
  );
}

type Result = ReturnType<typeof whatItBrought>;

function Worth({ b, unit }: { b: Result; unit: Unit }) {
  const [at, setAt] = useState<number | null>(null);
  const i = at ?? b.value.length - 1;
  const value = useMemo(() => Array.from(b.value), [b]);
  const put = useMemo(() => Array.from(b.put), [b]);
  const line = (swatch: ReactNode, name: string, x: number) => (
    <span className="inline-flex items-center gap-1.5">
      {swatch}
      {name} <span className="tabular font-semibold text-ink">{cash(x, unit)}</span>
    </span>
  );
  return (
    <>
      <p className="mb-2 flex flex-wrap gap-x-4 gap-y-1 text-[14px] text-muted">
        <span>{day((b.first + i) * DAY + DAY / 2)}</span>
        {line(<span aria-hidden className="inline-block w-4 border-t-2 border-accent" />, _t("Value"), value[i])}
        {line(<span aria-hidden className="inline-block w-4 border-t-2 border-dashed border-muted" />, "Put in", put[i])}
      </p>
      <AreaChart data={value} against={put} height={190} tone="accent" label="Value of what the files show, and the money put in" onScrub={(s) => setAt(s?.index ?? null)} empty="The line starts with the second day." />
      <p className="mt-2 text-[13px] leading-snug text-muted">Put in is what was paid in minus what was taken out. Where the solid line is above the dashed one, there is a gain.</p>
    </>
  );
}

function Doubts({ b, coins }: { b: Result; coins: string[] }) {
  const lines: string[] = [];
  if (b.noPrice.length) lines.push(`No price at all, counted as nothing: ${names(b.noPrice)}.`);
  if (b.doubt.length) lines.push(`Binance's price is far from what you paid that day: ${names(b.doubt)}. It may be another coin with the same short name.`);
  if (b.oldPrice.length) lines.push(`No longer traded at Binance, valued at the last price there: ${names(b.oldPrice)}.`);
  if (b.ownPrice.length) lines.push(`Not at Binance, valued at the price of your own last trade: ${names(b.ownPrice)}.`);
  if (b.missing.length) lines.push(`More went out than ever came in; the missing part counts as paid in that day: ${names(b.missing)}.`);
  if (coins.length > MAX_COINS) lines.push(`Only ${MAX_COINS} of ${coins.length} coins were looked up.`);
  if (!lines.length) return null;
  return (
    <Notice tone="warning" title="Not every coin has a sure price">
      <ul className="list-disc space-y-1 ps-5">
        {lines.map((l) => (
          <li key={l} className="break-words">
            {l}
          </li>
        ))}
      </ul>
    </Notice>
  );
}
