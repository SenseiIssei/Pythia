# X17 minutes: Hyperliquid's own 1m candles for the 17 coins of S1's extension (pre-registration)

Pre-registered 2026-12-07, before the code change and before any minute of these coins was recorded. Recording only:
no book, no rule, no judgement. A forward stink-bid book on these coins waits for the S1 out-of-sample study
(`results/stinkbid_x17.md`) and its own pre-registration. What was looked at before writing: the coin names in
`free/hyperliquid/ctx.parquet` (all 17 have a row in the newest snapshot, 2026-12-07), the size of
`free/hl_candles/m1.parquet` (about 16 bytes a stored minute) and that `candleSnapshot` still serves the last 5,000
minutes. No price was read.

## Coins

The 17 coins of `lab.experiments.stinkbid_x17`, as Hyperliquid spells them: AAVE, ADA, ATOM, AVAX, BCH, DOGE, DOT,
FIL, LINK, LTC, NEAR, kPEPE (PEPE, priced per 1,000), SUI, TRX, UNI, XLM, XRP. A list in code
(`lab.collect.hl_candles.X17`), never a fetch of every listed coin. With F1's BTC, ETH and SOL: 20 coins.

## Recording (`lab.collect.hl_candles`, job `free-hl-candles`, hourly at :50, unchanged)

F1's rules unchanged: `candleSnapshot` interval 1m per coin, from the newest stored minute of that coin to now, at
most 3 days back (so a new coin's first run takes 3 days, never more), closed minutes only, one request a second.
Same file `free/hl_candles/m1.parquet` through `lab.collect.pit`, key (coin, ts_us), the first value wins. A gap the
API no longer serves stays a gap. The timeout (10 min) is raised only if a measured run needs it.

The F1 paper book (`lab.paper.stinkbid`) keeps reading BTC, ETH and SOL only; a test shows its journal on a fixture is
byte identical with and without the new coins in the file.

## Storage budget

20 coins of 1,440 minutes at about 16 bytes: about 0.5 MB a day, 15 MB a month. Budget: 2 MB a day (the stored
bytes times the share of rows in the last closed UTC day); the dataset `hl-candles` keeps its 1 GB cap.

## Health rule (the feeds row `hl-candles`)

Red, besides F1's existing rules (age, gaps, errors), when:
1. any coin of the list has a closed UTC day in the last 7 days, from its first full stored day on, with under 99 %
   of the day's 1,440 minutes stored, or a coin has no minute stored at all;
2. the last closed day's MB a day is above the budget.
The row names each coin's lowest coverage of those days (shown when under 100 %) and the MB a day.

## Trials

None: recording and its health only, no number judged. A book on these minutes is its own pre-registration.

## Amended 2026-12-09, before landing

The first landing (lane 12077, 2026-12-07) was stopped before it reached main and recorded nothing: on 2026-12-09
`free/hl_candles/m1.parquet` on the server holds BTC, ETH and SOL only. Re-landed with three changes, the rules above
unchanged:
1. The red reasons of the health rule reach the feeds row and the overview through the health file's `errors`
   (part `coverage`), which both already read; the table keeps the coverage per coin, the MB a day and the note.
   `lab.ops.jobs` and `lab.ops.overview` stay as they are.
2. The collector reads the file once a run (the newest minute per coin, the coverage) by a column scan, not once
   per coin, so the job keeps its 1g.
3. The job keeps its schedule, its timeout and its memory; only the descriptions in `research/ops/jobs.yaml` change.

No number.
