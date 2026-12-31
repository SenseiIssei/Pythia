# Chartaurus 0.9.0

Your own indicators and strategies, many more markets, and how to get money in and out.

## Downloads

| Platform | File |
|---|---|
| Windows | `Chartaurus_0.9.0_x64-setup.exe` |
| macOS (Apple silicon and Intel) | `Chartaurus_0.9.0_universal.dmg` |
| Linux | `.AppImage`, `.deb` or `.rpm` |
| Command line | `chartaurus-cli-v0.9.0-<platform>` (`.zip` on Windows, `.tar.gz` elsewhere) |

The builds are not code-signed yet. Windows SmartScreen asks once: More info, then Run anyway. On macOS, right-click the app and choose Open the first time; for the command line, `xattr -d com.apple.quarantine chartaurus pythia-server`.

Install it over the old version; settings, books and keys stay.

## New

- **Scripts.** Write your own indicators and strategies, or paste ones you have. Chartaurus reads many Pine scripts, version 3 to 6, also long ones with lists, boxes, tables and other candle lengths. The chart follows while you type, and a mistake is named with its line. Test a strategy on past prices with real costs. Seven examples are included.
- **More markets.** Coins priced in 23 currencies, among them euros and Bitcoin. More perps on shares. With a free key of your own: currencies, gold and silver from Tiingo, and daily candles of shares from Frankfurt, London, Toronto and more from Alpha Vantage.
- **Money in and out.** The Connect page shows for eight exchanges and brokers how to pay in and take out, what it costs, how long it takes and what goes wrong most often, with a link to each source.
- **The advanced pages in all 48 languages.**

## Fixed

- Price alerts on US shares were only looked at when the app started. They are watched all the time now.
- Progress, News and Lab Live were in German for everyone.

## Good to know

- A script only computes and draws. It never sends an order, neither with practice money nor with real money.
- Not every script runs. Libraries, colour gradients in fillings and company figures are missing, and the page says so. What works is listed in `docs/SCRIPTS.md`.
- Prices from Tiingo and Alpha Vantage are not live. The chart says so and offers no alerts there. Tiingo was tested with recorded answers so far, not with a real key.
- Plans, orders and practice money work in markets priced in dollars. The others are for reading.
- Chartaurus cannot move your money. Fees were read on 31 December 2026 and can change.
- Pine Script is a trademark of TradingView, Inc. Chartaurus has no connection with TradingView.

The full list is in `CHANGELOG.md`.

No strategy in Chartaurus is known to make money. Nothing in this release trades real money unless you switch it on. See SAFETY.md.
