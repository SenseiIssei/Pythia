# Alerts, the daily digest and the weekly report

Chartaurus tells the owner on the phone, without opening the app, whether money
is being made and when something is wrong. Everything goes to one Telegram
chat (or, instead, a Discord or Slack webhook), in one design.

| Who posts | When | What |
|---|---|---|
| the engine (`pythia-server`) | as it happens | autopilot events, trades and rebalances, big moves, risk, venue and data problems, model drift |
| the app, through `POST /api/alerts/chart` | as it happens | a price, an indicator or the scanner reached what a person set on the page Price alerts |
| a lab job, through `POST /api/alerts/event` or `lab.ops.notify` | as it happens | studies and the factory, listings, trending, CS2, Pokemon, model promotions |
| `lab.ops.notify` | every morning, after the learning loop | the daily digest with its chart |
| `lab.ops.notify --weekly` | Sunday 18:00 Europe/Berlin | the weekly report with its chart |
| `notify.py --health` (from `system_health.sh`) | hourly, only on a change | health check red for two runs in a row, and green again |

## What a message looks like

Every message is a card: a bold title with one leading emoji, one short
summary line, the key numbers aligned in a monospace block (signs, thousands
separators, %, a green or red circle for plus or minus), and an optional
footer in italics with the engine's name. No walls of text: a long post is
fitted to Telegram's limit by shortening its tables ("+12 more") and leaving
whole cards out ("+3 more in the app"), never by cutting it in the middle.

An autopilot stopped by its floor:

```
🛑 Momentum stopped
Max loss reached.
Equity            $9,412.30
P&L since start      -$587.70 -5.88 % 🔴
vs BTC since start         -4.10 pts 🔴
Closed so far                     14
Fees                          $11.20
Closed its 3 position(s). · Chartaurus
```

The fills of one rebalance, as one message with a small table. A rebalance
worked through partial maker fills sends them minutes apart: the sender holds
an autopilot's fills until none came for 150 s (`PYTHIA_ALERT_FILL_QUIET_S`),
at most 600 s after the first (`PYTHIA_ALERT_FILL_MAX_S`), and posts them as
one card; 200 waiting fills go out at once, and nothing is dropped.

```
🔁 Rebalance · Momentum
4 fills in 3 lines: bought $1,630.00, sold $1,500.00.
Side Coin  Value  Avg price
Sell ETH  $1,500  $3,000.00
Buy  BTC  $1,220 $61,000.00
Buy  SOL    $410    $151.30
Realised  +$5.00 🟢
Fees       $0.40
Demo: virtual money at the venue · Chartaurus
```

The daily digest (with the chart as a photo, this text as its caption): one
row per running autopilot, "Today" since yesterday's digest (its snapshot in
`<data>/notify/state.json`; without one, the learning report's last 24 hours),
"Start" since its start, "±BTC" points against BTC since its start:

```
📊 Daily · Wed 14 Oct
1 autopilot running, +$10.20 today 🟢 · BTC 24 h +0.50 %
Autopilot Value Today Start  ±BTC
Momentum  1,030 +1.00 +3.00 +1.50
Value in $, Today and Start in %, ±BTC in points against BTC since start; all demo
Today 9 orders filled · 3 positions closed · fees $1.25
Forward test tsmom ✅ on track · m4_ls 👀 watch · picks_ls 🌱 early
Health ✅ all green
Learning 2 cost updates; 1 autopilot running, best +1.50 points against BTC since start.
Chartaurus
```

German samples of every card are in [telegram-samples.md](telegram-samples.md).

On Telegram the title is bold, the numbers are in a `<pre>` block and the
footer is in italics: posts go with `parse_mode: HTML`, and every piece of text
in them is escaped (`&`, `<`, `>`), so a coin or strategy name can never break
the markup. Should Telegram still refuse a post's HTML, the same text goes out
once more as plain text. Discord gets the same card in its markdown (`**bold**`,
a code block), Slack in its own (`*bold*`, a code block).

### Charts

The daily digest and the weekly report come with one PNG (1200 x 1440 px,
drawn by `lab.ops.charts` with matplotlib) in the app's light look: white
background, near-black ink, one blue accent, green and red only for gains and
losses.

