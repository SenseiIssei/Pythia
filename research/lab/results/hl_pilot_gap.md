# What twelve real days on Hyperliquid cost against the paper twin m4_hl_5x5

Pre-registered in `results/hl_pilot_gap_prereg.md` (committed first). Code: `lab.experiments.hl_pilot_gap`, tests
`tests/test_hl_pilot_gap.py`. The tables below the marker are generated. A reading of records: nothing sent, armed or
changed, no cost model touched, 0 trials. All returns are points of the money the executor sized on, never an amount.

## Reading (2026-12-29)

- **Paper costs hold**, by the registered rule. Live slippage less the paper's booked slippage: median -4.6 bps, 95 %
  band by day -17.3 to +0.7 (43 orders, nine send days); 90th percentile +8.0 (+3.0 to +18.8).
- **The median flatters live.** Ten of the 43 are the entry of 12-02, compared with the paper's orders of 12-01, which
  the paper booked dear (up to 43 bps on coins whose recorded book cost under 2). Without them the median is -0.4 (-4.6 to
  +1.3) and the reading the same.
- **Single orders before 12-10 are rough.** Their mid is a book read 30 to 70 seconds after the send, so a line such as
  -50 or +28 bps is mostly the price moving, not the fill. The 12 orders with a stored mid (12-10 to 12-12): median 0.0,
  90th percentile +4.8, but only three days.
- **Live ended 3.78 points behind paper** over the twelve days (live +0.41, paper +4.19), and trading costs are not why:
  - **The stop: -3.42.** INIT, short, ran through its stop at the exchange on 12-13 and had fallen back about a quarter
    below it by the close. Paper has no such stop and held on. One event, chance decides its sign: no verdict on stops.
  - **Size and rounding: -0.40.** More than half is one coin: STRK on 12-08, -24 % on a slightly smaller live short.
  - **Wait: +0.42.** Up to 1.61 points on a single day, with both signs. It is noise, not a cost.
  - **Slippage +0.19, fees -0.05, funding -0.07.** The fees are the entry, which paper paid a day before the window.
    Funding's one visible day is 12-05: MEME's rate added up to about 580 bps, which paper books on the last run's price
    and the venue on each hour's.
  - **Rest: -0.44**, of it -0.41 on the stop's day.
- **The rest is within 0.05 points on 4 of 12 days only.** With the rest the parts sum to the gap by construction, so
  this is the check that counts, and it misses on eight days. Added up, the rest swings between -0.14 and +0.18
  and stands at -0.03 after 12-12: what a value read at the mark price against a book up to 70 seconds younger would
  leave, not a cost that builds up. On 12-13 it stays open. The stop's fill is not in the log; if all of that rest is
  the stop, it filled about 300 bps worse than the estimate (0.41 points on 13.9 % of the base, derived).
