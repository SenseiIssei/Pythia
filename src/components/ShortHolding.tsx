// How a short position reads in a holdings list (Home, the Autopilot cards):
// a "Short" label beside the coin and one line under the list saying what it
// means. Display only; the amount beside it is the size of the bet.

import { Chip } from "../design";

/** A coin held short: its name and a "Short" label. */
export function ShortTitle({ coin }: { coin: string }) {
  return (
    <span className="inline-flex items-center gap-2">
      {coin}
      <Chip>Short</Chip>
    </span>
  );
}

/** The one line under a list with a short in it: what the word means and what the amount is. */
export function ShortNote() {
  return (
    <p className="mt-3 border-t border-line pt-3 text-[13px] leading-relaxed text-muted">
      <b className="font-semibold text-ink">Short</b> is a bet that the price falls: it gains when the price falls and loses when it rises. The amount is
      the size of the bet, not a loss; the change beside it is the gain or loss.
    </p>
  );
}
