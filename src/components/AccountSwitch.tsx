// The account in the top bar, on every page: which money an order would use,
// and the way to another one.

import { useState } from "react";
import { ChevronDown, ShieldCheck, TriangleAlert, Wallet } from "lucide-react";
import { Badge, Button, Notice, Sheet } from "../design";
import { ACCOUNT_WORD, REAL_VENUES, accountFor, accountState, chooseAccount, useChosenAccount } from "../account";
import { liveMode } from "../live";
import { openPage } from "../navigate";
import { useStorePick } from "../store";
import { NO_HAND, type TicketRoute } from "../ticket";
import { exchangeName } from "../venueNames";

const WHAT: Record<TicketRoute, string> = {
  live: "Your own money at your exchange or broker.",
  demo: "The exchange's own test account. Real order book, virtual money.",
  paper: "Practice money inside Chartaurus, on real prices.",
};

export function AccountSwitch() {
  const { live, liveOn, cryptoCostVenue } = useStorePick((s) => ({
    live: { connected: s.live.connected, demoVenues: s.live.demoVenues },
    liveOn: (s.hand ?? NO_HAND).liveOn,
    cryptoCostVenue: s.cryptoCostVenue,
  }));
  const [open, setOpen] = useState(false);
  const pick = useChosenAccount();
  const none = liveMode() === "none";
  const account = none ? "paper" : accountFor(pick, live);
  const now = accountState(account, live, liveOn);
  const Icon = now.on ? TriangleAlert : account === "paper" ? ShieldCheck : Wallet;
  const at = REAL_VENUES.filter((v) => live.connected.includes(v)).map((v) => exchangeName(v === "crypto" ? cryptoCostVenue : v));
  const go = (page: "connect" | "trade") => {
    setOpen(false);
    openPage(page);
  };
  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        aria-label={`Account: ${now.label}. Change it`}
        title={now.detail}
        className={`inline-flex h-8 items-center gap-1.5 whitespace-nowrap rounded-control px-2.5 sm:h-7 text-[13px] font-semibold ${now.on ? "bg-down text-on-down" : account === "paper" ? "bg-up/10 text-up" : "bg-accent/10 text-accent"}`}
      >
        <Icon size={14} aria-hidden />
        {now.label}
        <ChevronDown size={13} aria-hidden />
      </button>
      {open && (
        <Sheet
          open
          onClose={() => setOpen(false)}
          title="Which account do you trade with?"
          footer={
            <Button full variant="secondary" onClick={() => go("connect")}>
              Connect an account
            </Button>
          }
        >
          {none ? (
            <Notice tone="info" title="The browser version only practises">
              Your own account needs the desktop app, or a backend of your own.
            </Notice>
          ) : (
            <div role="radiogroup" aria-label="Account" className="space-y-2">
              {(["live", "demo", "paper"] as const).map((a) => {
                const s = accountState(a, live, liveOn);
                return (
                  <button
                    key={a}
                    type="button"
                    role="radio"
                    aria-checked={a === account}
                    onClick={() => {
                      chooseAccount(a);
                      if (a === "live" && !at.length) go("connect");
                      else if (a === "live" && !s.on) go("trade");
                      else setOpen(false);
                    }}
                    className={`w-full rounded-control border px-3 py-2.5 text-start hover:bg-surface-2 ${a === account ? "border-primary" : "border-line"}`}
                  >
                    <span className="flex items-center gap-2 text-[15px] font-semibold text-ink">
                      {ACCOUNT_WORD[a]}
                      {a === "live" && <Badge tone={s.on ? "bad" : "neutral"}>{s.on ? "On" : at.length ? "Off" : "Not connected"}</Badge>}
                    </span>
                    <span className="mt-0.5 block text-[13px] text-muted">
                      {WHAT[a]}
                      {a === "live" && at.length > 0 && ` Connected: ${at.join(", ")}.`}
                    </span>
                  </button>
                );
              })}
            </div>
          )}
          <p className="mt-3 text-[13px] text-faint">Every order window starts with this account. Choosing it sends nothing. Autopilots keep the money you gave them.</p>
        </Sheet>
      )}
    </>
  );
}