- **Orders:** all 48 matched to a coin and a paper order. Five have no recorded book (APE and MEME on 12-04, ALT, SAND
  and ZK on 12-09: new in the book that day, not yet on the recorder's list), so their slippage is not measured. Live and
  paper held the same coins after every send; the only difference is INIT after its stop.
- **The closing orders of 12-14** cost 0.05 points, 0.04 of it fees.
- **The brief's 40 minutes are 25:** m4_hl_5x5's paper job runs at 06:15 UTC, m4_hl_small's at 06:00.

**m4_hl_small's 5.5 bps (`results/m4_fill_c2_r2.md`): contradicts, narrowly.** Live slippage was +1.2 bps notional weighted,
band -2.0 to +5.0, and 5.5 lies just above it. That rests on the rough mids and on 12-02: without that day (-1.4 to +5.8)
and on the 12 orders with a stored mid (+4.7, +2.3 to +6.0) both 5.5 and today's 4.4 lie inside, which would read "too few
orders to tell". Nothing here speaks for raising the model. No model is changed.

<!-- generated below by lab.experiments.hl_pilot_gap; edit above this line only -->

## Slippage, live less paper (bps, positive is dearer than paper)

Reading: **paper costs hold**. m4_hl_small's 5.5 bps: **contradicts**.

| orders | n | send days | median d (95 % band) | p90 d (band) | live slippage, notional weighted (band) |
|---|---|---|---|---|---|
| judged | 43 | 9 | -4.6 (-17.3 to +0.7) | +8.0 (+3.0 to +18.8) | +1.2 (-2.0 to +5.0) |
| with a stored mid (12-10 to 12-12) | 12 | 3 | -0.0 (-2.3 to +2.5) | +4.8 (+3.5 to +5.5) | +4.7 (+2.3 to +6.0) |
| without the entry of 12-02 | 33 | 8 | -0.4 (-4.6 to +1.3) | +9.4 (+4.1 to +18.8) | +2.5 (-1.4 to +5.8) |

Live fill less the walked recorded book: median -0.7 bps, p90 +13.7, over 43 orders.

Orders: 48 sent, 48 matched, 5 without a recorded book, 9 closing. None unmatched.

## Per day (points of the sizing base; plus is good for live)

| day | live | paper | gap | wait | slippage | fees | funding | size | stop | rest | orders | marks |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 12-02 | +1.24 | +1.41 | -0.17 | -0.14 | +0.03 | -0.05 | +0.01 | +0.00 | +0.00 | -0.02 | 10 | book mid, fee assumed |
| 12-03 | -0.45 | -0.36 | -0.10 | -0.18 | +0.00 | +0.00 | +0.00 | +0.00 | +0.00 | +0.08 | 0 |  |
| 12-04 | +3.40 | +3.36 | +0.04 | +0.08 | -0.01 | +0.00 | +0.01 | -0.01 | +0.00 | -0.03 | 6 | book mid, fee assumed, no book |
| 12-05 | -6.71 | -5.76 | -0.95 | -0.67 | +0.04 | +0.00 | -0.14 | -0.02 | +0.00 | -0.16 | 4 | book mid, fee assumed |
| 12-06 | +2.62 | +0.98 | +1.63 | +1.61 | +0.01 | +0.00 | +0.01 | -0.05 | +0.00 | +0.07 | 6 | book mid, fee assumed |
| 12-07 | -0.26 | -0.46 | +0.20 | -0.05 | +0.00 | +0.00 | +0.01 | -0.01 | +0.00 | +0.25 | 2 | book mid, fee assumed |
| 12-08 | +3.97 | +4.55 | -0.58 | -0.24 | +0.00 | +0.00 | +0.01 | -0.23 | +0.00 | -0.12 | 0 |  |
| 12-09 | +2.29 | +1.94 | +0.34 | +0.39 | +0.10 | +0.00 | +0.00 | +0.03 | +0.00 | -0.18 | 8 | book mid, fee assumed, no book |
| 12-10 | -2.31 | -1.97 | -0.34 | -0.34 | +0.00 | +0.00 | +0.00 | -0.07 | +0.00 | +0.07 | 4 | fee assumed |
| 12-11 | -1.02 | -0.66 | -0.36 | -0.38 | +0.03 | +0.00 | +0.00 | -0.03 | +0.00 | +0.01 | 6 | fee assumed |
| 12-12 | +1.68 | +1.34 | +0.34 | +0.36 | +0.00 | +0.00 | +0.00 | -0.02 | +0.00 | +0.01 | 2 |  |
| 12-13 | -4.02 | -0.19 | -3.83 | -0.01 | +0.00 | +0.00 | +0.01 | +0.00 | -3.42 | -0.41 | 0 | paper end built, stop estimated |
| all twelve | +0.41 | +4.19 | -3.78 | +0.42 | +0.19 | -0.05 | -0.07 | -0.40 | -3.42 | -0.44 | 48 | |
| without 12-02 | -0.83 | +2.78 | -3.61 | +0.56 | +0.16 | +0.00 | -0.08 | -0.40 | -3.42 | -0.42 | 38 | |
| close 12-14 | -0.05 | +0.00 | -0.05 | +0.00 | -0.01 | -0.04 | +0.00 | +0.00 | +0.00 | n/a | 9 | from the fills, no value after them |

Explained (rest within 0.05 points): 4 of 12 days (12-02, 12-04, 12-11, 12-12). Largest rest 0.41 points; above 1 point: none.
The rest added up over the days: -0.02 +0.06 +0.03 -0.14 -0.07 +0.18 +0.06 -0.12 -0.05 -0.04 -0.03 -0.44.

## Coins on one side only

- 12-13, paper only at the day's end: INIT (the stop at the exchange fired, INIT)
- The other 11 days: the same coins on both sides, after the send and at the day's end.

The stop: INIT on 12-13 (a recorded book lies past the trigger), 13.9 % of the base, the book's walk 12.0 bps past the trigger.

## Every order (bps, positive is paid)

| day | coin | side | share of the base | live against the mid | book walked | paper booked | d | against the paper's fill | mid from | fee |
|---|---|---|---|---|---|---|---|---|---|---|
| 12-02 | ADA | buy | 10.0 % | -0.3 | +0.3 | +17.0 (12-01) | -17.3 | n/a | book | assumed |
| 12-02 | ETH | buy | 10.0 % | +1.5 | +0.3 | +33.3 (12-01) | -31.8 | n/a | book | assumed |
| 12-02 | INIT | sell | 10.5 % | -41.4 | +0.8 | +5.6 (12-01) | -47.0 | n/a | book | assumed |
| 12-02 | PUMP | sell | 10.1 % | -1.7 | +1.7 | +17.2 (12-01) | -18.9 | n/a | book | assumed |
| 12-02 | TRX | buy | 9.9 % | -6.4 | +0.5 | +42.6 (12-01) | -48.9 | n/a | book | assumed |
| 12-02 | WIF | sell | 10.1 % | +18.5 | +1.1 | +15.4 (12-01) | +3.0 | n/a | book | assumed |
| 12-02 | WLFI | sell | 10.9 % | +3.1 | +0.3 | +25.5 (12-01) | -22.4 | n/a | book | assumed |
| 12-02 | XLM | buy | 10.1 % | -2.0 | +0.4 | +20.9 (12-01) | -23.0 | n/a | book | assumed |
| 12-02 | XRP | buy | 9.6 % | -1.0 | +1.9 | +22.8 (12-01) | -23.8 | n/a | book | assumed |
| 12-02 | ZRO | sell | 9.5 % | +0.0 | +0.9 | +0.0 (12-01) | +0.0 | n/a | book | assumed |
| 12-04 | INIT | buy | 11.8 % | +4.0 | +5.8 | +0.0 | +4.0 | +237.6 | book | assumed |
| 12-04 | PUMP | buy | 9.1 % | +9.6 | +1.9 | +0.0 | +9.6 | +150.4 | book | assumed |
| 12-04 | WLFI | buy | 8.1 % | -7.4 | +1.9 | +0.0 | -7.4 | +103.8 | book | assumed |
| 12-04 | APE | sell | 10.1 % | n/a | n/a | +0.0 | n/a | -57.8 | none | assumed |
| 12-04 | BLUR | sell | 10.1 % | +5.3 | +5.3 | +2.7 | +2.6 | -94.2 | book | assumed |
| 12-04 | MEME | sell | 10.2 % | n/a | n/a | +25.8 | n/a | -236.6 | none | assumed |
| 12-05 | APE | buy | 7.3 % | -20.6 | +6.9 | +5.5 | -26.1 | -50.8 | book | assumed |
| 12-05 | ZRO | buy | 6.3 % | -50.2 | +1.7 | +0.0 | -50.2 | +58.3 | book | assumed |
| 12-05 | STRK | sell | 10.0 % | +2.6 | +2.6 | +5.2 | -2.6 | -10.9 | book | assumed |
| 12-05 | WLFI | sell | 10.1 % | +27.8 | +3.8 | +19.2 | +8.6 | -121.6 | book | assumed |
| 12-06 | BLUR | buy | 8.4 % | -1.6 | +11.1 | +3.2 | -4.8 | -1.9 | book | assumed |
| 12-06 | ETH | sell | 8.4 % | -9.0 | +0.4 | +36.2 | -45.2 | -5.9 | book | assumed |
| 12-06 | TRX | sell | 8.8 % | -0.4 | +0.4 | +1.2 | -1.5 | -7.4 | book | assumed |
| 12-06 | ACE | buy | 10.0 % | +23.7 | +7.9 | +0.0 | +23.7 | -10.1 | book | assumed |
| 12-06 | CRV | buy | 10.0 % | +18.8 | +3.6 | +0.0 | +18.8 | -30.4 | book | assumed |
| 12-06 | INIT | sell | 10.0 % | +11.7 | +5.2 | +20.3 | -8.6 | -65.1 | book | assumed |
| 12-07 | XLM | sell | 9.7 % | -4.6 | +0.4 | +7.9 | -12.6 | +26.1 | book | assumed |
| 12-07 | BIGTIME | buy | 9.8 % | +15.4 | +3.6 | +0.0 | +15.4 | -219.1 | book | assumed |
| 12-09 | BIGTIME | sell | 10.2 % | -9.1 | +6.8 | +4.5 | -13.6 | -45.7 | book | assumed |
| 12-09 | INIT | buy | 12.8 % | -15.5 | +3.0 | +50.0 | -65.5 | -29.9 | book | assumed |
| 12-09 | WLFI | buy | 9.3 % | +0.7 | +0.7 | +0.0 | +0.7 | -29.5 | book | assumed |
| 12-09 | XRP | sell | 8.0 % | -1.6 | +0.1 | +3.8 | -5.3 | +26.5 | book | assumed |
| 12-09 | ALGO | sell | 10.0 % | +2.0 | +1.0 | +0.9 | +1.2 | -8.0 | book | assumed |
| 12-09 | ALT | buy | 10.0 % | n/a | n/a | +0.0 | n/a | -20.7 | none | assumed |
| 12-09 | SAND | buy | 9.9 % | n/a | n/a | +0.0 | n/a | -48.6 | none | assumed |
| 12-09 | ZK | sell | 10.0 % | n/a | n/a | +10.1 | n/a | -2.5 | none | assumed |
| 12-10 | ALT | sell | 10.3 % | +5.5 | +2.7 | +0.0 | +5.5 | -26.3 | stored | assumed |
| 12-10 | SAND | sell | 10.2 % | +5.2 | +2.2 | +3.5 | +1.7 | -22.9 | stored | assumed |
| 12-10 | BERA | buy | 10.1 % | +6.2 | +3.1 | +10.8 | -4.7 | +36.6 | stored | assumed |
| 12-10 | TIA | buy | 10.0 % | -0.4 | +2.2 | +0.0 | -0.4 | -2.4 | stored | assumed |
| 12-11 | MEME | buy | 9.2 % | +28.3 | +14.1 | +28.3 | +0.0 | -13.2 | stored | assumed |
| 12-11 | WIF | buy | 8.4 % | +3.5 | +0.9 | +2.6 | +0.9 | -19.6 | stored | assumed |
| 12-11 | ZK | buy | 9.7 % | +3.5 | +0.9 | +0.0 | +3.5 | +28.3 | stored | assumed |
| 12-11 | ENA | sell | 10.0 % | +0.0 | +0.1 | +7.4 | -7.4 | -40.0 | stored | assumed |
| 12-11 | INIT | sell | 9.9 % | +1.8 | +2.9 | +21.8 | -20.0 | +34.7 | stored | assumed |
| 12-11 | WLFI | sell | 10.0 % | +0.0 | +3.8 | +4.6 | -4.6 | +38.9 | stored | assumed |
| 12-12 | ACE | sell | 11.5 % | +0.0 | +6.8 | +0.0 | +0.0 | +31.9 | stored | recorded |
| 12-12 | BIGTIME | buy | 10.0 % | +5.0 | +3.7 | +0.0 | +5.0 | +15.4 | stored | recorded |
| 12-14 close | ADA | sell | 8.4 % | -1.2 | +0.4 | n/a | n/a | n/a | stored | recorded |
| 12-14 close | ALGO | buy | 9.9 % | +0.3 | +2.1 | n/a | n/a | n/a | stored | recorded |
| 12-14 close | BERA | sell | 10.1 % | +3.1 | +5.3 | n/a | n/a | n/a | stored | recorded |
| 12-14 close | BIGTIME | sell | 9.9 % | +5.0 | +2.5 | n/a | n/a | n/a | stored | recorded |
| 12-14 close | CRV | sell | 10.0 % | +0.8 | +0.8 | n/a | n/a | n/a | stored | recorded |
| 12-14 close | ENA | buy | 10.9 % | -5.4 | +1.0 | n/a | n/a | n/a | stored | recorded |
| 12-14 close | STRK | buy | 10.1 % | +5.1 | +1.3 | n/a | n/a | n/a | stored | recorded |
| 12-14 close | TIA | sell | 9.6 % | +1.3 | +1.5 | n/a | n/a | n/a | stored | recorded |
| 12-14 close | WLFI | buy | 9.7 % | +1.6 | +1.6 | n/a | n/a | n/a | stored | recorded |
