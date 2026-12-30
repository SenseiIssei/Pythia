import { _t } from "../i18n/t";
import { useEffect, useState } from "react";
import { BellPlus, BellRing, ScanSearch, Trash2 } from "lucide-react";
import { Badge, Button, Card, List, ListRow, Notice, Page, Toggle } from "../design";
import { Nothing, SwitchRow } from "../pagekit";
import { HonestNote } from "../components/HonestNote";
import { setChartMarket } from "../components/ChartToolbar";
import { isTauri } from "../engine";
import { fmtDateTime } from "../lib/intl";
import { openPage } from "../navigate";
import { dropAway, hasServer, readAway, removeBoth, switchBoth, type AwayAlarm } from "../trading/alarmAway";
import { clearFired, setNotify, useAlarms, type Alarm, type Fired } from "../trading/alarmStore";
import { SENT_LABEL, firedText, labelOf, ruleText } from "../trading/alarms";
import { baseOf, parseMarketKey, type Timeframe } from "../trading/feeds";
import { SHOWN_CANDLES } from "../trading/scanner";

const when = (t: number) => fmtDateTime(t, undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
const LOG_ROWS = 20;

function openMarket(market: string, tf: Timeframe) {
  if (market) {
    setChartMarket(market, tf);
    openPage("chart");
  } else openPage("scanner");
}

const tickerOf = (market: string) => {
  const m = parseMarketKey(market);
  return m ? { ticker: baseOf(m) } : { icon: ScanSearch };
};

export function Alarms() {
  const { alarms, log, notify } = useAlarms();
  const [problem, setProblem] = useState<string | null>(null);
  const [blocked, setBlocked] = useState(false);
  /** What the own server watches; null without one or while it does not answer. */
  const [there, setThere] = useState<AwayAlarm[] | null>(null);
  useEffect(() => {
    if (!hasServer()) return;
    let ended = false;
    readAway().then(
      (s) => !ended && setThere(s.alarms),
      () => {},
    );
    return () => {
      ended = true;
    };
  }, []);
  const elsewhere = (there ?? []).filter((a) => a.on && !alarms.some((x) => x.id === a.id));
  const dropElsewhere = async (id: string) => {
    const why = await dropAway(id);
    setProblem(why);
    if (!why) setThere((l) => l && l.filter((a) => a.id !== id));
  };
  const canNotify = typeof Notification !== "undefined";

  const askDevice = async (on: boolean) => {
    if (!on) return setNotify(false);
    const ok = (await Notification.requestPermission()) === "granted";
    setBlocked(!ok);
    setNotify(ok);
  };

  return (
    <Page title="Price alerts" subtitle="Tells you when a price, an indicator or the scanner reaches what you set. It never buys or sells.">
      {problem && <Notice tone="warning">{problem}</Notice>}
      <Card
        title="Your alerts"
        right={
          alarms.length > 0 && <Button size="sm" variant="secondary" icon={BellPlus} onClick={() => openPage("chart")}>
            On the chart
          </Button>
        }
      >
        {alarms.length === 0 ? (
          <Nothing
            icon={BellRing}
            title="No alerts yet"
            action={
              <span className="flex flex-wrap justify-center gap-2">
                <Button size="sm" onClick={() => openPage("chart")}>
                  Set one on the chart
                </Button>
                <Button size="sm" variant="secondary" onClick={() => openPage("scanner")}>
                  Open the Scanner
                </Button>
              </span>
            }
          >
            Example: tell me when Bitcoin rises above a price. On the chart, press Alert above the candles. In the Scanner, one switch tells you about every new hit.
          </Nothing>
        ) : (
          <List>
            {[...alarms].reverse().map((a) => (
              <AlarmRow key={a.id} a={a} done={!a.repeat && log.some((f) => f.key.startsWith(`${a.id}:`))} onProblem={setProblem} />
            ))}
          </List>
        )}
      </Card>

      {elsewhere.length > 0 && (
        <Card title="On your server, set on another device">
          <List>
            {elsewhere.map((a) => (
              <div key={a.id} className="flex items-center gap-1">
                <div className="min-w-0 flex-1">
                  <ListRow {...tickerOf(a.market)} title={labelOf(a.market)} subtitle={<span className="text-ink">{ruleText(a.rule)}</span>} onClick={() => openMarket(a.market, "tf" in a.rule ? a.rule.tf : "5m")} />
                </div>
                <Delete label={`${labelOf(a.market)}: ${ruleText(a.rule)}`} onClick={() => void dropElsewhere(a.id)} />
              </div>
            ))}
          </List>
        </Card>
      )}

      {log.length > 0 && (
        <Card
          title="Went off"
          right={
            <Button size="sm" variant="ghost" onClick={clearFired}>
              Clear list
            </Button>
          }
        >
          <List>
            {log.slice(0, LOG_ROWS).map((f) => (
              <FiredRow key={f.key} f={f} />
            ))}
          </List>
        </Card>
      )}

      <Card title="Where they reach you">
        <p className="text-[14px] leading-relaxed text-muted">
          In this window, and in the chat you connected for Chartaurus&apos;s other messages: {isTauri() ? "the webhook under Settings" : "Telegram, Discord or Slack"}. Its quiet hours, mute and switches count here too.{" "}
          <button type="button" className="underline hover:text-ink" onClick={() => openPage(isTauri() ? "settings" : "notifications")}>
            {isTauri() ? "Open Settings" : "Open Notifications"}
          </button>
        </p>
        {canNotify && (
          <SwitchRow
            label="Also as a notification of this device"
            hint={blocked ? "This device does not allow it for Chartaurus. You can change that in its settings." : "The device may ask once whether Chartaurus may."}
            on={notify}
            onChange={(on) => void askDevice(on)}
          />
        )}
        <p className="mt-2 text-[14px] leading-relaxed text-muted">
          The prices are watched on this device, straight from the exchange, for as long as Chartaurus is open{isTauri() ? ", also in the tray" : ", also in a background tab"}. Closed or asleep, it sees nothing: the next time it
          runs it reads what it missed and tells you late, with the time it happened. {hasServer() ? "An alert set with \"Also when this device is off\" is watched by your server too. " : isTauri() ? "With this computer off, nobody watches. " : ""} The scanner looks back {SHOWN_CANDLES} candles at most. So do not rely on an alert in place of a stop order at your exchange.
        </p>
      </Card>
      <HonestNote />
    </Page>
  );
}

function AlarmRow({ a, done, onProblem }: { a: Alarm; done: boolean; onProblem: (p: string | null) => void }) {
  const r = a.rule;
  const name = r.kind === "scan" ? _t("Scanner") : labelOf(a.market);
  return (
    <div className="flex items-center gap-1">
      <div className="min-w-0 flex-1">
        <ListRow
          {...tickerOf(a.market)}
          title={name}
          subtitle={
            <>
              <span className="text-ink">{ruleText(r)}</span>
              <span className="block">{a.on ? `${a.repeat ? "Every time" : "Once"}${a.away ? ", also when this device is off" : ""}` : done ? "Went off, so it is off now" : "Off"}</span>
            </>
          }
          onClick={() => openMarket(a.market, "tf" in r ? r.tf : "5m")}
        />
      </div>
      <Toggle label={`${name}: ${ruleText(r)}`} on={a.on} onChange={(on) => void switchBoth(a, on).then(onProblem)} />
      <Delete label={`${name}: ${ruleText(r)}`} onClick={() => void removeBoth(a).then(onProblem)} />
    </div>
  );
}

function Delete({ label, onClick }: { label: string; onClick: () => void }) {
  return (
    <button type="button" aria-label={`Delete ${label}`} title="Delete" onClick={onClick} className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-full text-muted hover:bg-surface-2 hover:text-ink">
      <Trash2 size={16} aria-hidden />
    </button>
  );
}

function FiredRow({ f }: { f: Fired }) {
  const { title, body } = firedText(f);
  const bad = f.sent === "failed" || f.sent === "limit";
  return (
    <ListRow
      {...tickerOf(f.market)}
      title={title}
      subtitle={
        <>
          {body}
          <span className="mt-1 flex flex-wrap items-center gap-2">
            {when(f.at)} <Badge tone={bad ? "warn" : f.sent === "sent" ? "good" : "neutral"}>{SENT_LABEL[f.sent]}</Badge>
          </span>
        </>
      }
      onClick={() => openMarket(f.market, "tf" in f.what ? (f.what.tf as Timeframe) : "5m")}
    />
  );
}