- top: each running autopilot's equity in % (since its start for the digest,
  over the week for the report) against BTC bought and held over the same
  span (dashed grey), with the last value at the end of each line
- bottom left: P&L per sleeve, green bars up, red bars down
- bottom right: what the autopilots hold, by value, with its share

It goes as a Telegram photo (`sendPhoto`) whose caption is the card in HTML.
When the card does not fit a caption (1024 characters), the photo carries the
title and summary and the full card follows as a message. The data comes from
every autopilot engine's `GET /api/state` (`PYTHIA_AUTOPILOT_STATE_URLS`, the
main and the safe account, each autopilot labelled with its account) and BTC
prices from Binance's public klines; without either, or without matplotlib, the
digest goes out as text.

## Categories

Every alert has a category with a switch in the app (Notifications, "What is
sent"). All are on by default.

| Id | Switch | Sent by | What |
|---|---|---|---|
| `trades` | Trades | engine | each fill of an autopilot outside a lab rebalance; fills that arrive together go out as one message |
| `rebalances` | Rebalances | engine | the fills of one lab-book rebalance, one message with a table (side, coin, value, price), realised P&L and fees |
| `dailyPnl` | Daily P&L | lab | the morning digest with its chart |
| `bigMoves` | Big moves | engine | a coin an autopilot holds, or an autopilot's equity, moving more than the set % within an hour or a day |
| `chart` | Chart and scanner alerts | app, through the engine | what a person set on the chart or in the scanner ([DAYTRADING.md](DAYTRADING.md), "How price alerts work") |
| `autopilot` | Autopilot events | engine | an autopilot started, stopped, or ended by take profit or its end time |
| `risk` | Risk | engine | floor hit, kill switch, daily loss brake, orders refused again and again |
| `venue` | Venue and data problems | engine and lab | reconcile mismatch, market data stale, the hourly health check |
| `models` | Models | engine and lab | a model muted by drift and back in range, a retrain or promotion |
| `studies` | Studies and factory | lab | study and strategy factory results |
| `listings` | Listings | lab | new coins listed on a venue |
| `trending` | Trending | lab | volume surges on coins Alpaca lists, and the daily watchlist |
| `cs2` | CS2 | lab | CS2 skin market findings |
| `pokemon` | Pokemon | lab | Pokemon card market findings |
| `weekly` | Weekly report | lab | Sunday 18:00: the week in one chart and a few numbers |

The kill switch, a floor hit and the daily loss brake are urgent: they go out
whatever the switches, the mute and quiet hours say, and past the hourly
limit, because they mean the money stopped trading or reached its daily loss
limit. So does an autopilot's equity moving twice the big-move size, and a lab
event posted with `"urgent": true`.

The test message (`POST /api/alerts/test`) and the morning note after quiet
hours have no category and always go out.

## Quiet hours

From 23:00 to 07:00 Europe/Berlin by default (summer and winter time alike),
only urgent alerts go out. The rest are recorded (`reason: "quiet"` in
`GET /api/alerts`) and summed up in one message once quiet hours are over: one
line per autopilot for its fills, one per other kind of alert with its count
and the newest title. A note too long for the chat leaves whole lines out from
the end and says how many.

```
🌙 Quiet hours are over
15 alerts were held back from 23:00 to 07:00. Urgent ones went out at once.
Test · TSMOM tranches: rebalance, 9 sells, 3 buys, sold $904, bought $303, fees $2.10, realised +$45.00
Big move: 2, the last ETH -5.0 % in 1 h
Listings: New on Kraken: ZK
Chartaurus
```

Start, end and time zone are set in the app (Notifications, Quiet hours) or
through `POST /api/alerts/settings`; they can be switched off. The lab follows
the same hours: a lab post in quiet hours is held in `reports/notify/held.json`
and listed by the next `notify.py --pending` after them; a daily digest that
falls into quiet hours is sent by `--pending` once they end, and still counts
as the day's digest; the health alarm waits for the first bad run after them.
`PYTHIA_QUIET_HOURS` (`off`, or `23:00-07:00`) overrides the hours for a lab
job.

## Big moves

The engine samples every minute each active autopilot's equity and the price
of every coin they hold, and compares it with an hour and 24 hours before.
Past the set size (3 % in an hour and 8 % in a day by default, set in the app
or with `bigMoves` in `POST /api/alerts/settings`):

```
📈 BTC +4.2 % in 1 h
Held by Momentum.
Now        $67,234.10
1 h ago    $64,524.00
Change        +4.20 % 🟢
Chartaurus
```

A move counts only once that much history exists, so a restart never reads
its first minutes as a move. The same move is said once per window, and again
only when it grew by another full threshold.

## Language

The messages to the chat (and to the alert webhook) are in English or German;
the app, the journal, the reports and the API stay in English. Choose
**Message language: English / Deutsch** under Settings, Notifications, or send
`{"language": "de"}` to `POST /api/alerts/settings`. `PYTHIA_ALERT_LANG=de`
(or `en`) in the environment of the engine and the lab jobs fixes it over the
setting, and the app says so.

In German every card, digest, chart and lab post is worded anew: numbers as
`1.234,56 $` and `+3,20 %`, days as `Do 15. Okt`, times in Europe/Berlin,
trading words that are at home in German kept (Sharpe, Drawdown, Stop,
Take-Profit, Autopilot, Paper):

```
🛑 Momentum gestoppt
Höchstverlust von 5 % erreicht (Wert 9.500,00 $, Untergrenze 9.500,00 $).
Wert               9.500,00 $
GuV         -500,00 $ -5,00 % 🔴
Abschlüsse                 14
Gebühren              12,50 $
3 Positionen geschlossen.
```

The words live in one catalog per side: `crates/pythia-core/src/alerts_i18n.rs`
(`Msg`, one arm per language) for the engine, `research/lab/lab/ops/i18n.py`
(`CATALOG`, one entry per language) for the lab. A new message is one more
entry in both; the tests check that every one has both languages and that the
German has no English left in it. Names and what a venue or a report says
(a coin, a strategy, an error) stay as they are.

## How the engine sends

The engine only queues an alert; a background task posts it. The queue
between them is bounded (256), so a slow or dead destination never holds up a
tick: when the queue is full, new alerts are dropped and that is logged once.
Alerts arriving within two seconds of each other go out as one post (one card
each, the fills of one autopilot in one table). The same alert (same key) is
sent once per dedup window (30 minutes). At most 20 posts per rolling hour; the
rest are recorded with `reason: "hourlyLimit"` and counted on the next post,
urgent ones pass. A failing destination is logged once, and once more when it
works again.

## Settings

| Variable | Default | Meaning |
|---|---|---|
| `PYTHIA_TELEGRAM_BOT_TOKEN` | unset | the bot's token (from BotFather) |
| `PYTHIA_TELEGRAM_CHAT_ID` | unset | the owner's chat with the bot; both are needed |
| `PYTHIA_ALERT_WEBHOOK` | unset | instead of Telegram: a Discord or Slack webhook; wins when set |
| `PYTHIA_ALERT_FORMAT` | `discord` | with a webhook: `discord` posts `{"content"}`, `slack` posts `{"text"}` |
| `PYTHIA_ALERT_PREFIX` | `Chartaurus` | the footer of every post, to tell several engines apart in one chat |
| `PYTHIA_ALERT_LANG` | unset | `en` or `de`: the language of the messages, over the setting in the app |
| `PYTHIA_ALERT_REJECTS` | `3` | engine: more than this many demo or live orders refused in a row is an alert |
| `PYTHIA_ALERT_DEDUP_MIN` | `30` | engine: the same alert is sent at most once in this many minutes |
| `PYTHIA_ALERT_MAX_PER_HOUR` | `20` | engine: posts per rolling hour; urgent ones pass |
| `PYTHIA_ALERT_EVENT_FROM` | unset | engine: besides 127.0.0.1 and ::1, who may post events: addresses or prefixes ending in `.` (`172.17.` for a Docker bridge), comma separated |
| `PYTHIA_ALERT_IMAGE_DIR` | unset | engine: a folder an event's image may come from, besides `PYTHIA_DATA` |
| `PYTHIA_QUIET_HOURS` | unset | lab: `off`, or `HH:MM-HH:MM`, over the settings file |
| `PYTHIA_ALERT_VIA` | unset | lab: `engine` posts lab cards through `POST /api/alerts/event` |
| `PYTHIA_ALERT_EVENT_URL` | from the state URL | lab: where that endpoint is |
| `PYTHIA_AUTOPILOT_STATE_URLS` | `http://127.0.0.1:8788/api/state,http://127.0.0.1:8789/api/state` | lab: every autopilot engine (main and safe Alpaca paper account), comma separated; `?name=` names an account, else main, safe by place; one that does not answer is skipped |
| `PYTHIA_AUTOPILOT_STATE_URL` | unset | lab: the old single engine, read only when the list is unset; `off` for none |

The category switches, quiet hours, big-move sizes and the message language
are saved with the engine state (`PYTHIA_STATE_FILE`) and written for the lab to
`reports/notify/settings.json` under `PYTHIA_DATA` at start and on every
change.

The bot token and the webhook URL are secrets: read from the environment only,
never logged, never written to a file Chartaurus owns, and an error says only the
kind of failure (`HTTP 500`, `not delivered (ConnectionRefusedError)`), never
the URL, the token or the chat id.

`PYTHIA_ALERT_WEBHOOK` is separate from the older `PYTHIA_WEBHOOK_URL`, which
still mirrors every fill, exit and risk line of the journal as plain text.

## Engine alerts

| Alert | Category | Sent when |
|---|---|---|
| Autopilot started | autopilot | an autopilot is started: capital, mode, venue, books, its rules in one line |
| Autopilot stopped | autopilot | stopped by hand: equity, P&L, against BTC, trades and fees |
| Stop rule hit | autopilot | take profit (stop) or its end time ended it |
| Floor hit | risk, urgent | max loss, max loss in $, trailing floor or locked-in profit floor |
| Kill switch | risk, urgent | engaged or released by hand, or tripped by the drawdown brake |
| Daily loss brake | risk, urgent | the day's loss reached `maxDailyLossPct`; once per UTC day |
| Orders refused | risk | more than `PYTHIA_ALERT_REJECTS` demo (or live) orders refused in a row; once per streak |
| Reconcile mismatch | venue | a venue reconcile corrected Chartaurus's book, or the Alpaca paper account and the demo book differ |
| Market data stale | venue | quotes or candles stale for more than 10 minutes; once per episode, and once when fresh again |
| Model drift | models | a shadow model has inputs outside its trained range; once when it starts, once when it ends |
| Trade | trades or rebalances | a fill of an autopilot (paper, demo or live); a lab book's fills count as a rebalance |
| Big move | bigMoves | see Big moves |
| Chart alert | chart | the app reports that an alert set by a person went off |

## Daily digest

`python -m lab.ops.notify` reads `reports/learn/latest.json`,
`reports/forward/latest.json` and `_health/system.json`, and the engine's
`GET /api/state` for the chart, and posts:

- one table, one row per running autopilot (at most twelve; the rest are
  counted): a short name, its value, today and since start in %, points against
  BTC since its start; "today" is the change since the day before's digest
  (its snapshot, keys of older digests migrated), else the learning report's
  last 24 hours, else "n/a", never the change since start
- one line with the day's orders filled, positions closed and fees, summed
  over the autopilots (without the day before's numbers: the totals since
  start, and it says so)
- the real money readiness line and the AI brief, when there are reports
- the forward test status of every paper book
- anything red in the last health check, and a check that has not run for
  more than two hours
- the learning loop's headline, and a warning when its report is not today's

Without a destination it prints the digest and posts nothing; `--dry-run` does
the same with one set. It keeps its own snapshot in `<data>/notify/state.json`,
written only after a post went through.

Every digest except a dry run is written to `reports/notify/latest.json` as
`{"ts", "text", "html", "delivered", "photo"}` (`text` without markup, `html` as
posted; `delivered` false when the post failed or no destination is set),
which the engine shows as `lastDigest`.

`notify.py --pending` (every five minutes) sends a digest when
`reports/notify/request.json` (written by `POST /api/alerts/digest`, or by a
digest held in quiet hours) is newer than the last digest; one request gets one
digest, delivered or not. A digest on demand does not move the snapshot. It
also sends the note on lab posts held in quiet hours, once they are over.

## Weekly report

`python -m lab.ops.notify --weekly` runs on Sunday afternoons and sends once a
week, from 18:00 Europe/Berlin (`--force`: now, whatever the day). For each
running autopilot: equity, the week and since start in $ and %, against BTC
over the week, how far below its peak, trades this week; the best and worst
sleeve; and the chart over the week. Its state (the week sent, the trade
counts) is in `<data>/notify/state.json`.

## Health alarm

`notify.py --health <system.json>` is run by `system_health.sh` after each
hourly check. One run not ok stays quiet (a container restarting at that
moment); two in a row post once with every red check; the next all-green run
posts once that it is green again. The same `system.json` read twice counts as
one run. A post that fails, or falls into quiet hours, is tried again on the
next bad run. Its state is `_health/alert_state.json`.

## HTTP API

The engine (`pythia-server`) reports its alerts over HTTP so a dashboard can
show them. Like the rest of the engine's API it has no authentication of its
own, so the port stays private: publish it on 127.0.0.1 only
(`-p 127.0.0.1:8787:8787`, or `PYTHIA_BIND=127.0.0.1:8787` outside a container)
and put anything that reaches it from outside behind its own access control.
Nothing in a response carries the webhook URL, the bot token or the chat id.

| Method and path | Does |
|---|---|
| `GET /api/alerts` | destination, mute, today's counts, the last 100 posts, the last digest |
| `POST /api/alerts/test` | sends one test card now |
| `POST /api/alerts/mute` | mutes for `{minutes}`; 0 unmutes |
| `POST /api/alerts/digest` | asks the lab for a digest now |
| `GET /api/alerts/settings` | the category switches, quiet hours, big-move sizes |
| `POST /api/alerts/settings` | changes them |
| `POST /api/alerts/event` | a lab job posts an alert (this machine only) |

### GET /api/alerts

```json
{
  "enabled": true,
  "destination": "telegram",
  "mutedUntilMs": 0,
  "counts": { "sentToday": 3, "failedToday": 1, "suppressedToday": 2 },
  "recent": [
    {
      "ts": 1760450400000,
      "kinds": ["bigMove"],
      "title": "BTC +4.2 % in 1 h",
      "text": "<b>📈 BTC +4.2 % in 1 h</b>\nHeld by Momentum.\n<pre>...</pre>\n<i>Chartaurus</i>",
      "delivered": false,
      "error": null,
      "reason": "quiet"
    },
    {
      "ts": 1760446800000,
      "kinds": ["trade", "trade", "trade"],
      "title": "Rebalance · Momentum",
      "text": "<b>🔁 Rebalance · Momentum</b>\n...",
      "delivered": true,
      "error": null
    },
    {
      "ts": 1760443200000,
      "kinds": ["event"],
      "title": "Week 42",
      "text": "<b>🗓️ Week 42</b>\n...",
      "delivered": true,
      "error": null,
      "photo": true
    }
  ],
  "lastDigest": { "ts": 1760424600000, "text": "📊 Daily · Wed 14 Oct\n..." }
}
```

- `enabled` false and `destination` null: no destination is configured.
  `destination` is `telegram`, `discord` or `slack`.
- `mutedUntilMs`: epoch ms, 0 when not muted.
- `counts` are for the current UTC day: `sentToday` posts that went through,
  `failedToday` posts the destination did not take, `suppressedToday` events
  held back by the mute, quiet hours or the hourly limit. Repeats dropped by
  the dedup window and alerts switched off are not counted.
- `recent`: newest first, at most 100, kept in memory (a restart starts it
  empty). One entry per post; events held back are one entry per batch with
  `delivered` false, `error` null and `reason` `muted`, `quiet` or
  `hourlyLimit`. `title` is the first card's title, `text` the post in the
  destination's markup, `photo` true when a chart went with it. `kinds` are
  `autopilotStarted`, `autopilotStopped`, `stopRuleHit`, `floorHit`,
  `killSwitch`, `dailyLossBrake`, `orderRejects`, `reconcileMismatch`,
  `dataStale`, `modelDrift`, `trade`, `bigMove`, `chart`, `event`,
  `overnight` and `test`.
- `lastDigest`: `ts` and `text` of `reports/notify/latest.json` under
  `PYTHIA_DATA`, null when there is none yet.

### POST /api/alerts/test

No body. Posts one test card through the configured destination right away,
past the queue, the dedup window, the hourly limit, the mute and quiet hours,
and records it in `recent`. It shows the design and what is set:

```
✅ Test message
Alerts from the engine reach this chat.
Categories on               15 of 15
Quiet hours           23:00 to 07:00
Big move         3 % / 1 h, 8 % / 24 h
Example gain     +$1,234.50 +1.23 % 🟢
Example loss         -$87.65 -0.42 % 🔴
Chartaurus
```

- `200` it went through: `{"ts", "kinds": ["test"], "title": "Test message", "text", "delivered": true, "error": null}`
- `502` the destination did not take it: the same record with `delivered`
  false and `error` such as `"HTTP 401"`
- `409` alerts are not configured

### POST /api/alerts/mute

`{"minutes": 120}` answers `200 {"mutedUntilMs": 1760457600000}`;
`{"minutes": 0}` unmutes. At most 10080 minutes (seven days); more is `400`.
While muted, events are recorded with `reason` `muted` and nothing is posted
but the urgent ones. The mute is saved in the engine state file at once. The
test message and the lab's posts are not muted (they follow the switches and
quiet hours).

