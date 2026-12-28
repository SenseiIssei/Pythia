// The one sheet that switches on real orders by hand for an account: what can
// be lost, what else would start, one typed phrase.

import { useState } from "react";
import { Button, Field, Notice, Sheet, inputCls, money } from "../design";
import { useStore } from "../store";
import { HAND_PHRASE, NO_HAND, errorText } from "../ticket";
import { notNow, switchOnReal, wakesUp } from "../realTrading";
import type { Venue } from "../types";

export function RealTradingSheet({ venue, name, onClose }: { venue: Venue; name: string; onClose: () => void }) {
  const { live, strategies, autopilots, hand } = useStore();
  const [phrase, setPhrase] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const { perOrderUsd, perDayUsd } = (hand ?? NO_HAND).limits;
  const why = notNow(live, venue);
  const others = wakesUp(strategies, autopilots, live, venue);
  async function go() {
    setBusy(true);
    setError("");
    try {
      await switchOnReal(venue, live, phrase);
      onClose();
    } catch (e) {
      setError(errorText(e));
      setBusy(false);
    }
  }
  return (
    <Sheet
      open
      onClose={onClose}
      title={`Real trading on ${name}`}
      footer={
        <div className="grid grid-cols-2 gap-2">
          <Button variant="secondary" full onClick={onClose}>
            Cancel
          </Button>
          <Button variant="danger" full disabled={busy || !!why || phrase.trim() !== HAND_PHRASE} onClick={() => void go()}>
            {busy ? "Checking the key" : "Switch on"}
          </Button>
        </div>
      }
    >
      <Notice tone="danger" title="This is your own money">
        After this, an order you confirm is bought or sold for real on {name}: at most {money(perOrderUsd, 0)} per order and {money(perDayUsd, 0)} per day. You can lose all of it.
      </Notice>
      <ul className="mt-3 list-disc space-y-1.5 pl-5 text-sm text-muted">
        <li>You see price, fee and possible loss before every order, and nothing goes out without your confirmation.</li>
        <li>Stop at the top of every page halts new buys at once.</li>
        <li>It stays on until you switch it off or Chartaurus restarts.</li>
      </ul>
      {others.length > 0 && (
        <Notice tone="warning" title="These start trading for real too" className="mt-3">
          {others.join(", ")}: set to real money earlier, and they trade on their own. Set them to practice first if you only want to trade by hand.
        </Notice>
      )}
      {why && (
        <Notice tone="warning" className="mt-3">
          {why}
        </Notice>
      )}
      <Field label={`Type ${HAND_PHRASE}`} className="mt-4">
        <input className={inputCls} autoComplete="off" spellCheck={false} value={phrase} onChange={(e) => setPhrase(e.target.value)} />
      </Field>
      {error && (
        <p role="alert" className="mt-3 text-sm text-down">
          {error}
        </p>
      )}
    </Sheet>
  );
}
