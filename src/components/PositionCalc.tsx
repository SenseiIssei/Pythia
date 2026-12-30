// The position calculator: from what the account may lose to how much to buy,
// with every cost inside. It only calculates; it places nothing. On the Chart
// page its three prices are lines a person can drag, on its own page they are
// typed.

import { _t } from "../i18n/t";
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { BigNumber, Button, Card, Field, List, Notice, Segmented, inputCls, money as moneyIn } from "../design";
import { More, Row } from "../pagekit";
import { useAdvanced } from "../uiMode";
import { fmtNumber } from "../lib/intl";
import { costPresets } from "../trading/costs";
import { priceDigits } from "../trading/chartView";
import { loadPlanPrefs, parseAmount, priceText, savePlanPrefs, type PlanDraft, type PlanPrefs } from "../trading/planState";
import type { Ticket } from "../trading/practice";
import { otherSide, plan, roundQty, type Side } from "../trading/risk";

/** Round numbers, so that the result can be checked in the head. */
const EXAMPLE: Record<Side, PlanDraft> = {
  long: { side: "long", entry: "100", stop: "95", target: "110" },
  short: { side: "short", entry: "100", stop: "105", target: "90" },
};

export const EMPTY_PLAN: PlanDraft = { side: "long", entry: "", stop: "", target: "" };

const amount = (p: number) => {
  const d = priceDigits(p);
  return fmtNumber(p, "en-US", { minimumFractionDigits: 0, maximumFractionDigits: d });
};
const pct = (x: number, d = 2) => `${x.toFixed(d)} %`;

