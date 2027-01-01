# Chartaurus 0.10.1

A fix for everyone who uses Ollama.

## Downloads

| Platform | File |
|---|---|
| Windows | `Chartaurus_0.10.1_x64-setup.exe` |
| macOS (Apple silicon and Intel) | `Chartaurus_0.10.1_universal.dmg` |
| Linux | `.AppImage`, `.deb` or `.rpm` |
| Command line | `chartaurus-cli-v0.10.1-<platform>` (`.zip` on Windows, `.tar.gz` elsewhere) |

The builds are not code-signed yet. Windows SmartScreen asks once: More info, then Run anyway. On macOS, right-click the app and choose Open the first time; for the command line, `xattr -d com.apple.quarantine chartaurus pythia-server`.

Install it over the old version; settings, books and keys stay.

## Fixed

- **Ollama cut answers off.** On most computers Ollama gives a model little room for a question and its answer. A model that thinks first could be cut off in the middle, above all with the four roles of 0.10.0. Chartaurus now asks for what each question needs, and no more, because it costs memory.
- **The model suggested for Ollama was far too big** for most computers. Now it is `qwen3.5:4b`, a download of 3.3 GB. A model you picked yourself stays.
- When Ollama is not running, a model is missing, or your own server gives an answer too little room, the message says so and what to do.

## Good to know

- Ollama takes more memory than before while it answers, because the model gets more room.
- LM Studio, llama.cpp and other servers set the room themselves. Give the model a context of 16,000 tokens there.
- This was tested with a stand-in for Ollama, not with a real model yet.

What came with 0.10.0 (four AI roles for one market, your own AI models, shorter answers for AI programs) is in [its release notes](https://github.com/SenseiIssei/Chartaurus/releases/tag/v0.10.0). The full list is in `CHANGELOG.md`.

No strategy in Chartaurus is known to make money. Nothing in this release trades real money unless you switch it on. See SAFETY.md.
