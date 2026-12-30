// The order ticket: one order placed by hand, in two steps. "Check the order"
// asks the engine what it would cost and whether every rule allows it; only
// the button in the sheet sends it, and only that very order. The same ticket
// serves practice, demo and real money, and other pages can embed it
// (the chart) or put a calculator inside it (`sizer`).

import { _t } from "../i18n/t";
import { useEffect, useImperativeHandle, useMemo, useRef, useState, type ReactNode, type Ref } from "react";
import { Check, TriangleAlert, X } from "lucide-react";
import { Button, Card, Field, Notice, Segmented, Sheet, Tabs, inputCls } from "../design";
import { Row } from "../pagekit";
import { RealTradingSheet } from "./RealTradingSheet";
import { StockSearch } from "./StockSearch";
import { AddTarget, TargetRows } from "./TargetRows";
import { useStore } from "../store";
import { useAdvanced } from "../uiMode";
import { exchangeName } from "../venueNames";
import { fmtNumber } from "../lib/intl";
import { modelFor } from "../engine/costs";
import { forgetFreeCash, useFreeCash } from "../freeCash";
import { accountFor, chooseAccount, chosenAccount, useChosenAccount } from "../account";
import { liveMode } from "../live";
import { openPage } from "../navigate";
import {
  PREVIEW_MS,
  RATE_MS,
  canTrade,
  marketLabel,
  confirmTicket,
  errorText,
  formFrom,
  handBook,
  inMoney,
  parseNumber,
  priceText,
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
import { TARGETS, type PlanField, type PlanLines, type TargetField } from "../trading/planLines";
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
  /** Free money on the chosen route, once it is known. */
  freeCash: number | null;
}

/** What the chart beside the order can ask of it. Nothing here sends anything. */
export interface TicketHandle {
  start: (side: Side) => void;
  /** A line was dragged to this price in dollars. */
  drag: (field: PlanField, usd: number) => void;
  plan: (p: { stop: number; target: number }) => void;
  /** A price picked in the order book, in dollars. Buying or selling stays as chosen. */
  limit: (usd: number) => void;
}

/** The fee rate the last check showed, by account, venue and kind of order. */
const feeSeen = new Map<string, number>();

