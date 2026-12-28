// The order ticket: one order placed by hand, in two steps. "Check the order"
// asks the engine what it would cost and whether every rule allows it; only
// the button in the sheet sends it, and only that very order. The same ticket
// serves practice, demo and real money, and other pages can embed it
// (the chart) or put a calculator inside it (`sizer`).

import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { Check, TriangleAlert, X } from "lucide-react";
import { Badge, Button, Card, Chip, Field, Notice, Segmented, Sheet, inputCls } from "../design";
import { Row } from "../pagekit";
import { RealTradingSheet } from "./RealTradingSheet";
import { StockSearch } from "./StockSearch";
import { useStore } from "../store";
import { useAdvanced } from "../uiMode";
import { exchangeName } from "../venueNames";
import { fmtNumber } from "../lib/intl";
import { ACCOUNT_WORD, accountFor, chooseAccount, chosenAccount, useChosenAccount } from "../account";
import { liveMode } from "../live";
import { openPage } from "../navigate";
import {
  PREVIEW_MS,
  RATE_MS,
  canTrade,
  confirmTicket,
  errorText,
  formFrom,
  handBook,
  inMoney,
  parseNumber,
  previewTicket,
  rememberCurrency,
  toRequest,
  type TicketCurrency,
  type TicketForm,
  type TicketKind,
  type TicketPrefill,
  type TicketPreview,
  type TicketRequest,
  type TicketRoute,
  type TicketSent,
} from "../ticket";
import { allTicked, useChecklist } from "../trading/checklist";
import type { Side } from "../types";

/** What a calculator inside the ticket works with. */
export interface SizerContext {
  marketId: string;
  side: Side;
  kind: TicketKind;
  /** The money every number here is in. */
  currency: TicketCurrency;
  entry: number;
  stopLoss: number | null;
  takeProfit: number | null;
  /** Free money on the chosen route, once a check has read it. */
  freeCash: number | null;
}

const NO_TICKS: ReadonlySet<string> = new Set();

const amountText = (n: number) => fmtNumber(n, "en-US", { maximumFractionDigits: 8 });

const KIND_HINT: Record<TicketKind, string> = {
  market: "Fills at once at the best price there is.",
  limit: "Fills only at your price or better. It may never fill.",
  stop: "Waits for its price and then becomes a market order.",
};

const ROUTE_WORD: Record<TicketRoute, string> = { paper: "practice", demo: "demo", live: "real money" };

