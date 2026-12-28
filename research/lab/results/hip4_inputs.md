# The missing inputs of the HIP-4 record: what the probe found

2026-12-28. Registration: `results/hip4_inputs_prereg.md`. Code: `lab.collect.deribit_vol` (job `free-deribit`, table
`short`), `lab.collect.hl_candles` (job `free-hl-candles`, coin HYPE), report `reports/hip4/latest.md`. Counts only; no fair
value, hit rate or return was computed. 0 trials.

Three real requests in all (Deribit's BTC and USDC option books, three days of HYPE's minutes). Everything after them ran
on the stored answers.

| currency | book | expiries up to 3 days ahead | options with a bid and an ask |
|---|---|---|---|
| BTC | BTC, already asked for | 3 (22, 46 and 70 hours) | 30 of 36, 34 of 36, 36 of 36 |
| SOL | USDC, one request more | 2 (22 and 46 hours) | 23 of 30, 25 of 26 |
| ETH | ETH, already asked for | not probed | not probed |

- **SOL is listed with daily expiries and quotes**, so it is in the new table, and in that table only.
- The answer gives bid and ask prices, no bid and ask volatility. Worked out of the mark price the same way, the venue's own
  mark volatility came back within 0.1 points on 31 options near the money.
- `surface.parquet` from the same answer is byte identical with the code before and after the change.
- HYPE: 4,321 minutes in 3 days, none missing.
- **Deribit lists daily HYPE options as well** (28 of 40 and 31 of 38 quoted), in the answer SOL comes from. The registration
  left them out, so HYPE has minutes but no implied volatility. Storing them needs an amendment and no further request.

## What a study has, and from when

The volatility starts with the first run on the server, HYPE's minutes three days before it. A contract whose whole life
has a volatility must begin after that run: with a first run before 2026-12-29 06:00 UTC the first one settles on
2026-12-30, and the 90th day is 2027-03-29, a day after the earliest one of the HIP-4 record itself (2027-03-28).

`free/deribit/short.parquet` has no source history and is not in the backup (`surface.parquet` is). The line for it in
jobs.yaml is `- free/deribit/short.parquet`; the owner decides.

Open, and the owner's to clear before any money: whether a private person in Germany may trade these contracts is
unchecked.
