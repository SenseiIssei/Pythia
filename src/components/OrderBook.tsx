// The live order book beside the chart. Its line to the exchange is open only
// while this panel is on screen and the window is visible.

import { useEffect, useRef, useState } from "react";
import { Field, Spinner, inputCls } from "../design";
import { More } from "../pagekit";
import { fmtNumber } from "../lib/intl";
import { groupSide, stepOf, streamBook, takeCost, type Book, type BookRow, type Grouping } from "../trading/book";
import { priceDigits, shortNumber, stepDigits } from "../trading/chartView";
import { baseOf, marketKey, marketLabel, type MarketRef, type StreamState } from "../trading/feeds";
import { parseAmount } from "../trading/planState";
import { costIn, inDollars, signOf } from "../trading/quote";

/** Price steps shown per side. */
const ROWS = 6;

const STEPS: { id: Grouping; label: string }[] = [
  { id: "fine", label: "Fine" },
  { id: "medium", label: "Medium" },
  { id: "coarse", label: "Coarse" },
];

const price = (p: number, d: number) => fmtNumber(p, "en-US", { minimumFractionDigits: d, maximumFractionDigits: d });
// Little is not nothing, so it does not read as zero.
const worth = (m: MarketRef, x: number) => (inDollars(m) && x < 0.01 ? "under $0.01" : costIn(m, x));
const share = (x: number) => (x < 0.00001 ? "under 0.001 %" : `${(x * 100).toFixed(3)} %`);

/** Made once: the book above it changes every second, this never does. */
const HOW = (
  <More title="How to read this">
    <div className="space-y-2 text-[13px] leading-relaxed text-muted">
      <p>
        Above the middle stand the sellers, below it the buyers. A long bar means many orders at that price. &quot;Added up&quot; is the worth of all orders from the middle to that row.
      </p>
      <p>Anyone can withdraw an order at any moment, so a big one is no promise that the price stops there. Hidden orders are not in the book.</p>
      <p>
        We tested on about 50 coins, 2024 to mid 2026, whether more buyers than sellers in the book say where the price goes from one day to the next. They did not, beyond chance. We have not tested shorter times. What the book does show is what an
        order costs right now.
      </p>
    </div>
  </More>
);

