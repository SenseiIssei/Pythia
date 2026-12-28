// Watches the price alerts for as long as one is on, whatever page is open,
// and shows in the window when one goes off. Without an alert it does nothing
// and the code that watches is not even loaded.

import { useEffect, useRef, useState } from "react";
import { BellRing, X } from "lucide-react";
import { fmtDateTime } from "../lib/intl";
import { useKeepOpen } from "../keepOpen";
import { openPage } from "../navigate";
import { useAlarms } from "../trading/alarmStore";
import { firedText } from "../trading/alarms";

/** Older than this when shown: it happened while Chartaurus was closed or asleep. */
const LATE = 180_000;

export function AlarmHost() {
  const { alarms, log } = useAlarms();
  const any = alarms.some((a) => a.on);
  useEffect(() => {
    if (!any) return;
    let stop: (() => void) | null = null;
    let ended = false;
    import("../trading/alarmWatch").then(
      (m) => {
        if (!ended) stop = m.watchAlarms();
      },
      () => {},
    );
    return () => {
      ended = true;
      stop?.();
    };
  }, [any]);

  // Only what goes off from now on; the rest stands on the page.
  const known = useRef(new Set(log.map((f) => f.key)));
  const [seen, setSeen] = useState(0);
  const fresh = log.filter((f) => !known.current.has(f.key));
  void seen;
  // Watching needs the page, and what went off should still be there when the person comes back.
  useKeepOpen(any || fresh.length > 0);
  if (fresh.length === 0) return null;
  const close = () => {
    log.forEach((f) => known.current.add(f.key));
    setSeen((n) => n + 1);
  };
  const { title, body } = firedText(fresh[0]);
  return (
    <div role="alert" className="fixed bottom-24 right-4 z-50 flex w-[min(360px,calc(100vw-32px))] items-start gap-3 rounded-card bg-surface p-4 shadow-pop md:bottom-6 md:right-6">
      <BellRing size={18} aria-hidden className="mt-0.5 shrink-0 text-warn" />
      <button
        type="button"
        className="min-w-0 flex-1 text-left"
        onClick={() => {
          close();
          openPage("alarms");
        }}
      >
        <span className="block text-[15px] font-semibold text-ink">{title}</span>
        <span className="mt-0.5 block text-[13px] leading-snug text-muted">{body}</span>
        {Date.now() - fresh[0].at > LATE && <span className="mt-0.5 block text-[13px] leading-snug text-muted">Happened {fmtDateTime(fresh[0].at, undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" })}</span>}
        {fresh.length > 1 && <span className="mt-1 block text-[13px] text-muted">and {fresh.length - 1} more</span>}
      </button>
      <button type="button" aria-label="Close" onClick={close} className="-m-1.5 inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-muted hover:bg-surface-2 hover:text-ink">
        <X size={16} aria-hidden />
      </button>
    </div>
  );
}