### POST /api/alerts/digest

No body. Writes `reports/notify/request.json` under `PYTHIA_DATA` and answers
`202 {"requestedAt": 1760450400000}`; the lab's `notify.py --pending` sends the
digest within about five minutes. `409` when the engine has no data folder.

### GET /api/alerts/settings

```json
{
  "categories": [
    { "id": "trades", "label": "Trades", "emoji": "💱", "about": "Each fill of an autopilot outside a rebalance.", "source": "engine", "on": true },
    { "id": "dailyPnl", "label": "Daily P&L", "emoji": "📊", "about": "The morning digest with the equity chart.", "source": "lab", "on": false }
  ],
  "quietHours": { "enabled": true, "start": "23:00", "end": "07:00", "timezone": "Europe/Berlin" },
  "bigMoves": { "hourPct": 3.0, "dayPct": 8.0 },
  "quietNow": false,
  "language": "en",
  "languageEnv": null,
  "languages": [{ "id": "en", "label": "English" }, { "id": "de", "label": "Deutsch" }]
}
```

All fifteen categories are listed, in the order of the table above.
`languageEnv` is `"en"` or `"de"` when `PYTHIA_ALERT_LANG` fixes the language.

### POST /api/alerts/settings

A change; what is left out stays:

```json
{ "categories": { "trades": false, "pokemon": false }, "quietHours": { "start": "22:30", "end": "06:30" }, "bigMoves": { "dayPct": 10 } }
```

