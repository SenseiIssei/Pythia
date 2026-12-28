// The latest reports of the company behind a share market, under the chart, and
// their marks for the chart itself. Asked for when such a market is opened and
// every five minutes while it is on screen.

import { useEffect, useState } from "react";
import { ExternalLink } from "lucide-react";
import { Button, Card, Chip, Field, Notice, inputCls } from "../design";
import { LoadingRows } from "../pagekit";
import { fmtDateTime } from "../lib/intl";
import { NextResults } from "./NextResults";
import { nextResults, noteGuess } from "../trading/results";
import { filingTitle, loadContact, reader, readFilings, saveContact, secPage, validContact, type Answer, type Company } from "../trading/filings";

const AGAIN = 5 * 60_000;
const DAY = 86_400_000;
const SHOWN = 6;
/** The engine sends older results along for the estimate; the list stays short. */
const MOST = 40;

export interface FilingsState {
  answer: Answer | null;
  contact: string;
  setContact: (s: string) => void;
}

/** Reads the filings of `company`; null for none switches it off. */
export function useFilings(company: Company | null): FilingsState {
  const [got, setGot] = useState<{ cik: number; answer: Answer } | null>(null);
  const [contact, setContact] = useState(loadContact);
  const cik = company?.cik;

  useEffect(() => {
    if (!company || !reader() || (reader() === "app" && !contact)) return;
    const ctrl = new AbortController();
    let timer = 0;
    let last = 0;
    const read = async () => {
      window.clearTimeout(timer);
      last = Date.now();
      const answer = await readFilings(company, contact, ctrl.signal);
      if (ctrl.signal.aborted) return;
      if (answer.state === "ok") noteGuess(company, nextResults(answer.list, last));
      // A list already here stays when a later look fails.
      setGot((old) => (answer.state !== "ok" && old?.cik === company.cik && old.answer.state === "ok" ? old : { cik: company.cik, answer }));
      // Without a contact on the server asking again changes nothing.
      if (answer.state !== "no-contact") timer = window.setTimeout(look, AGAIN);
    };
    const look = () => {
      if (!document.hidden) void read();
    };
    const onVisible = () => !document.hidden && Date.now() - last >= AGAIN && void read();
    void read();
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      ctrl.abort();
      window.clearTimeout(timer);
      document.removeEventListener("visibilitychange", onVisible);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cik, contact]);

  return {
    answer: got && got.cik === cik ? got.answer : null,
    contact,
    setContact: (s) => {
      saveContact(s);
      setGot(null);
      setContact(s);
    },
  };
}

const when = (t: number) => fmtDateTime(t, undefined, { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });

export function Filings({ company, state }: { company: Company; state: FilingsState }) {
  const [all, setAll] = useState(false);
  const { answer, contact, setContact } = state;
  const by = reader();
  const ask = by === "app" && (!contact || answer?.state === "refused");
  const list = answer?.state === "ok" ? answer.list.slice(0, MOST) : null;

  return (
    <Card title={`Reports from ${company.name}`}>
      <p className="text-[13px] leading-relaxed text-muted">
        What the company filed with the US stock market authority, the SEC. Often the source of the news that moves the price.{" "}
        <a href={secPage(company)} target="_blank" rel="noreferrer noopener" className="underline hover:text-ink">
          All at the SEC
        </a>
      </p>
      <NextResults key={company.cik} company={company} read={!!list} />

      {!by && (
        <p className="mt-2 text-[13px] leading-relaxed text-muted">
          The list and the marks on the chart come with the desktop app or a Chartaurus server of your own. The SEC asks every program for a contact address, and a web page cannot send one.
        </p>
      )}
      {answer?.state === "refused" && (
        <Notice tone="warning" className="mt-3" title="The SEC did not answer this request">
          It asks for a pause, or does not accept the contact address. Chartaurus tries again in five minutes.
        </Notice>
      )}
      {answer?.state === "failed" && (
        <Notice tone="warning" className="mt-3" title="No reports right now">
          The SEC cannot be reached. Chartaurus tries again in five minutes.
        </Notice>
      )}
      {answer?.state === "no-contact" && (
        <Notice className="mt-3" title="One setting is missing">
          The SEC wants a contact address with every program's request. Set PYTHIA_SEC_CONTACT to your e-mail address where your Chartaurus server runs.
        </Notice>
      )}
      {ask && <ContactForm key={contact} was={contact} onSave={setContact} />}
      {by && !answer && !ask && (
        <div className="mt-3">
          <LoadingRows rows={3} label="Reading the reports" />
        </div>
      )}

      {list && list.length === 0 && <p className="mt-3 text-[14px] text-muted">No reports among its latest filings.</p>}
      {list && list.length > 0 && (
        <>
          <ul className="mt-2 divide-y divide-line">
            {(all ? list : list.slice(0, SHOWN)).map((f) => (
              <li key={f.url}>
                <a href={f.url} target="_blank" rel="noreferrer noopener" className="flex items-start justify-between gap-3 rounded-control py-2.5 hover:bg-surface-2">
                  <span className="min-w-0">
                    <span className="block text-[15px] font-semibold leading-snug text-ink">
                      {filingTitle(f)} {Date.now() - f.t < DAY && <Chip tone="accent">New</Chip>}
                    </span>
                    <span className="block text-[13px] text-muted">
                      {when(f.t)}, form {f.form}
                    </span>
                  </span>
                  <ExternalLink size={15} aria-hidden className="mt-1 shrink-0 text-muted" />
                </a>
              </li>
            ))}
          </ul>
          {list.length > SHOWN && (
            <Button variant="secondary" size="sm" className="mt-2" onClick={() => setAll(!all)}>
              {all ? "Show fewer" : `Show all ${list.length}`}
            </Button>
          )}
          <p className="mt-3 text-[12px] leading-relaxed text-faint">
            Source: SEC EDGAR, times are your local time. This market is a perp on the share, not the share itself. Our lab tested buying large US shares after surprisingly good quarterly numbers: the
            gain could not be told from luck.
          </p>
        </>
      )}
    </Card>
  );
}

function ContactForm({ was, onSave }: { was: string; onSave: (s: string) => void }) {
  const [text, setText] = useState(was);
  const [tried, setTried] = useState(false);
  const clean = text.trim();
  const ok = validContact(clean);
  return (
    <form
      noValidate
      className="mt-3 flex flex-wrap items-start gap-3"
      onSubmit={(e) => {
        e.preventDefault();
        setTried(true);
        if (ok) onSave(clean);
      }}
    >
      <Field
        label="Your e-mail address, for the SEC"
        className="w-full max-w-md"
        hint="The SEC asks every program for a contact address. It is kept on this device and goes to the SEC only, never to us."
        error={tried && !ok ? "This does not look like an e-mail address." : undefined}
      >
        <input type="email" autoComplete="email" value={text} onChange={(e) => setText(e.target.value)} placeholder="you@example.com" className={inputCls} />
      </Field>
      <Button variant="secondary" type="submit" className="sm:mt-[26px]">
        Show reports
      </Button>
    </form>
  );
}
