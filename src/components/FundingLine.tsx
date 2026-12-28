// Two sentences about the perpetual future of the market on the chart: what
// holding it costs, and how much money is in it.

import { useEffect, useState } from "react";
import { money, signedPct } from "../design";
import { fmtNumber } from "../lib/intl";
import { marketLabel, type MarketRef } from "../trading/feeds";
import { averageRate, dailyCost, perDay, perpOf, readWeek } from "../trading/funding";
import { streamDay, type DayPrice } from "../trading/line";

/** Without an answer for this long there is no such perp. */
const PATIENCE = 8_000;
/** The numbers come about once a second; the sentence is written again this often at most. */
const DRAW_MS = 5_000;

const big = (n: number) => `$${fmtNumber(n, "en-US", { notation: "compact", maximumFractionDigits: 1 })}`;
const rate = (hourly: number) => signedPct(perDay(hourly) * 100, 3);

export function fundingText(now: Pick<DayPrice, "funding" | "open">, week: ReturnType<typeof averageRate>): string[] {
  const out: string[] = [];
  if (now.funding != null) {
    const cost = dailyCost(now.funding, 1000);
    const who = now.funding === 0 ? "nobody pays" : now.funding > 0 ? "buyers pay sellers" : "sellers pay buyers";
    out.push(`Funding ${rate(now.funding)} a day, ${who}: ${money(Math.abs(cost))} a day for each $1,000 held${week && week.hours >= 24 ? `. Average of the last ${Math.round(week.hours / 24)} days ${rate(week.rate)}` : ""}`);
  }
  if (now.open != null) out.push(`Open interest ${big(now.open)}: the size of all positions that are open`);
  return out;
}

export function FundingLine({ market }: { market: MarketRef }) {
  const perp = perpOf(market);
  const { symbol } = perp;
  const [now, setNow] = useState<DayPrice | null>(null);
  const [week, setWeek] = useState<ReturnType<typeof averageRate>>(null);
  const [none, setNone] = useState(false);

  useEffect(() => {
    setNow(null);
    setWeek(null);
    setNone(false);
    const m: MarketRef = { source: "hyperliquid", symbol };
    let stop = () => {};
    let timer = 0;
    let ctrl = new AbortController();
    const end = () => {
      stop();
      ctrl.abort();
      window.clearTimeout(timer);
    };
    const start = () => {
      ctrl = new AbortController();
      let drawn = 0;
      timer = window.setTimeout(() => setNone(true), PATIENCE);
      stop = streamDay(m, (d) => {
        window.clearTimeout(timer);
        if (performance.now() - drawn < DRAW_MS && drawn > 0) return;
        drawn = performance.now();
        setNone(false);
        setNow(d);
      });
      // Without it the sentence only lacks the average.
      readWeek(symbol, Date.now(), ctrl.signal).then(setWeek, () => {});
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
  }, [symbol]);

  const said = now ? fundingText(now, week) : [];
  return (
    <p className="tabular px-1 text-[13px] leading-relaxed text-muted">
      <span className="font-semibold text-ink">{marketLabel(perp)}</span> on Hyperliquid: {said.length ? `${said.join(". ")}.` : none ? "no answer. There may be no perpetual future of this market." : "reading."}
    </p>
  );
}
