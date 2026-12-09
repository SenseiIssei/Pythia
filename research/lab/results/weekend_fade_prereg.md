# R3F: the weekend fade on commodity perps forward, on paper (pre-registration)

Registered 2026-12-09 and committed before the book's code. The preparation was approved by the owner the same day;
switching the job on is a separate decision of his and has not been made. Follows R3 (`results/hip3_commodity_r3.md`),
whose verdict names this step. Book and code, written after this file: `lab.paper.weekend_fade`, job
`paper-weekend-fade` in `research/ops/jobs.yaml`, added switched off. Paper only: public data, no account, key, order
or wallet; nothing a live bot or the engine reads changes. Nothing here may change once the book has taken its first
position; a change is a new registration with a new record.

**What was seen before writing.** All of R3: 24 weekends of 2026-01-10 to 2026-06-28, 89 positions, +104.5 bps a
weekend after 24 bps of costs, t 2.02 (the bar was 2), without its best weekend t 1.72, 67 % of the weekends won, the
worst position -1,174 bps in price, the next worst -482 bps. Q1's fail of the same rule on equity perps. On 2026-12-09
one look at the eight order books (a Wednesday, 20:27 UTC): half spreads of 0.06 to 4.4 bps, at least 107 USD on
every best level. No weekend after 2026-06-28 was looked at, and none is: R3's lockbox (from 2026-07-01) stays unread.

## Question

Does R3's fade earn after the real spreads on weekends nobody had seen when the rule was fixed?

## The rule

R3's, unchanged where R3 fixed it:
- **Markets**: xyz's GOLD, SILVER, COPPER, PLATINUM, PALLADIUM, CL, BRENTOIL and NATGAS. A delisted one drops out, none
  is added.
- **Weekend**: the futures trade on its Friday and its Monday. Not counted: the weekends with a CME holiday on one of
  the two, the Fridays 2026-12-25, 2027-01-01, 2027-03-26, 2027-12-24 and 2028-04-14.
- **Signal**: w = Sunday's close / Friday's close - 1 from the daily candles (UTC); at least 1M USD of notional on the
  Friday and a candle on Friday, Saturday and Sunday. When |w| >= 1 %, a position against w. No other filter.
- **Hold**: from Monday 00:00 UTC to Monday 24:00 UTC, funding received or paid.
- **A weekend's return** is the equal-weight mean of its positions' net returns.

Different from R3, and said openly:
1. **A fixed largest loss per position, which R3 did not have.** A position is closed when its price has moved 10 %
   against its entry. That changes the rule: R3's numbers are numbers without a stop, and this book is not a pure
   repeat of R3. The 10 % is a round number, wide against R3's positions (one of 89 ended the Monday worse than -10 %)
   and not the result of a search; what it would have done inside R3's Mondays is unknown, there were no minutes to
   test it on. The same positions without the stop are recorded beside, so R3's own rule gets its forward record too.
   The book is judged with the stop.
2. **Prices and spreads from the real order book** instead of candle closes with a flat 3 bps. The fee stays R3's
   9 bps a fill, also where a market's fee is lower today.

## The book

- **Size**: 10 USD a position, at most 8 positions, 100 USD of paper cash, no compounding. The largest planned loss is
  1 USD and costs a position, about 8.50 USD a weekend. A stop is not a guarantee: a price that jumps over it is
  booked at the worse price, as below.
- **Entry**: the job starts Monday 00:00 UTC, reads the daily candles, then at once the order book (`l2Book`, 20
  levels) of each market with a signal, and fills 10 USD through its levels (asks for a long, bids for a short). The
  book's time is the entry time. A book later than 00:10 UTC is not used: the weekend is **missed**, never filled in
  afterwards.
- **Stop**: checked on Tuesday on the market's 1 minute candles from the first full minute after the entry. The first
  minute whose low (long) or high (short) reaches the stop price closes the position at the worse of the stop price
  and that minute's close, less 14 bps (R3's wide half spread).
- **Exit**: else on Tuesday 00:00 UTC through the order book like the entry. When that run comes later than 00:10 UTC,
  the position leaves at Monday's last close less 14 bps and is marked late; when the minutes are gone by then (the API
  keeps about 3.5 days), the stop is checked on hourly candles the same way.
- **Funding**: the settlements after the entry up to the exit, from `fundingHistory`. One not yet served counts as the
  mean of the others and is marked.
- **Net** = side x (exit / entry - 1) + funding - 18 bps of fees.
- **What counts**: only weekends from the first Monday the switched on job runs. Nothing before it is computed or added.

## Judged

Once, after **52 weekends with at least one position**. R3 had one on each of its 24 weekends, so this takes about 13
months from the start (from Monday 2026-12-14 to the beginning of January 2028). When 52 are not reached 78 weeks after
the first one, the book ends as not passed.

**Pass** when all hold:
1. mean weekend net above 20 bps;
2. t over weekends above 2 and the 5th percentile of a bootstrap over weekends (2,000 draws, seed 0) above 0;
3. the mean above 0 in both halves of the weekends (split by count);
4. the mean without the two best weekends above 0 (R3's known weakness);
5. at most 20 % of the counted weekends missed.

Rules 1 to 3 are R3's. A pass is a proposal to the owner for a small live test under its own pre-registration, his
decision. A fail ends the book. There is no early pass, however good the numbers look.

## Ended early

Checked after every settled weekend; the book then takes no new position and counts as not passed:
1. **Loss**: the sum of the weekend nets is 1,500 bps or more below its highest value so far (from 0 at the start).
   R3's deepest was 628 bps.
2. **No sign of life**: after 26 weekends with a position their mean is 0 or below.
3. **The stop does not hold**: one position loses more than 20 % net.

**What these rules can tell** (R3's 24 weekends drawn at random, 2,500 times, without the stop, so a rough guide): a
fade as strong as R3's passes in about 88 % of the cases, one half as strong in about 29 %, none at all in about 1 %.
Without any effect the early rules end the book in about 72 % of the cases.

## Reported, not judged

The same positions without the stop; R3's own sum (candle closes, 24 bps); the fees of today's fee modes (GOLD 9 bps,
the others 0.9); the half spread and the cost of 10 and of 1,000 USD at each entry and exit; metals and energy apart;
each market; the mean without the best weekend; markets that failed to answer; DSR over the registry when judged.

## Weaknesses known now

One year is at most 52 separate bets, and the positions of a weekend move together. The paper fill takes the book as it
stands; 10 USD does not move it, larger sizes would. The stop is checked on trade prices, a real stop on Hyperliquid
triggers on the mark price. Sunday's close and the entry are seconds apart, and an error of the last trade can enter
both. The rule passed R3 at the bar and its relative Q1 failed, so a forward fail is not a surprise.

## Amended 2026-12-09, while the code was written, before the job was switched on or any weekend was read

Three cases the text above left open; no threshold changed:
- Early end 2 is checked once, at the 26th weekend with a position.
- A position whose candles or funding cannot be read on Tuesday keeps the order book it left through and is settled by
  the next run. When that run cannot read them either, it is booked at the fixed largest loss, 10 % plus 14 bps and
  the fees, in every sum. Nothing is left out because its data failed after the entry.
- A market that does not answer at the entry has no position that weekend and is named in the record; when none
  answers the weekend is missed.

## Trials

1 trial, family hand: `hand:weekend_fade:forward`, registered when judged, declared now in `lab.ops.trial_audit`.

No number.
