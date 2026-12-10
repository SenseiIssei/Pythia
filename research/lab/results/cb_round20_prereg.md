# The Coinbase round: 20 paper books on spot USDC pairs, live data, 100 USDC each (pre-registration)

Registered 2026-12-10 and committed before any code and before any number of the 20 rules. Ordered by the owner on
2026-12-09 (20 new Coinbase ideas, all on paper, with the money that is really there, fees included). Code, written
after this file: `lab.paper.cb_round`, one hourly job `paper-cb-round`; the one backward run `lab.experiments.cb_round20`.
Paper only: public data, no key, no order, nothing a live bot or the engine reads changes. No rule is changed after this
commit; a change is a new registration with a new record.

**What was seen before writing.** The results of the earlier studies named below, all public history of BTC and ETH in
broad strokes (nobody writes such rules blind), today's order books of nine products, the volume and the first day of
the 144 USDC pairs the account sees, today's MVRV of BTC (0.92), and 30 to 90 day fee sums of chains and protocols. No
rule below was run on past prices by this project before this file.

## Money, fees, fills (the same for every book)

- **100 USDC** a book, what the portfolio holds today. Spot pairs against USDC only, no leverage, no short.
- **Coins**: only those whose USDC pair the owner's account listed on 2026-12-09 (144 of the 405 public ones; BNB, LDO,
  MORPHO and every staked coin are not among them), except in `listing_breakout`, see there.
- **Fees** read from the account on 2026-12-09: taker 0.50 %, maker 0.25 %. They stay fixed for the record.
- **Immediate order**: walks the product's real order book (500 levels a side) of the moment of the decision, plus
  0.50 %. Quantity cut to the product's `base_increment`; under 1 USDC or the product's minimum no order. When the
  average price is more than 1 % from the mid, the order is not made and noted.
- **Resting order**: counts as filled only when a 1 minute candle that began after it was placed trades 0.2 % through its
  price; filled at its price (cut to `price_increment`), plus 0.25 %. A resting bid at or above the market, or an offer at or
  below it, is not placed. When the last run is more than 90 minutes back, the minutes between do not count and the
  order counts as placed again now.
- **No fresh data, no trade**: an order book older than 60 seconds or missing, a product that does not trade, or a signal
  source that does not answer or is older than its limit postpones the whole decision to the next hour. Nothing is
  filled in afterwards.
- **When decided**: the first run in the hours 00 to 05 UTC of a due day, on closed UTC days, at the prices of that run.
  Daily books every day, weekly ones on Mondays (`net_liquidity` on Saturdays), monthly ones on the 1st. Without a
  decision by 05:59 UTC it is **missed**, counted and not made up. Every book also takes one decision at the start
  of the round (the first run, at most 6 hours of retries), by the same rule, so all 20 begin together.
- **Slots**: books with several coins give each new coin equity / slots, at most the cash left shared over the new coins.
  What stays in is not resized. Free slots are USDC at 0 %.
- **Loss stop**: a book worth 70 USDC or less at an hourly check buys nothing more, ever. Its rule may still sell; it
  stays visible.
- **Value**: at the last trade price, every hour; one journal row a day.

**The 20 large coins** used by `high52` and `alt_rotation`: the account's USDC pairs with a full year of candles and
the highest median daily volume of the last 90 days, without stablecoins and gold, fixed now: BTC, ETH, ZEC, XRP, SOL,
NEAR, SUI, ADA, LINK, UNI, DOGE, LTC, XLM, QNT, VVV, TAO, PUMP, HBAR, AERO, AVAX. One that stops trading drops out, none is
added.

## The 20 rules

Comparison: **B** = 100 USDC in BTC, **BE** = 50 in BTC and 50 in ETH, both bought at the start through the book with
the taker fee and never touched. A third book holds USDC only. The three do not count as ideas.

**Relative strength**
1. `ethbtc_trend` (weekly, BE): all in ETH when ETH/BTC closed more than 2 % above its 200 day average, all in BTC when more
   than 2 % below, between them no change (start: the side of the average). Why: the ratio has moved in legs of many
   months, and both coins are always held anyway. The pair's mean reversion failed in `family_pairs`; this is the
   opposite bet.
2. `btc_gold` (monthly, B): all in the better of BTC and gold (PAXG) over the last 90 days. Why: both are bought as scarce
   money, at different times; the switch may leave BTC's long falls early. `rebalance_r8` held both, it did not choose.
3. `alt_rotation` (weekly, B): an equal-weight index of the 18 large coins other than BTC and ETH, measured in BTC. More than
   2 % above its 100 day average: the five of them with the highest 90 day median volume, a fifth each, chosen at the switch. More than 2 %
   below: BTC. Between: no change (start: the side of the average). Why: altcoin seasons are shared by the whole
   group, so the group is timed and no single coin is picked (picking failed in the momentum families).

