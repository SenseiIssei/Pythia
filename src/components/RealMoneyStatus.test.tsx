import { describe, expect, it } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { RealMoneyStatusCard, STALE_MS, WordsCard, realMoneyStatus, type StatusInput } from "./RealMoneyStatus";
import type { PumpfunView } from "../pumpfunLive";
import type { OnchainView } from "../onchainLive";
import type { LiveConfig } from "../types";

const NOW = 1_800_000_000_000;
const rate = { price: 150, open: 150, t: NOW };
const eurUsd = { price: 1.1, open: 1.1, t: NOW };

function pumpfun(over: Record<string, unknown> = {}, status: Record<string, unknown> = {}): PumpfunView {
  return {
    running: true,
    killFile: false,
    nowMs: NOW,
    control: null,
    status: {
      t: NOW,
      running: true,
      on: false,
      mode: "test",
      rule: "rule",
      kill: false,
      gate: ["mainnet simulation missing"],
      refusing: null,
      ack: { mode: "test" },
      stops: { daily: false, total: false },
      control: null,
      balanceSol: 0.8,
      limits: { maxDailyLossSol: 0.5, maxTradeSol: 0.25 },
      ...status,
    },
    ...over,
  } as unknown as PumpfunView;
}

function onchain(over: Record<string, unknown> = {}, status: Record<string, unknown> | null = {}): OnchainView {
  return {
    running: false,
    killFile: false,
    nowMs: NOW,
    eurUsd,
    status:
      status == null
        ? null
        : { t: NOW, on: false, mode: null, gate: ["not started"], kill: false, ack: null, totalUsd: 0, limits: null, ...status },
    ...over,
  } as unknown as OnchainView;
}

const armedReal: LiveConfig = { armed: true, paper: false, dryRun: false, venues: [], timeoutSec: 10, extendedHours: false };
const autopilot = { equity: 110, floorEquity: 88, config: { name: "A" } } as unknown as StatusInput["engine"]["running"][number];

function input(over: Partial<StatusInput> = {}): StatusInput {
  return {
    nowMs: NOW,
    engine: { mode: "server", live: { ...armedReal, armed: false }, killSwitch: false, maxDailyLossPct: 3, running: [], eurUsd },
    pumpfun: { v: pumpfun(), err: null, rate },
    onchain: { v: onchain(), err: null },
    ...over,
  };
}

const part = (o: ReturnType<typeof realMoneyStatus>, key: string) => o.parts.find((p) => p.key === key)!;

