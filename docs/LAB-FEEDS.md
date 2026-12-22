# Lab feeds

Any lab job can show up in the app without touching the engine or the UI: it
writes one JSON file, and the Research page and the Home insights pick it up on
their next refresh.

## Where

```
<PYTHIA_DATA>/reports/<name>/latest.json
```

`<name>` is the job's folder name (`listings`, `trending`, `cs2`, `models`,
...). Folders starting with `_` or `.` are private to the lab and skipped.
`report.write(name, markdown, data)` in `research/lab/lab/report.py` already
writes this file; dated copies next to it are ignored by the app.

The engine serves every feed at `GET /api/lab/feeds` (desktop app: the
`lab_feeds` command), worst status first, then newest.

## The header

Five fields at the top level of the JSON. Everything else in the file is kept
for the job's own use and ignored by the feed.

| field        | type            | meaning                                                         |
|--------------|-----------------|-----------------------------------------------------------------|
| `title`      | string          | What the card is called, in plain words: "New listings".        |
| `updated_ms` | integer         | When the job ran, Unix milliseconds. File time if missing.      |
| `status`     | `ok` `watch` `bad` | Green, amber or red. Anything else shows as unknown.         |
| `headline`   | string          | One sentence a beginner can read: what happened, and so what.  |
| `items`      | array           | The rows under the headline, at most 50.                        |

camelCase spellings (`updatedMs`, `atMs`) are read too.

Each item is either a plain string or an object:

| field        | type            | meaning                                                         |
|--------------|-----------------|-----------------------------------------------------------------|
| `label`      | string, required| The row's name: a coin, a model, a book.                        |
| `value`      | string or number| Shown on the right, as written: "+2.1 %", "new".               |
| `status`     | `ok` `watch` `bad` | The row's own colour.                                        |
| `detail`     | string          | One line under the label: why it matters.                       |
| `link`       | string          | A web link, or `study:<name>` to open `results/<name>.md`.      |
| `importance` | number 0..100   | How much it matters today. Home shows the top three.            |
| `at_ms`      | integer         | When the row happened, if not when the job ran.                 |

A file without the header still shows, with a title from its folder name and
a headline from its `verdict` or `headline` field, marked as not following the
convention.

## Example

```json
{
  "title": "New listings",
  "updated_ms": 1792059000000,
  "status": "watch",
  "headline": "Alpaca added SUI/USD today. It is too new for any strategy to trade.",
  "items": [
    {"label": "SUI/USD", "value": "new", "status": "watch",
     "detail": "Listed on Alpaca today; needs 60 days of history first.",
     "link": "study:alpaca_universe", "importance": 85}
  ]
}
```

From Python:

```python
from lab import report

data = {...}  # whatever the job keeps for itself
data.update(report.feed_header("New listings", "watch", headline, items))
report.write("listings", markdown, data)
```

`feed_header` checks the status and that every item has a label.

## How Home picks its three insights

From every feed and from the forward report and learning loop, the app takes
candidates and scores them:

- an item's own `importance`, or 60 for a `bad` feed's headline and 35 for a
  `watch` one;
- a paper book or autopilot below its backtest's band: 75, otherwise worth
  watching: 40;
- a model promoted by the learning loop: 70, rejected: 35;
- half the score after 36 hours, nothing after a week.

The forward report and the learning loop write the header too, so they show
up in any reader of the feeds; where the app has their full reports it uses
the plain sentences above instead of their feed items.

The three highest, at most one per feed, are shown. With nothing above 20, the
card says all is quiet. The code is `pickInsights` in `src/labFeeds.ts`.

## Where it shows

- **Home**, "Today in the lab": the three insights. Hidden without an engine.
- **Lab** (advanced view): the paper books, forward tests and verdicts, and
  the **pump.fun lab** (below).
- **Research** (advanced view): the same insights, every strategy book with
  its backtest, forward test, gate 7 progress and the autopilots running it,
  the model scores and registry decisions, what the learning loop changed,
  every other feed as a card with its items, and every study.

## Study write-ups

`results/<name>.md` (the markdown `report.write` copies when
`PYTHIA_RESULTS` is set) is the full write-up of a study. The app ships the
copies in the repository and the engine serves newer ones from
`PYTHIA_LAB_RESULTS`, else `<PYTHIA_DATA>/results`, at `GET /api/lab/studies`.
The Research page takes each study's one-line verdict from its row in the
"Results so far" table of `research/lab/README.md` (a row that says
`See results/<name>.md` is linked to that write-up), the families of the
strategy sweep from the sweep table, and any other write-up from its first
`**Verdict: ...**` paragraph, so start the results section with one. The
write-up's first `# ` heading is its title.

## The research catalog

`research/lab/catalog/<area>.json` (`coinbase`, `alpaca`, `hyperliquid`, `other`) says in plain words what every
study and paper book is. Each file is a list of objects:

