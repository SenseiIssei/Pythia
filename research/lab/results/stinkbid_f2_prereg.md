# F2: stink bids forward on Hyperliquid's own minutes of X17's 17 coins, paper (pre-registration)

Registered 2026-12-09 and committed before the code and before any recorded minute of these coins. Proposed in the
Hyperliquid lane on 2026-12-09 and chosen by the owner for registration the same day. Follows X17
(`results/stinkbid_x17.md`), whose own text names the next step: "at most a pre-registration to extend F1's forward
paper record, still no money". F1 (`results/stinkbid_f1_prereg.md`) keeps running unchanged on BTC, ETH and SOL;
F2 is a second book beside it. Data and paper only: no account, key, order or wallet; nothing a live bot or the
engine reads changes.

**What was seen before writing.** All numbers of X17 (pass on Binance spot 2022-12 to 2026-11: 4,261 fills, +55.9 bps
net a fill at 9 bps, blocks +57, +83, +31, +40, 16 of 17 coins positive, drawdown 7.7 %, fills clustered in the same
cascades) and of the readiness ladder's step 2 for S1 (`results/stinkbid_step2.md`: failed on deflation, DSR 0.022,
and on a PBO that cannot be measured; one bar late and at the era's costs the rule stays positive). On the server,
dates only: `free/hl_candles/m1.parquet` holds BTC, ETH and SOL from 2026-11-28; the 17 coins' recording
(`results/hl_candles_x17_prereg.md`, amended 2026-12-09) is on main but not yet deployed, so no minute of them
exists. No price of the 17 coins on Hyperliquid was read.

**Why this and not a new rule.** The lane's first sketch of F2 (bids 8 to 15 % below on five alts with HYPE, out
after 24 hours) is not tested: it would be a new rule in a family that already fails step 2 on deflation, and every
variant raises the trial count. What the stink bids lack is not another backtest but a record on Hyperliquid's own
wicks, which spot candles stand in for. F2 adds no level, coin choice or exit; it is X17's rule unchanged.

## Question

Do S1's stink bids, unchanged, earn on Hyperliquid's own one minute candles of the 17 coins X17 tested on Binance
spot, over twelve months forward, as X17's history says they should?

## Recording (needs the deploy of `hl_candles_x17`, the owner's decision)

`lab.collect.hl_candles` with its X17 list (AAVE, ADA, ATOM, AVAX, BCH, DOGE, DOT, FIL, LINK, LTC, NEAR, kPEPE, SUI,
TRX, UNI, XLM, XRP), job `free-hl-candles` hourly, unchanged by F2. F2 does not fetch anything itself.

## Paper book (`lab.paper.stinkbid_f2`, a daily job after `paper-stinkbid`, both written after this file)

- **Start**: 00:00 UTC of the first day on which every one of the 17 coins has at least 99 % of the day's 1,440
  minutes stored (the feeds row's rule); written into the book's first journal row and never moved.
- **Rule**: S1's unchanged (`lab.experiments.stinkbid_s1`): levels 4, 7 and 10 % below the last hour's close, a fill
  when the minute's low is 0.2 % through the bid, take profit +3 % with the same 0.2 %, time exit after 6 hours,
  9 bps a round trip, one position per coin and level, 10 USD an order, 510 USD cash (17 coins x 3 levels x 10 USD).
  kPEPE is priced per 1,000 PEPE; returns do not depend on it.
- **Replay** every day on every stored minute from the start to the last full hour. A position whose exit the data
  has not reached is open and marked at the last close. A coin's minute gap the API no longer serves stays a gap; the
  replay sees no low there (no fill and no exit in it), counted per coin.
- **Book** in `<data>/paper/stinkbid_f2/`: fills.csv (coin, level, fill time, entry, exit time, exit, how, net,
  open), journal.csv (day, equity_usd, drawdown, closed and open fills, net bps a fill, minutes per coin), latest.json.
- **A band** from X17's judged fills (2022-12 to 2026-11, weekly blocks as SB2 did for F1): expected fills a month,
  net bps a fill and the equity of 510 USD after 30, 60, 90 and 365 days (5th, 50th, 95th percentile), computed once
  when the book is built and before its first day is read; the forward report shows the book against it.

## Judged twelve months after the start

On the book's closed fills, all must hold:
1. at least 60 closed fills;
2. mean net return per fill above 40 bps;
3. the book's drawdown below 15 % (S1's hourly equity rule).
Fewer than 60 fills at twelve months: the record runs twelve more months once, then is judged the same way on all its
fills. **Pass**: a proposal to the owner for a live subset that fits the account (10 USD post-only orders through
`lab.paper.hl_live`'s gates, under its own pre-registration), his decision; it does not lift the stink bids past
step 2, which needs a longer record. **Fail**: the extension ends; F1 runs on as registered.

Reported, not judged: net per coin and per level, the 365-day band's position, net at 20 bps a round trip, the
share of fills inside the same cascade hour across coins, F1's book over the same days.

## Trials

One trial, family hand: `hand:stinkbid_f2:forward`, registered when judged, declared now in trial_audit.

No number.