describe("realMoneyStatus", () => {
  it("says plainly when nothing trades real money, and lists what is still open", () => {
    const o = realMoneyStatus(input());
    expect(o.level).toBe("not");
    expect(o.title).toBe("No real money is trading from this app");
    const e = part(o, "engine");
    expect(e.state).toBe("Not armed");
    expect(e.checks.filter((c) => c.ok === false).map((c) => c.label)).toEqual([
      "Live routing armed by you (typed ARM LIVE on the Live page)",
      "An autopilot or strategy set to Live by you",
    ]);
    expect(e.atRisk).toBeNull();
    expect(part(o, "pumpfun").state).toBe("Not trading");
  });

  it("without an engine with keys it is practice only", () => {
    const o = realMoneyStatus(input({ engine: { ...input().engine, mode: "none", live: null } }));
    const e = part(o, "engine");
    expect(e.state).toBe("Practice only");
    expect(e.checks[0]).toEqual({ label: "Connected to an engine (it keeps the exchange keys you add)", ok: false });
  });

  it("with no backend at all it says practice money only, not unknown", () => {
    const o = realMoneyStatus(
      input({
        engine: { ...input().engine, mode: "none", live: null },
        pumpfun: { v: null, err: "needs a connected backend", rate: null },
        onchain: { v: null, err: "needs a connected backend" },
      }),
    );
    expect(o.level).toBe("not");
    expect(o.title).toBe("This app trades practice money only");
    expect(part(o, "pumpfun").state).toBe("Not connected");
    expect(part(o, "onchain").level).toBe("off");
  });

  it("paper endpoint and dry run are armed but never real money", () => {
    const paper = realMoneyStatus(input({ engine: { ...input().engine, live: { ...armedReal, paper: true }, running: [autopilot] } }));
    expect(part(paper, "engine").level).toBe("off");
    expect(part(paper, "engine").state).toBe("Armed on the paper endpoint: no real money");
    const dry = realMoneyStatus(input({ engine: { ...input().engine, live: { ...armedReal, dryRun: true }, running: [autopilot] } }));
    expect(part(dry, "engine").state).toBe("Armed in dry run: nothing is sent");
    expect(paper.level).toBe("not");
  });

  it("a live autopilot is real money, with its loss bound in money", () => {
    const o = realMoneyStatus(input({ engine: { ...input().engine, live: armedReal, running: [autopilot] } }));
    expect(o.level).toBe("live");
    expect(o.title).toBe("Real money is trading now");
    const e = part(o, "engine");
    expect(e.state).toBe("Trading real money (1 autopilot)");
    expect(e.atRisk).toContain("$110");
    expect(e.atRisk).toContain("$22");
    expect(e.atRisk).toContain("3 % of the account");
    expect(e.stop.page).toBe("risk");
  });

  it("the kill switch wins over an armed engine", () => {
    const o = realMoneyStatus(input({ engine: { ...input().engine, live: armedReal, running: [autopilot], killSwitch: true } }));
    expect(part(o, "engine").state).toBe("Stopped by the kill switch");
    expect(o.level).toBe("not");
  });

  it("the pump.fun bot: trading, stopped, paused, and its wallet as the most it can lose", () => {
    const on = realMoneyStatus(input({ pumpfun: { v: pumpfun({}, { on: true, gate: [] }), err: null, rate } }));
    expect(on.level).toBe("live");
    const p = part(on, "pumpfun");
    expect(p.state).toBe("Trading real money (test)");
    expect(p.atRisk).toContain("0.80 SOL (about");
    expect(p.atRisk).toContain("120");
    expect(p.atRisk).toContain("lost a day");
    const killed = part(realMoneyStatus(input({ pumpfun: { v: pumpfun({ killFile: true }), err: null, rate } })), "pumpfun");
    expect(killed.state).toBe("Stopped by the kill switch");
    expect(killed.checks.find((c) => c.label === "Kill switch off")?.ok).toBe(false);
    const paused = part(realMoneyStatus(input({ pumpfun: { v: pumpfun({ control: { paused: true } }), err: null, rate } })), "pumpfun");
    expect(paused.state).toBe("Paused by you");
  });

  it("old or unreadable data is called out instead of guessed", () => {
    const old = realMoneyStatus(input({ nowMs: NOW + STALE_MS + 60_000, pumpfun: { v: pumpfun({}, { on: true, gate: [] }), err: null, rate } }));
    expect(part(old, "pumpfun").level).toBe("unknown");
    expect(part(old, "pumpfun").state).toBe("Last read 4 min ago");
    expect(old.level).toBe("unknown");
    expect(old.title).toBe("No real money trading that this app can see");
    const down = realMoneyStatus(input({ pumpfun: { v: null, err: "502", rate } }));
    expect(part(down, "pumpfun").state).toBe("Cannot be read");
    expect(down.sub).toContain("pump.fun bot");
  });

  it("a part that is still loading is being read, not unreadable", () => {
    const o = realMoneyStatus(input({ onchain: { v: null, err: null } }));
    expect(o.level).toBe("unknown");
    expect(o.title).toBe("Checking for real money");
    expect(o.sub).toBe("Still reading: On-chain wallet.");
    const broken = realMoneyStatus(input({ onchain: { v: null, err: null }, pumpfun: { v: null, err: "502", rate } }));
    expect(broken.title).toBe("No real money trading that this app can see");
    const live = realMoneyStatus(input({ onchain: { v: null, err: null }, pumpfun: { v: pumpfun({}, { on: true, gate: [] }), err: null, rate } }));
    expect(live.level).toBe("live");
  });

  it("names the server books it cannot see, with their caps", () => {
    const s = part(realMoneyStatus(input()), "server");
    expect(s.state).toBe("Not shown in this app");
    expect(s.atRisk).toContain("250 USD");
    expect(s.atRisk).toContain("120 USD");
    expect(s.stop.page).toBeNull();
  });
});

describe("RealMoneyStatusCard", () => {
  it("renders the answer, the checks with met or open for screen readers, and the way to stop", () => {
    const html = renderToStaticMarkup(<RealMoneyStatusCard o={realMoneyStatus(input())} />);
    expect(html).toContain("No real money is trading from this app");
    expect(html).toContain("Needed before it trades real money");
    expect(html).toContain(": open");
    expect(html).toContain(": met");
    expect(html).toContain("Kill switch on the Risk page");
    expect(html).not.toMatch(/arm now|Arm live<\/button>/i);
  });

  it("explains the words", () => {
    const html = renderToStaticMarkup(<WordsCard />);
    for (const w of ["Kill switch", "Dry run", "Paper endpoint", "GO_FLAT"]) expect(html).toContain(w);
  });
});
