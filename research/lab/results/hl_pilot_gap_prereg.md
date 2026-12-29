# What twelve real days on Hyperliquid cost against the paper twin m4_hl_5x5 (pre-registration)

Registered 2026-12-29, committed alone, before the code and before any slippage, cost, return or gap was computed. A
reading of records: nothing is sent, started, armed or changed, `lab.paper.hl_live` and every cost model stay as they
are. Context: `results/review_2026-10-27.md` (sections 2 and 3), `results/m4_fill_c2_r2.md`, R5's registry, R6's windows,
the readiness ladder. Code: `lab.experiments.hl_pilot_gap`, written after this file. Result: `results/hl_pilot_gap.md`.
Nothing here changes once a number exists.

## Question

From 2026-12-02 to 12-14 the executor traded m4_hl_5x5 with real money. What is live less paper, and what is it made of?

## What was seen before

- The task's brief: 48 orders on nine send days, one stop that fired, nine closing orders, fees empty in part, the
  proposal of 5.5 bps in `results/m4_fill_c2_r2.md`.
- The records' field names and types, the time and kind of every line of the log, the coins and sides of the orders,
  which rows have a fee and a paper slippage, the time and direction of the two transfers, the paper job's schedule,
  the code of `hl_live`, `hl_dryrun`, `m4_hl_small`. No fill price, mid, slippage, fee, transfer or account value was
  printed.
- Checks of structure: every order of the nine sends filled; live and paper hold the same coins after every send; the
  size of every new position gives the same sizing base within about 1 %; the base over the account's value and over the
  paper's equity at the send days, to two decimals. Those ratios show coarsely how both accounts moved. No gap was
  formed from them.
- Coverage: recorded books within 70 s of 06:15 and 06:40 for every coin held, except APE and MEME on 12-04 and ALT,
  SAND and ZK on 12-09 (new in the book, not yet in the recorder's list that day). Funding and hourly candles complete.

**The brief's 40 minutes are about 25.** m4_hl_5x5's job runs at 06:15 UTC since its first commit (research/ops/jobs.yaml;
06:00 is m4_hl_small's), its orders files were written at 06:15 or 06:16 on every day from 12-02 on. The part keeps its
meaning, the wait between the paper's marks and the live send, with the paper's true time.

## The records and how an order gets its coin

- **Window:** 12-02 06:40 to 12-14 02:15 UTC. A day runs from one send (or the line "nothing to send") to the next, the
  last one from 12-13 06:40 to the value read just before the closing orders: twelve days.
- **Coin and side before 12-10:** the log holds fills without a coin. Order i of a send is order i of that day's
  orders file (both come from `hl_dryrun.plan`: closes first, then opens, by name); on 12-02, when the paper sent nothing
  and the account started flat, the coins held on paper by name. It counts as matched when a close has the size held live
  and an open the size of the paper's position times base over equity, within 2 %. Else it is named as unmatched.
  From 12-10 on `costs.jsonl` names the coin and must agree with the log.
- **Base:** the money the executor sizes on (`hl_live.book_targets`), the median over all opens of size live over size on
  paper times the paper's equity that day. All live returns are shares of this base, all paper returns shares of
  the paper's equity after its fills that day: the same notional per unit. The base is never written down.
- **Mid at the send (m40):** `costs.jsonl`'s mid where stored; else the recorded book nearest the send, marked **book mid**
  (it was read 30 to 70 s after the send, so a single order's slippage carries that drift). Without a book within 5
  minutes the slippage is **not measured**: the order is named, left out of the median, and enters the daily parts
  at the paper's slippage (difference 0), its price difference then lying in the wait.
- **Mid at the paper's run (m15):** a traded coin's from its limit price (1 % through the mid, `hl_dryrun`), else the
  recorded book nearest 06:15.

## Per order (48 sends, 9 closes, 1 stop)

In bps, positive is paid: live fill against m40; the recorded book nearest the send walked for that size
(`m4_fill_c2.walk`) against its own mid; the paper's booked slippage; live fill against the paper's fill price
(the wait included). The 12-02 orders are compared with the paper's orders of 12-01, which opened the same positions
a day earlier (marked, slippage only). Closes and the stop have no paper order: shown, not judged.

## Per day: live less paper, in points of the base

Live return: the value at the next send less the value at this one, less `flows.jsonl` in between, over the base.
Paper return: the next journal row's price and funding P&L less this row's cost, over this row's equity. The last day's
paper end has no run: the paper's positions at the recorded books nearest 12-14 02:15 and the lake's funding (marked).
With w the position after the day's fills over base or equity, and primes the next day's marks:

1. **wait:** sum of w_paper x ((m40' - m15') - (m40 - m15)); on the last day m15' = m40'.
2. **slippage:** live fills against m40 over the base, less the paper's booked slippage over its equity (sign: paid is minus).
3. **fees:** `fee_usd` where recorded, else 4.5 bps (marked), less the paper's 4.5 bps.
4. **funding:** position x hourly open x the lake's hourly rate in the interval, less the journal's funding.
5. **size and rounding:** sum of (w_live - w_paper) x (m40' - m40).
6. **stop:** the stopped position at the stop's fill against m40' at the day's end, with its fee. The log has no fill price:
   the trigger is 40 % over the entry (`hl_live.stop_orders`), the time the first recorded book with its mid at or past the
   trigger in the hour before the log's line (else the log's time), the fill the trigger plus that book's walk. Estimated,
   marked.
7. **rest:** the gap less parts 1 to 6. It holds mark price against mid, the book read up to 70 s after the value, the
   stop's estimate, transfers made by hand (not in `flows.jsonl`).

Parts 1 to 6 are each computed from the records, never from the gap. With the rest the parts sum to the gap by
construction, so the honest check is the rest: **explained** is a day whose rest is within 0.05 points, and the count of
such days is reported. A rest above 1 point is named as an unexplained day.

The closing orders are a line of their own (slippage and fees over the base; no value was logged after them, so no rest).
Totals are shown with and without the entry of 12-02 (live opened ten positions, paper paid on 12-01, outside the
window).

Coins held on one side only, per day after the send and at the day's end, with the log's reason.

## Reading, fixed now

**d** = live slippage less the paper's booked slippage per order, over the sends with a measured slippage. Median and 90th
percentile, equal weight an order. Band: 95 %, 10,000 bootstrap draws of whole send days, seed 7.

- **too few to tell** when fewer than 30 orders or 6 days are measured;
- **paper costs hold**: median d at most 2 bps and the median's band ends under 5;
- **paper is too cheap**: median d above 2 bps and the median's band starts above 0;
- everything else: **too few to tell**.

Beside it, deciding nothing: d on the orders with a stored mid (12-10 to 12-12), d without 12-02, live against the walked book.

**The line on m4_hl_small's 5.5 bps:** the notional weighted mean of live slippage over the same orders, with the same
bootstrap. **Supports** when 5.5 lies in the band and today's 4.4 does not; **contradicts** when 5.5 lies outside; **too few
orders to tell** when both lie inside or fewer than 30 orders are measured. No model is changed.

## Privacy

Public repository: the result holds basis points, points, shares, dates, coins and counts. No account value, base, size,
price, transfer, order id, nonce, address, name or note. A test reads the written files for such fields.

## Trials

**0 trials.** Nothing is searched, no strategy variant, parameter or backtest is run, no lockbox return is read. Declared
in `lab.ops.trial_audit`.
