# P3: resting bids on stablecoins below the peg ("depeg insurance"), pre-registration

Pre-registered 2026-12-01, before the study's code and before any price was read. Idea 3 of
`proposals/2026-12-01-new-edge-ideas-round2.md`: in a panic around a stablecoin (USDC after SVB in March 2023, FDUSD
in April 2025, USDe on 2025-10-10) the price falls well below 1 for minutes to hours while redemption arbitrage needs
hours to days; a bid that already rests there is filled and earns the way back to 1. The counter case is binary: UST
never came back (May 2022). Unlike S1 and F1 (stink bids on BTC, ETH, SOL) the bet is on a return to a redemption
value, and the loss is a default.

What was looked at before writing: only which monthly 1 minute archives data.binance.vision lists per symbol (counts
and first and last month, no price): USDCUSDT 90 (2018-12 to 2026-10, with gaps), FDUSDUSDT 40, TUSDUSDT 97,
USDPUSDT 56, PAXUSDT 36 (2018-10 to 2021-09, USDP's old name), BUSDUSDT 52, DAIUSDT 2, USDEUSDT 14, USTUSDT 6
(2021-12 to 2022-05), USTCUSDT 44 (from 2023-03), USD1USDT 18, RLUSDUSDT 10, XUSDUSDT 20, SUSDUSDT 17, USDSUSDT 24,
USDSBUSDT 4, BFUSDUSDT 15, FRAXUSDT 10; none for PYUSD, GUSD, HUSD, USDK, LUSD.

## The data and the coins (a fixed rule)

Binance spot 1 minute candles from data.binance.vision's monthly archives (public, free), downloaded one file after
the other into the run's folder only. Coins: every USD stablecoin quoted against USDT with at least 12 monthly
archives, renamed symbols joined as one coin (PAXUSDT then USDPUSDT as USDP; USTUSDT then USTCUSDT as UST), and UST
always: USDC, FDUSD, TUSD, USDP, BUSD, USDE, USD1, XUSD, SUSD, USDS, BFUSD, UST. Out by the rule: DAI (2), RLUSD (10),
FRAX (10), USDSB (4). USDSUSDT is taken as listed although the symbol may have named two different coins over the
years (noted, not changed). The quote is USDT: a USDT premium looks like a discount of the other coin; that is part
of what is measured, and a USDT default is outside this test.

## The rule (from the idea, nothing fitted)

- Per coin three levels 0.985, 0.97 and 0.95, 10 USD each (units = 10 / bid).
- At every full UTC hour H a level's bid is set when the close of the last minute before H is at least 0.995 (the coin
  is at its peg) and that minute lies within the hour before H; it rests for the minutes of [H, H + 60 min). A bid is
  always below the price when set, so it is a resting maker order.
- **Fill:** the first minute in the hour whose low is at least 0.1 % below the bid (`low <= bid x 0.999`); filled in
  full at the bid.
- **One position per coin and level:** while it is open, that level places no bid; the next bid is the one set at
  the first full hour after the exit minute (and only at the peg).
- **Exit:** a resting sell at 0.997, live from the minute after the fill, filled when a minute's high is at least
  0.1 % above it (`high >= 0.997 x 1.001`), at 0.997; else at the close of the first minute that ends 30 days or more
  after the fill minute; if the coin's data ends first, at its last close (UST: USTUSDT's last close, the USTC
  archives start ten months later). No stop.
- **Costs (judged):** Binance spot's regular fee, 10 bps in (maker) and 10 bps out, 20 bps a round trip:
  net = exit / entry - 1 - 0.0020. Reported, not judged: 2 bps a side (Hyperliquid spot's maker and taker on a
  stable pair).
- An **event** is a coin's run of fills each within 7 days of the one before.

## The pass (all must hold, every coin's whole history)

1. at least 8 fills from at least 5 events;
2. the sum of all net P&L in USD, UST included, above 0;
3. that sum still above 0 without the best single event;
4. the return on tied capital above 5 % a year: the summed net P&L over (30 USD x the years each coin's data spans,
   summed over the coins). Below that, parking in HLP is better.

Reported, not judged: fills and P&L per event (USDC 2023-03, UST 2022-05 and the others), per coin and per level, the
take profit share, days held, the 2 bps cost case, HLP's yearly returns from `results/hlp_history.json` next to it.

## What follows from it

Pass: a forward paper record on venues Jakob can use from Germany (Hyperliquid spot USDT0/USDC, Kraken's stablecoin
pairs against USD and EUR), only for coins with redemption by a regulated issuer; real money only with his yes.
Fail: the idea ends.

## Trials

One trial, `hand:depeg_bids_p3:rule`, family hand, registered in R5 before the numbers (the run's registry copy) and
declared in trial_audit.

No number.