**Long trend**
4. `mom12` (monthly, BE): BTC and ETH, half each, each held while its close is above its close 350 days earlier. Why: the
   yearly horizon is the classic one in other markets and trades about once a year. Kin to `btc_gated` (200 days, failed its
   deflation) and to the 28 day momentum that failed; the horizon is the difference.
5. `high52` (monthly, B): of the 20 large coins the five closest to their highest close of 350 days, only those within
   20 % of it, a fifth each. Why: George and Hwang's anchor effect in stocks, buyers hesitate near an old high. Kin to
   the breakouts that failed on Coinbase (T8), but a ranking by nearness, monthly and without a trigger.

**Sentiment and value**
6. `fear_greed` (daily, B): BTC bought when the Fear and Greed index is at 24 or lower (its own "extreme fear"), sold at 75
   or higher ("extreme greed"), in between no change. Why: the crowd's extremes; a few trades a year.
7. `mvrv` (weekly, B): BTC's share = (3 - MVRV) / 2, between 0 and 1, traded when it differs from the held share by 10
   points or more (sold or bought down to the target). Why: market value over the value coins last moved at is the only
   valuation BTC has; below 1 the average holder loses.

**Network**
8. `hash_ribbons` (daily, B): in BTC when the 30 day average hash rate is above the 60 day one and BTC's 10 day average close
   is above its 20 day one; out when the 30 day hash average falls below the 60 day one. Why: miners who give up sell
   coins, and that selling ends when the hash rate recovers.
9. `active_users` (weekly, BE): BTC and ETH, half each, each held while the 30 day average of its active addresses is above the
   365 day one (out below 97 % of it, in between no change, start: out). Why: use of a network is the closest thing to
   its sales.

**Fundamentals**
10. `fee_growth` (monthly, BE): of the native coins of 15 chains (ETH, SOL, AVAX, SUI, NEAR, APT, ARB, OP, POL, HYPE, STRK, INJ,
    SEI, ADA, TON) the three whose fees of the last 90 days grew most over the 90 days before (DefiLlama), only with growth
    above 0 and at least 100,000 USD of fees, a third each. Why: growing use that is paid for.
11. `price_fees` (monthly, BE): of 14 protocol tokens (AAVE, UNI, HYPE, PUMP, SKY, AERO, CAKE, JTO, CRV, COMP, PENDLE, LIGHTER,
    LINK, ENA) with at least 1M USD of revenue a year (DefiLlama, 90 days annualised) the four with the lowest market value
    (CoinGecko) to revenue, a quarter each; a held one stays while it is among the cheapest six. Why: the value premium,
    for the only coins with an income.

**Macro**
12. `nasdaq` (weekly, B): BTC while the Nasdaq Composite's last close is above its average of 200 sessions. Why: BTC falls
    with growth stocks, and their trend is less noisy than its own.
13. `dollar` (weekly, B): BTC while the ICE dollar index is below its average of 200 sessions. Why: a falling dollar has gone with
    looser money worldwide.
14. `net_liquidity` (weekly, Saturdays, B): BTC while the Federal Reserve's securities holdings less the Treasury's account less the
    overnight reverse repos are above their level 13 weeks earlier (latest Wednesday; New York Fed and Treasury). Why: the dollars left for markets.

**After stress**
15. `panic_day` (daily, B): when BTC's last day returned less than -2.5 standard deviations of its 90 days before, on at least twice the
    mean volume of the 30 days before, BTC for 10 days; a new panic starts the 10 days again. Why: forced sellers pay
    for speed. Kin to `flush_long` (positive, but too few events to show it).
16. `vix_calm` (daily, B): when the VIX closed at 30 or higher within the last 20 sessions and its last close is at most 80 % of the
    highest of them, BTC for 30 days; while that holds the 30 days start again. Why: the fear premium in all risky
    assets is highest just after the peak.

**Resting orders**
17. `dip_ladder` (daily, BE): on BTC and ETH resting bids of 12.50 USDC at 12, 18, 24 and 30 % below the highest price of the last 30
    days, renewed every day; each filled one gets a resting offer 10 % above its fill and no other exit. Why: pay the
    maker fee only and let deep, fast falls come. Other than the stink bids (T6, failed at these fees): held for
    weeks, 10 % target, no time exit.
18. `btc_grid` (hourly, B): half in BTC at the start; then always one resting bid 5 % below and one offer 5 % above the last
    trade, 10 USDC each, as long as cash and coins last. Why: earns from going back and forth, loses against BTC in a
    long rise.