export function OrderBook({ market, step, size, onStep, onSize, onPrice }: { market: MarketRef; step: Grouping; size: string; onStep: (g: Grouping) => void; onSize: (s: string) => void; /** A price was picked, in dollars. Without it the rows are only to read. */ onPrice?: (usd: number) => void }) {
  const key = marketKey(market);
  const book = useRef<{ key: string; b: Book } | null>(null);
  const [, redraw] = useState(0);
  const [stream, setStream] = useState<StreamState>("connecting");
  const [problem, setProblem] = useState<string | null>(null);

  useEffect(() => {
    let stop: (() => void) | null = null;
    const start = () => {
      stop = streamBook(market, step, ROWS, {
        change: (b) => {
          book.current = { key, b };
          setProblem(null);
          redraw((n) => n + 1);
        },
        state: setStream,
        problem: (e) => setProblem(e instanceof TypeError ? "The exchange cannot be reached. Check your connection." : e instanceof Error ? e.message : String(e)),
      });
    };
    const look = () => {
      stop?.();
      stop = null;
      if (document.visibilityState !== "hidden") start();
    };
    look();
    document.addEventListener("visibilitychange", look);
    return () => {
      stop?.();
      document.removeEventListener("visibilitychange", look);
    };
    // `market` is described by `key`.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, step]);

  const b = book.current?.key === key && book.current.b.sound ? book.current.b : null;
  const amount = parseAmount(size);
  /** In wider steps Hyperliquid sends rounded prices only. */
  const exact = market.source !== "hyperliquid" || step === "fine";

  return (
    <section aria-label="Order book">
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-[13px] font-semibold text-ink">Order book</h2>
        <select aria-label="How much price one row covers" title="How much price one row covers" value={step} onChange={(e) => onStep(e.target.value as Grouping)} className="h-7 cursor-pointer rounded-control bg-transparent text-[12px] text-muted hover:text-ink">
          {STEPS.map((x) => (
            <option key={x.id} value={x.id}>
              {x.label}
            </option>
          ))}
        </select>
      </div>
      {b ? (
        <Rows b={b} step={step} market={market} exact={exact} live={stream === "live"} onPrice={onPrice} />
      ) : (
        <div className="flex h-[300px] items-center justify-center px-4 text-center text-[13px] text-muted">{problem ? <p role="alert">{problem}</p> : <Spinner />}</div>
      )}
      <More title="What an order would cost">
        <Field label={`Order at once, ${signOf(market)}`}>
          <input inputMode="decimal" autoComplete="off" value={size} onChange={(e) => onSize(e.target.value)} className={`${inputCls} tabular`} />
        </Field>
        <div className="mt-2 text-[13px] leading-relaxed text-muted">
          {!exact ? (
            <p>Choose Fine to see this. In the wider steps Hyperliquid does not send the exact prices.</p>
          ) : !(amount > 0) ? (
            <p>Type an amount.</p>
          ) : (
            b && (
              <>
                <Cost market={market} label="Buying" cost={takeCost(b, true, amount)} amount={amount} />
                <Cost market={market} label="Selling" cost={takeCost(b, false, amount)} amount={amount} />
                <p>Against the middle price, as the book stands now. Fees come on top.</p>
              </>
            )
          )}
        </div>
      </More>
      {HOW}
    </section>
  );
}

function Cost({ market, label, cost, amount }: { market: MarketRef; label: string; cost: number | null; amount: number }) {
  return (
    <p className="tabular">
      {label}: <span className="text-ink">{cost == null ? "more than the known orders" : `${share(cost)}, ${worth(market, cost * amount)}`}</span>
    </p>
  );
}

export function Rows({ b, step, market, exact, live, onPrice }: { b: Book; step: Grouping; market: MarketRef; exact: boolean; live: boolean; onPrice?: (usd: number) => void }) {
  const bid = b.bids[0][0];
  const ask = b.asks[0][0];
  const by = stepOf(step, bid);
  const digits = stepDigits(by);
  const asks = groupSide(b.asks, false, by, ROWS, b.askEnd);
  const bids = groupSide(b.bids, true, by, ROWS, b.bidEnd);
  let max = 0;
  for (const r of asks) max = Math.max(max, r.size);
  for (const r of bids) max = Math.max(max, r.size);
  const mid = (bid + ask) / 2;

  const row = (r: BookRow | undefined, i: number, up: boolean) => (
    <tr key={`${up ? "b" : "a"}${i}`} className={onPrice ? "h-7 cursor-pointer hover:bg-surface-2 lg:h-5" : "h-5"} title={r && onPrice && "Fills in a limit order at this price. Nothing is sent."} onClick={r && onPrice && (() => onPrice(r.price))}>
      {r && (
        <>
          <td className={up ? "text-up" : "text-down"}>
            {onPrice ? (
              // The whole row takes the click; this is for the keyboard.
              <button type="button" aria-label={`Limit order at ${price(r.price, digits)}`} className="rounded-sm">
                {price(r.price, digits)}
              </button>
            ) : (
              price(r.price, digits)
            )}
          </td>
          <td className="relative text-end text-ink">
            <span aria-hidden className={`absolute inset-y-px end-0 rounded-sm ${up ? "bg-up/20" : "bg-down/20"}`} style={{ width: `${(r.size / max) * 100}%` }} />
            <span className="relative pe-1">{shortNumber(r.size)}</span>
          </td>
          <td className="text-end text-muted">{shortNumber(r.sum)}</td>
        </>
      )}
    </tr>
  );

  return (
    <table className="tabular mt-1 w-full table-fixed border-collapse text-[12px]">
      <caption className="sr-only">
        Orders waiting on {marketLabel(market)}, {live ? "live" : "connecting"}
      </caption>
      <thead>
        <tr className="text-faint">
          <th scope="col" className="pb-1 text-start font-medium">
            {`Price, ${signOf(market)}`}
          </th>
          <th scope="col" className="pb-1 text-end font-medium">
            {baseOf(market)}
          </th>
          <th scope="col" className="pb-1 text-end font-medium">
            {`Added up, ${signOf(market)}`}
          </th>
        </tr>
      </thead>
      <tbody>
        {Array.from({ length: ROWS }, (_, i) => row(asks[ROWS - 1 - i], i, false))}
        <tr>
          <td colSpan={3} className="py-1.5">
            <div className="flex items-baseline justify-between border-y border-line py-1.5">
              <span className="text-[15px] font-semibold text-ink" title="The middle between the best buyer and the best seller">
                {exact ? price(mid, priceDigits(mid)) : `about ${price(mid, digits)}`}
              </span>
              <span className="text-muted" title="Between the best buyer and the best seller">
                {!live ? "Connecting" : exact ? `Gap ${share(ask / bid - 1)}` : ""}
              </span>
            </div>
          </td>
        </tr>
        {Array.from({ length: ROWS }, (_, i) => row(bids[i], i, true))}
      </tbody>
    </table>
  );
}
