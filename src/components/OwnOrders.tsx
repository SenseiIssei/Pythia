// What the person holds and has ordered, for the chart that shows the market:
// the lines go to the canvas, and a stop or target that was dragged is asked
// about here. Only the button in that window changes anything.

import { useEffect, useRef, useState } from "react";
import { accountFor, useChosenAccount } from "../account";
import { ConfirmSheet } from "../design";
import { useStore } from "../store";
import { NO_HAND, errorText, inMoney, setHandLevels, stopPlace } from "../ticket";
import type { MarketRef } from "../trading/feeds";
import { heldHere, movedLevels, ownLines, resultOf, sameLines, tradedAs, type Moved, type OwnLine } from "../trading/ownLines";

export interface OwnOrdersProps {
  market: MarketRef;
  /** Hands the lines to the canvas. */
  onLines: (l: readonly OwnLine[]) => void;
  moved: Moved | null;
  onDone: () => void;
}

export default function OwnOrders({ market, onLines, moved, onDone }: OwnOrdersProps) {
  const { markets, positions, live, hand } = useStore();
  const route = accountFor(useChosenAccount(), live);
  const id = tradedAs(market, markets);
  const sent = useRef<readonly OwnLine[]>([]);
  // The store speaks up with every price; the canvas only hears of a change.
  useEffect(() => {
    const list = ownLines(id, route, positions, hand);
    if (sameLines(sent.current, list)) return;
    sent.current = list;
    onLines(list);
  }, [id, route, positions, hand, onLines]);
  useEffect(() => () => onLines([]), [onLines]);

  const p = moved && id ? heldHere(id, route, positions).find((x) => x.key === moved.line.key) : undefined;
  // Sold meanwhile: nothing to ask about.
  useEffect(() => {
    if (moved && !p) onDone();
  }, [moved, p, onDone]);
  if (!moved || !p) return null;
  const r = resultOf(p, hand);
  const next = r && movedLevels(moved, hand, r.rate);
  if (!r || !next) return null;
  return <MoveSheet key={moved.line.id} moved={moved} next={next} r={r} qty={p.qty} real={p.live || !!p.demo} pair={p.symbol} hand={hand ?? NO_HAND} onDone={onDone} />;
}

function MoveSheet({ moved, next, r, qty, real, pair, hand, onDone }: { moved: Moved; next: NonNullable<ReturnType<typeof movedLevels>>; r: NonNullable<ReturnType<typeof resultOf>>; qty: number; real: boolean; pair: string; hand: typeof NO_HAND; onDone: () => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const { money, price } = inMoney(r.currency);
  const stop = moved.line.kind === "stop";
  const word = stop ? "stop" : "target";
  const part = moved.line.part;
  const gain = (next.at - r.paid) * qty * (part ? part.pct / 100 : 1);
  // The engine refuses these too; here it is said before the button is pressed.
  const wrong = stop ? next.at >= r.now : next.at <= r.now;
  const s = hand.stops?.find((x) => x.key === moved.line.key && !x.heldId);
  const save = async () => {
    setBusy(true);
    setError("");
    try {
      await setHandLevels(moved.line.key!, next.levels);
      onDone();
    } catch (e) {
      setError(errorText(e));
      setBusy(false);
    }
  };
  const row = "flex justify-between gap-4 py-1.5";
  return (
    <ConfirmSheet
      open
      title={`Move the ${word} for ${pair}?`}
      confirm={`Move ${word}`}
      busy={busy || wrong}
      error={wrong ? (stop ? "The price is already at or below this stop. Put it lower." : "The price is already at or above this target. Put it higher.") : error}
      onConfirm={() => void save()}
      onClose={onDone}
      body={
        <>
          <dl className="tabular text-ink">
            <div className={row}>
              <dt className="text-muted">{stop ? "Stop-loss" : "Target"} until now</dt>
              <dd>{price(next.was)}</dd>
            </div>
            <div className={row}>
              <dt className="text-muted">New {word}</dt>
              <dd className="font-semibold">{price(next.at)}</dd>
            </div>
            <div className={row}>
              <dt className="text-muted">Price now</dt>
              <dd>{price(r.now)}</dd>
            </div>
            <div className={row}>
              <dt className="text-muted">Result there, before fees</dt>
              <dd className={gain < 0 ? "text-down" : "text-up"}>
                {gain < 0 ? "\u2212" : "+"}
                {money(Math.abs(gain))}
              </dd>
            </div>
          </dl>
          <p className="mt-3 text-[14px] leading-relaxed">
            {stop ? "When the price gets there, everything is sold at the price of that moment, which can be lower." : part ? `When the price gets there, ${Number(part.pct.toFixed(2))} % of what you hold is sold.` : "When the price gets there, everything is sold."}{" "}
            {!real ? "This is practice money." : s ? `Until now: ${stopPlace(s, price, next.targets)}` : ""}
          </p>
        </>
      }
    />
  );
}