Answers `200` with the settings as `GET` gives them, saved with the engine
state at once and written to `reports/notify/settings.json`. All or nothing:
an unknown category, a time that is not `HH:MM`, an unknown time zone, an
hour size outside 0.5 to 50, a day size outside 1 to 90 or a `language` other
than `en` or `de` is `400` with the reason, and nothing changes. An unknown field is a `4xx` from the parser.

### POST /api/alerts/chart

What the app posts when an alert set on the chart or in the scanner goes off.
It takes numbers and fixed words only and no text, so whoever can reach the
app cannot use it to write into the chat; the engine words it in the set
language:

```json
{ "key": "m5x0:29967117", "market": "BTC/USDT", "agoMin": 0,
  "what": { "kind": "price", "up": true, "level": 65000, "price": 65012.5 } }
```

`kind` is `price`, `rsi`, `line` (`vwap`, `ema9`, `ema21`, `sma50`) or `scan`
(1 to 60 hits); one of each is in
`crates/pythia-core/src/alerts_chart_examples.json`, which the tests of the app
and of the engine both read. `agoMin` above 2 is said in the message: the
alert was reached while the app was closed. `key` deduplicates.

- `202 {"queued": true, "quietNow": false, "muted": false}`: queued
- `200 {"queued": false, "reason": "off"}`: its category is switched off
- `400` a market name with other characters, a price not above zero, an unknown
  candle length; an unknown field is a `4xx` from the parser
