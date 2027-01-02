# Chartaurus CLI

Two programs:

- `pythia-server` is the engine without a window. It trades on paper unless you give it keys and arm it.
- `chartaurus` watches and steers a running engine from the terminal.

## Start

```bash
cp .env.example .env      # optional: keys, alerts; without keys everything stays on paper
./chartaurus serve            # starts pythia-server in this terminal, on 127.0.0.1:8787
```

In a second terminal:

```bash
./chartaurus status           # engine mode, kill switch, account, one line per autopilot
./chartaurus ls --all         # every autopilot, stopped ones too
./chartaurus show <id>        # one autopilot in detail
./chartaurus pause <id>
./chartaurus resume <id>
./chartaurus stop <id> --flatten
./chartaurus kill             # kill switch on or off, asks first
./chartaurus preflight        # what blocks a paper or live run
./chartaurus watch            # status every 10 seconds
```

## Four AI roles

One AI looks for reasons to buy, one for reasons against it, one for the risks, and one sums up. You get an opinion, and nothing is ever sent. No engine has to run.

```bash
./chartaurus roles BTCUSDT --days 7 --provider ollama     # a model on this computer, no key
./chartaurus roles --settings > my.json                   # points, length, time, and a wish for each role
./chartaurus roles ETHUSDT --setup my.json
./chartaurus roles SAP --candles sap.csv                  # time,open,high,low,close,volume, one line a day
./chartaurus roles --score                                # how often they were right
```

Keys for other providers and the address of your own server go into `.env` (see `.env.example`).

## Your own scripts

Indicators and strategies written in Pine Script run here as they do in the app, with the same code. No engine has to run, and nothing is ever sent.

```bash
./chartaurus script my.pine                               # is it right, and which settings it has
./chartaurus script my.pine BTCUSDT --tf 4h               # what it shows now, and a test on past prices
./chartaurus script my.pine BTCUSDT --set "Length=50"     # with another setting
./chartaurus script my.pine SAP --candles sap.csv         # any market, from a file
./chartaurus script my.pine BTCUSDT --tf 15m --watch      # again after every finished candle, until Ctrl+C
./chartaurus roles BTCUSDT --script my.pine               # the four AI roles get its values too
```

A test keeps the newest 30% of the candles apart. Look at them with `--newest` once you are done changing things. Which parts of Pine Script work is in [SCRIPTS.md](https://github.com/SenseiIssei/Chartaurus/blob/main/docs/SCRIPTS.md).

## Good to know

`--json` prints the engine's raw answer, for scripts. Another engine is reached with `--url` or `PYTHIA_URL`, for example `PYTHIA_URL=http://127.0.0.1:8788 ./chartaurus status`.

On Windows the programs are `chartaurus.exe` and `pythia-server.exe`. On macOS, if the system refuses to run a downloaded binary, allow it once with `xattr -d com.apple.quarantine chartaurus pythia-server`.

Autopilots are started from the desktop app or the web UI, where you see what you are starting. Safety rules are in [SAFETY.md](https://github.com/SenseiIssei/Chartaurus/blob/main/SAFETY.md).
