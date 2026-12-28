import { Button, Screen } from "../design";
import { finishOnboarding } from "../firstRun";
import { FirstOrder } from "./FirstOrder";

/** One screen for a new person: three steps to the first order, how to stop, and what nobody can promise. */
export function Onboarding({ onDone }: { onDone: (start?: "connect") => void }) {
  function finish(start?: "connect") {
    finishOnboarding();
    onDone(start);
  }
  return (
    <Screen label="Welcome">
      <main className="mx-auto flex min-h-full w-full max-w-xl flex-col px-4 pb-6 pt-8 sm:px-6 sm:pt-16">
        <div className="flex-1 animate-slide-up">
          <h1 className="text-[28px] font-bold leading-tight tracking-tight text-ink sm:text-[32px]">Trade your own account from one place</h1>
          <p className="mb-7 mt-3 text-[16px] leading-relaxed text-muted">Coins at Kraken, Binance, Coinbase, OKX, Bybit or Bitvavo, US shares and ETFs at Alpaca. Three steps to your first order:</p>
          <FirstOrder />
          <p className="mt-7 text-[14px] leading-relaxed text-muted">
            <b className="font-semibold text-ink">Stop</b> at the top of every page halts new buys at once. Chartaurus gives no advice: most day traders lose money, and none of our own studies found a strategy that earns reliably.
          </p>
        </div>
        <div className="space-y-2 pt-8">
          <Button full onClick={() => finish("connect")}>
            Connect my account
          </Button>
          <Button full variant="secondary" onClick={() => finish()}>
            Look around first
          </Button>
        </div>
      </main>
    </Screen>
  );
}