- `409` alerts are not configured
- `429` more than 8 scanner messages or 15 others in an hour, so that a wild
  market cannot use up the hourly limit of the engine's own alerts

The desktop app has no server; its command `chart_alert` takes the same body
and posts one line to the webhook saved in Settings.

### /api/alerts/watch

The price alerts the server watches itself, so they are told while the person's
devices are off. After each closed candle of a watched market it looks at the
candles the engine has; it asks no exchange for anything, and without an alert
the task sleeps. The list is kept beside the engine's state file
(`state.json` has `state.alarms.json`).

- `GET`: `missing` (`chat`: no channel is set, `file`: `PYTHIA_STATE_FILE` is
  not set, else null), `max` (30), `candleMin`, `markets`, `frames` (candle
  lengths per `rsi`, `vwap`, `ema9`, `ema21`, `sma50`) and `alarms`, each with
  `last` (`at`, `what`, `sent`) once it went off
- `POST {"id": "m5x0", "market": "binance:BTCUSDT", "repeat": false, "rule":
  {"kind": "price", "up": true, "level": 65000}}` sets one, or sets it anew
  under the same id; `rsi` has `level` and `tf`, `line` has `line` and `tf`.
  `400` with the reason when it cannot be watched here, `409` when `missing`
- `POST /remove {"id": "m5x0"}`: `{"removed": true}`
- `POST /fired`: a device saw one of them go off. Body and answers of
  `POST /api/alerts/chart`; told already, it answers
  `200 {"queued": true, "already": true, ...}` and sends nothing. The app sends
  every alert but the scanner's here; one the server does not know goes out as usual