**Accumulation**
19. `value_avg` (weekly, B): the position in BTC is brought to 2 USDC times the weeks since the start (first week 2): the gap is
    bought, a surplus of 1 USDC or more sold. Why: Edleson's value averaging buys more when it is cheap and needs no forecast.

**New coins**
20. `listing_breakout` (daily, BE): coins that Coinbase listed against USDC 31 to 120 days ago (T7: the first month is the bad one),
    without stablecoins, wrapped and renamed coins; bought when yesterday's close is above every earlier close since the listing
    and yesterday's volume is at least 250,000 USDC; 5 slots, the higher volume first. Sold when the close is 20 % below the highest
    close since the purchase, or after 60 days. Why: the few coins that survive the first month's selling at a new high have no
    holder left who waits to get out even. Public data do not say whether the account may trade a new coin; noted as a weakness.

A signal's age limit: candles the last closed day; Nasdaq, VIX, dollar 5 days; MVRV, hash rate, addresses, Fear and
Greed 3 days; fees 4 days; the Fed's figures 10 days.

Expected trades a month, guessed before any run: 0 to 1 for rules 1, 2, 4, 6, 7, 12, 13, 14, 15, 16; 1 to 2 for 3, 8, 9; 2 to 4 for 5, 10,
11, 17, 18, 20; about 4 of 2 USDC for 19.

## What was left out

Market breadth (failed in `regime_hmm` and the regime study), stablecoin growth (`flow_overlays`), negative funding
(`family_funding`), turn of the month and weekends (`family_season`), the quietest coins (`family_lowvol`), the laggards
(`family_reversal`), rebalancing (`rebalance_r8`), pairs (`family_pairs`), a volatility target (`vol_managed`), the 200 day
trend of BTC itself (`btc_gated`), staked ETH (the account cannot trade it).

## Judged

Twice, never in between: on the first day after **365** and after **730** days of record. Interim numbers are reported and
decide nothing. With 20 books the best one always looks good by luck, so all 20 are judged together:

- For each book its daily returns are regressed on its comparison's; `a` is the intercept (what it earned beyond the
  share of the market it carried), its t with Newey and West's errors over 10 days, p one-sided from the normal
  distribution. A stopped book and one that never traded count (the latter with p = 1).
- **Holm's correction over all 20**, at 1 % in the first look and 4 % in the second, 5 % together.
- **Pass** = significant there, and worth more than 100 USDC after costs, and worth more than its comparison or with
  at most half its largest fall, and at most 20 % of its decisions missed. A pass is a proposal to the owner for a small
  live test under its own registration.
- After 365 days a book that did not pass goes on when `a` is above 0 and ends otherwise. After 730 days every book
  ends that did not pass.

**What this can tell, said now**: very little. The best of 20 needs t above 3.3 after one year, an information ratio no
honest rule of this kind has; after two years still about 2.0 a year. Most likely nothing passes. The round shows what the rules do
with real fees and books, and it can show that one is bad; it will hardly prove that one is good. The rank of the day is
not a result.

## The backward run

Once, after the code, the same rules on daily closes of the past where data exist, at the taker fee of 0.50 % a side
plus 5 bps (BTC, ETH, gold) or 20 bps (others), resting orders on hourly lows and highs with the same 0.2 %, from 2020-01-01
at the earliest to 2026-06-30 (the lockbox after it stays closed). It gives the forward report its bands and sorts nobody
out. The large coins of 2026 are known to have survived, so `high52` and `alt_rotation` look better there than they were.
`price_fees` gets none (no free history of market values); another rule whose data do not reach back far enough is named with
the reason. Which ones looked bad is written down.

## Amended 2026-12-10, while the code was written, before the backward run and before the round began

Cases the text above left open; no rule and no threshold changed:
- **A level the market has already passed** cannot rest. `dip_ladder`'s offer is then placed 0.5 % above the market, and
  `btc_grid`'s bid or offer moves on by further 5 % steps until it can rest. Else both could stand still for ever after one
  fast hour.
- **A coin Coinbase takes off its list** is kept at its last price and no longer blocks the book's other orders.
- **The three held books** try their start every hour until it works; the 6 hours bind only the 20.
- **The newest minute** is left to the next run, its candle may not be complete when it is read.
- **Two sources of the same thing**: FRED did not answer the server, so the Nasdaq, the VIX and the dollar come from Yahoo, as the
  lab's macro table does.
- **The backward run has no loss stop**: when it would have struck depends on the day one starts. The day each book
  would have been stopped from its first day on is written beside. Its gold is Binance's PAXG (Coinbase's is too young), its resting orders use
  Binance's hourly lows and highs of BTC and ETH, its network and fee figures are taken two days old.

## Trials

20 trials, family hand: `hand:cbr_<book>:forward`, registered when judged, declared now in `lab.ops.trial_audit`.

No number.
