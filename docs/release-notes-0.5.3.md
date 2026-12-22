# Pythia 0.5.3

Corrected research numbers, on top of the new app from 0.5.2.

## Downloads

| Platform | File |
|---|---|
| Windows | `Pythia_0.5.3_x64-setup.exe` |
| macOS (Apple silicon and Intel) | `Pythia_0.5.3_universal.dmg` |
| Linux | `.AppImage`, `.deb` or `.rpm` |
| Command line | `pythia-cli-v0.5.3-<platform>` (`.zip` on Windows, `.tar.gz` elsewhere) |

The builds are not code-signed yet. Windows SmartScreen asks once: More info, then Run anyway. On macOS, right-click the app and choose Open the first time; for the command line, `xattr -d com.apple.quarantine pythia pythia-server`.

## Fixed

- **A data leak in the research.** Five coins that were listed twice had lost their futures data, and the backtests of three strategies used that data. They were calculated again. No verdict changed, but M4 perps looks weaker than before (Sharpe 0.89 to 0.64).
- **Honest ranges.** The backtest numbers of books built on the M4 model jump when the model is trained again on practically the same data. The README and the Research page now say so.

## New since 0.5.1, if you skipped 0.5.2

- Home leads newcomers to a first practice autopilot, and the menu is sorted.
- Every study is listed with its verdict in plain words, with search and filters.
- One page says whether real money is trading, the most it can lose and how to stop it.
- Less memory. Measured on one Windows PC: 454 to 319 MB on Home, 462 to 254 MB in the tray.

The full list is in `CHANGELOG.md`.

No strategy in Pythia is known to make money. Nothing in this release trades real money unless you arm it. See SAFETY.md.
