# Pythia 0.5.2

Easier to start with, the whole research in one place, and one page that says whether real money is trading.

## Downloads

| Platform | File |
|---|---|
| Windows | `Pythia_0.5.2_x64-setup.exe` |
| macOS (Apple silicon and Intel) | `Pythia_0.5.2_universal.dmg` |
| Linux | `.AppImage`, `.deb` or `.rpm` |
| Command line | `pythia-cli-v0.5.2-<platform>` (`.zip` on Windows, `.tar.gz` elsewhere) |

The builds are not code-signed yet. Windows SmartScreen asks once: More info, then Run anyway. On macOS, right-click the app and choose Open the first time; for the command line, `xattr -d com.apple.quarantine pythia pythia-server`.

## New

- **A clear first minute.** Home says what Pythia is and leads to your first practice autopilot. The menu is sorted into Start, Explore, Money and Config.
- **All of the research.** Every study with its verdict in plain words, with search and filters. 128 of 258 failed, and you can read each one. Live paper results show when the app is connected to a server that runs the lab.
- **Is real money trading?** One page answers that first, then shows what is still missing, the most you can lose and how to stop it.
- **Shorts read as shorts,** with their size instead of a negative amount.
- **Less memory.** Measured on one Windows PC: 454 to 319 MB on Home, 462 to 254 MB in the tray.

The full list is in `CHANGELOG.md`.

No strategy in Pythia is known to make money. Nothing in this release trades real money unless you arm it. See SAFETY.md.
