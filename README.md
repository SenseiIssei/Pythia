# Chartaurus

English · [Deutsch](docs/i18n/README.de.md) · [简体中文](docs/i18n/README.zh-CN.md) · [日本語](docs/i18n/README.ja.md) · [한국어](docs/i18n/README.ko.md) · [Español](docs/i18n/README.es.md) · [Français](docs/i18n/README.fr.md) · [Português](docs/i18n/README.pt-BR.md)

<img src="docs/img/hero.png" alt="Chartaurus, a free trading app for your own accounts" width="100%">

Trade your own accounts from one app: coins at Kraken, Binance, Coinbase, OKX, Bybit and Bitvavo, US shares and ETFs at Alpaca. Chartaurus shows the price, the fee and the possible loss before every order, and brings the tools that usually cost a monthly fee. It is free and open source, runs on your own computer, and your money and your keys stay with you.

**Trading can cost you everything you put in, and no strategy in here is known to make money.** Chartaurus gives no advice. Read [SAFETY.md](SAFETY.md) before you switch real trading on.

<table>
  <tr>
    <td width="50%"><img src="docs/img/app-trade.png" alt="Buying next to the live chart"></td>
    <td width="50%"><img src="docs/img/app-preview.png" alt="Price, fee, loss at the stop and every check before an order goes out"></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/img/app-scanner.png" alt="The scanner"></td>
    <td width="50%"><img src="docs/img/app-connect.png" alt="The accounts you can connect"></td>
  </tr>
</table>

The orders in these pictures use practice money.

## Start in three steps

