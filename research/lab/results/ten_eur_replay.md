# The P3 and R2 pump.fun books replayed without the stale rows, and the weekly paper line

Pre-registration `results/ten_eur_replay_prereg.md`. Run 2026-11-30 06:19 UTC on the server's paper ledger, failed
buys and state.json of that hour, 1 SOL = 64.88 EUR (the `sol_eur` of `realistic.json` of 2026-11-29, for both runs).
Before: the code before this change (`realistic.daily`, `weekly.build`) on the same data; after: this change. Both
into a scratch folder; nothing on the server was written. No trial: R5's registry unchanged (checked byte for byte
after both runs).

## Why the wallets went below 0

`realistic.ten_status` and `small_status` took the collector's wallet from state.json, the book as it ran with the
stale rows in it, and took the stale rows' P&L off the end (`less_stale`). P_pool0_10eur's 166 stale rows (+9.10 SOL)
were early winners of a compounding wallet: every later stake was sized on them. Taking their P&L off at the end left
-3.70 SOL. The replay drops them before sizing and recomputes every stake from the replayed wallet.

## Deviation from the pre-registration: the depth cap

The pre-registered check (the replay with every row kept, next to the collector's wallet) gave 1.80 SOL for
P_pool0_10eur against the collector's 5.40 on the first run. Cause: the pipeline cuts a stake to `MAX_IMPACT` of the
coin's depth (`pipeline.py`, the buy), and 43 of its 3,517 rows were cut so (0.666 SOL where the sizing gave 0.82).
The sizing rounds down to 0.01 SOL, so a stake in the ledger that is not a whole 0.01 SOL is that cut; the replay now
keeps it (the replayed stake is at most such a ledger stake). This is the collector's own mechanics, not a choice
made on the numbers. With it, every row kept:

| book | replay, every row kept | collector (state.json) |
|---|---|---|
| P_pool0_wait_10eur | 0.0588 SOL | 0.0588 SOL |
| P_pool0_10eur | 5.3961 SOL | 5.3961 SOL |
| P_cmig_model_10eur | 0.0785 SOL (P1's tainted row out) | 0.0757 SOL |
| R2's three (stale and tainted kept) | 0.9592, 0.5964, 0.9023 SOL | 0.9649, 0.5974, 0.9023 SOL |

R2's small differences come from positions open across each other (up to 3 slots) and the one open at the report.

## P3: the 10 EUR books

| book | wallet before | trades before | mean before | band before | gate before | wallet after | trades after (not paid) | mean after | band after | gate after |
|---|---|---|---|---|---|---|---|---|---|---|
| P_pool0_wait_10eur | 0.0532 | 4 | -27.9 % | n/a | fails: mean, band, P2 gap | 0.0726 (cannot pay) | 3 (1) | -24.3 % | n/a | fails: mean, band, P2 gap |
| P_pool0_10eur | -3.7047 | 3351 | +0.4 % | -1.1 % to +2.0 % | fails: band, P2 gap | 0.0712 (cannot pay) | 17 (3334) | -2.4 % | -19.4 % to +13.1 % | fails: mean, band, P2 gap |
| P_cmig_model_10eur | 0.0785 | 11 | -5.6 % | -8.5 % to -2.3 % | fails: mean, band, P2 gap | 0.0785 | 11 (0) | -5.6 % | -8.5 % to -2.3 % | fails: mean, band, P2 gap |

Wallets in SOL, from 0.109 SOL each, 32.3 days. P_pool0_10eur without its stale rows is broke after 17 trades: the
stale winners were what kept it trading, and from then on it cannot pay one trade (0.05 SOL with its slippage room,
the reserve and the rent). Its mean and band are of the 17 trades it paid; the 3,334 later rows are rows a 10 EUR
wallet would not have had. P_pool0_wait_10eur's one stale row was its only winner. P_cmig_model_10eur had no stale
row and is unchanged. P2's gap +8.8 points: no book passes either way.

## R2: the small-wallet books

| book | wallet before | P&L before | trades before | wallet after | P&L after | trades after (not paid) | top-ups after | stale left out |
|---|---|---|---|---|---|---|---|---|
| P_pool5_top30t_sw10o3n | -0.0078 | -1.531 | 2374 | 0.9346 | -1.080 | 2355 (22) | 3 | 102 (+1.008 SOL) |
| P_pool5_top30t_sw10o2n | -0.3450 | -1.374 | 2273 | 1.0226 | -0.977 | 2260 (16) | 3 | 97 (+0.979 SOL) |
| P_pool5_top30t_sw10o1n | 0.5162 | -0.995 | 1845 | 0.6396 | -0.878 | 1846 (1) | 2 | 73 (+0.426 SOL) |

SOL, from 0.55 SOL; the wallet counts R2's top-ups to 0.55 (its rule since its deploy), the P&L does not. All three
lose after costs. The P1 counts in the table are now of the rows without restart rows, as P3's (the ladder's total of
tainted pump.fun trades 463 before, 455 after).

## The weekly paper line

`weekly.paper_month` staked P3's share of the wallet now where that was under the cap; at -3.70 SOL the stake was
-1.85 SOL, and the band's lower end (-1.1 %) minus P2's gap (+8.8 points) times that negative stake gave money. Now a
10 EUR book whose edge after P2's gap is not above 0, or whose wallet is at or below 0 or cannot pay a trade, is
"keins" and adds 0 EUR (W2's step 5), named under "nicht addiert".

- Before (2026-11-29's page): "Papier nach der Kapital-Regel: +34.237,14 EUR im Monat aus 6 Büchern",
  P_pool0_10eur +34.251,51 EUR.
- Before, today's data: +37.024,18 EUR from 6 books, P_pool0_10eur +37.038,03 EUR, P_cmig_model_10eur -4,51 EUR.
- After, today's data: -9,34 EUR from 4 books (small50_tsmom1 -0,09; small100_breakout_sol3 -0,19; small40_vol_target
  -3,47; small40_spy_trend -5,58), zum Ziel fehlen 189,34 EUR; "2 keins nach P2s Lücke oder ohne zahlbares Wallet
  (P_pool0_10eur, P_cmig_model_10eur)". No pump.fun book adds money.

The page's "Wallet-Wachstum, zählt nicht" and the books' "Woche" lines jump once on the next page (P_pool0_10eur
+3.54 SOL against last week's -3.47 SOL), the restatement and not a week's trading. No other line of the page changed.
The ladder's P3 table and `realistic.md` render with the replayed wallets.

## Tests

`tests/test_pumpfun_ten_eur_replay.py`: a short ledger with one stale winner in the middle (replayed 0.094 SOL, the
old way 0.069, every row kept 0.169 as the collector), a book that cannot pay stops and never goes below 0, failed
buys' fees only while it can pay, the replayed P&L follows from the paid rows, the depth cap kept, R2 without the
stale row and its top-up, a band below 0 after P2's gap giving 0 EUR, a negative or unpayable wallet adding nothing.
All failed before the change. The P3, pool fix, P1 and weekly tests that asserted the old subtraction now assert the
replay.
