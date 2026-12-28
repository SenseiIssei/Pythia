# The tests that failed on main, made independent of the lab's data folder (2026-10-29)

T3, T4, T7 and T8 found 13 or 14 failures in the full research/lab suite on unchanged main. Each test file was
run on its own on main (571d1dd) three ways: as the lanes run it (PYTHIA_DATA=/data), with PYTHIA_DATA unset (the
code's default is /data as well) and with PYTHIA_DATA on an empty temp folder. No trial, no number: the fixes only
change where tests read from, and one code fix.

## The list

| test | failed | cause | fix |
|---|---|---|---|
| `test_notify.py`: numbers_have_signs_separators_and_percent, tables_put_words_left_and_numbers_right_and_long_posts_fit, digest_says_what_the_money_did, the_table_also_holds_each_autopilot_against_btc_above_its_200_day_average, today_and_its_trades_come_from_yesterdays_snapshot, losses_red_health_and_a_stale_report_are_said, many_autopilots_are_cut_to_a_phone_screen, the_weekly_card_counts_the_week (8) | with /data | alert language: `notify.alert_lang` reads the owner's `<data>/reports/notify/settings.json` (German) wherever a test gives the data folder no temp root | an autouse fixture sets PYTHIA_ALERT_LANG=en; the tests that check German still set de themselves |
| `test_model_zoo.py`: train_due_promotes_shadows_reports_and_alerts, drift_is_alerted_once (2) | with /data | alert language: the zoo's alerts go through notify, which read the settings from /data (T2's finding) | the `root` fixture points PYTHIA_DATA at its temp folder (PYTHIA_REPORTS unset) and sets PYTHIA_ALERT_LANG=en |
| `test_forward_report.py`: modelled_only_books_and_funding (1) | with /data | reads real data: `forward_report.ROOT` is bound from `lab.data` at import, so `report_stats` found the lab's real report for picks_ls and the book got an expected band | the `reports` fixture sets `fr.ROOT` to its temp folder too |
| `test_factory_trees.py`: every_tree_is_a_trial_and_the_report_shows_it (1, the "once") | with /data | reads real data: `build.feature_leaves` reads the lab's `features/coverage.json` and the search drew feature leaves (and read candles) the synthetic panel has not got, so one of the 40 trials came out a duplicate | test_factory's `home` fixture (shared by the factory tests) points `lab.data.ROOT`, `WRITE_ROOT` and the feature store's `ROOT` and `OUT` at its temp folder; the test also runs in 16 s instead of 140 |
| `test_execution_e1.py`: the_replay_executor_applies_its_limit_before_the_send (1) | always | a real bug: since E1's bounds (cf5a74a, 2026-10-28) `RealExecutor` reads its class's `buy_tol`, set once from `POOL_BUY_TOL`, and E1's `tol_executor` still only patched the module's `POOL_BUY_TOL`, so every replay limit ran at the live 0.60 | `tol_executor`'s class sets `buy_tol = tol` (2 lines in `lab/experiments/execution_e1.py`); the test also passes the default `LiveConfig()` so the live bot's control and status files are not read; a new test checks each limit executor keeps its own bound |
| `test_pokemon.py` (2 in the lanes' runs) | before 244c265 | clock: the alert tests ran on the real clock; 244c265 (2026-10-29 morning) froze it | nothing more needed: 43 passed with /data and with an empty folder, no file under /data read (checked with an audit hook) |

E1's published result (`results/execution_e1.md`, 2026-10-27) was made before cf5a74a, so it is not affected; an
E1 replay run between 2026-10-28 22:00 UTC and this commit would have given the same numbers for every limit.

## Slow, not failing

With other runs in parallel, `test_pokemon.py` (walk forward, about 5 min a test), `test_model_zoo.py`,
`test_overfit_t2.py` and `test_model_factory_g2.py` each take 5 to 25 min; a per-file timeout of 15 min killed
them once. Each passes on its own in both modes. `test_ladder.py`'s smoke test on the real folder still reads /data
on purpose and skips where it is not mounted.

# The lab's red tests, second round (2026-12-28)

A first attempt at the same repair (lane 12139) was refused because it also changed `tests/conftest.py`, which is
locked. This one stays inside the test files. Each case was first run on its own on unchanged main (f9764924) in two
modes: PYTHIA_DATA=/data (read only, as the lanes run it) and PYTHIA_DATA on an empty temp folder. No trial, no number;
only tests changed, no product code: none of them showed a fault in it.

| test | cause | fix | /data before | empty before | /data after | empty after |
|---|---|---|---|---|---|---|
| `test_cs2.py`: rebalance_buys_after_fees_and_respects_caps | `book.load_state(None)` reads the running paper book, under 10,000 EUR since November, so 10 % at 50 EUR is 19 pieces. The rule is right | an autouse fixture points `lab.collect.cs2.ROOT` at the test's temp folder; the 20 pieces stay | red (19, not 20) | green | green | green |
| `test_hip3_gold_q3.py`: collectors_coins_filter | `hl_perps_1d.run` compares the 2 made-up perps with the last list the job free-hl-perps-1d stored, and refuses a shortened one, as it should | the autouse fixture points `pit.FREE` at the temp folder; the guard and its own test are untouched | red (1 part, not 2) | green | green | green |
| `test_step2_route_memo.py`: every_file_named_exists_and_every_block_with_a_number_names_one | it asked for the data folder's reports wherever the folder exists, an empty one too | `missing()` asks for them only in the lab's folder, the one with `trials/registry.jsonl`; on /data the check is the same as before. A new test shows that a missing report and a missing repo file are both found | green | red (weekly/latest.md) | green | green |
| `test_factory.py`: digest_goes_through_notify_post_to_telegram | `lab.ops.notify` asks PYTHIA_DATA at every call, so the made-up digest went into `reports/notify/sent.jsonl` and `reports/notify_sent/latest.json` of a writable folder | the `home` fixture also sets PYTHIA_DATA to its temp folder and unsets PYTHIA_REPORTS | green (read only) | green, but wrote both | green | green, writes nothing |

## The whole suite, file by file

322 files, each in its own process with a limit of 30 min (50 min for the two repeated files below).

| run | passed | red | skipped | cut off | wrote |
|---|---|---|---|---|---|
| before, /data | 5128 | 2 | 6 | 0 | read only |
| before, empty folder | 5129 | 1 | 6 | 0 | test_factory |
| after, /data | 5131 | 0 | 6 | 0 | read only |
| after, empty folder | 5131 | 0 | 6 | 0 | nothing |
| after, writable copy of /data | 5131 | 0 | 6 | 0 | nothing |

- The one more test is the memo's new one. No file was skipped or cut off in the end. In the runs before the change
  test_model_zoo and test_overfit_t2 (empty folder), and test_meta_daily, test_model_factory_g2 and test_model_zoo
  (/data), were stopped by hand because too many threads shared 3 cores, and run again to their end: those are counted.
- The same 6 skips in every run: test_jobs (2: no rsync in the container, one also needs root), test_modern_m1 (no
  catboost), test_pumpfun_latency and test_pumpfun_live_speed (need a recorded day in PYTHIA_REPLAY_DAY),
  test_step2_route_memo (the ladder's report is no longer the 2026-12-14 snapshot).
- The writable copy: every file under 300 kB, and every one under 50 MB that is not parquet, as a real copy, the rest as
  links to the read-only originals; 359,625 entries with size and time listed before and after, no difference. An audit
  hook on every open, mkdir, rename and remove in the test process saw no attempt to write there either. The same check
  on the old test_factory does show its two files. The old suite ran on the copy only for its first 97 files.

## Tests that still read the default data folder

Found with the audit hook on the writable copy, so by what they do and not by their text: 119 tests in 55 files. All are
green in both modes and none writes, so none was changed for it. By the module that reads:

| read by | what | test files (without `test_` and `.py`) |
|---|---|---|
| `ops/notify.py` | the owner's message settings and switches | cs2, cs2_trends, onchain_wallet, overview, polymarket, pumpfun, pumpfun_wallet_limits, readiness |
| `factory/ledger.py` | the factory's ledgers | factory_small, perps_studies, pumpfun_pipeline, pumpfun_real_latency, pumpfun_rt, pumpfun_study_timing, round_two, smallaccount_r10, trio_studies |
| `features/store.py`, `features/external.py`, `candles/store.py` | coverage.json, candles, funding | factory_lockbox, overfit_t2 |
| `features/book.py`, `collect/book_depth.py` | order book depth, delistings | features, cost_aware_t7, depth_signal_o1 |
| `paper/forward_report.py`, `paper/power.py` | backtest bands, reports, the factory's shadows | forward_report, m4_repair_last_day, power, stinkbid_power, stinkbid_step2 |
| `paper/hl_live.py`, `exec/dryrun.py` | live/flows.jsonl, the Alpaca paper state | hl_live, alpaca_paper |
| `experiments/fam_common.py`, `models/m11_slippage.py`, `onchain/meme.py` | the perps' history folders, costs/base.json, the meme books' state | history_d1, model_zoo, onchain_meme |
| `pumpfun_rt/live.py`, `model.py`, `realistic.py`, `study.py` | the bot's models, the factory's params and books, control and settings, study reports | pumpfun_adaptive_a1, pumpfun_blocklist, pumpfun_factory_f3, pumpfun_live_categories, pumpfun_live_twin, pumpfun_pipeline, pumpfun_pool_state_fix, pumpfun_real_latency, pumpfun_realistic, pumpfun_rt, pumpfun_selection_gap_p2, pumpfun_selection_gap_p2r2, pumpfun_slippage_e1, pumpfun_smallwallet_r2, pumpfun_study_timing, pumpfun_ten_eur_p3, pumpfun_trends |
| `pumpfun_rt/live_exec.py`, `live_service.py`, `measure.py`, `store.py`, `categorize.py`, `blocklist.py`, `pipeline.py` | the live feed, control and proof files, the paper ledger, creations, categories, blocked mints, KILL | messages, onchain_live, onchain_meme, onchain_review, pumpfun_factory_f3, pumpfun_latency, pumpfun_live, pumpfun_live_match, pumpfun_live_speed, pumpfun_pipeline, pumpfun_pool_state_fix, pumpfun_realistic, pumpfun_rt, pumpfun_sizing, pumpfun_study_timing, pumpfun_trends, pumpfun_wallet_limits |
| the test itself, on purpose | the lab's reports | ladder (two tests on /data, their marks also read by promote), step2_route_memo |

The next ones likely to turn red: with a `pumpfun_rt/KILL` file set, one test each in test_pumpfun_pipeline (the live
executor's fills), test_pumpfun_realistic (the ideal twins) and test_pumpfun_trends (the paper books) fails, tried on a
temp folder with only that file and `reports/pumpfun_rt/KILL` in it. Neither file exists on /data today. The kill switch
is right, the tests' start is not; the cure is the same, a temp root in each file's fixture.
