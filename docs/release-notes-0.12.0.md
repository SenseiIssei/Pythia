# Chartaurus 0.12.0

Your own Pine scripts now run in a terminal too.

## Downloads

| Platform | File |
|---|---|
| Windows | `Chartaurus_0.12.0_x64-setup.exe` |
| macOS (Apple silicon and Intel) | `Chartaurus_0.12.0_universal.dmg` |
| Linux | `.AppImage`, `.deb` or `.rpm` |
| Command line | `chartaurus-cli-v0.12.0-<platform>` (`.zip` on Windows, `.tar.gz` elsewhere) |

The builds are not code-signed yet. Windows SmartScreen asks once: More info, then Run anyway. On macOS, right-click the app and choose Open the first time; for the command line, `xattr -d com.apple.quarantine chartaurus pythia-server`.

Install it over the old version; settings, books and keys stay.

## New

- **Your own scripts in a terminal.** `chartaurus script my.pine BTCUSDT --tf 4h` runs an indicator or strategy written in Pine Script without the app. It says what the script shows now, and it tests a strategy on past prices, with costs, against simply holding and against trades at random moments.
- **Stay and watch.** With `--watch` it says it again after every finished candle.
- **Check a script.** Without a market it only reads the script, names a mistake with its line and lists its settings. Change one with `--set "Length=50"`.
- **The four AI roles** can take a script along in a terminal too: `chartaurus roles BTCUSDT --script my.pine`.

## Fixed

- `pythia-server --version` and `--help` answer now. Before, any word behind it started the engine.

## Good to know

- It is the same code as in the app, so a script says the same in both. Chartaurus reads a part of Pine Script, the list is in `docs/SCRIPTS.md`.
- In a terminal the candles come from Binance or from a file of yours. Lines, boxes, labels and tables are not shown there.
- A test keeps the newest 30% of the candles apart. Look at them with `--newest` once you are done changing things.
- A script never sends an order, neither with practice money nor with real money.
- The app itself is almost the same as in 0.11.0.

The full list is in `CHANGELOG.md`.

Pine Script is a trademark of TradingView, Inc. Chartaurus has no connection with TradingView. No strategy in Chartaurus is known to make money. Nothing in this release trades real money unless you switch it on. See SAFETY.md.
