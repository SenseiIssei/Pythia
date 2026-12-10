# cb_round20: 20 Coinbase rules looked at backwards once

Pre-registered in `results/cb_round20_prereg.md` (committed before the code). Books: `lab.paper.cb_round`, job
`paper-cb-round`; this run: `lab.experiments.cb_round20`, 2026-12-10. The part below the marker is generated; its numbers
feed the forward report's bands (`cb_round20_band.json`). No trial, no judgement, nobody is sorted out.

## Reading

**Only three of the 19 rules earned more than holding and fell less deep: `btc_gold`, `mom12` and `listing_breakout`.** A fourth,
`fee_growth`, earned a little more and fell deeper. The other 15 earned less than simply holding.

**Looked bad, said plainly**: `panic_day` lost money (-3.0 % a year while BTC made +38.7 %). `alt_rotation`, `net_liquidity`,
`fear_greed`, `vix_calm` and `mvrv` earned far less than BTC held and fell about as deep. `hash_ribbons`, `value_avg` and
`ethbtc_trend` earned less and were no real relief either. `btc_grid` made +5 % in all: its 50 USDC of BTC were
sold by 2020-04-23, and from then on its bid lay far below a market that never came back. That is the rule as
registered, and it can happen again.

**The four better ones are weak evidence too**:
- `listing_breakout` lives on a few trades: 43 % won, the median is -7.8 %. One coin, RAVE in April 2026 (+989 % in six days),
  is worth half of the final sum; without it the book ends at +45.5 % a year, level with its comparison's +43.5 %.
  Products Coinbase deleted altogether are missing, 20 bps of slippage is too kind for coins this small, and
  whether the account may trade a new coin is unknown.
- `fee_growth` made +1,042 % in 2023 alone (OP, INJ, SOL, NEAR) and lost 41 to 65 % in 2022 and 2025.
- `btc_gold` starts in November 2020, after the spring crash, with about three switches a year. Gold's rise of 2025 is in it.
- `mom12` rests on 18 trades in six and a half years. Kin to the 200 day gate, which failed its deflation.

`high52`, `dollar` and `nasdaq` earned less than BTC but fell 50 to 57 % instead of 77 %.

**What to keep in mind**: the start of 2020 is a kind one (BTC +301 % that year), so every band in the forward report is wide and
leans upwards. `high52`, `alt_rotation` and `fee_growth` pick from coins known to have survived. Seven books would have hit their
30 % stop in March 2020, within three months of the start, and bought nothing ever after: the stop protects the money
and ends the experiment. The rules were written by people who know this history.

<!-- generated below by lab.experiments.cb_round20; edit above this line only -->

## The backward run

Calculated once, to 2026-06-30, costs as registered, no loss stop. `holding` is the book's registered comparison over the same days. No trial and no judgement: the books run whatever stands here.

| Book | from | a year | holding | deepest fall | holding | trades a month | 30 % lost first on | looked |
|---|---|---|---|---|---|---|---|---|
| `ethbtc_trend` | 2020-01-01 | +40.8 % | +43.5 % | 84 % | 78 % | 0.6 | never | bad: less than holding, no calmer |
| `btc_gold` | 2020-11-27 | +37.5 % | +25.1 % | 54 % | 77 % | 0.5 | never | good: more than holding |
| `alt_rotation` | 2020-01-01 | +5.7 % | +38.7 % | 90 % | 77 % | 2.9 | never | bad: less than holding, no calmer |
| `mom12` | 2020-01-01 | +58.9 % | +43.5 % | 58 % | 78 % | 0.2 | never | good: more than holding |
| `high52` | 2020-01-01 | +35.2 % | +38.7 % | 54 % | 77 % | 1.7 | never | mixed: less than holding, calmer |
| `fear_greed` | 2020-01-01 | +3.9 % | +38.7 % | 73 % | 77 % | 0.2 | 2020-03-13 | bad: less than holding, no calmer |
| `mvrv` | 2020-01-01 | +18.5 % | +38.7 % | 62 % | 77 % | 0.8 | never | bad: less than holding, no calmer |
| `hash_ribbons` | 2020-01-01 | +31.5 % | +38.7 % | 69 % | 77 % | 0.4 | 2020-03-13 | bad: less than holding, no calmer |
| `active_users` | 2020-01-01 | +36.0 % | +43.5 % | 58 % | 78 % | 0.4 | 2020-03-13 | mixed: less than holding, calmer |
| `fee_growth` | 2020-01-01 | +45.3 % | +43.5 % | 89 % | 78 % | 1.0 | never | mixed: more than holding, deeper falls |
| `price_fees` | | | | | | | | not calculated: no free history of the tokens' market values |
| `nasdaq` | 2020-01-01 | +30.6 % | +38.7 % | 57 % | 77 % | 0.2 | 2020-03-13 | mixed: less than holding, calmer |
| `dollar` | 2020-01-01 | +30.9 % | +38.7 % | 50 % | 77 % | 0.4 | never | mixed: less than holding, calmer |
| `net_liquidity` | 2020-01-10 | +7.7 % | +37.1 % | 79 % | 77 % | 0.7 | 2020-03-13 | bad: less than holding, no calmer |
| `panic_day` | 2020-01-01 | -3.0 % | +38.7 % | 48 % | 77 % | 0.5 | never | bad: lost money |
| `vix_calm` | 2020-01-01 | +17.2 % | +38.7 % | 66 % | 77 % | 0.2 | 2020-03-13 | bad: less than holding, no calmer |
| `dip_ladder` | 2020-01-01 | +13.6 % | +43.5 % | 44 % | 78 % | 3.8 | 2020-03-12 | mixed: less than holding, calmer |
| `btc_grid` | 2020-01-01 | +0.7 % | +38.7 % | 19 % | 77 % | 1.0 | never | mixed: less than holding, calmer |
| `value_avg` | 2020-01-01 | +26.4 % | +38.7 % | 70 % | 77 % | 2.6 | never | bad: less than holding, no calmer |
| `listing_breakout` | 2020-01-01 | +61.4 % | +43.5 % | 67 % | 78 % | 4.1 | never | good: more than holding |