export function OrderTicket({
  prefill,
  sizer,
  onSent,
}: {
  prefill?: TicketPrefill | null;
  sizer?: (ctx: SizerContext) => ReactNode;
  onSent?: (orderId: string) => void;
}) {
  const { markets, positions, live, hand, cryptoCostVenue } = useStore();
  const advanced = useAdvanced();
  const spot = useMemo(() => markets.filter(canTrade), [markets]);
  const [f, setForm] = useState<TicketForm>(() => formFrom(prefill ?? { marketId: "" }, accountFor(chosenAccount(), live)));
  const [bad, setBad] = useState<{ field: string; why: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [sent, setSent] = useState("");
  const [preview, setPreview] = useState<{ p: TicketPreview; request: TicketRequest } | null>(null);
  const [freeCash, setFreeCash] = useState<number | null>(null);
  // Outside the sheet: a check that is repeated because 30 seconds passed keeps the ticks.
  const [ticked, setTicked] = useState<ReadonlySet<string>>(NO_TICKS);
  useEffect(() => {
    if (!preview) setTicked(NO_TICKS);
  }, [preview]);

  const last = useRef(prefill);
  const asked = useRef(0);

  // Another account chosen in the top bar changes the order window too, but not
  // one that an AI program filled in: that stays with practice money.
  const account = accountFor(useChosenAccount(), live);
  const lastAccount = useRef(account);
  useEffect(() => {
    if (account === lastAccount.current) return;
    lastAccount.current = account;
    // A check that is still running, or its sheet, belongs to the account before.
    asked.current++;
    setBusy(false);
    setPreview(null);
    setFreeCash(null);
    setForm((x) => (last.current?.draft ? x : { ...x, route: account }));
  }, [account]);

  // A new prefill (another click on the chart) replaces the order. It keeps the
  // account the person chose and never names real money itself.
  useEffect(() => {
    if (!prefill || prefill === last.current) return;
    const was = last.current;
    last.current = prefill;
    setForm((x) => formFrom(prefill, was?.draft ? accountFor(chosenAccount(), live) : x.route));
    setSent("");
    // A check that is still running, or its sheet, belongs to the order before.
    asked.current++;
    setBusy(false);
    setPreview(null);
    setBad(null);
    setError("");
  }, [prefill]);

  const market = spot.find((m) => m.id === f.marketId) ?? null;
  const unit = market?.symbol.split("/")[0] ?? "units";
  // The first market stands in until one is picked.
  const first = spot[0]?.id;
  useEffect(() => {
    if (!f.marketId && first) setForm((x) => (x.marketId ? x : { ...x, marketId: first }));
  }, [f.marketId, first]);

  const venue = market?.venue;
  const demoReady = !!venue && (live.demoVenues ?? []).includes(venue);
  const connected = !!venue && live.connected.includes(venue);
  const realOn = !!venue && !!hand?.liveOn.includes(venue);
  const [switching, setSwitching] = useState(false);

  // Euros are for coins; a share is always paid in dollars.
  const eur = f.currency === "eur" && (!venue || venue === "crypto");
  const currency: TicketCurrency = eur ? "eur" : "usd";
  const shown = inMoney(currency);
  const rate = hand?.euro?.rate ?? 0;
  const lastPrice = !market ? 0 : !eur ? market.price : rate > 0 ? market.price / rate : 0;
  // Nothing reads the rate while no euros are held, so choosing them does: a
  // check with practice money, which is all it is used for.
  const [rateError, setRateError] = useState("");
  const rateAt = hand?.euro?.atMs ?? 0;
  useEffect(() => {
    if (!eur || !f.marketId) return;
    let on = true;
    setRateError("");
    const read = () => {
      if (Date.now() - rateAt < RATE_MS) return;
      previewTicket({ marketId: f.marketId, side: "buy", kind: "market", route: "paper", currency: "eur", notional: 10 }).then(
        (p) => on && setRateError(p.price > 0 ? "" : (p.blocked ?? "")),
        (e) => on && setRateError(errorText(e)),
      );
    };
    read();
    const again = setInterval(read, 30_000);
    return () => {
      on = false;
      clearInterval(again);
    };
  }, [eur, f.marketId, rateAt]);

  const set = (patch: Partial<TicketForm>) => {
    setForm((x) => ({ ...x, ...patch }));
    setBad(null);
    setError("");
    setSent("");
  };

  const heldIn = (c: TicketCurrency) => positions.find((p) => p.marketId === f.marketId && p.book === handBook(f.route, c));
  const heldHere = heldIn(currency);
  const heldOther = heldIn(eur ? "usd" : "eur");
  const entry = (f.kind !== "market" ? parseNumber(f.price) : null) ?? lastPrice;

  async function check(request: TicketRequest) {
    const n = ++asked.current;
    setBusy(true);
    setError("");
    try {
      const p = await previewTicket(request);
      if (n !== asked.current) return;
      setFreeCash(p.freeCash ?? null);
      setPreview({ p, request });
    } catch (e) {
      if (n !== asked.current) return;
      setError(errorText(e));
      setPreview(null);
    }
    setBusy(false);
  }

  function submit() {
    const r = toRequest({ ...f, currency });
    if ("why" in r) return setBad(r);
    setBad(null);
    void check(r.request);
  }

  if (liveMode() === "none") {
    return (
      <Card title="Order">
        <Notice tone="info">Orders by hand need the desktop app or a connected backend. This browser version only simulates.</Notice>
      </Card>
    );
  }

  const err = (k: string) => (bad?.field === k ? bad.why : undefined);
  const input = (k: "amount" | "price" | "stopLoss" | "takeProfit", placeholder: string) => (
    <input
      className={`${inputCls} tabular`}
      inputMode="decimal"
      autoComplete="off"
      value={f[k]}
      placeholder={placeholder}
      aria-invalid={bad?.field === k}
      onChange={(e) => set({ [k]: e.target.value })}
    />
  );

  return (
    <Card title="Order" right={<Badge tone={f.route === "live" ? "bad" : f.route === "demo" ? "accent" : "good"}>{ACCOUNT_WORD[f.route]}</Badge>}>
      <form
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault();
          submit();
        }}
      >
        <Segmented<TicketRoute>
          label="Account"
          value={f.route}
          onChange={(route) => {
            chooseAccount(route);
            setFreeCash(null);
            set({ route });
          }}
          options={(["live", "demo", "paper"] as const).map((id) => ({ id, label: ACCOUNT_WORD[id].replace(" account", "") }))}
        />
        {f.route === "live" && realOn && <p className="text-[13px] text-down">This order spends real money. You can lose it.</p>}
        {venue && ((f.route === "live" && !realOn) || (f.route === "demo" && !demoReady)) && (
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl bg-surface-2 px-4 py-3">
            <p className="min-w-0 flex-1 basis-48 text-[13px] text-ink">
              {f.route === "demo" || !connected ? `Connect your ${f.route === "demo" ? "demo account" : "account"} for this market first. It takes a few minutes.` : "Your account is connected. Real orders are still off."}
            </p>
            {f.route === "live" && connected ? (
              <Button type="button" size="sm" onClick={() => setSwitching(true)}>
                Switch on real trading
              </Button>
            ) : (
              <Button type="button" size="sm" onClick={() => openPage("connect")}>
                Connect
              </Button>
            )}
          </div>
        )}

        <Field label="Market" error={err("market")}>
          <select className={inputCls} value={f.marketId} onChange={(e) => set({ marketId: e.target.value, price: "", stopLoss: "", takeProfit: "", amount: f.unit === "qty" ? "" : f.amount })}>
            {!f.marketId && <option value="">Pick a market</option>}
            {/* A share just added from the search, until the engine's next state lists it. */}
            {f.marketId.startsWith("alpaca:") && !spot.some((m) => m.id === f.marketId) && <option value={f.marketId}>{f.marketId.slice(7)}</option>}
            {spot.map((m) => (
              <option key={m.id} value={m.id}>
                {eur && m.venue === "crypto" ? `${m.symbol.split("/")[0]}/EUR` : m.symbol}
              </option>
            ))}
          </select>
        </Field>
        {liveMode() !== "none" && <StockSearch onPick={(marketId) => set({ marketId, price: "", stopLoss: "", takeProfit: "", amount: f.unit === "qty" ? "" : f.amount })} />}
        {venue === "crypto" && (
          <Segmented<TicketCurrency>
            label="Pay in"
            value={currency}
            onChange={(c) => {
              rememberCurrency(c);
              setFreeCash(null);
              set({ currency: c, price: "", stopLoss: "", takeProfit: "", amount: f.unit === "money" ? "" : f.amount });
            }}
            options={[
              { id: "usd", label: "Dollars" },
              { id: "eur", label: "Euros" },
            ]}
          />
        )}
        {eur && !advanced && <p className="text-[13px] text-faint">Uses the euros in your account, without changing them into dollars first. Every price here is in euros.</p>}
        {market && (
          <div className="flex items-baseline justify-between text-sm">
            <span className="text-muted">{eur ? "Last price, about" : "Last price"}</span>
            <span className="tabular font-semibold text-ink">{lastPrice > 0 ? shown.price(lastPrice) : rateError ? "Not known" : "Reading"}</span>
          </div>
        )}
        {eur && rateError && !lastPrice && <p className="text-[13px] text-warn">{rateError}</p>}

        <Segmented<Side>
          label="Buy or sell"
          value={f.side}
          onChange={(side) => set({ side, all: side === "sell" })}
          options={[
            { id: "buy", label: "Buy" },
            { id: "sell", label: "Sell" },
          ]}
        />
        {f.side === "sell" && (
          <p className="text-[13px] text-muted">
            {heldHere ? `You hold ${amountText(heldHere.qty)} ${unit} here (${ROUTE_WORD[f.route]}).` : `You hold no ${unit} bought by hand with ${ROUTE_WORD[f.route]}. A sell only closes what you bought here.`}
            {heldOther && ` You hold ${amountText(heldOther.qty)} ${unit} bought with ${eur ? "dollars" : "euros"}; switch above to sell that.`}
          </p>
        )}

        <div className="space-y-2">
          <Segmented<TicketKind>
            label="Kind of order"
            value={f.kind}
            onChange={(kind) => set({ kind })}
            options={[
              { id: "market", label: "Market" },
              { id: "limit", label: "Limit" },
              { id: "stop", label: "Stop" },
            ]}
          />
          <p className="text-[13px] text-faint">{KIND_HINT[f.kind]}</p>
        </div>

        {f.side === "sell" && (
          <div className="flex gap-2" role="group" aria-label="How much to sell">
            <Chip selected={f.all} onClick={() => set({ all: true })}>
              Everything held
            </Chip>
            <Chip selected={!f.all} onClick={() => set({ all: false })}>
              Part of it
            </Chip>
          </div>
        )}
        {!(f.side === "sell" && f.all) && (
          <div className="grid grid-cols-[minmax(0,1fr)_auto] items-end gap-2">
            <Field label={f.unit === "money" ? `Amount in ${eur ? "euros" : "dollars"}` : `Amount in ${unit}`} error={err("amount")}>
              {input("amount", f.unit === "money" ? "25" : "0.01")}
            </Field>
            <Button variant="secondary" onClick={() => set({ unit: f.unit === "money" ? "qty" : "money", amount: "" })}>
              {f.unit === "money" ? `In ${unit}` : eur ? "In euros" : "In dollars"}
            </Button>
          </div>
        )}
        {f.kind !== "market" && <Field label={f.kind === "limit" ? "Limit price" : "Price to wait for"} error={err("price")}>{input("price", !eur && market ? String(market.price) : lastPrice > 0 ? String(Number(lastPrice.toPrecision(6))) : "")}</Field>}

        {f.side === "buy" && (
          <div className="grid grid-cols-2 gap-3">
            <Field label="Stop-loss (optional)" hint={advanced ? undefined : "Sells if the price falls to here."} error={err("stopLoss")}>
              {input("stopLoss", "None")}
            </Field>
            <Field label="Target (optional)" hint={advanced ? undefined : "Sells if the price rises to here."} error={err("takeProfit")}>
              {input("takeProfit", "None")}
            </Field>
          </div>
        )}

        {sizer && market && (
          <div>
            {sizer({
              marketId: market.id,
              side: f.side,
              kind: f.kind,
              currency,
              entry,
              stopLoss: parseNumber(f.stopLoss),
              takeProfit: parseNumber(f.takeProfit),
              freeCash,
            })}
          </div>
        )}

        {error && (
          <p role="alert" className="text-sm text-down">
            {error}
          </p>
        )}
        {sent && (
          <Notice tone="success">
            <span role="status">{sent}</span>
          </Notice>
        )}
        <Button type="submit" full disabled={busy || !market}>
          {busy ? "Checking" : "Check the order"}
        </Button>
        <p className="text-center text-[13px] text-faint">Nothing is sent yet. You see price, fees and checks first.</p>
      </form>

      {switching && venue && <RealTradingSheet venue={venue} name={exchangeName(venue === "crypto" ? cryptoCostVenue : venue)} onClose={() => setSwitching(false)} />}
      {preview && (
        <PreviewSheet
          key={preview.p.token ?? preview.p.expiresMs}
          p={preview.p}
          request={preview.request}
          busy={busy}
          ticked={ticked}
          onTick={(line, on) =>
            setTicked((old) => {
              const next = new Set(old);
              if (on) next.add(line);
              else next.delete(line);
              return next;
            })
          }
          onAgain={(r) => void check(r)}
          onClose={() => setPreview(null)}
          onSent={({ id, held, afterStop }) => {
            setPreview(null);
            setSent(afterStop ? "Your stop is taken back from the exchange first, then this order goes out. You can follow it below." : held ? "The order waits for its price. You find it below." : f.route === "paper" ? "Done with practice money." : "The order is on its way. You find it below and in Activity.");
            onSent?.(id);
          }}
        />
      )}
    </Card>
  );
}

