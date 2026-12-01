# L1: leveraged ETF decay, short both 3x legs on HIP-3 (pre-registration)

Pre-registered 2026-12-01, before the study's code and before any return was computed. Idea 1 of
`proposals/2026-12-01-new-edge-ideas-round2.md`: a 3x ETF resets its leverage every day and so loses against three
times its index over several days, more the more the index moves (volatility drag, roughly beta(beta-1)/2 times the
variance, plus fees and financing). Short the bull and the bear ETF together and earn both legs' drag, roughly
neutral to the direction. The cost path is new: on HIP-3 (`xyz:SOXL`, `xyz:SOXS`) a short costs a fee under 2 bps
plus funding, no borrow fee. The question the test answers: is the drag large enough after funding.

What was looked at before writing: the lab's `etf/daily` has no SOXL, SOXS or TQQQ. Yahoo's chart endpoint (the lab's
existing path, `etf_trend.download_yahoo`) serves daily data for SOXL and SOXS from 2010-03-11, TQQQ from 2010-02-11,
QQQ from 2000, SOXX from 2001, all to 2026-11-30 without gaps in its rows, with split events (SOXL 2, SOXS 10 reverse
splits, the last on 2026-03-05 and 2026-07-15, TQQQ 8, SOXX 2). Counts, first and last dates and split events only;
no price, return or drag was computed.

## The data

Yahoo's daily `close` (adjusted for splits, not for dividends: a perp tracks the price, a short perp pays no
dividend) for SOXL, SOXS, TQQQ, QQQ, SOXX, fetched once, stored with the fetch time in `results/letf_decay_l1.json`.
Split check before any number: on every listed split date and the day after, the series' daily return must lie
within 15 percentage points of three times (SOXL, TQQQ) or minus three times (SOXS) the index's (SOXX, QQQ) return
that day; and no daily return anywhere may exceed 70 % in size. A failed check stops the study (reported, no number).

## The two books (both judged, each on its own)

- **A, SOXL and SOXS:** short SOXL and short SOXS, each 50 % of the book's equity (gross 1x). Gross 1x, not 2x:
  the idea's "25 USD each on 100 USD (1x a leg)" contradicts itself; the lower gross is chosen now because a month
  like +30 % in semiconductors costs the SOXL short most of its notional, and 2x gross would double that.
- **B, TQQQ against Nasdaq-100:** short TQQQ with notional N and long QQQ with notional 3N (the stand-in for a
  3x long position on HIP-3's `xyz:XYZ100`, not reset daily), gross 4N = the book's equity (gross 1x).

**Rebalance (main rule):** at the close of the first trading day of each month both legs are set back to their
targets on the equity at that close. **Band (counted trial, reported, not judged):** instead, at any close where a
leg's notional is more than 25 % away from its target.

**Daily marking:** each leg's P&L is its notional times the day's close-to-close return (minus for a short); the
notionals drift with prices between rebalances. Equity at or below 0 ends the book (0 after).
**Costs:** 2 bps on every traded notional (the start and each rebalance). **Funding:** three levels, 0 %, 5 % and
10 % a year on the gross notional, accrued per calendar day between closes. Cash earns nothing (conservative).

## Periods

In-sample 2016-01-01 to 2020-12-31: reported, not judged. **Validation, judged:** 2021-01-01 to 2026-11-30, six
calendar years (2026 to November).

## The pass (validation, main rule, each book on its own)

At 5 % funding: the book's CAGR above 8 %, Sharpe (daily returns, times sqrt 252) above 0.8, maximum drawdown of the
daily equity below 25 %, at least 4 of the 6 years positive. At 10 % funding: CAGR above 0. All five must hold.

Reported, not judged: every funding level and both periods; the worst month and its date; each year; the band
variant; the drag on its own (book at 0 % funding minus costs); a straight-line month of +30 % and -30 % in the index
(21 equal daily steps) applied to each book; as a reality check of the funding level, the mean annualized funding of
Binance's SOXLUSDT perp (`hist/binance_um/funding`) and of HIP-3's `xyz:SOXL` and `xyz:SOXS` in the C3 record
(`free/hip3/ctx.parquet`, hours since 2026-12-01).

## What follows from it

A book that passes: a pre-registration for a 60-day forward paper record on HIP-3's real marks and funding (as the
idea says), still no money. Fail: that book's idea ends.

## Trials

Four, family hand, registered in R5 before the numbers (the run's registry copy):
`hand:letf_decay_l1:soxl_soxs`, `hand:letf_decay_l1:tqqq_qqq`, `hand:letf_decay_l1:soxl_soxs_band`, `hand:letf_decay_l1:tqqq_qqq_band`.

No number.
