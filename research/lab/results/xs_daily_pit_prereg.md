# xs_daily's features rebuilt per cut instead of read from the cache: pre-registration

Pre-registered 2026-11-30, before the code that rebuilds and before its first run. Closes T1b's open item
"xs_daily-Merkmale werden aus dem Cache gelesen, nicht je Schnitt neu gebaut". From the review
`results/review_2026-10-27.md` (sections 2 and 3), R5's registry (`metrics.trial_pool`, `<data>/trials/registry.jsonl`),
R6's windows (in sample to 2023-12-31, validation 2024-01-01 to 2026-06-30, lockbox from 2026-07-01) and the readiness
ladder (`lab.ops.ladder`). Paper only: nothing a live bot, a wallet or the engine reads changes; the cached panel, M4L's
frozen panel, the paper books and their bands stay as they are.

## Why

Every backtest of m4_perps, m4_hl_small, perps_neutral and funding_carry reads xs_daily's panel as one build of the whole
history (`<data>/lab-cache/xs_daily_panel.parquet`, rebuilt each morning; M4L's frozen cut
`<data>/lab-cache/m4l_panel.parquet`, built 2026-11-02). A row of day d in such a build may hold what was only known
later: a value corrected after d, a coin kept or dropped by what it did after d, a perp chosen by later volume. M4L saw
the judged cell of M4H move from 1.79 to 1.20 between two builds three days apart. If the panel leaks, the bands and
the ladder's step 2 numbers (`results/m4_step2.md`) are optimistic.

## Data and what "stamped at or before the cut" means

Only what is on disk, no download: `<data>/hist/binance_spot/klines_1h` (every symbol of `hist/universe.json`),
`<data>/hist/binance_um/klines_1d`, `funding` and `metrics` (every perp of `hist/um_universe.json`). The rows carry
only the time they describe; the history to 2026-09 was fetched in one batch on 2026-10-06 (the files' times), so a
value Binance corrected after a cut cannot be told from the first value on disk. That part is not testable here; the
result names the collector job it would need (the 03:30 history backfill keeping each day's file as first fetched,
with `lab.collect.pit`'s collected_us and known_us). What is tested is everything else: each feature and the universe
from the rows up to the cut only.

A cut c is a decision day: its features are known at 00:00 UTC of c + 1. Rows used for cut c:

- spot hourly bars with open time before c + 1 day (closed by the end of c);
- perp daily bars with open time at or before c;
- funding settlements at or before 00:00 of c + 1 (xs_daily's own "known at the end of d" rule);
- open interest and long/short snapshots stamped before c + 1 day;
- the two symbol lists as they are (names only: a name with no row before the cut adds nothing).

## Cuts

The first day of each month from 2024-01-01 to 2026-06-01: 30 cuts, all in R6's validation window.

## The rebuild

xs_daily's own code on those rows: `picks.hourly_segments`' breaks, `xs_daily._segment_frame`, `build_panel`'s panel
step (BTC beta, correlation, residuals, perp join, eligibility, dispersion) and `perp_daily`, nothing rewritten. The
cut day's universe follows `m4_ls.live_panel`, the rule the paper books decide with: eligible without the entry price
(it is the fill one hour after the cut, not an input) and the dispersion `disp1` over that set.

## Compared, cell by cell

The rows of day c in the rebuild against (A) the cached panel (built 2026-11-30) and (B) M4L's frozen panel, both
taken as they are with the same live rule on day c.

- **Universe cells**: one per coin eligible on day c in either panel (age at least 60 days, 28-day volume at least
  1 M USD, a 112-day return); it differs when one panel has the coin and the other does not.
- **Feature cells**: xs_daily's 51 features (`FEATURES`: 47 ranked raw, 4 market columns) plus `perp` (which perp)
  and `perp_adv28` (the books' liquidity cut), on the coins eligible in both: 53 cells a coin.
- **Same**: both null, or equal text, or |a - b| <= 1e-9 x max(|a|, |b|) (the leak harness's `RTOL`).
- **Share differing** per cut: differing cells over all cells (universe plus feature). Also shown per cut, as
  information: the cells per feature, the largest relative difference, and how many of the 100 most liquid eligible
  perps (by `perp_adv28`) differ.

Every kind of difference found is traced to its cause in the code or the data.

## Point in time panel and the books' holdouts

A rebuild for every day of the books' history (about 2,300) is not run. Each cause found at the cuts is applied to
every row of the frozen panel as a rebuild at that row's day would have it; the derived panel must equal the rebuild
on the cut day at all 30 cuts (0 differing cells), or step 3 stops and the result says so. When no cause is found the
point in time panel is the frozen one and the books' numbers do not change.

On it, the code as it is:

- **m4_perps** (`lab.experiments.m4_step2`): reg7n refit walk-forward on the point in time panel (`m4h.build`), the
  100 most liquid perps Kraken Futures lists, rank buffer 50 %, decision days 2024-01-01 to 2026-06-28, one close
  late (the tested series) and on time, both at the costs of their era. First the same code on the frozen panel must
  give `results/m4_step2.json`'s late and era Sharpes (0.89, 0.71) to 0.005, or the run stops.
- **funding_carry** (`lab.experiments.funding_carry`): its pick as it runs (F7, 10/10, three 3-day tranches, the 100
  most liquid perps, funding both ways, 10 bps per unit of turnover), on time, holdout 2024-01-01 to 2026-06-30, on the
  frozen panel and on the point in time panel. Deviation: its published holdout ran to the end of the funding archive;
  both runs here stop at R6's lockbox.

The Sharpe change per book is point in time minus frozen.

## Reading rule

- **leak** (red in T1) when at any cut more than 1 % of cells differ in (A) or (B) for a cause that is not a late
  correction, or when a book's holdout Sharpe moves by more than 0.2 (either way);
- **pass** otherwise. Differences under 1 % with a cause are reported with that cause either way.
- Differences between (A) and (B) on the same day that the rebuild does not share are the two builds' drift, not a
  cut effect: reported as such.

## The leak harness

A new check in `lab.leak` (T1), run weekly with the others in the `books` part: xs_daily's panel builder from its raw
rows (spot hourly bars, perp daily bars, funding, metrics, each with the time it is known) to the decision rows (the
live rule's universe, the 51 features, perp and perp_adv28), every kind (shuffle, shift, missing, cut) through
`lab.leak.check`. Real rows: BTCUSDT, ETHUSDT and the three spot symbols listed most recently whose 65th day falls
inside the newest 500 days, at the harness's three cuts and at each of those coins' 65th day. Pass or red in
`reports/leak/latest.md` like every other check. Tested on a fixture where a late row changes a feature.

## Trials

4 in R5's registry (the run's copy of it), family hand, with their in-sample Sharpes before any holdout number:
`hand:xs_daily_pit:m4_perps:late`, `hand:xs_daily_pit:m4_perps:era` (point in time),
`hand:xs_daily_pit:funding_carry:pit` and `hand:xs_daily_pit:funding_carry:frozen` (the base at R6's cut is a new
number too). The frozen m4_perps rerun reproduces registered trials and adds none; the cell comparison and the leak
check are no trial. No number is written here.
