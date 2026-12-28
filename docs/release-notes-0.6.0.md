# Chartaurus 0.6.0

Pythia is called Chartaurus now, and it starts from your own exchange or broker account: chart, order window and positions on one page.

## Downloads

| Platform | File |
|---|---|
| Windows | `Chartaurus_0.6.0_x64-setup.exe` |
| macOS (Apple silicon and Intel) | `Chartaurus_0.6.0_universal.dmg` |
| Linux | `.AppImage`, `.deb` or `.rpm` |
| Command line | `chartaurus-cli-v0.6.0-<platform>` (`.zip` on Windows, `.tar.gz` elsewhere) |

The builds are not code-signed yet. Windows SmartScreen asks once: More info, then Run anyway. On macOS, right-click the app and choose Open the first time; for the command line, `xattr -d com.apple.quarantine chartaurus pythia-server`.

**Coming from Pythia:** your settings, books and keys stay. On Windows the installer removes the old program. On macOS and Linux, delete the old app yourself. If an AI program reads the app over MCP, copy the entry from the Connect page again.

## New

- **One trading page.** The chart from edge to edge, the order window and the order book beside it, your positions and orders below. Fee, stop and target in money before you send anything, and every order needs one more click.
- **US shares on the chart**, searched by symbol or name. It needs your own free Alpaca key; the prices come from IEX, one US exchange.
- **Auto plans.** Buy a fixed amount on a schedule, keep a mix of coins, or let a stop follow the price. They predict nothing, have caps you set, and show their costs and their worst past result before they start.
- **Market map, buyers and sellers under the chart, your own formula, saved chart views**, and price alerts that a server of your own can watch while every device is off.
- **Ideas**, with an honest label: on 2020 to June 2026 these rules lost 0.85 % each on average after costs, and the page says so on every idea.

## Faster and smaller

- A stop or target is checked the moment a price from the live stream reaches it. Before, it took up to three seconds.
- Measured on one Windows PC: a backend at rest takes 13 instead of 36 MB, and the desktop app in the tray keeps only its engine after five minutes, 16 instead of 270 MB.

## Fixed

- A price like 48103.41 went out as 48103.410000000003, and an exchange with cent steps turned the order away.
- The Stop button only ever stops. Pressing it on two devices could release it again.
- Every real order is saved before it is sent, so a crash or power cut leaves nothing out of the books.

The full list is in `CHANGELOG.md`.

No strategy in Chartaurus is known to make money. Nothing in this release trades real money unless you switch it on. See SAFETY.md.
