# E4: the earnings announcement premium at HIP-3 costs

Pre-registration: `research/lab/results/earnings_hip3_e4_prereg.md`. Panel to 2026-11-30; 179 HIP-3 markets listed at the run, 48 panel names among them (today's listing for past years: look-ahead in the universe). Hedge fee 0.90 bps. 7 trials.

**Verdict: fail** (main variant `e5_x1_vol`, the old selection window's pick)

| rule | value | pass |
|---|---|---|
| mean net per event above 20 bps | -21.15 | no |
| t above 2 | -0.91 | no |
| both halves positive | +11.1 / -39.9 | no |
| positive with trading costs doubled | -36.8 | no |

Out of sample from 2016, per event, bps:

| variant | events | per year | gross (name - SPY) | net | net at 5 % funding | t | win | worst | last 3 y | 2005-15 |
|---|---|---|---|---|---|---|---|---|---|---|
| e5_x1 | 1471 | 135 | +9.6 | -28.7 | -17.4 | -1.45 | 47% | -3357 | -76.7 | +21.5 |
| e5_x3 | 1471 | 135 | +18.3 | -28.0 | -12.6 | -1.22 | 47% | -4398 | -65.0 | +2.4 |
| e2_x1 | 1416 | 130 | +26.0 | -0.1 | +5.1 | -0.01 | 51% | -3615 | -20.1 | +16.5 |
| e2_x3 | 1416 | 130 | +35.6 | +1.6 | +10.8 | +0.08 | 49% | -4632 | -6.7 | -5.0 |
| e5_x1_vol | 1075 | 99 | +16.9 | -21.2 | -9.9 | -0.91 | 48% | -3357 | -62.1 | +43.5 |
| e5_x3_vol | 1075 | 99 | +29.0 | -17.3 | -1.9 | -0.63 | 48% | -4398 | -33.6 | +24.8 |
| full universe, main variant | 10639 | 977 | +24.3 | -30.1 | -18.8 | -4.82 | 48% | -4095 | -4.8 | -13.6 |

Main variant by year (net bps, events):

2016: -81.4 (71) 2017: +133.4 (81) 2018: -89.3 (84) 2019: +49.5 (67) 2020: +38.4 (92) 2021: +59.6 (94) 2022: -84.4 (86) 2023: +1.5 (83) 2024: -153.1 (96) 2025: +96.6 (100) 2026: -92.9 (221)

Events overlap in earnings season, so the t across events overstates the evidence. Capacity (two events at a time) is not modelled. SPY stands in for the SP500 perp; its funding is not credited.
Note added after the run (2026-12-01): 2026 has 221 events for the main variant against 67 to 100 in the years
before. Not checked whether that is the newer members among today's HIP-3 names or events whose exit lies beyond the
panel's last day (held to the data's end). Without 2026 the main variant's yearly table gives -2.6 bps per event
over 2016 to 2025, still far below the 20 bps bar and t near 0; the verdict does not depend on it.
