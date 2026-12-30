// Headlines for the market under the chart. Reads only while this list is on
// screen and the window is visible: once when it opens, then after each quarter
// of an hour, when GDELT has put out new lists.

import { plural } from "../pagekit/format";
import { useEffect, useMemo, useState, useSyncExternalStore } from "react";
import { ExternalLink } from "lucide-react";
import { Button, Card, Chip, Notice, Segmented } from "../design";
import { LoadingRows } from "../pagekit";
import { fmtClock, fmtDateTime } from "../lib/intl";
import { marketKey, marketLabel, type MarketRef } from "../trading/feeds";
import { MAX_HOURS, MB_PER_HOUR, QUARTER, READY, canRead, lookFurther, newestQuarter, newsState, onNews, readNews, storiesAbout, storiesWide, type Story } from "../trading/news";
import { WIDE, matters, subjectOf, wideOf } from "../trading/newsWords";

const SHOWN = 8;
const MOST = 100;

/** Keeps the lists up to date and says what is there. */
function useNews() {
  const news = useSyncExternalStore(onNews, newsState, newsState);
  const { hours } = news;
  useEffect(() => {
    if (!canRead()) return;
    const ctrl = new AbortController();
    let timer = 0;
    const read = async () => {
      window.clearTimeout(timer);
      if (document.hidden) return;
      await readNews(matters, ctrl.signal);
      if (ctrl.signal.aborted) return;
      // The next quarter, or sooner when this one was not complete.
      const now = Date.now();
      const { failed, missing } = newsState();
      const wait = failed || missing.has(newestQuarter(now)) ? 3 * 60_000 : newestQuarter(now) + QUARTER + READY + 5_000 - now;
      timer = window.setTimeout(() => void read(), wait);
    };
    const onVisible = () => void read();
    void read();
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      ctrl.abort();
      window.clearTimeout(timer);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [hours]);
  return news;
}

const when = (t: number) => (Date.now() - t < 12 * 3_600_000 ? fmtClock(t, undefined, { hour: "2-digit", minute: "2-digit" }) : fmtDateTime(t, undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }));

export default function MarketNews({ market }: { market: MarketRef }) {
  const news = useNews();
  const key = marketKey(market);
  // `market` is described by `key`.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const [subject, wide] = useMemo(() => [subjectOf(market), wideOf(market)] as const, [key]);
  const own = useMemo(() => (subject ? storiesAbout(news.list, subject) : []), [news.list, subject]);
  const general = useMemo(() => storiesWide(news.list, wide, subject), [news.list, wide, subject]);
  const [pick, setPick] = useState<"own" | "general">("own");
  const [all, setAll] = useState(false);

  const show = subject ? pick : "general";
  const list = show === "own" ? own : general;
  const newest = news.read.size ? Math.max(...news.read) : null;
  const first = news.busy && news.read.size === 0;
  const loadMore = news.hours < MAX_HOURS;

  if (!canRead())
    return (
      <Card title="News">
        <p className="text-[14px] text-muted">This browser is too old to unpack the lists of headlines. The rest of the page works.</p>
      </Card>
    );
  return (
    <Card title={subject ? `News about ${subject.name}` : "News"}>
      <p className="text-[13px] leading-relaxed text-muted">
        Headlines picked by words, not checked by anyone. They get here 5 to 20 minutes after GDELT saw them, often later, so the price may have moved long before.
        {!subject && ` We have no search words for ${marketLabel(market)}, so these are the general ones.`}
      </p>
      {subject && (
        <div className="mt-3">
        <Segmented
          label="Which headlines"
          options={[
            { id: "own", label: `${subject.name} (${own.length})` },
            { id: "general", label: `${WIDE[wide].name} (${general.length})` },
          ]}
          value={pick}
          onChange={(p) => {
            setPick(p);
            setAll(false);
          }}
        />
        </div>
      )}
      {news.failed && (
        <Notice tone="warning" className="mt-3" title="The newest headlines could not be loaded">
          Chartaurus tries again in three minutes. What was read before stays.
        </Notice>
      )}
      {first && (
        <div className="mt-3">
          <LoadingRows rows={4} label="Reading the headlines of the last hour" />
        </div>
      )}
      {!first && list.length === 0 && news.read.size > 0 && (
        <p className="mt-3 text-[14px] text-muted">{news.hours === 1 ? "Nothing in the last hour." : `Nothing in the last ${news.hours} hours.`}</p>
      )}
      {!first && !news.failed && !news.busy && news.read.size === 0 && news.missing.size > 0 && (
        <p className="mt-3 text-[14px] text-muted">GDELT has not put out any lists for the last hour. Chartaurus looks again in three minutes.</p>
      )}
      {list.length > 0 && (
        <ul className="mt-2 divide-y divide-line">
          {list.slice(0, all ? MOST : SHOWN).map((s) => (
            <Row key={s.url} s={s} />
          ))}
        </ul>
      )}
      <div className="mt-2 flex flex-wrap items-center gap-2">
        {list.length > SHOWN && (
          <Button variant="secondary" size="sm" onClick={() => setAll(!all)}>
            {all ? "Show fewer" : `Show ${Math.min(MOST, list.length)}`}
          </Button>
        )}
        {news.read.size > 0 && loadMore && (
          <Button variant="secondary" size="sm" disabled={news.busy} onClick={lookFurther}>
            {news.busy ? "Reading" : `One hour further back (about ${MB_PER_HOUR} MB)`}
          </Button>
        )}
      </div>
      <p role="status" className="mt-3 text-[12px] leading-relaxed text-faint">
        {newest != null && `Read up to ${fmtClock(newest + 2 * 60_000, undefined, { hour: "2-digit", minute: "2-digit" })}, ${plural(news.hours, "hour")} back${news.missing.size ? `, ${news.missing.size} quarter hours are missing at the source` : ""}. `}
        Source:{" "}
        <a href="https://www.gdeltproject.org/" target="_blank" rel="noreferrer noopener" className="underline hover:text-ink">
          The GDELT Project
        </a>
        , new lists every quarter of an hour. English only. The time is the one the page gives, or when GDELT saw it. Price forecasts, buying tips and adverts are left out as far as words show them. The links lead to
        other people's sites.
      </p>
    </Card>
  );
}

function Row({ s }: { s: Story }) {
  return (
    <li>
      <a href={s.url} target="_blank" rel="noreferrer noopener nofollow" className="flex items-start justify-between gap-3 rounded-control py-2.5 hover:bg-surface-2">
        <span className="min-w-0">
          <span className="block break-words text-[15px] font-semibold leading-snug text-ink">
            {s.title} {Date.now() - s.t < 30 * 60_000 && <Chip tone="accent">New</Chip>}
          </span>
          <span className="block text-[13px] text-muted">
            {when(s.t)}, {s.site}
            {s.others > 0 && ` and ${plural(s.others, "more site")}`}
          </span>
        </span>
        <ExternalLink size={15} aria-hidden className="mt-1 shrink-0 text-muted" />
      </a>
    </li>
  );
}