By year (the first one from the book's start, 2026 to June):

| Book | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|---|---|
| `hold_btc` | +301.1 % | +63.1 % | -64.8 % | +153.9 % | +119.8 % | -4.6 % | -31.9 % |
| `hold_5050` | +391.8 % | +258.3 % | -67.1 % | +103.6 % | +64.7 % | -9.2 % | -41.0 % |
| `ethbtc_trend` | +377.3 % | +201.3 % | -77.0 % | +140.8 % | +79.4 % | -1.0 % | -34.9 % |
| `btc_gold` | +67.4 % | +19.6 % | +1.1 % | +34.2 % | +112.5 % | +22.4 % | -15.9 % |
| `alt_rotation` | +210.1 % | +2.3 % | -72.8 % | +128.1 % | +83.9 % | -36.9 % | -37.4 % |
| `mom12` | +234.5 % | +250.6 % | -25.3 % | +44.5 % | +85.3 % | -19.1 % | +6.8 % |
| `high52` | +66.7 % | +30.8 % | -0.8 % | +97.5 % | +2.2 % | +35.0 % | +20.1 % |
| `fear_greed` | +36.0 % | +18.5 % | -64.8 % | +151.5 % | +33.1 % | -1.0 % | -31.9 % |
| `mvrv` | +123.3 % | +18.0 % | -55.3 % | +130.6 % | +49.4 % | -3.4 % | -23.3 % |
| `hash_ribbons` | +113.0 % | +80.8 % | -53.5 % | +112.4 % | +100.2 % | -10.9 % | -12.7 % |
| `active_users` | +203.5 % | +157.1 % | -36.0 % | +71.1 % | -0.7 % | +6.6 % | -18.5 % |
| `fee_growth` | +154.2 % | +204.2 % | -41.0 % | +1042.3 % | +13.9 % | -65.4 % | -44.8 % |
| `nasdaq` | +197.4 % | +63.1 % | -23.4 % | +40.0 % | +119.8 % | -28.5 % | -30.7 % |
| `dollar` | +156.1 % | +16.1 % | -3.5 % | +83.2 % | +26.6 % | +3.5 % | -16.6 % |
| `net_liquidity` | +189.8 % | +20.6 % | -61.4 % | +75.2 % | +25.9 % | -19.4 % | -32.6 % |
| `panic_day` | +32.9 % | -6.3 % | -17.2 % | +2.0 % | -3.7 % | -20.6 % | +2.2 % |
| `vix_calm` | +204.7 % | +51.2 % | -58.0 % | +0.0 % | +7.0 % | +25.6 % | +7.9 % |
| `dip_ladder` | +35.4 % | +52.5 % | -27.0 % | +26.4 % | +26.5 % | +4.6 % | -9.0 % |
| `btc_grid` | +5.0 % | +0.0 % | -0.0 % | +0.0 % | +0.0 % | -0.0 % | -0.0 % |
| `value_avg` | +116.8 % | +43.6 % | -61.0 % | +153.9 % | +118.7 % | -0.8 % | -31.4 % |
| `listing_breakout` | +38.1 % | +279.3 % | -29.8 % | +76.6 % | +24.7 % | +3.2 % | +168.1 % |
