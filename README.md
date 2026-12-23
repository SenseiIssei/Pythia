# Pythia

English · [Deutsch](docs/i18n/README.de.md) · [简体中文](docs/i18n/README.zh-CN.md) · [日本語](docs/i18n/README.ja.md) · [한국어](docs/i18n/README.ko.md) · [Español](docs/i18n/README.es.md) · [Français](docs/i18n/README.fr.md) · [Português](docs/i18n/README.pt-BR.md)

<img src="docs/img/hero.png" alt="Pythia, a paper-first trading cockpit that counts every try" width="100%">

Try out trading ideas on live markets without risking a cent. Pythia gives you a practice account, autopilots that trade it for you, and an open research lab that shows which ideas held up and which did not. It is free, runs on your own computer and needs no account.

**No strategy in here is known to make money.** Most ideas we tested failed, and you can read every one of them. Read [SAFETY.md](SAFETY.md) before you connect a real account.

<table>
  <tr>
    <td width="50%"><img src="docs/img/app-home.png" alt="Home screen"></td>
    <td width="50%"><img src="docs/img/app-autopilot.png" alt="An autopilot on practice money"></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/img/app-research.png" alt="Every paper book and study with its verdict"></td>
    <td width="50%"><img src="docs/img/app-realmoney.png" alt="The page that says whether real money is trading"></td>
  </tr>
</table>

Home and Autopilot show sample data. Research shows our own paper books on 22 December 2026.

## Start in three steps

1. Download the app for your system from the [latest release](https://github.com/SenseiIssei/Pythia/releases/latest) and open it.
2. Take the short tour, then pick an amount of practice money and how careful the autopilot should be.
3. Watch it trade on real prices, next to what simply holding Bitcoin would have done.

| Platform | File |
|---|---|
| Windows | `Pythia_<version>_x64-setup.exe` |
| macOS (Apple silicon and Intel) | `Pythia_<version>_universal.dmg` |
| Linux | `.AppImage`, `.deb` or `.rpm` |
| Command line | `pythia-cli-<version>-<platform>`: `pythia` and the headless engine `pythia-server`, see [cli/README.md](cli/README.md) |

The builds are not code-signed yet. Windows asks once (More info, then Run anyway); on macOS, right-click the app and choose Open the first time.

## What you can do with it

- **Run autopilots.** Each one trades its own amount until you stop it or its loss rule does. Run several side by side and compare them.
- **See what works and what does not.** The Research page lists every study with its verdict in plain words, failures as openly as passes. Connected to a server that runs the lab, it also shows how the paper books are doing right now.
- **Follow the markets.** Crypto, US shares and ETFs, with predictions that are checked later against what really happened.
- **Get told when something happens.** Alerts go to Telegram or any webhook, in English or German.
- **Know when it is real.** One page says whether real money is trading, the most it can lose and how to stop it. Everything starts on practice money, and only you can change that.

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

- A fresh install trades nothing real. Autopilots start on paper or on a venue's demo account.
- Live trading needs your own keys and a typed confirmation per venue. Nothing arms itself.
- Keys live in the OS keychain or the server's environment and are never logged or sent to the UI.
- The app and the engine have no withdrawal, deposit or transfer function. Give API keys trade permission only.
- With real money, crypto spot is buy only and short selling of shares is off until you allow it. The practice account can simulate shorts. Polymarket is read only.

[SAFETY.md](SAFETY.md) has the full list. Security issues go through [SECURITY.md](SECURITY.md).

## How it is built

<img src="docs/img/architecture.svg" alt="Pythia: UI on top, the Rust engine, the research lab and recorder, the markets at the bottom" width="100%">

A Rust engine does the trading, a desktop app and a web UI sit on top, and a research lab in Python decides what the engine may trade. The risk manager stands in front of every order with a kill switch, loss limits and exposure caps; if something is unclear, it refuses. A book from the lab only reaches an autopilot together with its evidence.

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

The server listens on `127.0.0.1:8787` (`PYTHIA_BIND` changes it). Keys in `.env` are optional; without them everything stays on paper. Without `VITE_PYTHIA_SERVER` the web UI runs a small paper engine in the browser.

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
| [`cli`](cli/README.md) | `pythia` command line |
| [`src-tauri`](src-tauri) | Desktop app |
| [`src`](src) | React UI |
| [`research/lab`](research/lab/README.md) | Studies, models, paper books, strategy factory |
| [`research/recorder`](research/recorder/README.md) | Market data recorder and history backfill |
| [`research/ops`](research/ops/README.md) | Job table, health checks, deploy scripts |
| [`docs`](docs) | The [day trading tools](docs/DAYTRADING.md); runbooks for [demo trading](docs/DEMO.md), [live runs](docs/LIVE-RUN.md), [alerts](docs/ALERTS.md), [models](docs/MODELS.md), [the Claude API](docs/AI.md) and the [readiness rule](docs/LIVE-READINESS.md) |

## License

[MIT](LICENSE). Market data from Alpaca, Binance, Kraken, Bybit, OKX, Coinbase, Deribit, DefiLlama, Polymarket and SEC EDGAR; each source's terms apply to its data. If Pythia is useful to you, you can [support it on Ko-fi](https://ko-fi.com/senseiissei).
