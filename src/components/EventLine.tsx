// One line on the chart page about the next official release: a mention from a
// day before, a warning in the last hour. It sleeps until the next of these
// moments instead of counting down.

import { useEffect, useState } from "react";
import { CalendarClock } from "lucide-react";
import { Notice } from "../design";
import { fmtClock } from "../lib/intl";
import { openPage } from "../navigate";
import { HOUR, daysAway, eventNames, eventState } from "../trading/events";

export function EventLine() {
  const [now, setNow] = useState(Date.now);

  useEffect(() => {
    let timer = 0;
    const look = () => {
      window.clearTimeout(timer);
      const t = Date.now();
      setNow(t);
      const { next } = eventState(t);
      // At most half a day: the day's name in the sentence changes too, and timers cannot be very long.
      timer = window.setTimeout(look, Math.min(next - t, 12 * HOUR) + 50);
    };
    // A sleeping computer stops timers.
    const onVisible = () => !document.hidden && look();
    look();
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      window.clearTimeout(timer);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, []);

  const { state } = eventState(now);
  if (!state) return null;
  const { phase, events } = state;
  const time = fmtClock(events[0].t, undefined, { hour: "2-digit", minute: "2-digit" });
  const link = (
    <button type="button" className="underline hover:text-ink" onClick={() => openPage("calendar")}>
      Calendar
    </button>
  );
  if (phase === "ahead")
    return (
      <p className="px-1 text-[13px] leading-relaxed text-muted">
        <CalendarClock size={14} aria-hidden className="mr-1.5 inline align-[-2px]" />
        Next: <span className="font-semibold text-ink">{eventNames(events)}</span>, {daysAway(events[0].t, now)} at {time}. {link}
      </p>
    );
  return (
    <Notice tone="warning" icon={CalendarClock} title={phase === "soon" ? `${eventNames(events)} at ${time}` : `${eventNames(events)} came out at ${time}`}>
      Prices often jump around this moment, in either direction. Buying and selling can cost more than usual, and a stop can fill well past its price. {link}
    </Notice>
  );
}