1. Download the app for your system from the [latest release](https://github.com/SenseiIssei/Chartaurus/releases/latest) and open it.
2. Connect your exchange or broker. The app leads you through it and checks what your key may do. No account yet, or not ready? Start with practice money or an exchange's demo account.
3. Pick a market, enter an amount, look at the preview and confirm. For real orders you switch real trading on first, once after every start.

| Platform | File |
|---|---|
| Windows | `Chartaurus_<version>_x64-setup.exe` |
| macOS (Apple silicon and Intel) | `Chartaurus_<version>_universal.dmg` |
| Linux | `.AppImage`, `.deb` or `.rpm` |
| Command line | `chartaurus-cli-<version>-<platform>`: `chartaurus` and the headless engine `pythia-server`, see [cli/README.md](cli/README.md) |

The builds are not code-signed yet. Windows asks once (More info, then Run anyway); on macOS, right-click the app and choose Open the first time.

## What you can do with it

- **Buy and sell.** Market, limit and stop orders in dollars or euros, with stop-loss and target, on one page with the chart, the order book and your positions. A click on a price in the book fills in a limit order. Stops rest at the exchange, so they also work while Chartaurus is closed. You can sell in parts at up to three targets; Chartaurus sells those itself, so it has to be running.
- **Keep control.** You set the most you spend per order and per day. The Stop button on every page halts new buys at once, and you can still sell.
- **Read the market.** Live candles from 1 minute to 1 day for coins, perps and, with your own free Alpaca key, US shares and ETFs. Drawing tools, indicators and chart views you save under a name, lines from your own formulas, chart patterns with their own track record, order book, market map, scanner, news and the economic calendar.
- **Be told.** Price alerts in the app or in your Telegram, Discord or Slack chat, on a server of your own also with every device off. The Ideas page lists what stands out each hour, says what speaks against it and that its rules lost money in our test.
- **Plan and look back.** How much to buy for the loss you accept, a trading journal that tells skill from luck, all accounts in one portfolio, and files for your tax return.
- **Practise first.** Trade past days candle by candle, or live prices with practice money.
- **Automate, if you want.** Autopilots run on practice money until you decide otherwise, each with its own amount and loss rule. Auto plans buy on a schedule, keep a mix or trail a stop in your own account; you confirm every start with a typed phrase. Grid and step bots practise only.
- **In your language.** English, and from the next release on also Chinese (简体中文) and German for everything needed to trade. The research pages stay in English. How to add or correct a translation: [src/i18n/README.md](src/i18n/README.md).
- **Bring your AI.** Connect an exchange's own tools (MCP), let your AI program read Chartaurus, or ask Chartaurus's assistant. None of them can send an order: they draft, you confirm.

[docs/DAYTRADING.md](docs/DAYTRADING.md) compares each tool with what paid services charge for it. [docs/CONNECT.md](docs/CONNECT.md) says what works at which exchange.

## What the research found so far

<img src="docs/img/forward.png" alt="Return of the paper autopilots since 15 October 2026 against BTC" width="100%">

The paper autopilots have been running since 15 October 2026. Bitcoin lost 44 % in that time. The main autopilot is about flat at +0.3 %, because its rules kept it in cash for most of that time. Two experiments that bet on some coins rising and others falling are up 28 % and 21 % since 21 October. Two months is far too short to call that skill, and both failed our strictest test.

<img src="docs/img/research_funnel.png" alt="Trials counted over time and the verdict of every study" width="100%">

The lab has written up 258 studies so far. 128 failed and 2 were stopped before they ran. 16 passed the test they set themselves but are not confirmed yet, 25 are still being judged on paper, and the other 87 are measurements and tools.

<img src="docs/img/scoreboard.png" alt="Out-of-sample Sharpe of the tested strategies against BTC and the noise bar" width="100%">

Why so strict? Try thousands of ideas and some will look brilliant by luck alone. The dashed line is what the best of 7,661 random strategies would score: a Sharpe of about 3.33 (return per unit of risk). Our best books land between about 1 and 1.3, holding Bitcoin 0.74. The thin lines show how far two books move with the fill time and when their model is trained again on practically the same data; one jumps between 1.3 and 1.9. A number like that proves nothing, and that is why they stay on practice money.

<img src="docs/img/by_year.png" alt="Sharpe per year for five books that still run" width="100%">

Every study is written down before its first run and tested on data it has not seen, after costs. All verdicts are in [`research/lab/README.md`](research/lab/README.md), and [`scripts/readme_charts.py`](scripts/readme_charts.py) draws these charts and names the source of every number.

## Safety

- A fresh install sends no real order. You switch real trading on per account with a typed phrase, and every restart switches it off again.
- Every order by hand has a preview, and only your confirmation sends it, once.
- Keys live in the OS keychain or the server's environment and are never logged or sent to the UI. A key that may withdraw is refused for real orders by hand, where the exchange says so.
- The app and the engine have no withdrawal, deposit or transfer function.
- Real money buys and sells, without leverage. Selling shares short is off until you allow it. Polymarket is read only.

[SAFETY.md](SAFETY.md) has the full list. Security issues go through [SECURITY.md](SECURITY.md).

## How it is built

<img src="docs/img/architecture.svg" alt="Chartaurus: UI on top, the Rust engine, the research lab and recorder, the markets at the bottom" width="100%">

A Rust engine does the trading, and a desktop app and a web UI sit on top. A research lab in Python decides which strategies the autopilots may run. The risk manager stands in front of every order with a kill switch, loss limits and exposure caps; if something is unclear, it refuses. A strategy from the lab only reaches an autopilot together with its evidence.

## For developers

You need Node.js (current LTS), Rust 1.85 or newer and, for the lab, Python 3.

Desktop app:

```bash
npm install
npm run tauri dev
npm run tauri build
```

Server and web UI:

```bash
cp .env.example .env
npm run server
```

```bash
echo "VITE_PYTHIA_SERVER=http://localhost:8787" > .env.local
npm run dev
```

The server listens on `127.0.0.1:8787` (`PYTHIA_BIND` changes it). Keys in `.env` are optional; without them everything stays on practice money. Without `VITE_PYTHIA_SERVER` the web UI runs a small paper engine in the browser.

On a phone, open the web UI of your own server and add it to the home screen; it then starts like an app. For that the server has to be reachable over https and behind a login, because the engine has none of its own ([`SECURITY.md`](SECURITY.md)). Drawings, lists, alerts and the journal live in each browser: **Settings, Backup** saves them to a file and brings them back on another device.

Research lab:

```bash
cd research/lab
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python -m pytest tests
```

The data comes from the recorder in `research/recorder` and its history backfill. [`research/lab/README.md`](research/lab/README.md) lists every study, [`research/ops/README.md`](research/ops/README.md) the scheduled jobs.

Checks:

```bash
npm run check
npm run preflight
npm run security:scan
```

Install the pre-commit hook once per clone, so no secret, address or personal path reaches a commit: `git config core.hooksPath scripts/hooks` (or `npm run hooks:install`).

On Windows the npm scripts remove `CC` and `CXX` from the environment, because paths with spaces break native Rust builds.

To redraw the charts:

```bash
pip install matplotlib
PYTHIA_DATA=/path/to/lab/data python scripts/readme_charts.py
```

Without `PYTHIA_DATA` the forward chart is skipped.

## Layout

| Path | Contents |
|---|---|
| [`crates/pythia-core`](crates/pythia-core) | Engine: strategies, risk, autopilots, execution, venues, forecasts, alerts |
| [`crates/pythia-ml`](crates/pythia-ml) | Model inference (LightGBM, ONNX) with parity tests against the lab |
| [`server`](server) | HTTP and WebSocket server over the engine |
| [`cli`](cli/README.md) | `chartaurus` command line |
| [`src-tauri`](src-tauri) | Desktop app |
| [`src`](src) | React UI |
| [`research/lab`](research/lab/README.md) | Studies, models, paper books, strategy factory |
| [`research/recorder`](research/recorder/README.md) | Market data recorder and history backfill |
| [`research/ops`](research/ops/README.md) | Job table, health checks, deploy scripts |
| [`docs`](docs) | [Connecting accounts](docs/CONNECT.md); the [day trading tools](docs/DAYTRADING.md); runbooks for [demo trading](docs/DEMO.md), [live runs](docs/LIVE-RUN.md), [alerts](docs/ALERTS.md), [models](docs/MODELS.md), [the Claude API](docs/AI.md) and the [readiness rule](docs/LIVE-READINESS.md) |

## License

[MIT](LICENSE). Market data from Alpaca, Binance, Kraken, Bybit, OKX, Coinbase, Deribit, DefiLlama, Polymarket and SEC EDGAR; each source's terms apply to its data. If Chartaurus is useful to you, you can support it on [GitHub Sponsors](https://github.com/sponsors/SenseiIssei), [with PayPal](https://paypal.me/DevMercySF) or [on Ko-fi](https://ko-fi.com/senseiissei).
