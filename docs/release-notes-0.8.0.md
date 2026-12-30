# Chartaurus 0.8.0

Chartaurus speaks 48 languages.

## Downloads

| Platform | File |
|---|---|
| Windows | `Chartaurus_0.8.0_x64-setup.exe` |
| macOS (Apple silicon and Intel) | `Chartaurus_0.8.0_universal.dmg` |
| Linux | `.AppImage`, `.deb` or `.rpm` |
| Command line | `chartaurus-cli-v0.8.0-<platform>` (`.zip` on Windows, `.tar.gz` elsewhere) |

The builds are not code-signed yet. Windows SmartScreen asks once: More info, then Run anyway. On macOS, right-click the app and choose Open the first time; for the command line, `xattr -d com.apple.quarantine chartaurus pythia-server`.

Install it over the old version; settings, books and keys stay.

## New

- **48 languages.** Chinese, Japanese, Korean, Hindi, Spanish, Portuguese, French, German, Italian, Russian, Ukrainian, Polish, Turkish, Arabic and many more. A new installation offers the language of your computer. If you already use Chartaurus, choose yours under Settings.
- **From right to left** in Arabic, Hebrew, Persian and Urdu. Charts and numbers stay as they are.
- **A short README in every language.**
- **Clearer words.** The stop price of a position is labelled Stop-loss now, so it is not mistaken for the button that stops trading.

## Good to know about the languages

- Everything needed for trading is translated. The advanced pages, the research and messages from the engine or an exchange are still in English, and so are the words you type to confirm real money.
- The translations were made with AI help and checked by programs, not by native speakers. If a text is unclear, the English one counts. Corrections are welcome: each language is one file in `src/i18n/lang`.
- Only the language you choose is loaded.

The full list is in `CHANGELOG.md`.

No strategy in Chartaurus is known to make money. Nothing in this release trades real money unless you switch it on. See SAFETY.md.
