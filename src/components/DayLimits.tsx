// A person's own limits for a day of trading by hand, and the list they go
// through before a buy. The limits are kept by the engine (engine/day_rules.rs);
// this only shows and sets them.

import { plural } from "../pagekit/format";
import { _t } from "../i18n/t";
import { useState } from "react";
import { ACCOUNT_WORD, accountFor, useChosenAccount } from "../account";
import { Button, Field, inputCls, money } from "../design";
import { More, Row, Section } from "../pagekit";
import { fmtClock } from "../lib/intl";
import { useStore } from "../store";
import { errorText, parseNumber, setDayRules, type DayRules, type DayStatus } from "../ticket";
import { MAX_ITEMS, MAX_TEXT, STARTER, saveChecklist, useChecklist } from "../trading/checklist";

const signed = (n: number) => `${n < 0 ? "\u2212" : "+"}${money(Math.abs(n))}`;

export function dayText(r: DayRules): string {
  const a = [r.maxLossUsd != null && `stop after a loss of ${money(r.maxLossUsd, 0)}`, r.maxBuys != null && `at most ${r.maxBuys} ${r.maxBuys === 1 ? "buy" : "buys"}`].filter(Boolean);
  return a.length ? a.join(", ") : _t("none");
}

/** What two fields stand for, or why they do not. Empty means no limit. */
export function readRules(loss: string, buys: string): DayRules | string {
  const a = loss.trim() ? parseNumber(loss) : undefined;
  const b = buys.trim() ? Number(buys.trim()) : undefined;
  if (a === null) return "Enter an amount above 0, or leave it empty.";
  if (b !== undefined && !(Number.isInteger(b) && b > 0)) return "Enter a whole number of buys, or leave it empty.";
  return { maxLossUsd: a, maxBuys: b };
}

export function DayLimits() {
  const { hand, live } = useStore();
  const route = accountFor(useChosenAccount(), live);
  const day = hand?.day;
  if (!day) return null;
  const a = day.accounts.find((x) => x.route === route);
  const { maxLossUsd, maxBuys } = day.rules;
  const none = maxLossUsd == null && maxBuys == null;
  return (
    <Section title="Your limits for a day" hint="Many people lose most on the day they do not stop. Set your own end, then Chartaurus refuses further buys by hand.">
      {a && !none && (
        <div className="divide-y divide-line">
          {maxLossUsd != null && <Row label={`Today, ${ACCOUNT_WORD[route].toLowerCase()}`} value={signed(a.resultUsd)} tone={a.resultUsd < 0 ? "down" : "up"} sub={`Buying stops at ${signed(-maxLossUsd)}. Fees and open positions count`} />}
          {maxBuys != null && <Row label="Buys today" value={`${a.buys} of ${maxBuys}`} />}
        </div>
      )}
      {a?.blocked && (
        <p role="status" className="mt-2 text-sm text-warn">
          Done for today: {a.blocked}.
        </p>
      )}
      <More title={none ? "Set a limit" : `Your limits: ${dayText(day.rules)}`}>
        <RulesForm key={JSON.stringify([day.rules, day.next])} day={day} />
      </More>
      <Checklist />
    </Section>
  );
}

function RulesForm({ day }: { day: DayStatus }) {
  const start = day.next ?? day.rules;
  const [loss, setLoss] = useState(start.maxLossUsd != null ? String(start.maxLossUsd) : "");
  const [buys, setBuys] = useState(start.maxBuys != null ? String(start.maxBuys) : "");
  const [msg, setMsg] = useState("");
  const at = fmtClock(day.endsMs, undefined, { hour: "2-digit", minute: "2-digit" });
  async function save() {
    const r = readRules(loss, buys);
    if (typeof r === "string") return setMsg(r);
    try {
      setMsg((await setDayRules(r)) ? "Saved." : `Saved. What is looser begins at ${at}.`);
    } catch (e) {
      setMsg(errorText(e));
    }
  }
  return (
    <div className="space-y-3">
      <div className="grid grid-cols-2 gap-3">
        <Field label="Stop after a loss of, dollars">
          <input className={inputCls} inputMode="decimal" value={loss} placeholder="None" onChange={(e) => setLoss(e.target.value)} />
        </Field>
        <Field label="Most buys a day">
          <input className={inputCls} inputMode="numeric" value={buys} placeholder="None" onChange={(e) => setBuys(e.target.value)} />
        </Field>
      </div>
      {day.next && <p className="text-[13px] text-ink">From {at} on: {dayText(day.next)}.</p>}
      <p className="text-[13px] text-faint">
        Practice, demo and real money count each for itself, until {at} your time. At the loss limit your waiting buys are taken back; your holdings and their stops stay, and you can always sell. A stricter limit holds at once. A looser one begins the next day once you have traded. Autopilots have limits of their own.
      </p>
      <Button variant="secondary" size="sm" onClick={() => void save()}>
        Save day limits
      </Button>
      {msg && (
        <p role="status" className="text-[13px] text-muted">
          {msg}
        </p>
      )}
    </div>
  );
}

function Checklist() {
  const items = useChecklist();
  const [text, setText] = useState("");
  const add = () => {
    if (!text.trim()) return;
    saveChecklist([...items, text]);
    setText("");
  };
  return (
    <More title={items.length ? `Your checklist before a buy: ${plural(items.length, "line")}` : "A checklist before each buy"}>
      <div className="space-y-3">
        <p className="text-[13px] text-faint">You tick every line before a buy can be confirmed. Kept on this device only.</p>
        {items.length > 0 && (
          <ul className="space-y-1">
            {items.map((i) => (
              <li key={i} className="flex items-start justify-between gap-3 text-sm text-ink">
                <span className="min-w-0 break-words py-1.5">{i}</span>
                <Button variant="ghost" size="sm" aria-label={`Remove: ${i}`} onClick={() => saveChecklist(items.filter((x) => x !== i))}>
                  Remove
                </Button>
              </li>
            ))}
          </ul>
        )}
        {items.length < MAX_ITEMS && (
          <form
            className="grid grid-cols-[minmax(0,1fr)_auto] items-end gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              add();
            }}
          >
            <Field label="A line of your own">
              <input className={inputCls} value={text} maxLength={MAX_TEXT} onChange={(e) => setText(e.target.value)} />
            </Field>
            <Button type="submit" variant="secondary">
              Add
            </Button>
          </form>
        )}
        {items.length === 0 && (
          <Button variant="secondary" size="sm" onClick={() => saveChecklist(STARTER)}>
            Start with four lines
          </Button>
        )}
      </div>
    </More>
  );
}
