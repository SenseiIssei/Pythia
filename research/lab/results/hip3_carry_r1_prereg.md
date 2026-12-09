# R1: HIP-3 carry with real stocks, short xyz's stock perp and long the stock (pre-registration)

Registered 2026-12-09 and committed before the study's first number. Proposed in the Hyperliquid lane on 2026-12-09
(round 3, R1) and chosen by the owner for registration the same day. Context: `results/hl_basis_p9.md` (P9),
`results/hip3_spread_d2.md` (D2), `results/hip3_weekend_q1.md` (Q1), `results/hip3_gold_q3.md` (Q3), R5's registry
(`metrics.trial_pool`), R6's windows (lockbox from 2026-07-01, not read). Code: `lab.collect.hip3_1d` (Q1's
collector), daily stock closes from Yahoo's chart API (`lab.experiments.etf_trend.download_yahoo`) and
`lab.experiments.hip3_carry_r1` (written after this file). Result: `results/hip3_carry_r1.md` and `.json`. Nothing here
may change once a number exists; a change is a new registration. Data and study only: no account, key, order or book.

**What was seen before writing.** P9's result (spot against perp on Hyperliquid's main dex earned +12.2 % a year on
funding, below HLP's +18.2 %), D2's (a funding gap rule between two HIP-3 dexes churned and lost 6.9 bps a trade),
Q1's (xyz's equity perps over the Monday: funding +4.4 bps a position for the fade, whose side changed with the
weekend move) and Q3's (xyz:GOLD against PAXG: the funding gap paid +0.68 % of the capital over 72 days held). On
2026-12-09, fields and reachability only: xyz's funding is in Q1's collector (`fundingHistory`, hourly, for Q1's
universe); Yahoo's chart API answers from the server (a 5-day request for TSLA, only the first bytes looked at);
Stooq serves an HTML page. No level, mean or sign of any xyz market's funding was computed for this question, and no
stock price was read.

## Question

xyz's HIP-3 perps on US stocks trade around the clock, mostly against traders who want to be long. When their longs
pay funding, a short perp held against the same stock bought outright (Alpaca: no commission, fractional shares from
1 USD) earns that funding with little price risk. After both legs' costs and the gap between the perp and the stock,
does such a book earn more than 8 % a year on its capital and more than HLP?

## Universe and data

- **Markets**: Q1's fixed list of single US stocks and US ETFs (`lab.experiments.hip3_weekend_q1.UNIVERSE` without
  the two index perps XYZ100 and SP500, which have no stock of their own), each paired with its US listing.
- **Perp**: daily candles (00:00 UTC) and hourly funding (positive: the longs pay) from `lab.collect.hip3_1d`.
- **Stock**: daily adjusted closes (splits and dividends) from Yahoo's chart API, at the US close (20:00 or 21:00
  UTC); a market whose download fails is left out and named.
- **Liquidity**: a market may be entered only when its perp's mean daily notional over the 7 days before is at least
  1M USD.
- **Splits**: a market with a split in its days in range (Yahoo's split events) is left out and named; a pair day on
  which the perp's and the stock's returns differ by more than 25 % is listed in the results as a data check.
- Every candle closing after 2026-07-01 00:00 UTC, every settlement after it and every stock close after 2026-06-30
  is cut before anything is computed.

## The rule (one trial)

- **Signal** at 00:00 UTC of each US market day D (a weekday that is not a NYSE full-day closure): g = the mean of
  the market's last 168 hourly funding rates times 8,760 (a year).
- **Book**: 5 slots on a capital C; a slot holds one pair, a stock leg and a perp leg of C / 10 each (the perp at 1x
  on its own margin). Flat slots earn 0.
- **Entry**: at D's signal, markets with g >= 20 % a year, not held, liquid, ranked by g, fill the free slots. The
  stock is bought at D's US close, the perp is shorted at 00:00 UTC of D + 1 (the next daily close after the stock,
  so the legs are filled about 3 to 4 hours apart and nothing is priced before it could be traded).
- **Exit**: at D's signal, a held pair with g < 0, or with g < 5 % after at least 7 days held, is closed the same way:
  the stock sold at D's US close, the perp bought back at 00:00 UTC of D + 1. A pair still held on 2026-06-30 is closed
  at that day's US close and 00:00 UTC of 2026-07-01, with its costs.
- **Daily return on C**, on the perp's 00:00 UTC grid: the stock leg marked at its last US close, the perp leg at its
  close, plus the funding settlements the short perp received or paid since the day before (the sign of each rate
  taken as it is), minus costs on fill days.
- **Costs a fill** (as a fraction of the leg): perp 9 bps taker plus 3 bps half spread; stock 0 commission plus 2 bps
  half spread. A round trip of the pair: 2 x 12 + 2 x 2 = 28 bps of a leg. Beside, not judged: the perp in growth mode
  (0.9 bps) and the half spreads doubled.

Days from the first US market day on which any universe market has 168 settlements to 2026-06-30.

## Reading rule

Over the days in range, **worth a forward paper book** when all hold:
1. at least 20 round trips and at least 300 pair-days held;
2. the yearly net return on C above 8 % and above HLP's over the same days (HLP from `lab.experiments.hlp_h1`'s
   steps, as P9 and Q3 did);
3. the 5th percentile of a bootstrap of the daily returns in blocks of 7 days (2,000 draws, seed 0) of the mean
   above 0;
4. the net return on C above 0 in both halves of the days.
Else **not worth it**, each failed rule named. Reported, not judged: every round trip (market, entry, exit, days,
funding part, price part, costs); the sums of the funding, price and cost parts; the share of slot-days filled; the
entry thresholds 10 % and 30 % a year beside 20 %; the costs beside; the mean and the spread of the perp's move
between the US close and 00:00 UTC over all market days, and its mean on entry and exit days; the largest drawdown
on C; DSR over R5 and the hand family. At 10 USD a leg C is 100 USD (a 150 USD account keeps 50 USD free). A "worth"
proposes a forward paper book under its own pre-registration; no money, no order.

## Trials

1 trial, family hand: `hand:hip3_carry_r1:carry`, registered in R5 before the numbers (the run's registry copy). The
thresholds and costs beside are views of the same rule. Declared in `lab.ops.trial_audit`.

No number.