export function PositionCalc({
  draft,
  onChange,
  base,
  venue,
  action,
  title = "Position size",
  feeNote,
  help,
  account,
  onQty,
  practice,
  currency = "USD",
}: {
  draft: PlanDraft;
  onChange: (d: PlanDraft) => void;
  /** The asset, "BTC"; null where the page does not know it. */
  base: string | null;
  /** The cost preset that fits the chart's market; null keeps the last choice. */
  venue: string | null;
  /** A button next to the title (the chart's "Clear"). */
  action?: { label: string; run: () => void };
  title?: string;
  /** What a person should know about the fees of this very market. */
  feeNote?: string;
  /** Explains each field and offers an example while the prices are empty. */
  help?: boolean;
  /** The free money of a connected account; without it the person types a size. */
  account?: number;
  /** The size that fits, rounded down, whenever it changes; null while the prices make no plan. For an order window. */
  onQty?: (qty: number | null) => void;
  /** Practice mode: its own account and kind of order, and what to do with the result. */
  practice?: { account: number; waiting: boolean; ticket: (t: Ticket) => ReactNode };
  /** The money the prices and the account are in. */
  currency?: "USD" | "EUR";
}) {
  const money = (n: number) => moneyIn(n, 2, currency);
  const advanced = useAdvanced();
  const [prefs, setPrefs] = useState<PlanPrefs>(() => ({ ...loadPlanPrefs(), ...(venue ? { venue } : {}) }));
  const [own, setOwn] = useState<{ fee: string; slip: string } | null>(null);
  const presets = useMemo(() => costPresets(base ?? ""), [base]);
  const preset = presets.find((p) => p.id === prefs.venue) ?? presets[0];
  const atOnce = own ? (parseAmount(own.fee) + parseAmount(own.slip)) * 100 : preset.taker + preset.slip;
  // A waiting order pays no spread, but it may never be filled. The stop never waits.
  const maker = practice ? practice.waiting : prefs.maker;
  const waiting = own || !maker ? atOnce : preset.maker;

  const set = (p: Partial<PlanPrefs>) => {
    const next = { ...prefs, ...p };
    setPrefs(next);
    savePlanPrefs(next);
  };
  const given = practice?.account ?? account;
  const r = plan({
    side: draft.side,
    account: given ?? parseAmount(prefs.account),
    riskPct: parseAmount(prefs.riskPct),
    entry: parseAmount(draft.entry),
    stop: parseAmount(draft.stop),
    target: draft.target.trim() === "" ? null : parseAmount(draft.target),
    entryBps: waiting,
    stopBps: atOnce,
    targetBps: waiting,
    leverage: parseAmount(prefs.leverage),
  });

  const qty = r.ok ? roundQty(r.qty) : null;
  useEffect(() => onQty?.(qty), [qty, onQty]);

  // The other direction keeps the distances: stop and target swap sides of the entry.
  const turn = (side: Side) => {
    if (side === draft.side) return;
    const entry = parseAmount(draft.entry);
    const digits = Math.max(...[draft.entry, draft.stop, draft.target].map((s) => /[.,](\d+)\s*$/.exec(s)?.[1].length ?? 0));
    const flip = (s: string) => {
      const x = otherSide(entry, parseAmount(s));
      return x == null ? s : priceText(x, digits);
    };
    const wrong = side === "long" ? parseAmount(draft.stop) > entry : parseAmount(draft.stop) < entry;
    onChange(wrong ? { ...draft, side, stop: flip(draft.stop), target: flip(draft.target) } : { ...draft, side });
  };

  const input = (label: string, value: string, on: (v: string) => void, hint?: string) => (
    <Field label={label} hint={hint}>
      <input inputMode="decimal" autoComplete="off" value={value} onChange={(e) => on(e.target.value)} className={`${inputCls} tabular`} />
    </Field>
  );

  return (
    <Card title={title} right={action && <Button variant="ghost" size="sm" onClick={action.run}>{action.label}</Button>}>
      <div className="space-y-3">
        <Segmented<Side>
          label="Direction"
          value={draft.side}
          onChange={turn}
          options={[
            { id: "long", label: "Buy" },
            { id: "short", label: "Short" },
          ]}
        />
        <div className="grid grid-cols-2 gap-3">
          {given == null && input(_t("Account"), prefs.account, (account) => set({ account }), help ? "All the money you trade with." : undefined)}
          {input("Risk per trade, %", prefs.riskPct, (riskPct) => set({ riskPct }), help ? "What one wrong trade may cost you." : undefined)}
          {input(_t("Entry"), draft.entry, (entry) => onChange({ ...draft, entry }), help ? "The price at which you get in." : undefined)}
          {input(_t("Stop-loss"), draft.stop, (stop) => onChange({ ...draft, stop }), help ? (draft.side === "long" ? "Where you give up, below the entry." : "Where you give up, above the entry.") : undefined)}
          {input(_t("Target"), draft.target, (target) => onChange({ ...draft, target }), help ? "Where you take the profit. May stay empty." : undefined)}
          <Field label="Costs of">
            <select
              value={own ? "own" : preset.id}
              onChange={(e) => {
                if (e.target.value === "own") setOwn({ fee: String(preset.taker / 100), slip: String(preset.slip / 100) });
                else {
                  setOwn(null);
                  set({ venue: e.target.value });
                }
              }}
              className={inputCls}
            >
              {presets.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.label}
                </option>
              ))}
              <option value="own">My own numbers</option>
            </select>
          </Field>
          {own && input("Fee per side, %", own.fee, (fee) => setOwn({ ...own, fee }))}
          {own && input("Spread and slippage, %", own.slip, (slip) => setOwn({ ...own, slip }))}
          {advanced && input("Most the position may be, x account", prefs.leverage, (leverage) => set({ leverage }), "1 means no borrowed money.")}
          {advanced && !own && !practice && (
            <Field label="Order type">
              <select value={prefs.maker ? "maker" : "taker"} onChange={(e) => set({ maker: e.target.value === "maker" })} className={inputCls}>
                <option value="taker">At once (taker)</option>
                <option value="maker">Waiting limit (maker)</option>
              </select>
            </Field>
          )}
        </div>

        {feeNote && !own && <p className="text-[13px] leading-snug text-muted">{feeNote}</p>}
        {draft.side === "short" && !own && preset.spot && (
          <p className="text-[13px] leading-snug text-muted">A short needs a borrowed coin or share, or a perp. The interest for that is not in these numbers.</p>
        )}

        {!r.ok ? (
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-card bg-surface-2 px-4 py-3">
            <p role="status" className="text-sm text-muted">
              {r.why}
            </p>
            {help && !draft.entry && !draft.stop && (
              <Button variant="secondary" size="sm" onClick={() => onChange(EXAMPLE[draft.side])}>
                Show me an example
              </Button>
            )}
          </div>
        ) : (
          <div role="status" aria-label="Result">
            <BigNumber label="Size" value={`${fmtNumber(roundQty(r.qty), "en-US", { maximumSignificantDigits: 4 })}${base ? ` ${base}` : ""}`} size="md" sub={`worth ${money(r.notional)} at entry`} />
            <List className="mt-2">
              <Row label="If the stop is hit" value={`−${money(r.loss)}`} tone="down" sub="Costs included" valueSub={`${pct(r.lossPct)} of the account`} />
              <Row
                label="Back to zero at"
                value={amount(r.breakEven)}
                sub="The price that pays back all costs"
                valueSub={`${pct(r.breakEvenPct, r.breakEvenPct < 0.1 ? 3 : 2)} away`}
              />
              {r.net != null && r.gross != null && (
                <Row
                  label="If the target is hit"
                  value={r.net >= 0 ? `+${money(r.net)}` : `−${money(-r.net)}`}
                  tone={r.net > 0 ? "up" : "down"}
                  sub={`${money(r.gross)} before ${money(r.costAtTarget ?? 0)} costs`}
                  valueSub={r.ratio != null ? `${r.ratio.toFixed(2)} x the loss` : undefined}
                />
              )}
              {r.winRate != null && <Row label="Has to win" value={`${(r.winRate * 100).toFixed(0)} % of the time`} sub="Just to end at zero" />}
            </List>
            {practice?.ticket({
              side: draft.side,
              waiting: practice.waiting,
              qty: r.qty,
              entry: parseAmount(draft.entry),
              stop: parseAmount(draft.stop),
              target: draft.target.trim() === "" ? null : parseAmount(draft.target),
              risk: r.loss,
              entryBps: waiting,
              atOnceBps: atOnce,
              targetBps: waiting,
            })}
            {r.capped && (
              <Notice tone="info" className="mt-2">
                The stop is so close that your risk would allow a bigger position than the account can pay for. The size is limited to the account.
              </Notice>
            )}
            {r.net != null && r.net <= 0 && (
              <Notice tone="warning" className="mt-2">
                The target is too close: costs are higher than the profit there.
              </Notice>
            )}
            {r.net != null && r.net > 0 && r.costShare != null && r.costShare > 0.25 && (
              <Notice tone="warning" className="mt-2">
                Costs take {(r.costShare * 100).toFixed(0)} % of the profit at this target.
              </Notice>
            )}
          </div>
        )}
        <More title="How this is worked out">
          <p className="text-[13px] leading-relaxed text-muted">
            Size = what you may lose, divided by the loss per unit at the stop. That loss includes the fee and the spread on the way in and out:{" "}
            {!Number.isFinite(atOnce)
              ? "enter your costs above"
              : waiting === atOnce
                ? `${(atOnce / 100).toFixed(3)} % per side here`
                : `${(waiting / 100).toFixed(3)} % for a waiting order and ${(atOnce / 100).toFixed(3)} % for the stop, which always sells at once`}
            . Fees are the lowest-volume tier and can
            change; check them at your exchange. In a fast market a stop can fill at a worse price than you set, so the loss can be bigger. This is arithmetic, not advice.
          </p>
        </More>
      </div>
    </Card>
  );
}
