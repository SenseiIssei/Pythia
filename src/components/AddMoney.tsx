// Paying in and taking out, for one account: ways, fees, time and what goes
// wrong. Information only (../funding.ts); every row links to its source.

import { useState } from "react";
import { ExternalLink } from "lucide-react";
import { Card, Field, inputCls } from "../design";
import { fmtDay } from "../lib/intl";
import { getLanguage } from "../i18n/t";
import { FUNDING, READ_ON, guessBank, waysFor, type Bank, type Way } from "../funding";

const BANKS: { id: Bank; label: string }[] = [
  { id: "eu", label: "Europe (euro)" },
  { id: "uk", label: "United Kingdom" },
  { id: "us", label: "United States" },
  { id: "else", label: "Somewhere else" },
];

/** No fee, as an amount: "Free" would read as "available" in many languages. */
const ZERO: Record<Bank, string> = { eu: "€0", uk: "£0", us: "$0", else: "0" };

/** `venue`: the account whose guide is open; without it the person chooses. */
export function AddMoney({ venue }: { venue?: string }) {
  const [picked, setPicked] = useState(FUNDING[0].id);
  const [bank, setBank] = useState<Bank>(guessBank);
  const f = FUNDING.find((x) => x.id === (venue ?? picked));
  if (!f) return null;
  const ins = waysFor(f.in, bank);
  const outs = waysFor(f.out, bank);
  return (
    <Card title="Money in and out">
      <p className="text-sm leading-relaxed text-muted">You move money at the exchange or broker itself. Chartaurus cannot do it and never asks you to send it anything.</p>
      <div className="mt-3 grid gap-3 sm:grid-cols-2">
        {!venue && (
          <Field label="Account">
            <select className={inputCls} value={f.id} onChange={(e) => setPicked(e.target.value)}>
              {FUNDING.map((x) => (
                <option key={x.id} value={x.id}>
                  {x.label}
                </option>
              ))}
            </select>
          </Field>
        )}
        <Field label="Where is your bank?">
          <select className={inputCls} value={bank} onChange={(e) => setBank(e.target.value as Bank)}>
            {BANKS.map((x) => (
              <option key={x.id} value={x.id}>
                {x.label}
              </option>
            ))}
          </select>
        </Field>
      </div>
      <Ways title="Pay in" list={ins} zero={ZERO[bank]} />
      <Ways title="Take out" list={outs} zero={ZERO[bank]} />
      {ins.length === 0 && outs.length === 0 && <p className="mt-4 text-sm text-ink">We found no fees we could confirm for this. Its own page shows what is open to you.</p>}
      {f.also && <p className="mt-3 text-[13px] leading-relaxed text-muted">{f.label} may offer more, depending on your country: {f.also}. The fee shows before you pay.</p>}
      <h3 className="mb-1 mt-4 text-sm font-semibold text-ink">Watch out</h3>
      <ul className="list-disc space-y-1.5 ps-5 text-sm text-muted">
        {f.traps.map((t) => (
          <li key={t}>{t}</li>
        ))}
        <li>Send a small amount first and wait until it has arrived.</li>
      </ul>
      <p className="mt-4 text-[13px] leading-relaxed text-faint">
        As of {fmtDay(READ_ON, undefined, { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" })}. Fees change, so check them{" "}
        <a href={f.page} target="_blank" rel="noreferrer noopener" className="underline hover:text-ink">
          on the page of {f.label}
        </a>{" "}
        before you send money.
      </p>
    </Card>
  );
}

function Ways({ title, list, zero }: { title: string; list: readonly Way[]; zero: string }) {
  if (list.length === 0) return null;
  const countries = list.some((w) => w.only) ? new Intl.DisplayNames([getLanguage(), "en"], { type: "region" }) : null;
  return (
    <>
      <h3 className="mb-1 mt-4 text-sm font-semibold text-ink">{title}</h3>
      <ul className="divide-y divide-line">
        {list.map((w) => (
          <li key={w.way} className="flex items-baseline gap-3 py-2 text-sm">
            <span className="min-w-0 flex-1 text-ink">
              {w.way}
              {w.only && <span className="text-muted"> ({countries?.of(w.only)})</span>}
              {w.takes && <span className="block text-[13px] text-muted">{w.takes}</span>}
            </span>
            <span className={`tabular shrink-0 text-end ${w.free ? "font-semibold text-up" : "text-ink"}`}>{w.free ? zero : (w.fee ?? "Shown before you pay")}</span>
            <a href={w.page} target="_blank" rel="noreferrer noopener" aria-label={`Where this is written: ${w.way}`} title="Where this is written" className="shrink-0 self-center text-faint hover:text-ink">
              <ExternalLink size={14} aria-hidden />
            </a>
          </li>
        ))}
      </ul>
    </>
  );
}
