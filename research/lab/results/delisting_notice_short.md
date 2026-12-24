# Short the perp after Binance's spot delisting or monitoring notice

Pre-registered in `results/delisting_notice_short_prereg.md` (committed first), the events in `results/delisting_notice_short_events.csv`
(committed before the run). Code: `lab.experiments.delisting_notice_short`, tests `tests/test_delisting_notice_short.py`. The part below the marker is
generated.

## Reading (written after the run)

**Not judged, too few: 20 announcement days are left, the rule needs 30.** As registered the run stopped at the count.
No bar after an entry was read, no return exists, no trial was registered. This says nothing for or against the idea.

- **What decides it.** 14 of Binance's spot notices end the coin's perp in the same text, 3 to 8 days later. The rule
  leaves out a coin whose own perp's delisting was announced by the entry, so 28 rows fall for that alone. Each of those
  perps last traded on exactly the day the text names. From 2026-02 to 2026-06-23 every spot notice did this for all its
  coins that still had a perp: only the monitoring tags still leave a perp to short for the week.
- **Only the counts, without a price** (computed beside, picking nothing):

  | set | events | announcement days |
  |---|---|---|
  | as registered | 56 | 20 |
  | with the tag notices the stored table misses | 86 | 27 |
  | keeping coins whose perp the notice itself ends | 84 | 32 |

  Filling the table's gap would not reach 30. Only another rule would: one that holds a perp until Binance settles it.
  That is a different trade with its own registration, a decision for the owner and not a variant of this one.
- **Reachable.** 9 of the 56 events had a perp on Hyperliquid or Kraken Futures on the day, 4 and 5. Even a pass would
  have rested on Binance's perps.
- **A fault in the stored table.** `lab.collect.book_depth.parse_title` skips a monitoring notice that also removes tags
  (8 up to 2026-06-23, a ninth on 2026-11-20) and the spot notice after the vote of 2025-04-08, and it reads no perp
  delisting from a spot notice's text. `lab.universe` drops a coin by its spot and perp rows, so it is touched only by the
  vote's 14 coins, dropped late or not at all; the tags matter only to studies that read them. Not repaired here.

<!-- generated below by lab.experiments.delisting_notice_short; edit above this line only -->

Generated 2026-12-24T07:01:27+00:00. Nothing from 2026-07-01 00:00 UTC on read.

## Verdict: not judged, too few

20 announcement days, 30 needed. As registered the run stopped at the count: no return computed, 0 trials registered.

## Events

199 rows of a notice and a coin with an exit before the lockbox, 111 of them with a perp on 38 days. 56 are events on **20 announcement days**: spot 8, monitoring 12; by year 2023 1, 2024 5, 2025 9, 2026 5. On the day 9 of the events were listed on Hyperliquid or Kraken Futures (4 and 5).

| left out | rows |
|---|---|
| no perp | 88 |
| own perp's delisting announced | 40 |
| a later notice | 10 |
| perp dead or reused | 3 |
| perp under 30 days old | 2 |

28 rows fell because the spot notice's own text settles the perp.
