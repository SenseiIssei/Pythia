# Build Chartaurus yourself

## How it is built

<img src="img/architecture.svg" alt="Chartaurus: UI on top, the Rust engine, the research lab and recorder, the markets at the bottom" width="100%">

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

On a phone, open the web UI of your own server and add it to the home screen; it then starts like an app. For that the server has to be reachable over https and behind a login, because the engine has none of its own ([`SECURITY.md`](../SECURITY.md)). Drawings, lists, alerts and the journal live in each browser: **Settings, Backup** saves them to a file and brings them back on another device.

Research lab:

```bash
cd research/lab
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python -m pytest tests
```

The data comes from the recorder in `research/recorder` and its history backfill. [`research/lab/README.md`](../research/lab/README.md) lists every study, [`research/ops/README.md`](../research/ops/README.md) the scheduled jobs.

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
| [`crates/pythia-core`](../crates/pythia-core) | Engine: strategies, risk, autopilots, execution, venues, forecasts, alerts |
| [`crates/pythia-ml`](../crates/pythia-ml) | Model inference (LightGBM, ONNX) with parity tests against the lab |
| [`server`](../server) | HTTP and WebSocket server over the engine |
| [`cli`](../cli/README.md) | `chartaurus` command line |
| [`src-tauri`](../src-tauri) | Desktop app |
| [`src`](../src) | React UI |
| [`research/lab`](../research/lab/README.md) | Studies, models, paper books, strategy factory |
| [`research/recorder`](../research/recorder/README.md) | Market data recorder and history backfill |
| [`research/ops`](../research/ops/README.md) | Job table, health checks, deploy scripts |
| [`docs`](../docs) | [Connecting accounts](CONNECT.md); the [day trading tools](DAYTRADING.md); runbooks for [demo trading](DEMO.md), [live runs](LIVE-RUN.md), [alerts](ALERTS.md), [models](MODELS.md), [the Claude API](AI.md) and the [readiness rule](LIVE-READINESS.md) |

## Data

Market data from Alpaca, Binance, Kraken, Bybit, OKX, Coinbase, Deribit, DefiLlama, Polymarket and SEC EDGAR; each source's terms apply to its data.
