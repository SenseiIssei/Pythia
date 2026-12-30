// Ideas: what stands out by fixed rules when an hour ends, facts about one's
// own positions, and an honest count of how the ideas did (src/ideas).

import { lower } from "../i18n/t";
import { useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";
import { Lightbulb, Info, TriangleAlert } from "lucide-react";
import { Card, Change, List, ListRow, Notice, Page, changeTone } from "../design";
import { ago } from "../design/format";
import { LoadingRows, More, Nothing, Section } from "../pagekit";
import { HonestNote } from "../components/HonestNote";
import { REAL_VENUES } from "../account";
import { fmtClock } from "../lib/intl";
import { walletSnapshot } from "../live";
import { openPage } from "../navigate";
import { useStore } from "../store";
import { SOURCE_NAME, SOURCE_URL } from "../trading/feeds";
import { allEvents } from "../trading/events";
import { companyNames } from "../trading/filings";
import { coinOf, holdNow, type Holding } from "../trading/portfolio";
import { pricesNow } from "../trading/portfolioPrices";
import { allExpected, inNewYork, known, onKnown } from "../trading/results";
import { NO_EDGE_TEXT } from "../ideas/evidence";
import { IdeaSheet } from "../ideas/IdeaSheet";
import { ENOUGH, scoreOf, total, useIdeaLog, type Idea } from "../ideas/log";
import { ownNotes, soonNotes } from "../ideas/own";
import { HOLD, HOUR, RULES, STOP, TARGET } from "../ideas/rules";
import { MOST_NEW, NOTHING_YET, running, watchIdeas, type IdeasView } from "../ideas/watch";
import { RULE_NAME, coinName, percent, resultText, scoreText, whatText } from "../ideas/words";

const clock = (t: number) => fmtClock(t, undefined, { hour: "2-digit", minute: "2-digit" });
/** An idea this old is no longer listed as new. */
const NEW = 6 * HOUR;
/** The accounts are read again when the page is opened after this long. */
const ACCOUNT_AGE = 10 * 60_000;

/** What the connected real accounts hold. Read when the page opens, not in between. */
function useHoldings(connected: boolean): Holding[] | null {
  const [list, setList] = useState<Holding[] | null>(null);
  const at = useRef(0);
  useEffect(() => {
    if (!connected || Date.now() - at.current < ACCOUNT_AGE) return;
    const ctrl = new AbortController();
    void (async () => {
      try {
        const { accounts } = await walletSnapshot();
        const prices = await pricesNow([...new Set(accounts.flatMap((a) => (a.practice ? [] : a.balances.map((b) => coinOf(b.asset, a)))))], ctrl.signal);
        if (ctrl.signal.aborted) return;
        at.current = Date.now();
        setList(holdNow(accounts, (c) => prices.get(c) ?? null).holdings);
      } catch {
        // The notes about the accounts are missing; Portfolio says why.
      }
    })();
    return () => ctrl.abort();
  }, [connected]);
  return connected ? list : null;
}

export function Ideas() {
  const { positions, hand, live, markets, cryptoCostVenue } = useStore();
  const log = useIdeaLog();
  const results = useSyncExternalStore(onKnown, known);
  const [view, setView] = useState<IdeasView>(NOTHING_YET);
  const [picked, setPicked] = useState<string | null>(null);
  useEffect(() => watchIdeas(cryptoCostVenue, setView), [cryptoCostVenue]);
  // A sheet lies above every page, so it goes when this one does.
  useEffect(() => () => setPicked(null), []);
  const holdings = useHoldings(REAL_VENUES.some((v) => live.connected.includes(v)));

  const now = Date.now();
  const { scan } = view;
  const open = running(log, now);
  const fresh = open.filter((x) => now - x.at < NEW);
  const older = open.filter((x) => now - x.at >= NEW);
  const ended = useMemo(() => [...log.open.filter((x) => x.r).sort((a, b) => b.at - a.at), ...log.done].slice(0, 30), [log]);
  const idea = picked ? [...log.open, ...log.done].find((x) => x.id === picked) : undefined;
  const score = scoreText(total(log));
  const soon = allEvents().filter((e) => e.t > now && e.t <= now + 24 * HOUR);

  const own = useMemo(() => ownNotes({ positions, hand, holdings, marketOf: (coin) => view.now.get(`binance:${coin}USDT`) }), [positions, hand, holdings, view.now]);
  // The positions change with every price; the dates only with what is held, and once an hour.
  const shares = [...(holdings ?? []).filter((h) => h.kind === "share").map((h) => h.name), ...positions.filter((p) => p.venue === "alpaca").map((p) => p.symbol)].join(" ");
  const dates = useMemo(() => {
    const names = new Map(companyNames());
    const at = Date.now();
    const { day } = inNewYork(at);
    return soonNotes(allEvents(), allExpected(results, day), new Set(shares.split(" ").flatMap((t) => names.get(t) ?? [])), day, at, clock);
  }, [shares, results, scan.readAt]);
  const notes = [...own, ...dates];

  /** The price of the last look, once an hour. */
  const lastOf = (x: Idea) => {
    const price = view.now.get(x.m)?.price;
    return price != null && scan.readAt != null ? { price, at: clock(scan.readAt) } : null;
  };

  const row = (x: Idea) => {
    // Until the next look there is no newer price than its own.
    const last = lastOf(x);
    const since = last && scan.readAt! > x.at ? (last.price / x.p - 1) * 100 : null;
    return (
      <ListRow
        key={x.id}
        ticker={coinName(x.m)}
        title={`${coinName(x.m)}: ${RULE_NAME[x.rule]}`}
        subtitle={
          <>
            <span className="block whitespace-normal text-ink">{whatText(x)}</span>
            <span className="block">Noted {ago(x.at)}</span>
          </>
        }
        onClick={() => setPicked(x.id)}
        right={since != null ? <Change pct={since} tone={changeTone(since)} size="sm" /> : undefined}
        rightSub={since != null ? <span className="text-faint">since then</span> : undefined}
      />
    );
  };

  return (
    <Page title="Ideas" subtitle="What stands out right now, found by fixed rules each time an hour ends. Facts, not advice. You decide.">
      <Card title="How the ideas did so far">
        <p className="text-[15px] leading-relaxed text-ink">{score}</p>
        <p className="mt-1.5 text-[13px] leading-relaxed text-muted">{NO_EDGE_TEXT}</p>
      </Card>

      {notes.length > 0 && (
        <Section title="Your positions and dates">
          <List className="-my-2">
            {notes.map((n) => (
              <ListRow key={n.id} icon={n.tone === "warn" ? TriangleAlert : Info} title={<span className="whitespace-normal">{n.title}</span>} subtitle={<span className="whitespace-normal">{n.text}</span>} onClick={() => openPage(n.page)} />
            ))}
          </List>
        </Section>
      )}

      <Section
        title="New ideas"
        hint={
          <span role="status">
            {scan.reading
              ? scan.readAt == null && scan.total > 0
                ? `Reading ${scan.done} of ${scan.total} coins`
                : "Reading the candles"
              : scan.nextAt != null && !scan.error && `Next look at ${clock(scan.nextAt)}`}
          </span>
        }
      >
        {scan.error && <Notice tone="warning">{scan.error} It tries again by itself.</Notice>}
        {fresh.length > 0 ? (
          <List className="-my-2">{fresh.map(row)}</List>
        ) : scan.readAt == null ? (
          !scan.error && <LoadingRows rows={3} label="Reading the candles" />
        ) : (
          <Nothing icon={Lightbulb} title="Nothing stands out">
            No rule fitted in the last hour. That is normal, and no trade costs nothing.
          </Nothing>
        )}
      </Section>

      {(older.length > 0 || ended.length > 0) && (
        <Card>
          {older.length > 0 && (
            <More title={`Still running (${older.length})`}>
              <List>{older.map(row)}</List>
            </More>
          )}
          {ended.length > 0 && (
            <More title={`Ended lately (${ended.length})`}>
              <List>
                {ended.map((x) => (
                  <ListRow
                    key={x.id}
                    ticker={coinName(x.m)}
                    title={`${coinName(x.m)}: ${RULE_NAME[x.rule]}`}
                    subtitle={
                      <>
                        <span className="block whitespace-normal">{resultText(x)}</span>
                        <span className="block whitespace-normal">
                          Random entry, {coinName(x.twin.m)}: {lower(resultText({ ...x, r: x.twin.r }))}
                        </span>
                      </>
                    }
                    onClick={() => setPicked(x.id)}
                  />
                ))}
              </List>
            </More>
          )}
        </Card>
      )}

      <Card>
        <More title="How it works">
          <div className="space-y-2.5 text-[14px] leading-relaxed text-muted">
            <p>
              It reads the 60 coins with the most trading, 1 hour candles, and looks at the last closed one: breakouts, chart patterns, yesterday&apos;s high, big moves, volume and a turning trend. It notes at most{" "}
              {MOST_NEW} an hour, those where costs take the least. No AI is involved. It rests while this page is not open.
            </p>
            <p>
              Entry is the price at that moment. The stop is {STOP} usual hours of movement below it, the target {TARGET} above. After {HOLD / 24} days an idea is closed at the price of then. When stop and target fall into the same hour it
              counts as the stop.
            </p>
            <p>
              Next to each idea stands the same bet on a coin drawn by lot at the same moment. Only that comparison says whether the rules are worth something. Costs are those of your exchange, for both sides. Every idea shown here is counted.
              {log.lost > 0 && ` ${log.lost} could not be followed to the end, because their prices were no longer there.`}
            </p>
            <ul className="space-y-1.5">
              {RULES.map((r) => {
                const s = scoreOf([log.sums[r]]);
                return (
                  <li key={r}>
                    <span className="text-ink">{RULE_NAME[r]}:</span>{" "}
                    {s ? `${s.n} finished, target ${percent(s.hit, 0)}, random ${percent(s.twinHit, 0)}, ${percent(s.net)} on average after costs${s.n < ENOUGH ? ". Too few to judge" : ""}` : "none finished yet"}
                  </li>
                );
              })}
            </ul>
            <p>
              Prices:{" "}
              <a href={SOURCE_URL.binance} target="_blank" rel="noreferrer noopener" className="underline hover:text-ink">
                {SOURCE_NAME.binance}
              </a>
              , for your personal use. Your exchange can differ a little. The ideas stay on this device.
            </p>
          </div>
        </More>
      </Card>
      <HonestNote />
      {idea && <IdeaSheet key={idea.id} idea={idea} last={lastOf(idea)} markets={markets} soon={soon} score={score} onClose={() => setPicked(null)} />}
    </Page>
  );
}