/** Sells a whole position bought by hand, through the same preview as any other order. */
export function SellAll({ marketId, route, currency }: { marketId: string; route: TicketRoute; currency: TicketCurrency }) {
  const [preview, setPreview] = useState<{ p: TicketPreview; request: TicketRequest } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function check(request: TicketRequest) {
    setBusy(true);
    setError("");
    try {
      setPreview({ p: await previewTicket(request), request });
    } catch (e) {
      setError(errorText(e));
      setPreview(null);
    }
    setBusy(false);
  }
  return (
    <>
      <Button size="sm" variant="secondary" disabled={busy} onClick={() => void check({ marketId, side: "sell", kind: "market", route, ...(currency === "eur" && { currency }) })}>
        {busy && !preview ? "Checking" : "Sell all"}
      </Button>
      {error && (
        <span role="alert" className="self-center text-[13px] text-down">
          {error}
        </span>
      )}
      {preview && (
        <PreviewSheet
          key={preview.p.token ?? preview.p.expiresMs}
          p={preview.p}
          request={preview.request}
          busy={busy}
          onAgain={(r) => void check(r)}
          onClose={() => setPreview(null)}
          onSent={() => setPreview(null)}
        />
      )}
    </>
  );
}

export function PreviewSheet({
  p,
  request: r,
  busy,
  ticked = NO_TICKS,
  onTick,
  onAgain,
  onClose,
  onSent,
}: {
  p: TicketPreview;
  request: TicketRequest;
  busy: boolean;
  /** The lines of the person's own checklist that are ticked. */
  ticked?: ReadonlySet<string>;
  onTick?: (line: string, on: boolean) => void;
  onAgain: (r: TicketRequest) => void;
  onClose: () => void;
  onSent: (sent: TicketSent) => void;
}) {
  const [old, setOld] = useState(false);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => {
    const t = setTimeout(() => setOld(true), PREVIEW_MS);
    return () => clearTimeout(t);
  }, []);

  const { money, price: priceText } = inMoney(p.currency ?? "usd");
  const real = r.route === "live";
  const buy = r.side === "buy";
  const own = useChecklist();
  const lines = buy && onTick ? own : [];
  const unit = p.symbol.split("/")[0];
  const where = r.route === "paper" ? "Practice account" : `${exchangeName(p.venue.split(" ")[0])}${r.route === "demo" ? " demo" : ""}`;
  const verb = buy ? "Buy" : "Sell";
  const blocked = !!p.blocked || !p.token;

  async function send() {
    if (!p.token || sending) return;
    setSending(true);
    setError("");
    try {
      const s = await confirmTicket(p.token);
      onSent(s);
    } catch (e) {
      // A lost answer is no proof that nothing was sent, so this never offers to repeat it blindly.
      const lost = e instanceof TypeError;
      setError(lost ? "No answer came back, so the order may have been sent. Look at your open orders before you try again." : errorText(e));
      setOld(true);
      setSending(false);
    }
  }

  return (
    <Sheet
      open
      onClose={onClose}
      title={`${verb} ${p.symbol}${real ? " with real money" : r.route === "demo" ? " in the demo account" : " with practice money"}`}
      footer={
        <div className="grid grid-cols-2 gap-2">
          <Button variant="secondary" full onClick={onClose}>
            Back
          </Button>
          {blocked || old ? (
            <Button full disabled={busy} onClick={() => onAgain(r)}>
              {busy ? "Checking" : "Check again"}
            </Button>
          ) : (
            <Button full variant={real ? "danger" : "primary"} disabled={sending || busy || !allTicked(lines, ticked)} onClick={() => void send()}>
              {sending ? "Sending" : real ? `${verb} for real` : r.kind === "stop" ? "Place the order" : verb}
            </Button>
          )}
        </div>
      }
    >
      {p.blocked && (
        <Notice tone={p.needsKeyConsent && !r.acceptUncheckedKey ? "warning" : "danger"} title="This order cannot be sent">
          {p.blocked}
        </Notice>
      )}
      {error && (
        <Notice tone="danger" title="Not confirmed">
          <span role="alert">{error}</span>
        </Notice>
      )}
      {!blocked && old && !error && <Notice tone="info">This check is more than 30 seconds old. Check again to see the price now.</Notice>}
      {p.needsKeyConsent && (
        <label className="mt-3 flex items-start gap-3 text-sm text-ink">
          <input type="checkbox" className="mt-1 h-4 w-4" checked={!!r.acceptUncheckedKey} disabled={busy} onChange={(e) => onAgain({ ...r, acceptUncheckedKey: e.target.checked })} />
          <span>I looked at the exchange: this API key may not withdraw or transfer money.</span>
        </label>
      )}

      {p.qty > 0 && (
        <div className="divide-y divide-line">
          <Row label="Amount" value={`${amountText(p.qty)} ${unit}`} sub={where} />
          <Row
            label={r.kind === "limit" ? "Limit price" : r.kind === "stop" ? "Goes out near" : "Expected price"}
            value={priceText(p.estPrice)}
            sub={r.kind === "limit" ? "Yours or better" : `Last price ${priceText(p.price)}. The real one can differ`}
          />
          <Row
            label="Fee"
            value={money(p.fee)}
            sub={p.notional > 0 ? `${((p.fee / p.notional) * 100).toFixed(2)} % of the order. ${p.feeSource ?? "Estimated"}` : undefined}
          />
          {p.slippage > 0 && <Row label="Spread and slippage" value={money(p.slippage)} sub="Estimated, already in the price" />}
          <Row label={buy ? "You pay about" : "You get about"} value={money(p.total)} sub={p.freeCash != null ? `Free in the account: ${money(p.freeCash)}` : undefined} />
          {p.atStop != null && <Row label="If the stop-loss is hit" value={money(p.atStop)} tone={p.atStop < 0 ? "down" : "up"} sub="Both fees included. In a fast market it can be worse" />}
          {p.atTarget != null && <Row label="If the target is hit" value={money(p.atTarget)} tone={p.atTarget < 0 ? "down" : "up"} sub="Both fees included" />}
        </div>
      )}

      {p.qty > 0 && p.feeElsewhere && p.feeElsewhere.length > 1 && (
        <details className="mt-3 text-[13px]">
          <summary className="cursor-pointer text-muted">Fee of this order at each exchange</summary>
          <ul className="mt-2 space-y-1" aria-label="Fee at each exchange">
            {p.feeElsewhere.map((f) => (
              <li key={f.exchange} className={`flex justify-between gap-3 ${f.this ? "font-semibold text-ink" : "text-muted"}`}>
                <span>{f.exchange}</span>
                <span className="tabular-nums">
                  {money(f.fee)} · {(f.rate * 100).toFixed(2)} %
                </span>
              </li>
            ))}
          </ul>
          <p className="mt-1 text-faint">Lowest tier from each exchange's fee page, your own rate where it was read. Spread not included.</p>
        </details>
      )}

      {p.warnings.map((w) => (
        <p key={w} className="mt-2 flex gap-2 text-[13px] text-warn">
          <TriangleAlert size={15} aria-hidden className="mt-0.5 shrink-0" />
          <span>{w}</span>
        </p>
      ))}

      {lines.length > 0 && !p.blocked && (
        <fieldset className="mt-4 space-y-2">
          <legend className="mb-1 text-[13px] font-semibold text-ink">Your checklist</legend>
          {lines.map((l) => (
            <label key={l} className="flex items-start gap-3 text-sm text-ink">
              <input type="checkbox" className="mt-1 h-4 w-4" checked={ticked.has(l)} onChange={(e) => onTick?.(l, e.target.checked)} />
              <span className="min-w-0 break-words">{l}</span>
            </label>
          ))}
        </fieldset>
      )}

      <ul className="mt-4 space-y-1.5" aria-label="What was checked">
        {p.checks.map((c) => (
          <li key={c.label} className="flex gap-2 text-[13px]">
            {c.ok ? <Check size={15} aria-label="ok" className="mt-0.5 shrink-0 text-up" /> : <X size={15} aria-label="not ok" className="mt-0.5 shrink-0 text-down" />}
            <span className={c.ok ? "text-muted" : "text-ink"}>
              <b className="font-semibold">{c.label}:</b> {c.detail}
            </span>
          </li>
        ))}
      </ul>
      <p className="mt-4 text-[13px] text-faint">Pythia gives no advice on what to buy. None of our own studies found a strategy that earns reliably.</p>
    </Sheet>
  );
}
