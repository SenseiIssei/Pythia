# Chartaurus 0.11.0

The four AI roles now work in a terminal too, you set their limits, and one of your scripts can go along.

## Downloads

| Platform | File |
|---|---|
| Windows | `Chartaurus_0.11.0_x64-setup.exe` |
| macOS (Apple silicon and Intel) | `Chartaurus_0.11.0_universal.dmg` |
| Linux | `.AppImage`, `.deb` or `.rpm` |
| Command line | `chartaurus-cli-v0.11.0-<platform>` (`.zip` on Windows, `.tar.gz` elsewhere) |

The builds are not code-signed yet. Windows SmartScreen asks once: More info, then Run anyway. On macOS, right-click the app and choose Open the first time; for the command line, `xattr -d com.apple.quarantine chartaurus pythia-server`.

Install it over the old version; settings, books and keys stay.

## New

- **The four roles without the app.** Type `chartaurus roles BTCUSDT` in a terminal. It works with a model on your own computer or with your key, and nothing else has to run. For a market Binance does not have, give it a file with daily candles. `chartaurus roles --score` shows how often the answers were right.
- **You set the limits.** How many points each role gives, how long an answer may be, how much time there is, and what each role should look at besides. In the app under "Limits and wishes", in a terminal with a small file that `chartaurus roles --settings` prints for you.
- **One of your scripts can go along.** Pick a script on the AI Signals page. Chartaurus runs it on the daily candles and gives the roles its values, its marks and where a strategy stands.

## Good to know

- An AI only gives an opinion, and it can be wrong. It never sends an order, and it cannot change your script.
- Scripts run in the app and on the web page, not in a terminal yet.
- The roles were tested with real prices and a stand-in for the AI, not with a real model yet.
- With a key of your own the provider charges you for each question. Longer answers cost more.

The full list is in `CHANGELOG.md`.

No strategy in Chartaurus is known to make money. Nothing in this release trades real money unless you switch it on. See SAFETY.md.
