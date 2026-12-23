# Chart patterns: the JSON format for the chart

Version 1 (2026-12-23). `pythia_core::engine::chart_patterns` reads a market's closed candles and returns the classic
chart patterns on them. The research lab holds the reference (`research/lab/lab/chartpatterns`), a fixture keeps both
equal. A pattern is a drawing aid, not a trade signal: what each one was worth in the lab's own test is in `stats`.

## Calling it

```rust
let r = chart_patterns::scan(&bars, &ChartParams::default());  // bars: &[Ohlc], closed candles, oldest first
let json = serde_json::to_string(&r)?;
```

For the measured hit rates (`stats`) name the market and the candle length:
`ChartParams { market: "crypto", tf: "1h", ..Default::default() }`. Measured are `crypto` with `1h`, `4h` and `1d`, `etf`
and `stocks` with `1d`; anything else gives `stats: null`.

One call reads the whole slice once. Give it 300 to 1,000 candles; fewer than 60 return an empty list. Call it again
when a candle closes, not on every tick.

## The answer

```json
{
  "v": 1,
  "bars": 500,
  "last_ts": 1766448000000,
  "patterns": [
    {
      "id": "double_bottom:1:2:1764633600000",
      "name": "double_bottom",
      "dir": 1,
      "scale": 2,
      "state": "triggered",
      "points": [
        {"ts": 1764028800000, "price": 104.0, "label": "0"},
        {"ts": 1764633600000, "price": 92.1, "label": "1"},
        {"ts": 1765238400000, "price": 98.4, "label": "2"},
        {"ts": 1765756800000, "price": 92.6, "label": "3"}
      ],
      "lines": [
        {"role": "trigger", "ts0": 1765238400000, "p0": 98.4, "ts1": 1766188800000, "p1": 98.4}
      ],
      "zone": null,
      "known_ts": 1765929600000,
      "trigger": {"price": 98.4, "ts": 1766188800000, "close": 98.9},
      "invalid": 92.1,
      "target": 104.7,
      "expires_ts": 1767139200000,
      "end_ts": null,
      "stats": null
    }
  ]
}
```

| field | meaning |
|---|---|
| `id` | name, direction, scale and first point: the same pattern keeps its id from call to call |
| `name` | snake_case, the list is in `chart_patterns::NAMES` |
| `dir` | 1 the textbook expects up, -1 down, 0 still open (a triangle, rectangle or broadening range before its break) |
| `scale` | size of the swings used, in average ranges: 2 small, 4 large |
| `state` | `forming` shape complete, trigger not yet hit; `triggered` broke the trigger, target and invalidation both open; `target` reached; `stopped` invalidation hit after the trigger; `failed` invalidated before the trigger; `expired` too old |
| `points` | the corners in time order, `label` as the textbooks write them (`X A B C D`, `LS H RS`, else numbers) |
| `lines` | straight lines to draw, `role` is `upper`, `lower`, `trigger`, `neckline` or `trend` |
| `zone` | `[low, high]` of a harmonic pattern's reversal zone or of a support or resistance level, else null |
| `known_ts` | open time of the candle at whose close the shape could first be known. Draw nothing earlier in a replay: a turning point is only known after the price has moved away from it |
| `trigger` | `price` now (a sloped line moves with time; null while both directions are open: the two `lines` are the triggers), `ts` and `close` of the breaking candle, null before |
| `invalid` | the price that disproves the pattern, null while both directions are open |
| `target` | the textbook target, null while both directions are open |
| `expires_ts` | open time of the last candle on which the trigger still counts, estimated from the candle spacing |
| `end_ts` | candle that ended it (target, stopped, failed, expired), null while it lives |
| `stats` | the lab's out-of-sample numbers for this name and direction, null when there were too few cases: `{"tf": "1d", "market": "crypto", "n": 412, "hit": 0.41, "random": 0.42, "net_bps": -18.0}`. `hit` is how often the target came before the invalidation, `random` the same bet at random entries on the same candles, `net_bps` the mean result a trade after costs |

All times are candle open times in epoch milliseconds, all prices in the market's own unit. New fields may be added;
fields are not renamed or removed without raising `v`.

## Drawing it

- Points joined in order, plus `lines`; `zone` as a band.
- `forming` dashed, `triggered` solid, ended ones faint or hidden. By default show the living ones and the last few ended.
- Show `stats` next to the name: hit rate and random hit rate together, never the hit rate alone.
- The lab's verdict (`research/lab/results/chart_patterns.md`): no pattern pays after costs. Say so where patterns are switched on.

500 candles take about 0.4 ms and 86 KB at the peak, 1,000 candles 0.9 ms and 278 KB (release build).