| field     | meaning                                                                                  |
|-----------|------------------------------------------------------------------------------------------|
| `id`      | a book: its name in `reports/forward/latest.json`; a study: its file name in `results/` without the ending |
| `kind`    | `book` or `study`                                                                        |
| `venue`   | `coinbase`, `alpaca`, `hyperliquid`, `kraken` or `other`                                 |
| `title`   | at most 40 characters, English                                                           |
| `what`    | one sentence for a beginner, at most 160 characters, English                             |
| `status`  | `paper`, `paused`, `failed`, `stopped`, `passed_unconfirmed` or `tool`                   |
| `verdict` | one sentence with the deciding number from the source, English                           |
| `source`  | the result file it comes from, from the repository root: `research/lab/results/<name>.md` |

`python -m lab.ops.catalog --check` checks the files (every field, the lengths, the values, no id twice, the
source exists, no long dashes; `tests/test_catalog.py` runs it on every commit) and lists the studies and books
without an entry. A pre-registration `<name>_prereg` or a run log `<name>_run` counts as covered when `<name>` has
an entry.

The app ships the catalog's text with its build (one lazy chunk, `src/labCatalog.ts`). What changes comes from
the lab job `catalog` (after `forward`), which writes `reports/catalog/latest.json`: the feed header (so it is a
feed like any other), `live` with one row per book of the forward report (`return_pct`, `days`, `since`,
`last`, `btc_pct`: BTC's move over the same days from the forward report's BTC closes, `paused`, `stale`: no new
mark for more than 2 days), `forward_ms` and `forward_stale` (older than 36 hours), the `gaps` and the `counts`.
The engine serves it as written at `GET /api/lab/catalog` (desktop app: the `lab_catalog` command; null before
the first run). Without it the Research page takes the forward report's rows, without the BTC comparison.

The Research page shows "Running on paper now" (every book not paused, best return first, old numbers marked)
and "All studies": the catalog plus every write-up it does not cover yet, filterable by venue and result, with
a search. Failed studies are listed like the ones that passed.

## Staying current

The Lab and Research pages read their endpoints again every 30 seconds
while the page is the one shown and the browser tab is in front, and say
"updated hh:mm" next to Refresh. A hidden page reads nothing.

## The pump.fun lab

`GET /api/lab/pumpfun` (read only, the same root as `/api/lab/feeds`;
`labview_pumpfun.rs`) serves the Lab page's pump.fun section:

- from `reports/pumpfun_rt/latest.json`: `status`, `headline`, `caveat`,
  `pick`, `readiness` (per pipeline strategy: days, trades, mean, the
  checks and `ready`) and `shadow` (the shadow books), as written;
- `reports/pumpfun_rt/execution.json` as written;
- `books`: the paper books of the pipeline strategies (the names in
  `readiness`, else every `P_` rule) from `paper/pumpfun_rt/ledger.csv`,
  closed entries of the last 7 days: entries, wins, mean per entry, P&L in
  SOL, one row per UTC day (newest first), a running P&L curve for the chart
  and the ten newest entries. Only the last 16 MB of the ledger are read.

The section also lists the newest `results/pumpfun_*.md` write-ups with
their titles and verdict lines, the same way the Research page reads them.
The desktop app has no reader for the endpoint yet; it shows the studies only.


## The Trends page

`GET /api/pumpfun/trends` (read only, the same root as the other pump.fun
endpoints; `pumpfun_live::trends_in`) answers `{"trends": ..., "dexscreener": ...}`,
each `null` without its file:

- `trends`: `reports/pumpfun_rt/trends.json` as written. The paper engine
  (container pythia-pumpfun-rt, `lab/pumpfun_rt/trends.py`) writes it every
  12 s of chain time from running counters per token (30 s buckets of the
  last 15 minutes): `lists.hot` (by buy SOL over 5 minutes), `lists.migrating`
  (curves above 70 %, by progress, then speed) and `lists.fresh` (migrated in
  the last 30 minutes, by pool volume), at most 30 each. Every entry has the
  volumes over 1, 5 and 15 minutes, buyers, net flow, the change over 5 and 15
  minutes, the market cap in SOL and USD (Kraken's SOLUSD ticker), progress,
  age, a 15 minute sparkline, P(win) and P(rug) (the Y9 selection models, once
  the curve completed), P(3x) (the early model, on the curve), the smart early
  buyers, the creator's earlier migrations, the dev's share sold, the flags,
  `blocked` (a mint in `/etc/pythia/blocked-mints.txt` or
  `<data>/pumpfun_rt/blocked-mints.txt`, one per line: never badged) and the
  `badges` it earned (the rules are in the file's `badges`). The file is read
  from the engine after it took each row and changes no paper decision.
- `dexscreener`: from `reports/trending/latest.json` (`lab.ops.trending`) its
  `updatedMs`, `status`, `caveat` and the `dex` list as `items`.

The app's Trends page (`?page=trends`, `&embed=1` for the DevPanel) polls it
every 10 s while shown. Nothing on it trades, and nothing reads pump.fun's
site or API.
