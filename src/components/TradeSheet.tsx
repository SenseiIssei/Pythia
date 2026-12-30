// One finished trade and what the person has to say about it: the setup, the
// mistakes and a note. These make the journal worth more than an account
// statement.

import { useEffect, useState } from "react";
import { Button, Chip, Field, List, Sheet, inputCls, money, signedMoney } from "../design";
import { Row } from "../pagekit";
import { fmtDateTime, fmtNumber } from "../lib/intl";
import { _t } from "../i18n/t";
import { MISTAKES, cleanMistakes, type JournalTrade } from "../trading/journal";
import { baseOf, marketLabel, parseMarketKey } from "../trading/feeds";
import { parseAmount } from "../trading/planState";

/** "$12.30", "12.30 EUR"; coins get the digits they need. */
export function cash(n: number, cur: string, signed = false): string {
  if (cur === "USD") return signed ? signedMoney(n) : money(n);
  const coin = !/^(EUR|GBP|CHF|JPY|TRY|AUD|CAD)$/.test(cur);
  const abs = fmtNumber(Math.abs(n), "en-US", coin ? { maximumSignificantDigits: 5 } : { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  return `${n < 0 ? "\u2212" : signed && n > 0 ? "+" : ""}${abs} ${cur}`;
}

/** "binance:BTCUSDT" reads "BTC/USDT"; names out of a file stay as they are. */
export function marketName(m: string): string {
  const ref = parseMarketKey(m);
  return ref ? marketLabel(ref) : m;
}

export function marketTicker(m: string): string {
  const ref = parseMarketKey(m);
  return ref ? baseOf(ref) : m;
}

export const tradeWhen = (t: number) => fmtDateTime(t, undefined, { day: "numeric", month: "short", year: "2-digit", hour: "2-digit", minute: "2-digit" });

const digits = (n: number) => fmtNumber(n, "en-US", { maximumSignificantDigits: 8 });

export type TradeWords = Pick<JournalTrade, "setup" | "mistakes" | "note" | "risk">;

export function TradeSheet({ trade, setups, mistakes, onSave, onDelete, onClose }: { trade: JournalTrade | null; setups: string[]; mistakes: string[]; onSave: (id: string, w: TradeWords) => void; onDelete: (id: string) => void; onClose: () => void }) {
  const [setup, setSetup] = useState("");
  const [picked, setPicked] = useState<string[]>([]);
  const [own, setOwn] = useState("");
  const [note, setNote] = useState("");
  const [risk, setRisk] = useState("");

  useEffect(() => {
    if (!trade) return;
    setSetup(trade.setup);
    setPicked(trade.mistakes);
    setOwn("");
    setNote(trade.note);
    setRisk(trade.risk != null ? String(Number(trade.risk.toFixed(2))) : "");
  }, [trade]);

  if (!trade) return null;
  const offered = [...new Set([...MISTAKES, ...mistakes, ...picked])];
  const toggle = (m: string) => setPicked((l) => (l.includes(m) ? l.filter((x) => x !== m) : [...l, m]));
  const riskNumber = risk.trim() === "" ? null : parseAmount(risk);
  const badRisk = riskNumber != null && !(riskNumber > 0);

  return (
    <Sheet
      open
      onClose={onClose}
      title={`${trade.side === "long" ? "Bought" : "Short"} ${marketName(trade.market)}`}
      footer={
        <div className="flex gap-2">
          <Button
            full
            disabled={badRisk}
            onClick={() => {
              onSave(trade.id, { setup: setup.trim(), mistakes: cleanMistakes([...picked, own]), note: note.trim(), risk: riskNumber });
              onClose();
            }}
          >
            Save
          </Button>
          <Button
            variant="ghost"
            onClick={() => {
              onDelete(trade.id);
              onClose();
            }}
          >
            Delete
          </Button>
        </div>
      }
    >
      <List>
        <Row label="After costs" value={cash(trade.net, trade.cur, true)} tone={trade.net >= 0 ? "up" : "down"} sub={`${cash(trade.gross, trade.cur, true)} before costs, costs ${cash(trade.costs, trade.cur)}`} />
        <Row label="In" value={digits(trade.entry)} sub={tradeWhen(trade.entryT)} />
        <Row label="Out" value={digits(trade.exit)} sub={tradeWhen(trade.exitT)} />
        <Row label="Quantity" value={digits(trade.qty)} />
      </List>
      <div className="mt-3 space-y-4">
        <Field label="Setup" hint="Why you took it, in a word or two. The same word every time, so trades can be compared.">
          <input list="pythia-setups" maxLength={40} autoComplete="off" value={setup} onChange={(e) => setSetup(e.target.value)} placeholder="Breakout" className={inputCls} />
        </Field>
        <datalist id="pythia-setups">
          {setups.map((s) => (
            <option key={s} value={s} />
          ))}
        </datalist>
        <div>
          <p className="mb-1.5 text-[13px] font-medium text-muted">Mistakes</p>
          <div role="group" aria-label="Mistakes" className="flex flex-wrap gap-2">
            {offered.map((m) => (
              <Chip key={m} selected={picked.includes(m)} onClick={() => toggle(m)}>
                {_t(m)}
              </Chip>
            ))}
          </div>
          <input aria-label="Another mistake" maxLength={40} autoComplete="off" value={own} onChange={(e) => setOwn(e.target.value)} placeholder="Another one" className={`${inputCls} mt-2`} />
        </div>
        <Field label="Risk" hint="What the stop would have cost. Leave it empty if there was none." error={badRisk ? "A number above zero" : undefined}>
          <input inputMode="decimal" autoComplete="off" value={risk} onChange={(e) => setRisk(e.target.value)} className={`${inputCls} tabular`} />
        </Field>
        <Field label="Note">
          <textarea rows={3} maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} className={inputCls} />
        </Field>
      </div>
    </Sheet>
  );
}
