# The days missing in the perp daily bars: a job that asks for them again, and what a switch would touch

As pre-registered in `results/perp_bar_holes_prereg.md`, 2026-12-28. Care, 0 trials, no return computed. Code:
`lab.collect.um_daily_rest holes`, `perp_bars_filled()` there, job and feeds row `um-perp-holes`, tests
`tests/test_um_daily_rest.py`.

**Nothing is downloaded yet.** The first run is on the server, the morning after the deploy. How many bars came, which
perps the API has none of and whether the 150 symbol days of the parity check are equal is then in
`reports/um_daily_rest/latest.md`, section "Days the archive lacks".

## What the first run will look for

From the stored files of 2026-12-28 (days 09-28 to 12-26), 1,865 symbol days:

| what | symbol days | |
|---|---|---|
| 2026-10-28 | 894 | no perp has a bar; 886 of the day before, 6 whose first bar is 10-29, 2 reused tickers |
| 2026-10-31 | 871 | 23 perps have a bar; 869 of the day before, 2 reused tickers |
| MDTUSDT | 8 | 10-13 to 10-20 |
| GRTUSDT | 1 | 10-05 |
| ANTUSDT, NUUSDT | 91 | 09-28 to 11-16 and 11-11: old tickers listed again in November. By the registered rule the months between are days missing between a first and a last bar. Not seen when the registration was written (it looked from September on); asked once, one request each, and named if there is no bar |

Against a stand-in for the API that answers every day: 1,765 requests for the holes and 150 for the parity check, 8 minutes
at the registered pace, 0.2 GB. The second run made none. `hist/` is not written.

2026-10-28 stays in the 90 days until 2027-01-27, 10-31 until 2027-01-30. The filled rows stay after that.

## What a switch would touch

A list from the code and the stored days, no replay was run. A switch means that a reader takes `perp_bars_filled()`
instead of the files. There are two builders for the books, `xs_daily.perp_daily` (the xs_daily panel) and
`picks_ls.perp_panel` (the sweep panel behind the low vol leg), and `upbit_listing_fade.bars` with
`upbit_fade_control.quote_volumes` for the Upbit study. It needs its own registration, and the parity check equal first.

### Panel rows (xs_daily)

Today 10-28 and 10-31 have 0 of about 364 perp rows. The rolling sums count rows, not calendar days, so a filled day also
moves the days after it:

| columns | days that change |
|---|---|
| `perp`, `perp_qv`, `basis`, `perp_share`, `fund1`, `fund_hold`, `oi_chg1`, `oi_chg7`, `ls_top` | 10-28 and 10-31 only |
| `fund7` (7 rows) | 10-28 to 11-06 |
| `perp_adv28` (28 rows; the choice of the 100 most liquid perps, no model input) | 10-28 to 11-27 |
| net labels `net7`, `y7n` (funding of 7 holding days, today 0 on a hole) | 10-22 to 10-31 (`net5` from 10-24, `net3` from 10-26) |

Not touched: prices, spot features, `eligible`, the plain labels. The features are ranks across the coins of a day, so a day
that changes changes for every coin of it. `panel-fingerprint` would be red on the day of the switch, rightly.

### Training rows of reg7n

- At most 3,478 eligible rows on 16 days, 10-22 to 11-06: 2,241 with another label, 2,118 with another feature (some
  both), of about 549,000.
- The walk-forward fold of 2026Q4 trains on rows up to 09-22: none of its training rows changes, only the rows it scores.
  The fold of 2027Q1 is the first that trains on them.
- The books' own weekly fits (`m4_ls.model_for`, every labelled row) hold these rows since early November. After a switch
  the next refit of m4_perps, m4_hl_small and m4_hl_5x5 differs from the one before; by how much is not measured.

### Gate 7 replay rows

The replay starts each book empty on its first decision day and carries it on, so every row after 10-28 can move. Directly:

| book | rows whose decision day is a hole | rows decided 10-28 to 11-27 (other volumes; until 11-06 other scores or funding too) |
|---|---|---|
| m4_perps | 10-29, 11-01 | 26 |
| funding_carry | 10-29, 11-01 | 26 |
| perps_neutral (all three legs) | 10-29, 11-01 | 27 |
| m4_hl_small (from 10-30) | 11-01 | 27 |

On a hole the replay has no liquid perp and gives up its book, the paper book kept its own. `holes` in `gate7_perps.json`,
part (b1) of `gate7_gap` and the reason "panel: no perp row" lose these two days. **The paper books decided without the
bars.** A replay on filled bars is closer to the rule and further from what the books could know: the filled rows carry
known_us, and a comparison with the paper books has to say which of the two it uses.

### The Upbit fade (`upbit_fade_unread`)

- The three that wait: KRW-HYPE (11-10, HYPEUSDT), KRW-ON (11-24, ONUSDT), KRW-HAEDAL (11-27, HAEDALUSDT). Both days lie in
  their 30 days before the listing. With the two bars they are judged like the others, and `run`'s stop on the store's
  holes falls once BTCUSDT has them too.
- Not in the task's list, found in the code: **KRW-BMT** (10-24) exits on 10-31. The day is missing today, so `trade` would
  close it at 10-30's price as "stopped trading". KRW-NIL (10-27) holds over both days. Volumes and the 30 days of the
  control perps change for the listings from 10-29 to 11-30.
- The look stays closed: it needs the owner's yes, a switch of `bars` and a new event table with its own commit.

## Limits

- Red comes 3 days after a lost day ended: the runs of the first three mornings may fail before anyone is told.
- An answer without a bar is final. Were the API to lack one perp's day only for a while, that day stays unanswered; only a
  day that lacks over 10 % of its traded perps is asked again as a whole.
- A perp whose last days are missing (its files stopped, the others went on) is no hole by the rule: it looks delisted.
- The cause stays in the recorder (`results/panel_holes.md`, point 3).
