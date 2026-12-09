# ETF reversion: buying short dips in SPY and QQQ (pre-registration)

Pre-registered 2026-12-09, before the study's code and before any return of these rules was computed. Idea 4 of the
Alpaca round of 2026-12-09 ("Kurzfristige Rückkehr im SPY/QQQ (IBS/RSI2, 1 bis 5 Tage)"); the owner agreed to build
and run the next idea ("ja, nächste Alpaca-Idee bauen und rechnen").

## Why

Index ETFs have been said to revert over one to five days: buy after a sharp down day or a close near the day's low,
sell after the bounce (Connors's 2-day RSI, the internal bar strength). The rules are public since the 2000s and have
been traded widely since. A long-only version trades a few times a month, fits Alpaca's zero commission and fractional
shares, and is in the market a fraction of the time. The lab tested short-term reversal on coins (`fast_strategies`,
`xs_factors`; crypto continues instead of reverting) and the overnight drift in index ETFs (`overnight`), not dip
buying in SPY and QQQ.

What was looked at before writing: the first and last date of the cached `etf/ohlc/SPY.csv` (1993-01-29) and
`etf/ohlc/QQQ.csv` (1999-03-10). No price was read.

## The data

- **SPY and QQQ:** Yahoo's daily open, high, low and close (the chart API `lab.experiments.overnight` uses, with high
  and low added), fetched when the study runs. Open and close adjusted by the day's factor AdjClose / Close, so
  dividends do not show as returns; high and low by the same factor (IBS is a ratio, the factor cancels).
- **Selection window (picks the rule):** 2000-01-01 to 2015-12-31 (QQQ has 200 days of history by then).
- **Out of sample (judged):** 2016-01-01 to the data's last day.

## The rules

Signals are read at a day's close; every order is executed at the **next day's open** (an order placed after the
close, no look-ahead). Long only, cash at 0 % when flat. Each symbol trades on its own and has half the book (fixed
weights of the book's value).

Entry, four trials:

- **R1:** 2-day RSI (Wilder) below 10 and the close above its 200-day simple average;
- **R2:** 2-day RSI below 10, no trend filter;
- **R3:** IBS = (close - low) / (high - low) below 0.2 and the close above its 200-day simple average;
- **R4:** IBS below 0.2, no trend filter.

Exit, the same for all: the first close after entry above the 5-day simple average of closes, or the fifth close in
the position, whichever comes first; sold at the next open. A new entry needs a new signal after the exit.

Costs: 5 bps a side (EQ2's equities convention), 10 bps a side as stress. **The judged rule** is the one with the
highest Sharpe (the book after 5 bps, daily, cash at 0 %) in the selection window.

## The pass (out of sample, the judged rule, 5 bps a side; all must hold)

1. the mean trade return after costs **above 0 with a t statistic of at least 2.0** (one sample, over the trades of
   both symbols);
2. the book's **Sharpe at least that of holding SPY and QQQ half and half** over the same days;
3. the book's return after costs **above 0 in both halves**: 2016 to 2020 and 2021 to the data's end.

Also reported, not judged: all four rules in both periods (trades, mean and median trade, hit rate, days held, CAGR,
volatility, Sharpe, maximum drawdown, share of days invested), the judged rule at 10 bps, each symbol alone, the same
rules filled at the signal day's close (the best case of a market-on-close order, not tradable as tested), each year,
and the return per invested day against the buy-and-hold mean day.

## Why it could fail

- Widely known and traded for twenty years; the edge may have moved to the close or vanished.
- Filling at the next open gives away the overnight bounce that much of the published edge comes from.
- Out of sample is mostly a bull market, where holding the index is a high bar for a book invested a fraction of the
  time; rule 2 asks for a Sharpe at least as high, not a higher return.
- For a German retail investor SPY and QQQ are not buyable (PRIIPs); a version would need UCITS twins or single shares.
  Short holding periods are taxed like any other gain, without the fund's partial exemption on single shares. That is
  written beside the result.

## What follows from it

Pass: a pre-registration for a paper sleeve on Alpaca's paper account (the judged rule on SPY and QQQ; an autopilot only
with the owner's yes), still no money. Fail: the record stays; no dip-buying rule.

## Trials

Four trials, family hand, `hand:etf_reversion:<R1|R2|R3|R4>`, registered in R5 before the numbers (the run's registry
copy) and declared in trial_audit. The stress, single symbol, at-close and yearly figures are reruns, not trials.

No number.
