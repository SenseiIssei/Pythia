# Changelog

All notable changes to Chartaurus, called Pythia up to 0.5.3. Versions follow [Semantic Versioning](https://semver.org); while the
major version is 0, a minor release may change behaviour.

## Unreleased

## 0.12.0 (2027-01-02)

- **Your own scripts in a terminal**: `chartaurus script my.pine BTCUSDT` runs an indicator or strategy written in Pine Script without the
  app. It says what the script shows now and tests a strategy on past prices, with costs. `--watch` stays and says it again after every
  finished candle. Without a market it only checks the script and lists its settings.
- **The four roles** can take a script along in a terminal too, with `--script`.
- `pythia-server --version` and `--help` answer. Before, any word behind it started the engine.

## 0.11.0 (2027-01-02)

- **The four roles work without the app**: `chartaurus roles BTCUSDT` in a terminal, with a model on your own computer or your key. No
  engine has to run. For a market Binance does not have, give it a file with daily candles. `--score` shows how often they were right.
- **You set the limits of the roles**: how many points each one gives, how long an answer and the whole question may be, and for each role
  what it should look at besides. In the app under "Limits and wishes", in a terminal with a file.
- **One of your scripts can go along** to the roles in the app. Chartaurus runs it on the daily candles and gives them its values, its
  marks and where a strategy stands. They cannot change it, and nothing is sent.

## 0.10.1 (2027-01-01)

- **Ollama** now gives a model enough room for its answer. On most computers it allowed so little that a model which thinks first was cut off
  in the middle, above all with the four roles. Chartaurus asks for what each question needs and no more, because it costs memory.
- The model suggested for Ollama was far too big for most computers. Now it is one that runs on a laptop.
- When Ollama is not running, a model is missing, or your own server gives an answer too little room, the message says so and what to do.

## 0.10.0 (2026-12-31)

- **Four roles, one market** on the AI Signals page (desktop app): one AI looks for reasons to buy, one for reasons against it, one for the
  risks, and one sums up. It runs on your own key or on a model on your computer, and the price stands there before you start. You see both
  sides, how likely it finds a higher price, and how often that happened in the past without any AI. Once the time is over each answer is
  checked, and the page says whether the AI was better than that simple rule. It cannot send an order.
- **Your own AI models**: connect LM Studio, llama.cpp, vLLM, Jan or any other server that speaks the OpenAI format, on your computer or in
  your network, next to Ollama. Kimi, Qwen, MiniMax, Cerebras and Together are new as providers. Pick a model for each provider, from its
  own list if you like.
- The models suggested for GPT, Gemini, Grok, GLM, Groq and OpenRouter were out of date, and some no longer existed. All are current now.
- **AI programs (MCP)**: the lists of markets and strategies are less than half as long, so your AI program needs fewer tokens. It can look
  at up to ten markets in one call, ask for the biggest rises and falls, and read daily candles of about two years. The entry for its
  settings file can be copied for most programs, VS Code and Codex.

## 0.9.0 (2026-12-31)

- **Scripts**: write your own indicators and strategies on a page of their own, or paste ones you have. Chartaurus reads a part of Pine
  Script (version 3 to 6; a trademark of TradingView, with which Chartaurus has no connection). The chart follows while you type, a mistake
  is named with its line, inputs become fields, and a strategy can be tested on past prices with real costs, against holding and against
  chance. Up to four scripts draw on the Trade page. They only compute and draw, no script sends an order. Also long scripts run: lists,
  maps, tables of numbers, types and methods of their own, lines, labels, boxes and tables on the chart, and candles of other markets and
  lengths, without looking ahead. What works and what is missing: docs/SCRIPTS.md.
- **More markets**: coins priced in euros, Bitcoin, lira and 20 other moneys, each shown in its own money. More perps on shares. With a
  free key of your own: currencies, gold and silver (Tiingo) and daily candles of shares from Frankfurt, London, Toronto and more (Alpha
  Vantage). These prices are not live, and the chart says so.
- **Money in and out**: the Connect page shows for each account how to pay in and take out, what it costs, how long it takes and what goes
  wrong most often, with a link to where it is written. Chartaurus itself still cannot move money.
- Price alerts on US shares were only looked at when the app started. They are watched all the time now.
- **The advanced pages speak all 48 languages too**: Live, the lab, models, predictions, trading cards, skins, coin launches and the rest.
  The research reports, messages from the engine or an exchange and the words you type to confirm real money stay in English.
- Progress, Chartaurus News and Lab Live were in German for everyone. They follow your language now; the articles themselves stay in the
  language the lab writes them in.
- A page embedded in another site follows the language of the browser until you choose one.

## 0.8.0 (2026-12-30)

- **Chartaurus in 48 languages**, among them Chinese, Japanese, Korean, Spanish, French, German, Russian, Arabic and Hindi. At the first
  start it offers the language of your computer; you change it there or under Settings. Everything needed for trading is translated: the
  trading page, orders, accounts, tools, autopilots, settings and the explanations. Arabic, Hebrew, Persian and Urdu run from right to
  left. The advanced pages, the research and messages from the engine or an exchange stay in English, and so do the words you type to
  confirm real money. If a translation is unclear, the English text counts. In English nothing more is loaded than before.
- **A short README in every language.** The research and the build guide have pages of their own now: docs/RESEARCH.md and
  docs/BUILDING.md.
- The stop price of a position is labelled Stop-loss now, so it is not mistaken for the button that stops trading.
- Clearer about keys: a leaked trading key cannot send your coins away, but it can lose money in bad trades.

## 0.7.0 (2026-12-29)

- **Selling in parts**: an order by hand can have up to three targets, each with a price and a share. The preview shows for each what it
  sells, its fee and its result, and the chart shows each as a line you can move. One target stays as it was. The stop rests at the
  exchange for everything you still hold; Chartaurus sells the parts itself, only while it runs, and renews the stop after each one. A
  part that is too small for the exchange is refused with the reason. For practice money, demo and real accounts; so far tested with
  practice money and against stand-ins for the exchanges.
- **Backup**: drawings, lists, price alerts, journal, practice and chart settings in one file, under Settings. Open it on another
  device or after a fresh start to get them back. Before anything is replaced you see how much is in the file and how much is here, and
  one click undoes it. Keys never go into the file.
- **On the home screen of a phone**: the web app of your own server can be added there and then opens like an app, without the browser
  around it.
- The window for the stop and targets of a holding says when a target was reached while it was open, instead of setting it again.
- **AppImage updates.** From this release on, the AppImage knows where its newest version is. AppImageUpdate and similar
  tools then fetch only the parts that changed. From 0.6.0, download this one once by hand.
- The AppImage also starts for other users and in a sandbox. The file in the 0.6.0 release was replaced for this on the day
  of the release; the program in it is the same.

## 0.6.0 (2026-12-28)

### New name: Chartaurus

- Pythia is called Chartaurus now, with a new symbol: a bull whose head is a candle. A coin called PYTHIA trades at several
  exchanges, and an app for trading should not be mistaken for it.
- Your settings, books and keys stay where they are. On Windows the new installer removes the old program and keeps the data.
  On macOS and Linux, delete the old app yourself.
- The terminal program is `chartaurus` instead of `pythia`. If an AI program reads the app over MCP, copy the entry from the
  Connect page again, because the program file has a new name.
- Settings that start with `PYTHIA_` and the engine `pythia-server` keep their names, so running servers need no change.

### Trading your own account comes first

- Chartaurus starts from your own account now. The account in the top bar says which money you trade with: your real
  account, an exchange's demo account or practice money. Every order window starts there. Choosing one sends nothing.
- Real trading is one step instead of two: a window on the Orders page connects both locks for one account after you typed
  the phrase. It names strategies and autopilots that would start with it, and goes back if something fails.
- Buy and Sell on the chart open the order window beside it, and on a market's page they lead to it.
- The start page shows your real account first. Trades in practice or demo money are marked as such and are no longer
  listed between your own.
- New menu: Trade, Tools, Accounts, Automation and Research. The tour, the first steps and the texts follow.
- Practice money, autopilots and the research lab stay as they were.

### One trading page

- The page you trade on is one calm screen now: the market with its price in the top bar, the chart from edge to edge, the order
  window fixed at the right with the order book below it, and your positions, open orders and history in tabs under the chart.
  Nothing scrolls but the lists. On a phone the same parts stand one below the other.
- The amount can be typed in money or in the coin, or taken as 10, 25, 50 or 100 % of what is free. What you get, the fee and the
  result at the stop and at the target stand right below it, and the stop and the target are lines on the chart you can drag.
- Every order still shows its check first and needs one more click. After an order the window is empty again, so the same one is
  not sent twice by accident.
- Indicators and drawing tools moved into two menus with a sentence of explanation each. The menu at the left shrinks to icons.
- The form without a chart is called **Orders** now. It also holds the limits and the switch for real money.
- Flatter cards, smaller corners and quieter colours on every page, light and dark.
- A coin held by hand and by a strategy at the same time shows as two rows on the start page.

### New tools

- **Auto plans**: buy a fixed amount daily, weekly or monthly, keep a mix of coins at the shares you set, or let a stop follow the
  price up. They predict nothing. Before a plan starts it shows its costs per year and what it would have done on past prices, the
  worst of it included. Each plan has caps per order, day and month, and a mix never sells more than it may buy back. With real money
  you type a sentence to start one, and again after every restart; the kill switch stops them all.
- **US shares on the chart**: find a share or ETF by symbol or name, see its candles and live trades and buy it in the same window as a
  coin. It needs your own free Alpaca key, which stays in the program. The prices come from IEX, one US exchange, and the page says so.
- **Order book**: a click on a price fills in a limit order at it. Nothing is sent.
- **Chart views**: keep market, candle length, indicators and number of charts under a name and bring them back with one click.
- **Ideas**: at the end of every hour, what stands out by fixed rules, with stop, target and costs, and with what speaks
  against it. Each idea is counted afterwards next to the same trade in another market picked at random, with both numbers shown. It
  sends nothing. We tested exactly these rules on 2020 to June 2026: the ideas lost 0.85 % each on average after costs, worse than coins
  drawn by lot, and the page says so on every idea.
- **Market map**: coins and perps as tiles, sized by volume and coloured by change.
- **Buyers and sellers** under the chart: per candle, how much was bought and how much was sold by those who took the price
  on offer. And **when a market usually moves**: the typical range and volume by hour of the day and by weekday.
- **Your own formula** as a line on the chart. It only calculates; nothing in it can run a program.
- **Price alerts with every device off**: with a Chartaurus server of your own, an alert can be watched there too. The server
  looks after every closed candle, and you are told once, whoever saw it first.

### Fixed

- Forecasts are scored again: each question is asked once an hour instead of every 15 seconds, so it is still there when its answer
  comes. Markets that are already decided and prices that did not move no longer count as hits.
- A limit price like 48103.41 went to the exchange as 48103.410000000003, and an exchange with cent steps turned the order away.
- The loss limit for a day counts each holding from its own price at the start of the day. A share without a price at night no longer
  turns yesterday's loss of a coin into one of today, and an old price ends nobody's day.
- The Stop button only ever stops. Pressing it on two devices, or changing a limit on a page that was open before, could
  release it again.
- Every real order is saved before it is sent and again with every answer, so a crash or power cut leaves nothing out of
  the books. A backend also saves when it is told to stop, and the desktop app when it quits.
- Starting the desktop app twice opens the window that is already there. Two running copies could overwrite each other's books.
- A state file that cannot be read is kept aside, and the desktop app says so before it starts empty.
- The test order in the setup check never spends more than the exchange's smallest order.
- A line of the tax record cut off by a crash no longer takes the next trade with it.
- An order whose status cannot be read is not taken for refused: Chartaurus keeps asking for several minutes, and then says plainly
  that you have to look at the exchange. An answer of an exchange that breaks off half-way is treated the same way.
- Shares of an Alpaca paper account and of the real one stay apart, and a coin order never goes to a paper address.
- Buying more of something changes only the stop or the target you typed anew. Both count from the moment the order fills.
- The preview shows the fee your own account pays, or the exchange's lowest tier with the date its page was read, and what the
  same order costs at each of the six exchanges. Kraken's higher fees of July 2026 are in.
- Orders at Alpaca look only at the cash that is really free, and parts of shares keep all nine decimals.
- A look at the balance at Kraken no longer holds up a stop or a sale for long.
- A backend refuses requests another web site triggers in your browser, also those that only read.
- Saving a key no longer drops the others when the system's key store does not answer.

### App

- Fixed in the desktop app on Windows: price alerts now also come as a notification after a restart. Before, the switch was on and nothing
  came. And the window reaches the engine the direct way again, which the app's own security rules had blocked (3.1 instead of 5.1 ms a call).
- The desktop app on Windows holds far less memory in the tray: after five minutes it closes its page and keeps only the engine, 16 instead
  of 270 MB, and opens the page again where it was in about a second. A price alert that is on, opened tax files, a practice day or a
  running calculation keep the page open; then it takes 90 instead of 140 MB of RAM. What was typed into a form and not saved is gone
  after those five minutes.
- New menu section Day trading. **Trade**: live candles from 1 minute to 1 day for coins and for perps
  on coins, shares, indices, metals and currencies, with volume, VWAP, moving averages, RSI, MACD, ATR,
  drawing tools and shortcuts. **Position size**: how much to buy so that a wrong trade costs only what
  was decided before, with all costs, also as lines to drag on the chart. **Practice trading**: a past
  day candle by candle, with practice money, real costs and strict rules for fills. The scanner,
  the calculator and practice trading place no orders.
- New pages **Orders** and **Connect**. Connect leads through linking an exchange account, demo or real, and
  checks what the key may do. Orders places single orders by hand: market, limit, stop, stop-loss and
  target, always with a preview first. Real money is off until it is armed and switched on with a typed
  phrase, with limits per order and per day; the rules are in SAFETY.md, section 3h. A plan on the chart
  can be handed to the same order window.
- Stops of positions bought by hand rest at the exchange, in a demo account and for real, so they also work
  while Chartaurus is closed. The Orders page says for each position where its stop is. Before anything else is
  sold there, the stop is taken back (SAFETY.md, section 3h).
- The target rests there together with the stop at Kraken, Binance, OKX, Coinbase and, for whole shares,
  Alpaca: what comes first cancels the other. Elsewhere Chartaurus keeps watching the target and says so.
- Coins can be traded by hand in euros: choose "Euros" in the order window. The order goes to the exchange's
  own euro pair, with limit, stop and target in euros, and the free euros of the account are checked. What is
  bought in euros is its own position. Limits and P&L of the whole app stay in dollars.
- **Ask Chartaurus** on the AI Signals page (desktop app): a model of your choice answers with Chartaurus's own tools and,
  if you pick one, the released tools of one of your exchange servers. It lists what it looked up. It cannot
  place an order; if you allow it, it puts a draft on the Orders page (SAFETY.md, section 3k).
- **Bitvavo** can be connected: balance, orders, stops at the exchange and lookups. It trades nearly every coin in
  euros only, so it is made for orders by hand in euros; the order window says so when a coin has no dollar pair.
  Bitvavo has no demo account and does not tell what a key may do, so that has to be checked there by hand.
- Amounts and prices at Binance, Bybit and OKX are put on the exchange's own steps, so a sale is no longer
  refused for too many decimals.
- An order whose answer got lost is looked up at the exchange by its own id instead of being booked as
  refused, and is never sent again. While the exchange refuses the key, as after a new internet address at
  home, an order by hand stays in the books and is asked for again.
- When an order fills in parts, each part is booked at its own price instead of the average so far.
- Chartaurus can read from an exchange's own MCP program, Coinbase first. Every tool is released by hand;
  tools that order, move money or make keys cannot be used (SAFETY.md, section 3i).
- The same for an exchange's MCP server on the web, in the desktop app also with a sign-in in your own browser.
  Chartaurus asks only for rights that read and keeps the sign-in in the system's key store.
- An AI program on the same computer can read Chartaurus over MCP: markets, backtests, strategies and the practice
  account, never a real account. Off until it is switched on under Connect. With a second switch it can hand in
  order drafts, which wait on the Orders page and send nothing (SAFETY.md, section 3j).
- For beginners: four first steps without money on the Chart page, a list of what the words mean on the Chart and Practice pages, an example and
  explained fields in the position calculator, and empty pages that say what to do first.
- **My markets** above the chart: up to 20 coins and perps of one's own choice with live price and change over 24 hours. A click shows one, the
  star beside the name (or W) adds and removes it. Charts and list share one line to each exchange, so changing the candle length is quicker.
- **Several charts at once** in the advanced view: one, two or four, each with its own candle length and, if wanted, its own market. A line drawn
  on one shows on every chart of that market.
- **Day levels** on the chart: lines at yesterday's high, low and close, this week's open and last week's high and low, with the prices as text below.
- **Scanner** in the same section: lists breakouts, unusual volume, big moves and opening range breaks in the
  busiest coins and perps, also on shares, each time a candle closes. A click opens the market on the chart.
- **Trading journal** in the same section: practice trades go in by themselves, others from any CSV file of an
  exchange or broker, single buys and sells included. It adds up results after costs by time of day, weekday,
  setup, mistake, market, direction and holding time, and says when luck alone can explain a result. Everything
  stays on the device.
- **Price alerts** in the same section: set on the chart (a price, the RSI, VWAP or an average) or in the Scanner.
  They show in the window, as a notification of the device if wanted, and go to the connected Telegram, Discord or
  Slack chat, with their own switch and within quiet hours. Watched while Chartaurus is open; what was reached while it was
  closed is told at the next start, with the time.
- **Chart patterns** on the chart and in the Scanner: double bottoms, triangles, flags, trend lines and the like,
  searched again each time a candle closes. Where our lab measured one, its hit rate stands next to that of random
  entries, and the page says that none of them made money after costs in a way that held up. No alert goes off for one.
- **Backtest** now runs on real past prices of any coin or perp in the chart: result after costs, next to simply holding and to
  500 runs with random entries. The newest 30 % stay hidden until asked for, the page counts how many settings were tried, and
  it says when luck or too few trades explain a result. The made-up market is still there. Paused strategies can be tested too;
  they gave no trades before.
- **Practice bots** in the same section: a grid and purchases in steps, with practice money on real prices, next to simply
  holding. They need nothing in the background: when the page opens they catch up with what happened since. Each can be tried
  on past prices first. Our own test stands on the page: over 328 runs the grid mostly ended with a small gain, but lost 1.8 %
  on average, while holding made 28.7 %.
- **Portfolio** in the section Money: every coin and share over all connected accounts and watched addresses with its part of the
  whole, the value day by day (noted on this device only), and from the exchanges' CSV files what was paid in, taken out, what it cost
  and what is left, in euros or dollars, beside the same money in Bitcoin. Coins without a sure price and accounts that did not answer
  are named. No tax, no advice. The desktop app may also read the reference rates of the European Central Bank.
- Your accounts: the open positions at Alpaca count now, not only the cash, and a paper account is marked as practice money and no
  longer part of the total.
- **Quarterly results**: the chart of a share market says when the company will probably report next, estimated from its past dates,
  with how often such estimates were right (half hit the day, 94 of 100 were at most a week off). The announced day can be typed in. A
  line above the chart warns from a week before, and the Economic calendar lists the companies whose chart was opened.
- **News** on the chart, off at first: headlines for the market from the open article lists of the GDELT Project, with the
  site's name, the time and a link. Picked by words, late by 5 to 20 minutes or more; price forecasts, buying tips and adverts are
  left out as far as words show them. Loads about 6 MB for an hour. The desktop app may now read these lists too.
- **Tax files** in the same section: opens the CSV exports of Binance, Kraken, Coinbase, Bitpanda and CoinTracking and plain
  lists of trades together, says what is missing (purchases, deposits without an origin, rows, files counted twice), and saves
  one file for a tax tool. The files stay on the device. No gains, no tax, no advice.
- Fixed: the CoinTracking CSV of Chartaurus's own real fills named the fee but left it out of the amounts, so the tax tool
  counted gains too high by the fees. Export it again if you imported it before.
- **Company reports** under the chart of a perp on a US-listed share: the newest annual, quarterly and current reports from
  the SEC in plain words, with a link to each, and marks on the chart. In the desktop app it asks for your e-mail address,
  because the SEC wants a contact with every request; on a server set `PYTHIA_SEC_CONTACT`.
- **Economic calendar** in the same section: when US inflation, jobs, growth and producer prices and the interest rate
  decisions of the Fed and the ECB come out, until the end of 2027, in local time. The chart marks these moments, mentions
  the next one a day before and warns in the last hour.
- **Order book and volume by price** on the Chart page, advanced view: who wants to buy and sell at which price, live, in
  three step sizes, what an order would cost right now, and at which prices most was traded in the candles in view.
- The app window may now connect to Binance's public market data and to Hyperliquid's public API for
  these pages; sources, terms and the comparison with paid tools are in docs/DAYTRADING.md.

## 0.5.3 (2026-12-22)

### Research

- A data leak in the panel of the M4 and carry books is fixed: five coins that were listed twice now
  keep their futures data. The backtests of three books were calculated again. No verdict changed;
  M4 perps is weaker than before (Sharpe 0.89 to 0.64 one close late).
- The README's scoreboard shows how far the M4 books move when their model is trained again.

## 0.5.2 (2026-12-22)

A clearer app for people who open it for the first time, the whole research in one place, and one
page that says whether real money is trading.

### App

- Home greets newcomers with what Pythia is and one button to the first practice autopilot; the
  short tour ends there too.
- The menu is sorted into Start, Explore, Money and Config, with plainer names ("Pythia wallet",
  "Your accounts").
- Research lists every study and paper book of the lab with its verdict in plain words, with search
  and filters by venue and result. With a server that runs the lab it also shows the live paper
  results, next to what holding Bitcoin did. It says plainly that a ranking is not proof.
- Real money answers first whether real money is trading now, then what each part still needs, the
  most it can lose and how to stop it. Practice and real money are kept apart everywhere.
- Short positions read as "Short" with their size instead of a negative amount.
- New pages: Pythia wallet, pump.fun live, Trends, News and Lab Live.
- A skip link and stronger contrast.

### Speed and memory

- Stops, targets and waiting orders are checked the moment a price from the live stream reaches them, about a millisecond later. Before,
  it took up to three seconds.
- The engine needs far less memory: a whole backend took 13 instead of 36 MB at rest, measured on one Windows PC. Saving holds it up for
  about 1 ms instead of 6, and the state file is a third to a quarter of its old size. Older state files still load.
- A slow answer from Polymarket, Alpaca or a webhook no longer holds up the engine, and the window gets only what changed.
- Only the page on screen works: pages load when first opened and pause while hidden.
- The engine sends the state once a tick instead of twice, leaves out the journal and orders when
  they did not change, and sends nothing while the window is in the tray. Measured on one Windows
  PC: 454 to 319 MB on Home and 462 to 254 MB in the tray.

### Engine and server

- A capped live test: one autopilot on real money, closed on every stop, started only by you.
- The on-chain trader and the pump.fun bot, both locked until the owner confirms them on the server.
- Kraken orders keep to the pair's price grid and lot size.
- `GET /api/lab/catalog` serves the live numbers of the research catalog.
- The command line is built as `pythia-cli`, so it no longer overwrites the desktop app in a local
  release build.

### Research

- 258 studies and 75 paper books are described in `research/lab/catalog/`, checked by
  `python -m lab.ops.catalog --check`. 128 studies failed; none is confirmed to make money.
- New README, screenshots and charts; the study counts in the charts come from the catalog.

## 0.5.1 (2026-10-21)

- Installers for Windows (setup .exe), macOS (universal .dmg) and Linux (.AppImage, .deb, .rpm),
  built by GitHub Actions from the version tag.
- `pythia`, a command line over the engine's HTTP API: status, list and show autopilots, pause,
  resume, stop, kill switch, preflight, watch, and `pythia serve` to start the headless engine.
  Shipped per platform together with `pythia-server`.
- README in eight languages with a plain architecture picture.

## 0.5.0 (2026-10-21)

Everything since 0.4.0 (2026-07-22): the autopilots, the research lab and its first full round of
studies, perps on paper, the model zoo, Telegram alerts and a calmer app.

### Engine

- Real OHLC candles drive the indicators; strategies fire once per closed bar and every market is
  badged `real bars` or `sim`.
- Gated live execution on Alpaca and the Kraken, Binance, Bybit, OKX and Coinbase spot connectors,
  with an order lifecycle that cancels at the venue on timeout, books partial fills once and
  reconciles against the broker (the broker always wins).
- Alpaca paper and live keys kept apart; extended hours as an opt-in; a readiness checklist, a
  per-market routing trace and a one-click test order on the Live page.
- Engine state persists across restarts (`PYTHIA_STATE_FILE`): positions, ids, client order ids,
  pending orders and forward records survive, and an unreadable state file is never overwritten.
- Lab strategies trade in the engine as books with their evidence attached; the auto pick reads the
  lab's forward evidence; experimental books are never auto-picked and run only where an autopilot
  names them.
- Strategy passports, and a live switch that respects them; hand orders never go live.
- Configurable crypto universe and US equity list, with Alpaca as a keyless feed for every coin.
- Candlestick patterns (the lab's 74 definitions, parity-tested) as a strategy kind, shipped paused
  as research with no edge.
- An append-only record of every real fill, with a CoinTracking export and a FIFO preview using
  German tax dates.

### Autopilots

- An amount that trades itself until stopped or a stop rule fires, on paper or on a venue's demo
  account; several run side by side as sub-accounts, each with its own book.
- Several lab books per autopilot, netted per coin, with a re-pick by evidence; a re-pick waits for
  the next lab signal instead of trading on its own.
- A running autopilot can be changed in place; a changed amount rescales its curve.
- Portfolio autopilots across crypto and US shares, chosen automatically or by hand, with a blended
  benchmark.
- Every crypto autopilot is held against BTC bought and held and against BTC above its 200-day
  average.
- Fixes for stale marks, late fills, cash checks, rounding dust, broker corrections, Alpaca's fee
  gap on a shared account and orders under the venue minimum.

### Perps

- Perps demo route with Kraken Futures and Bybit linear connectors: shorts on perps only, margin
  checks, funding per position, reconciliation.
- Perps paper books for M4 (reg7n on the coins Kraken Futures lists) and the funding carry, with
  signed weights; setup, long, short and funding shown in the app.

### Risk and costs

- Correlation-adjusted exposure caps, sizing on measured edge after 30 trades, drawdown-scaled
  entries, a portfolio volatility target and a volatility spike trim.
- A per-venue cost model calibrated from recorded order books replaces the flat guess; analytics
  show gross, costs and net as three figures; realised against modelled slippage per venue.
- Maker limits on the Alpaca crypto route, with fill statistics per route.

### Research lab (verdicts)

Every study is pre-registered, judged out of sample after costs and deflated over all trials ever
made (1,836 at this release). The full table is in `research/lab/README.md`.

- **Passed as registered, not confirmed:** the M4 residual (perps long/short beyond low vol and BTC,
  Sharpe 0.96 at 41 bps) and the funding carry (0.74 at 10 bps); both fail deflation and run only
  as experiments.
- **Run on paper as labelled experiments (failed deflation):** breakout top 10, momentum (daily,
  regime, seven weekly tranches), the tranche book with a MAX or Korean-premium filter, memecoin
  rotation and momentum, the 4h pullback trend and BTC above its 200-day average.
- **Failed or killed:** cross-venue spread, hourly meta-labels, spot-perp carry, the regime and HMM
  gates, daily vol for sizing, blends, ETF trend, fast and maker-only strategies, vol management,
  daily meta-labels, wider Alpaca universes, listings, S&P 500 ranking, intraday equities, the
  overnight drift, book portfolios, flow overlays, exit overlays, equity early detection,
  candlestick patterns, Polymarket models after the spread, the factory's genome, the gated BTC
  comparison, the earnings premium, index deletions, seasonality, quality and issuance, turn of the
  month, VIX carry, ETF routing, the crypto open gap, BTC variance premium, trend shorts, the
  deleveraging flush and the Kraken funding gap.
- **Too early or not run:** CS2 skins, Pokemon cards, the real-time pump.fun lab, the Crypto plus
  SPY forward test, pump.fun activity, insider purchases and the treasury premium.
- A strategy factory that breeds long-only rules from a typed grammar and holds them to the same
  bar; a forward report that holds every paper book and autopilot against its backtest; a forward
  audit and an autopilot cost audit.

### Models

- `pythia-ml` crate: LightGBM and ONNX inference with train/serve parity and model cards.
- M1 hourly volatility live in shadow mode; M2 weekly coin ranking in shadow; a model zoo with
  champion and challenger, daily shadow scores, drift checks and one retrain entry point.
- Models that beat their baseline: M1 volatility, M8q return quantiles, M8u upper tail, M2 plus low
  vol, the delisting hazard. Pythia-Net retired after three attempts that did not beat M2.

### AI

- Claude 5 models with a hard budget and a persisted ledger; metered calls for lab jobs.
- A daily brief and weekly review, news sentiment and a Polymarket forecaster, all scored like any
  other forecaster and shown against our own models.

### Alerts

- Telegram and webhook alerts for engine events and the lab: cards with trades tables, a daily
  digest with charts, a weekly report, quiet hours, categories and a mute that survives a restart.
- Every message in English or German.

### App

- A design system with light and dark themes, AA contrast enforced by a test, and a calm page kit
  across every page.
- Simple view by default, advanced behind one switch; onboarding, a legal gate and plain-language
  explanations.
- New pages: Autopilot, Activity, Notifications, Lab, Research, Models, Cards (Pokemon), CS2 Skins,
  and the pump.fun wallet page; bottom tabs on phones.

### Data and ops

- A 24/7 market data recorder (books, funding, open interest, liquidations) and verified history
  backfills into a parquet lake.
- One job table with a runner, health checks over every job and engine, and safe deploy scripts.
- Collectors for flow data, Polymarket, CS2, Pokemon cards and pump.fun, all read only.

### Docs

- New README with charts redrawn from the result files by `scripts/readme_charts.py`.
- Runbooks for demo trading, perps demo, alerts, models, the Claude API, real money readiness and
  the pump.fun live test.
- Removed the July handover notes (`NEXT-STEPS.md`) and the screenshots of the old interface.

## 0.4.0 (2026-07-22)

Multi-venue paper trading, the AI signal providers, the strategy composer, backtests, the
Monte-Carlo optimizer and the desktop, server and browser runtimes.
