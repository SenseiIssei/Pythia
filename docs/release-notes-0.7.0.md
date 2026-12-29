# Chartaurus 0.7.0

Sell in parts at up to three targets, and keep everything you made in one backup file.

## Downloads

| Platform | File |
|---|---|
| Windows | `Chartaurus_0.7.0_x64-setup.exe` |
| macOS (Apple silicon and Intel) | `Chartaurus_0.7.0_universal.dmg` |
| Linux | `.AppImage`, `.deb` or `.rpm` |
| Command line | `chartaurus-cli-v0.7.0-<platform>` (`.zip` on Windows, `.tar.gz` elsewhere) |

The builds are not code-signed yet. Windows SmartScreen asks once: More info, then Run anyway. On macOS, right-click the app and choose Open the first time; for the command line, `xattr -d com.apple.quarantine chartaurus pythia-server`.

Install it over the old version; settings, books and keys stay.

## New

- **Sell in parts.** An order by hand can have up to three targets, each with a price and a share. Before you send it you see what each part sells, its fee and its result, and on the chart each target is a line you can drag.
- **Backup.** Drawings, lists, price alerts, journal, practice and chart settings in one file, under Settings. Open it on another device to get them back; one click undoes it. Keys never go into the file.
- **On your phone.** The web app of your own server can be added to the home screen and then opens like an app.
- **AppImage updates.** AppImageUpdate and similar tools can fetch only what changed from this release on. Coming from 0.6.0, download the AppImage once by hand.

## Good to know about selling in parts

- With a real or demo account the stop rests at the exchange for everything you still hold, unless you chose to keep stops in Chartaurus. The targets are watched by Chartaurus, so it has to be running.
- For each part the stop is taken back for a short time, usually a few seconds, and then renewed for the rest. If Chartaurus or the connection fails in that moment, there is no stop until it is back.
- It was tested with practice money and against stand-ins for the exchanges, not yet on a real or demo account. Try it with a small amount first.

The full list is in `CHANGELOG.md`.

No strategy in Chartaurus is known to make money. Nothing in this release trades real money unless you switch it on. See SAFETY.md.
