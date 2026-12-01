# C3 and C4: HIP-3 market costs and Hyperliquid's top traders, recording pre-registration

Pre-registered 2026-12-01, before the collectors' code and before any recorded row. Ideas 5 and 7 of
`proposals/2026-12-01-new-edge-ideas.md`. Both are passive recordings for 30 days; the rules that judge them are
fixed here, now. Nothing trades, no book changes. What was looked at before writing: the shape of the public answers
only (`perpDexs`: 10 builder dexes, among them `xyz` with `xyz:XYZ100`, `xyz:GOLD`, single stocks and commodities;
`meta` per dex with `growthMode` and `deployerFeeScale`; `metaAndAssetCtxs` per dex with funding, premium, oracle,
mark, mid and impact prices; the stats leaderboard with about 47,000 rows of account value and day, week, month and
all-time P&L, ROI and volume; the stats vault list with about 9,500 vaults). No number was computed.

## C3: HIP-3 as a cheap way to hold slow index and gold rules (`lab.collect.hip3`, job `free-hip3`)

**Recording.** Every hour at :25, for every dex `perpDexs` lists except the first (the main dex, already recorded by
`free-hyperliquid`): `meta` and `metaAndAssetCtxs` with `dex`. One row per market and hour in `free/hip3/ctx.parquet`
(point in time, `lab.collect.pit`): dex, coin, funding (the hourly rate), premium, oracle, mark, mid, impact bid and
ask, open interest, day notional volume, growth mode, deployer fee scale, max leverage, delisted. Health in
`free/hip3/health.json`, a `feeds` row.

**Judged after 30 days of recording** (first full UTC day to the 30th), on the reference markets: `xyz:XYZ100`
against QQQ and `xyz:GOLD` against GLD (the lab's daily ETF closes, `etf/daily`), and any other dex's market whose
name is one of `SP500`, `US500`, `SPX`, `XYZ100`, `NDX`, `GOLD`, `XAU` against SPY, QQQ or GLD by that name. Per
market:
1. holding cost of a long a year: the mean hourly funding times 8,760, plus 12 round trips a year at the taker fee
   Hyperliquid's fee page gives for HIP-3 times the market's `deployerFeeScale`, cut by 90 % when its growth mode is
   enabled; **pass below 4 %**;
2. tracking: on days both trade, the market's mark from the hour nearest the ETF's close (21:00 UTC in winter,
   20:00 in summer) to the next such hour against the ETF's close to close return; **pass when the 95th percentile of
   the absolute difference is below 0.5 %**;
3. spread: the median of (impact ask - impact bid) / mid; **pass below 5 bps**.
A market that passes all three is a venue proposal: the existing S2 rules (`smallaccount_s2`) run on it on paper,
under a new pre-registration. One trial per judged market, `hand:hip3_c3:<market>`, counted only.

## C4: the top traders' positions as a signal (`lab.collect.hl_leaders`, job `free-hl-leaders`)

**Recording.** Once a day at 00:05 UTC: the stats leaderboard and vault list; the selection is the 50 rows with the
highest month P&L among accounts with an account value of at least 100,000 USD, not a vault address, and a month
volume at most 200 times the account value (market makers out). For each, `clearinghouseState`: the signed notional
of BTC, ETH and SOL and the account value. Stored in `free/hl_leaders/`: `board.parquet` (the 500 rows with the
highest month P&L, every window's P&L, ROI and volume), `positions.parquet` (address, coin, signed notional, account
value), `signal.parquet` (per coin: the summed signed notional over the summed account value of the selection, the
coin's mid at the same minute, accounts read).

**Judged after 30 days** (the 90 coin days of the first 30 full days): the Spearman correlation of the signal with
the coin's return over the next 24 hours (mid to the next day's mid), pooled over the three coins. **Continue when
the correlation is above 0.10 and its t statistic (`r * sqrt(n - 2) / sqrt(1 - r^2)`) above 2**; else the idea
ends and the recording stops. Continuing means more recording, never trading. One trial, `hand:hl_leaders_c4:ic`,
counted only.

## Trials

Declared now, registered when judged: one per judged C3 market (at most 7 by the names above, declared as 7) and one
for C4. The recordings themselves add none.

No number.
