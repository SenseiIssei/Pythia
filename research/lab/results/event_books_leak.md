# T1 for the event books, and the Upbit book on the ladder and in the reports

Pre-registered in `results/event_books_leak_prereg.md` (committed alone, before the code). Code: `lab.leak.checks`
(`EVENT_BOOKS`), `lab.leak.__main__`, `lab.ops.ladder`, `lab.paper.forward_report`, `lab.ops.weekly`,
`lab.paper.power`. Run on 2026-12-26 on the lab's data. **0 trials**, no performance number. Paper only: nothing a live
bot, a wallet or the engine reads changes.

**All five checks are green on the stored data, and each turns red with a look ahead built in.** That says these
decisions do not read what came after them. It says nothing about an edge. An earlier lane had found the same.

## 1. The checks

| check | decisions compared | cuts x copies | with a built in leak | time |
|---|---|---|---|---|
| `stinkbid_f2` | 7: the start day, 3 entries, 3 exits | 10 x 4 | red (books only fills that will reach their target) | 6.7 s |
| `stinkbid_cb` | 26: 13 entries, 13 exits | 10 x 4 | red (the bid under the close of its own hour) | 2.3 s |
| `weekend_fade` | 31: 23 market signals, 8 positions over 3 weekends | 3 x 4 | red (Monday's close for Sunday's) | 0.4 s |
| `upbit_fade` | 200: 45 made up listings on each of 4 days, 5 controls a day | 4 x 4 | red (asks for the day after the listing day) | 18.0 s |
| `hlp` | 23 daily runs | 4 x 4 | red (a run with the next day's snaps) | 0.9 s |

**Added time: 28 s** for all five in one process, with other work on the machine (14 s when it was quiet), limit 2
minutes. The memory peaked at 276 MB. The minutes will grow to the 90 days the checks read: on the stored minutes
repeated back to 90 days F2 takes 9 s and 575 MB and C1 2 s. The built in leaks were run on the server's data and are
tests on made up rows.

**The checks see the real books.** F2's three fills come out at the same minutes and prices as in the book's own
`fills.csv`, HLP's index of 2026-12-26 to the last digit of its journal.

**What a green row does not cover:**

- `stinkbid_f2` has decided little so far, and `hlp` has never left: its exit rules had no case on the stored data. They
  are covered by the tests on made up rows only. The same holds for R3F's 10 % stop.
- `weekend_fade`: the server stores the 8 markets as hourly marks since 2026-12-01, not as candles, so three weekends
  count and the last mark of a day is taken at 23:25 UTC. Near the 1 % line that is not always the book's own side: on
  2026-12-19 the book took silver (+1.09 %) and natural gas (-1.03 %), the marks say +0.97 % and -0.86 %. For the leak
  check that does not matter, it is not a replay of the book. One more run outside the job used Hyperliquid's own hourly
  candles since 2026-05-30, 12 weekends as cuts, 273 decisions: green too.
- `upbit_fade`: 43 of the 45 coins pass on each day; the ones that fail are too young on Binance, or lacked days on
  Hyperliquid. The controls belong to the first coin that passes (AAVE on all four days). No real listing exists yet,
  and the ticker clash, Upbit's list of markets and the liquidation hour stay outside (pre-registration, section 1).
- Fill prices are the order book of the moment and have no history to check.

A missing input, an input without a decision or a check without a cut is a red row that names the reason; tests cover
each. `upbit_fade` needs the candles of the job `free-hl-perps-1d` and the lake's Binance days.

## 2. The Upbit book is visible

- **Ladder**: `upbit_fade` stands on step 1, against 0, with `upbit_fade_prereg.md` and the study named as its tested
  history. On the server's data the other 76 rows are identical before and after, compared field by field from main's code
  and this one with the same clock. Until the next leak job (Sunday 2026-12-27 06:00 UTC) the leak line of the new checks
  says "not checked". It gets there with the first forward report after the deploy.
- **Forward report**: "No event yet: 0 new markets seen, 0 entered, 0 skipped, 0 missed, 0 ruled out. Judged once, at the
  40th entered event." Return, drawdown and turnover say n/a until an event has closed; then the mean net an event and
  the account. An unreadable record says so.
- **Weekly page**: "Upbit-Listings gegen BTC (upbit_fade): noch kein Ereignis; gesehen 0, eröffnet 0, übersprungen 0,
  verpasst 0; ein Urteil beim 40. eröffneten Ereignis". The text stands in `lab.ops.weekly`; no entry in the locked
  `lab/ops/i18n.py` was needed.
- **evidence.json**, the only one of these files the engine reads, is identical and stays without this book: it has
  neither a band nor days to be judged by. The power report's rows are identical too.

This also closes a trap: main's forward report did not know the book's column `equity_usd`. Run on a made up journal with
three closed events it said "Not started yet" and 0.0 %, the zero the task forbids.

## 3. No power row: four open choices

`lab.paper.power` leaves the book out on purpose. The earlier lane counted four open choices, but its list was not kept;
these are the four found here. Each needs the owner or a registration of its own before a row can exist.

1. **Which result is the promise**: the study's 95 events at Binance's prices (+631 bps), the 49 that were live on
   Hyperliquid (+660), or the 47 at the venue's own prices (+607). The first two share most events and differ in spread.
2. **Which cost**: the study's flat 40 bps or what the book pays through the order book (22 to 26 bps expected).
3. **Which clock**: per event or per calendar day. Events come in clusters (up to four at once) and share BTC's leg, so
   they are not independent; the study's bootstrap is over months, F1's power row uses 7 day blocks.
4. **How a daily look sits beside the one judgement at the 40th event**: T8's e-value may decide on any day, the book's
   registration knows one look only. A second way to pass or fail would change what was registered.

## Tests

`tests/test_leak.py`, `test_ladder.py`, `test_weekly.py`, `test_forward_report.py`, `test_power.py`,
`test_trial_audit.py` are green, with 22 new cases (254, before 232). The
whole lab suite ran in parts (302 files, about 4,600 tests), green but for two tests, both red without this change too:

- `test_cs2.py::test_rebalance_buys_after_fees_and_respects_caps`, known from earlier lanes.
- `test_hip3_gold_q3.py::test_collectors_coins_filter`, new: it reads the list of perps stored in the lab's data folder,
  which the job `free-hl-perps-1d` has written since its first run, so its made up list of 2 perps is refused as cut
  short. With an empty data folder it is green. Not changed here, it is outside this task.