/** Prices belong to one market and one money. */
const NO_PRICES = { price: "", stopLoss: "", takeProfit: "", targets: [] } satisfies Partial<TicketForm>;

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
  desk,
  onLines,
  ref,
}: {
  prefill?: TicketPrefill | null;
  /** Beside a chart: market and account are chosen at the top of the window. */
  desk?: boolean;
  /** Its prices as lines for the chart; null when there are none. */
  onLines?: (l: PlanLines | null) => void;
  ref?: Ref<TicketHandle>;
  sizer?: (ctx: SizerContext) => ReactNode;
  onSent?: (orderId: string) => void;
}) {
  const { markets, positions, live, hand, cryptoCostVenue } = useStore();
  const advanced = useAdvanced();
  const spot = useMemo(() => markets.filter(canTrade), [markets]);
  const [f, setForm] = useState<TicketForm>(() => formFrom(prefill ?? { marketId: "" }, accountFor(chosenAccount(), live)));
  const [bad, setBad] = useState<{ field: string; at?: number; why: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [sent, setSent] = useState("");
  const [preview, setPreview] = useState<{ p: TicketPreview; request: TicketRequest } | null>(null);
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
  const free = useFreeCash(venue, f.route, currency);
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
      if (p.fee > 0 && p.notional > 0) feeSeen.set(`${request.route}|${venue}|${request.kind}`, p.fee / p.notional);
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

  const err = (k: string) => (bad?.field === k ? bad.why : undefined);
  const buy = f.side === "buy";
  const qtyNow = !buy && f.all ? (heldHere?.qty ?? null) : f.unit === "qty" ? parseNumber(f.amount) : entry > 0 ? (parseNumber(f.amount) ?? 0) / entry || null : null;
  const worth = qtyNow && entry > 0 ? qtyNow * entry : null;
  const stopAt = parseNumber(f.stopLoss);
  // One target sells everything; several sell their share.
  const several = f.targets.length > 0;
  const goals = several ? f.targets.map((t) => ({ price: parseNumber(t.price), share: (parseNumber(t.pct) ?? 0) / 100 })) : [{ price: parseNumber(f.takeProfit), share: 1 }];
  // What the exchange's own rate is, is known from the last check; the practice account pays the listed one.
  const known = feeSeen.get(`${f.route}|${venue}|${f.kind}`);
  const feeRate = known ?? (f.route === "paper" && market ? modelFor(venue === "alpaca" ? "alpaca" : cryptoCostVenue, unit).takerBps / 10_000 : null);
  const at = (exit: number | null) => (buy && exit && qtyNow && worth ? (exit - entry) * qtyNow - (worth + exit * qtyNow) * (feeRate ?? 0) : null);
  const atStop = at(stopAt);
  const atGoals = goals.map((g) => {
    const all = at(g.price);
    return all == null || !g.share ? null : all * g.share;
  });
  const atTarget = atGoals.some((n) => n != null) ? atGoals.reduce<number>((sum, n) => sum + (n ?? 0), 0) : null;
  const sign = (n: number) => `${n < 0 ? "\u2212" : "+"}${shown.money(Math.abs(n))}`;

  // The same prices as lines on the chart, in dollars like everything there.
  const inUsd = eur ? rate : 1;
  const entryLine = f.kind === "market" ? null : parseNumber(f.price);
  const note = (n: number | null) => (n == null ? "" : sign(n));
  // As text, so the lines are only sent on when one of them changed.
  const goalLines = JSON.stringify(goals.map((g, i) => [buy ? g.price : null, note(atGoals[i])]));
  const stopNote = note(atStop);
  useEffect(() => {
    if (!onLines) return;
    const usd = (n: number | null) => (n && inUsd > 0 ? n * inUsd : null);
    const lines: PlanLines = { entry: usd(entryLine), stop: buy ? usd(stopAt) : null, target: null, notes: { stop: stopNote } };
    (JSON.parse(goalLines) as [number | null, string][]).forEach(([price, words], i) => {
      lines[TARGETS[i]] = usd(price);
      lines.notes![TARGETS[i]] = words;
    });
    onLines(lines.entry || lines.stop || TARGETS.some((t) => lines[t]) ? lines : null);
  }, [onLines, inUsd, buy, entryLine, stopAt, stopNote, goalLines]);
  useEffect(() => () => onLines?.(null), [onLines]);

  const text = (usd: number) => String(Number((usd / (inUsd || 1)).toPrecision(6)));
  const amountBox = useRef<HTMLInputElement>(null);
  useImperativeHandle(ref, () => ({
    start: (side) => {
      set({ side, all: side === "sell" });
      amountBox.current?.focus();
    },
    drag: (field, usd) => {
      if (!(inUsd > 0)) return;
      const n = TARGETS.indexOf(field as TargetField);
      if (n >= 0 && several) set({ targets: f.targets.map((t, i) => (i === n ? { ...t, price: text(usd) } : t)) });
      else set({ [field === "entry" ? "price" : field === "stop" ? "stopLoss" : "takeProfit"]: text(usd) });
    },
    limit: (usd) => {
      if (!(inUsd > 0)) return;
      set({ kind: "limit", price: priceText(usd, inUsd) });
      if (f.amount || (!buy && f.all)) amountBox.current?.scrollIntoView?.({ block: "nearest" });
      else amountBox.current?.focus();
    },
    plan: ({ stop, target }) => inUsd > 0 && set({ side: "buy", all: false, stopLoss: text(stop), takeProfit: text(target), targets: [] }),
  }));

  /** A share of the free money, or of what is held. All of it leaves room for the fee and a small step of the price. */
  const part = (share: number) => {
    if (!buy) return set(share === 1 ? { all: true, amount: "" } : { all: false, unit: "qty", amount: String(Number(((heldHere?.qty ?? 0) * share).toPrecision(8))) });
    const cash = Math.floor(((free ?? 0) * share * 100) / (share === 1 ? 1 + (feeRate ?? 0.01) + 0.002 : 1)) / 100;
    set({ all: false, amount: f.unit === "money" ? String(cash) : String(Number((cash / entry).toPrecision(6))) });
  };
  const canPart = buy ? !!free && free > 0 && entry > 0 : !!heldHere;

  const units = venue === "crypto" ? (["usd", "eur", "qty-usd", "qty-eur"] as const) : (["usd", "qty-usd"] as const);
  const setUnit = (v: (typeof units)[number]) => {
    const c: TicketCurrency = v.endsWith("eur") ? "eur" : "usd";
    const patch: Partial<TicketForm> = { unit: v.startsWith("qty") ? "qty" : "money", amount: "", all: false };
    if (c !== currency) {
      rememberCurrency(c);
      Object.assign(patch, { currency: c, ...NO_PRICES });
    }
    set(patch);
  };
  const box = (k: "amount" | "price" | "stopLoss" | "takeProfit", label: string, placeholder: string, after?: ReactNode) => (
    <div>
      <div className={`flex h-11 items-center gap-2 rounded-control border bg-surface pl-3 focus-within:border-accent sm:h-9 ${after ? "pr-1" : "pr-3"} ${err(k) ? "border-down" : "border-line-strong"}`}>
        <label className="flex min-w-0 flex-1 items-center gap-2">
          <span className="shrink-0 text-[13px] text-muted">{label}</span>
          <input
            ref={k === "amount" ? amountBox : undefined}
            className="tabular min-w-0 flex-1 bg-transparent text-right text-[15px] font-semibold text-ink !outline-none placeholder:font-normal placeholder:text-faint sm:text-[14px]"
            inputMode="decimal"
            autoComplete="off"
            value={k === "amount" && !buy && f.all ? "" : f[k]}
            placeholder={k === "amount" && !buy && f.all ? "All you hold" : placeholder}
            aria-invalid={bad?.field === k}
            onChange={(e) => set({ [k]: e.target.value, ...(k === "amount" && { all: false }) })}
          />
        </label>
        {after}
      </div>
      {err(k) && (
        <p role="alert" className="mt-1 text-[12px] text-down">
          {err(k)}
        </p>
      )}
    </div>
  );
  const line = (label: string, value: ReactNode, tone = "text-ink") => (
    <div className="flex justify-between gap-3">
      <dt className="text-muted">{label}</dt>
      <dd className={tone}>{value}</dd>
    </div>
  );

  if (liveMode() === "none") {
    return (
      <Card title="Order">
        <Notice tone="info">Orders by hand need the desktop app or a connected backend. This browser version only simulates.</Notice>
      </Card>
    );
  }

  const form = (
    <form
      className="space-y-2.5"
      onSubmit={(e) => {
        e.preventDefault();
        submit();
      }}
    >
      {!desk && (
        <>
          <Segmented<TicketRoute>
            label="Account"
            value={f.route}
            onChange={(route) => {
              chooseAccount(route);
              set({ route });
            }}
            options={[
              { id: "live", label: "Real" },
              { id: "demo", label: "Demo" },
              { id: "paper", label: "Practice" },
            ]}
          />
          <Field label="Market" error={err("market")}>
            <select className={inputCls} value={f.marketId} onChange={(e) => set({ marketId: e.target.value, ...NO_PRICES, amount: f.unit === "qty" ? "" : f.amount })}>
              {!f.marketId && <option value="">Pick a market</option>}
              {/* A share just added from the search, until the engine's next state lists it. */}
              {f.marketId.startsWith("alpaca:") && !spot.some((m) => m.id === f.marketId) && <option value={f.marketId}>{f.marketId.slice(7)}</option>}
              {spot.map((m) => (
                <option key={m.id} value={m.id}>
                  {eur && m.venue === "crypto" ? `${m.symbol.split("/")[0]}/EUR` : marketLabel(m)}
                </option>
              ))}
            </select>
          </Field>
          {liveMode() !== "none" && <StockSearch onPick={(marketId) => set({ marketId, ...NO_PRICES, amount: f.unit === "qty" ? "" : f.amount })} />}
        </>
      )}

      <div role="radiogroup" aria-label="Buy or sell" className="grid grid-cols-2 gap-1.5">
        {(["buy", "sell"] as const).map((side) => (
          <button
            key={side}
            type="button"
            role="radio"
            aria-checked={f.side === side}
            onClick={() => set({ side, all: side === "sell" })}
            className={`h-11 rounded-control text-[14px] font-semibold transition-colors sm:h-9 ${f.side !== side ? "bg-surface-2 text-muted hover:text-ink" : side === "buy" ? "bg-up text-canvas" : "bg-down text-on-down"}`}
          >
            {side === "buy" ? "Buy" : "Sell"}
          </button>
        ))}
      </div>
      <Tabs<TicketKind>
        label="Kind of order"
        value={f.kind}
        onChange={(kind) => set({ kind })}
        options={[
          { id: "market", label: "Market" },
          { id: "limit", label: "Limit" },
          { id: "stop", label: "Stop" },
        ]}
      />
      {!advanced && <p className="text-[12px] text-faint">{KIND_HINT[f.kind]}</p>}

      {f.route === "live" && realOn && <p className="text-[13px] text-down">This order spends real money. You can lose it.</p>}
      {venue && ((f.route === "live" && !realOn) || (f.route === "demo" && !demoReady)) && (
        <div className="space-y-2 rounded-control border border-line-strong p-3">
          <p className="text-[13px] text-ink">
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
      {!buy && (
        <p className="text-[12px] text-muted">
          {heldHere ? `You hold ${amountText(heldHere.qty)} ${unit} here (${ROUTE_WORD[f.route]}).` : `You hold no ${unit} bought by hand with ${ROUTE_WORD[f.route]}. A sell only closes what you bought here.`}
          {heldOther && ` You hold ${amountText(heldOther.qty)} ${unit} bought with ${eur ? "dollars" : "euros"}; choose ${unit} for ${eur ? "USD" : "EUR"} below to sell that.`}
        </p>
      )}

      {f.kind !== "market" && box("price", f.kind === "limit" ? "Limit price" : "Price to wait for", lastPrice > 0 ? String(Number(lastPrice.toPrecision(6))) : "")}
      {box(
        "amount",
        _t("Amount"),
        f.unit === "money" ? "25" : "0.01",
        <select
          aria-label="Unit of the amount"
          title={eur ? "Every price here is in euros" : undefined}
          className="h-9 max-w-[104px] cursor-pointer rounded-control bg-transparent px-1 text-[13px] text-muted hover:text-ink sm:h-7"
          value={`${f.unit === "qty" ? "qty-" : ""}${currency}`}
          onChange={(e) => setUnit(e.target.value as (typeof units)[number])}
        >
          {units.map((u) => (
            <option key={u} value={u}>
              {u === "usd" ? "USD" : u === "eur" ? "EUR" : units.length > 2 ? `${unit} for ${u === "qty-eur" ? "EUR" : "USD"}` : unit}
            </option>
          ))}
        </select>,
      )}
      <div role="group" aria-label={buy ? "Share of your free money" : "Share of what you hold"} className="grid grid-cols-4 gap-1.5">
        {[0.1, 0.25, 0.5, 1].map((x) => (
          <button
            key={x}
            type="button"
            disabled={!canPart}
            title={canPart ? undefined : buy ? "Your free money is not known yet" : "Nothing held here"}
            onClick={() => part(x)}
            className="tabular h-9 rounded-control bg-surface-2 text-[12px] text-muted hover:text-ink disabled:cursor-not-allowed disabled:opacity-40 sm:h-7"
          >
            {x * 100} %
          </button>
        ))}
      </div>
      {buy && (
        <>
          {box("stopLoss", "Stop-loss", _t("None"))}
          {several ? <TargetRows rows={f.targets} onChange={(targets) => set({ targets })} bad={bad?.field === "targets" ? { at: bad.at ?? 0, why: bad.why } : null} /> : box("takeProfit", _t("Target"), _t("None"))}
          {(several || f.takeProfit.trim()) && <AddTarget rows={f.targets} single={f.takeProfit} onChange={(targets) => set({ targets, takeProfit: "" })} />}
          {!advanced && <p className="text-[12px] text-faint">{several ? "Each target sells its share. The stop-loss sells all that is left." : "Both are optional. They sell when the price falls or rises to there."}</p>}
        </>
      )}
      {sizer && market && sizer({ marketId: market.id, side: f.side, kind: f.kind, currency, entry, stopLoss: stopAt, takeProfit: goals[0]?.price ?? null, freeCash: free })}

      <dl className="tabular space-y-1.5 py-1 text-[13px]">
        {!desk && line(eur ? "Last price, about" : "Last price", lastPrice > 0 ? shown.price(lastPrice) : rateError ? "Not known" : market ? "Reading" : "")}
        {!desk && free != null && line(_t("Free"), shown.money(free))}
        {buy ? line("You get about", qtyNow ? `${fmtNumber(qtyNow, "en-US", { maximumSignificantDigits: 5 })} ${unit}` : "\u2013") : line("You get about", worth ? shown.money(worth * (1 - (feeRate ?? 0))) : "\u2013")}
        {line("Fee, about", feeRate == null ? "shown in the check" : worth ? `${shown.money(worth * feeRate)} \u00b7 ${fmtNumber(feeRate * 100, "en-US", { minimumFractionDigits: 2, maximumFractionDigits: 3 })} %` : "\u2013")}
        {atStop != null && line("At the stop, about", sign(atStop), atStop < 0 ? "text-down" : "text-up")}
        {atTarget != null && line(several ? "At all targets, about" : "At the target, about", sign(atTarget), atTarget < 0 ? "text-down" : "text-up")}
      </dl>
      {eur && rateError && !lastPrice && <p className="text-[13px] text-warn">{rateError}</p>}
      {desk && err("market") && <p className="text-[13px] text-down">{err("market")}</p>}
      {error && (
        <p role="alert" className="text-[13px] text-down">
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
      <p className="text-center text-[12px] text-faint">Nothing is sent before you confirm.</p>
    </form>
  );

  const sheets = (
    <>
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
            forgetFreeCash();
            // Done: its prices are now the order's own lines, and the same order is not sent twice by accident.
            setForm((x) => ({ ...x, ...NO_PRICES, amount: "", all: false }));
            setSent(afterStop ? "Your stop is taken back from the exchange first, then this order goes out. You can follow it below." : held ? "The order waits for its price. You find it below." : f.route === "paper" ? "Done with practice money." : "The order is on its way. You find it below and in Activity.");
            onSent?.(id);
          }}
        />
      )}
    </>
  );
  if (desk) {
    return (
      <section aria-label="Order">
        {form}
        {sheets}
      </section>
    );
  }
  return (
    <Card>
      {form}
      {sheets}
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
  const verb = buy ? _t("Buy") : _t("Sell");
  // An engine from before several targets leaves them out without a word.
  const dropped = !!r.targets?.length && !p.atTargets?.length && p.atTarget == null;
  const why = p.blocked ?? (dropped ? "The engine this page is connected to is older than the page and does not know several targets, so they would be lost. Update it, or use one target." : "");
  const blocked = !!why || !p.token;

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
      {why && (
        <Notice tone={p.needsKeyConsent && !r.acceptUncheckedKey ? "warning" : "danger"} title="This order cannot be sent">
          {why}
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
          {p.atStop != null && <Row label="If the stop-loss is hit" value={money(p.atStop)} tone={p.atStop < 0 ? "down" : "up"} sub={`${p.atTargets?.length ? "Before any target, so all of it. " : ""}Both fees included. In a fast market it can be worse`} />}
          {p.atTarget != null && <Row label="If the target is hit" value={money(p.atTarget)} tone={p.atTarget < 0 ? "down" : "up"} sub="Both fees included" />}
          {p.atTargets?.map((t, i) => (
            <Row
              key={t.price}
              label={`Target ${i + 1} at ${priceText(t.price)}`}
              value={money(t.result)}
              tone={t.result < 0 ? "down" : "up"}
              sub={`Sells ${amountText(t.qty)} ${unit} (${Number(t.pct.toFixed(2))} %), fee ${money(t.fee)}. Both fees included`}
            />
          ))}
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
      <p className="mt-4 text-[13px] text-faint">Chartaurus gives no advice on what to buy. None of our own studies found a strategy that earns reliably.</p>
    </Sheet>
  );
}