Its messages have the switch, quiet hours, mute and hourly limit of
`POST /api/alerts/chart`. When the hour is used up, the alert stays open and is
told later, with the time it happened.

### POST /api/alerts/event

What a lab job posts, sent with the engine's card design, switches, quiet
hours, mute and limits:

```json
{
  "category": "studies",
  "title": "Factory 2026-10-17",
  "text": "3 new strategies survived the holdout.",
  "rows": [["Tried", "120"], { "label": "Best OOS Sharpe", "value": "+1.40", "sign": 1.4 }],
  "table": { "header": ["Name", "Sharpe"], "rows": [["tsmom_v2", "1.40"], ["carry", "0.90"]] },
  "footer": "results/factory.md",
  "image": "reports/notify/charts/factory.png",
  "urgent": false,
  "emoji": "🧪",
  "key": "factory:2026-10-17"
}
```

Only `category` and `title` are needed. A row is `[label, value]`, or an
object whose `sign` picks the green or red circle. `image` is a PNG or JPEG of
at most 10 MB inside `PYTHIA_DATA` (a relative path is taken from there) or
`PYTHIA_ALERT_IMAGE_DIR`; it goes as a Telegram photo with the card as its
caption. `key` deduplicates: the same key inside 30 minutes sends once.

- `202 {"queued": true, "quietNow": false}`: queued (`quietNow` true: it will
  wait for the end of quiet hours)
- `200 {"queued": false, "reason": "off"}`: its category is switched off
- `400` an unknown category (the answer lists them), an empty or longer than
  120 character title, more than 1500 characters of text, more than 20 rows
  or a table larger than 60 rows by 6 columns, or an image that is missing,
  outside those folders, too large or not a PNG or JPEG
- `403` from anywhere but 127.0.0.1, ::1 or `PYTHIA_ALERT_EVENT_FROM`
- `409` alerts are not configured

From the shell, through the lab instead of the engine:

```bash
python3 notify.py --event venue "Disk almost full" "12 GB left on /srv"
```

## Install

See `research/ops/README.md`, section "Alerts and the daily digest", for the
env file, the copy of `notify.py` (with `i18n.py` next to it), the lab image
with matplotlib and the cron lines.
