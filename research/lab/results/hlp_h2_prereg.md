# H2: HLP as the small account's first real-money place, forward record and paper book (pre-registration)

Pre-registered 2026-12-01, before the code and before any recorded row. Follows H1 (`results/hlp_history.md`: all five
rules passed on HLP's history, yearly 2023 +200 %, 2024 +56 %, 2025 +19 %, 2026 +11 %, points about 12 days apart so
single bad days like JELLY are not visible). H2 adds what H1 could not see: a dense forward record, fixed withdrawal
rules, and a paper book that runs them. Nothing trades, no real money moves. What was looked at before writing: the
shape of one `vaultDetails` answer for HLP (windows day, week, month, allTime and their perp twins; the day window has
56 points about 7 to 25 minutes apart; `apr`, `maxDistributable`, `isClosed`, `allowDeposits`). No number was computed.

## Recording (`lab.collect.hlp`, job `free-hlp`, hourly at :35)

One `vaultDetails` call for HLP (`0xdfc24b077bc1425ad1dea75bcb6f8158e10df303`). Stored point in time (`lab.collect.pit`)
in `free/hlp/`:
- `snap.parquet`, key ts_us (the run's hour): t_ms of the newest point, value (account value), pnl_all (the allTime
  window's newest P&L), apr, max_distributable, closed, allow_deposits.
- `points.parquet`, key ts_us (the point's own time): the day window's points, value and the step return from the
  point before in the same answer, (pnl - pnl before) / value before; a value at or below 0 gives no step.
Health in `free/hlp/health.json`, a `feeds` row.

## Paper book (`lab.paper.hlp`, job `paper-hlp`, daily at 00:40 UTC)

Book `hlp` in `<data>/paper/hlp/`, journal.csv with `equity_usd` (the column the allocator reads). Start: the first
run, 50 EUR in USD at the allocator's EUR/USD. The index chains the hourly snaps: (pnl_all - pnl_all before) / value
before, flows do not count. Equity = start × index.

Withdrawal rules, fixed now; the first that holds takes the book out:
1. equity 10 % or more below its peak since the start;
2. a fall of 3 % or more over any 24 hours, measured on the hourly snaps of the last day (trailing 24 h at each hour);
3. the vault closed (`isClosed`) or deposits off (`allowDeposits` false);
4. the lock-up: HLP pays out at the earliest 4 days after the last deposit, so an exit inside the first 4 days is
   booked at the index of day 4 after the start, not the day the rule held.
Out means out: the equity stays at the exit value, no automatic re-entry. Back in only with a new pre-registration and
the owner's yes. A recorder gap of 6 hours or more in a row is marked `blind` in the journal (no rule judged on it, the
day's note says so).

## Judged on 2026-12-16 (the 14 full UTC days from 2026-12-02)

**Ready for a real-money proposal** when the book is still in, the hourly record has at most 6 missing hours over the
14 days, and no day is `blind`. Ready means a proposal to the owner only: how the money gets in (his main wallet by
hand, or the API wallet's `vaultTransfer` after a tested 10 USD round trip) and whether HLP joins the allocator (a
change to the allocator rule of 2026-12-01: HLP is not a ladder strategy) are his decisions. The return over 14 days
is reported, never judged: H1 already judged the yield.

## Trials

None: no variant is chosen and no number picks anything. One record, `hand:hlp_h2:forward`, is not a trial.

No number.
