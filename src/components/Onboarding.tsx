import { useEffect, useRef, useState } from "react";
import { ArrowLeft, ArrowLeftRight, Eye, Power } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { Button, Screen } from "../design";

const DONE_KEY = "pythia.onboarding.v1";

export function hasSeenOnboarding(): boolean {
  try {
    return localStorage.getItem(DONE_KEY) === "1";
  } catch {
    return false;
  }
}

/** Show the walkthrough again (Settings offers this). */
export function resetOnboarding(): void {
  try {
    localStorage.removeItem(DONE_KEY);
  } catch {
    /* ignore */
  }
}

interface Step {
  icon: LucideIcon;
  tint: string;
  title: string;
  body: string[];
}

/**
 * Three screens for a new person: what this is, how an order goes out, how to
 * stop everything. The last one asks which money to start with.
 */
const STEPS: Step[] = [
  {
    icon: ArrowLeftRight,
    tint: "bg-accent/10 text-accent",
    title: "Trade your own account from one place",
    body: [
      "Connect your exchange or broker and buy and sell from here: coins at Kraken, Binance, Coinbase, OKX, Bybit or Bitvavo, US shares and ETFs at Alpaca.",
      "Charts, a scanner, price alerts, a trading journal and tax files are included. Pythia is free, and your money stays at your exchange.",
    ],
  },
  {
    icon: Eye,
    tint: "bg-up/10 text-up",
    title: "You see the costs before every order",
    body: [
      "Each order shows its price, the fee and what you lose if the stop is hit. Only your confirmation sends it. You set the most you want to spend per order and per day.",
      "Pythia gives no advice. Most day traders lose money, and none of our own studies found a strategy that earns reliably. Only use money you could lose entirely.",
    ],
  },
  {
    icon: Power,
    tint: "bg-down/10 text-down",
    title: "Stop is always one click away",
    body: [
      "The Stop button at the top of every page halts new buys at once. You can still sell what you hold.",
      "Now choose how to start. You can change the account at the top at any time.",
    ],
  },
];

/** Where the tour leads: to the own account, or to an autopilot with practice money. */
export type TourEnd = "connect" | "autopilot";

export function Onboarding({ onDone }: { onDone: (start?: TourEnd) => void }) {
  const [i, setI] = useState(0);
  const step = STEPS[i];
  const last = i === STEPS.length - 1;
  // The last screen swaps Continue for two other buttons; keep keyboard focus on
  // the first of them instead of losing it to the page.
  const finale = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (last) finale.current?.querySelector("button")?.focus({ preventScroll: true });
  }, [last]);

  function finish(start?: TourEnd) {
    try {
      localStorage.setItem(DONE_KEY, "1");
    } catch {
      /* ignore */
    }
    onDone(start);
  }

  return (
    <Screen label="Welcome tour">
      <main className="mx-auto flex min-h-full w-full max-w-xl flex-col px-4 pb-6 pt-6 sm:px-6 sm:pt-12">
        <div className="flex items-center justify-between gap-3">
          {i > 0 ? (
            <button type="button" onClick={() => setI(i - 1)} aria-label="Back" className="inline-flex h-9 w-9 items-center justify-center rounded-full bg-surface-2 text-ink hover:bg-line">
              <ArrowLeft size={17} aria-hidden />
            </button>
          ) : (
            <span className="h-9 w-9" aria-hidden />
          )}
          <div className="flex gap-1.5" role="img" aria-label={`Step ${i + 1} of ${STEPS.length}`}>
            {STEPS.map((_, k) => (
              <span key={k} className={`h-1.5 rounded-full transition-all ${k === i ? "w-6 bg-ink" : k < i ? "w-1.5 bg-ink" : "w-1.5 bg-line-strong"}`} />
            ))}
          </div>
          <button type="button" onClick={() => finish()} className="rounded-control px-2 py-1 text-[13px] font-semibold text-muted hover:text-ink">
            Skip
          </button>
        </div>

        <div key={i} className="flex-1 animate-slide-up pt-8 sm:pt-16">
          <span className={`mb-6 flex h-16 w-16 items-center justify-center rounded-full ${step.tint}`} aria-hidden>
            <step.icon size={28} />
          </span>
          <h1 className="text-[28px] font-bold leading-tight tracking-tight text-ink sm:text-[32px]">{step.title}</h1>
          <div className="mt-4 space-y-3 text-[16px] leading-relaxed text-muted">
            {step.body.map((p) => (
              <p key={p}>{p}</p>
            ))}
          </div>
        </div>

        <div className="pt-8">
          {last ? (
            <div ref={finale} className="space-y-2">
              <Button full onClick={() => finish("connect")}>
                Connect my account
              </Button>
              <Button full variant="secondary" onClick={() => finish("autopilot")}>
                Practise without money first
              </Button>
            </div>
          ) : (
            <Button full onClick={() => setI(i + 1)}>
              Continue
            </Button>
          )}
          <p className="mt-3 text-center text-[13px] text-faint">
            {i + 1} of {STEPS.length}
          </p>
        </div>
      </main>
    </Screen>
  );
}
