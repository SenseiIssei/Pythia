# Chartaurus 0.10.0

Ask an AI for both sides of a market, with your own model or the newest ones.

## Downloads

| Platform | File |
|---|---|
| Windows | `Chartaurus_0.10.0_x64-setup.exe` |
| macOS (Apple silicon and Intel) | `Chartaurus_0.10.0_universal.dmg` |
| Linux | `.AppImage`, `.deb` or `.rpm` |
| Command line | `chartaurus-cli-v0.10.0-<platform>` (`.zip` on Windows, `.tar.gz` elsewhere) |

The builds are not code-signed yet. Windows SmartScreen asks once: More info, then Run anyway. On macOS, right-click the app and choose Open the first time; for the command line, `xattr -d com.apple.quarantine chartaurus pythia-server`.

Install it over the old version; settings, books and keys stay.

## New

- **Four roles, one market.** On the AI Signals page one AI looks for reasons to buy, one for reasons against it, one for the risks, and one sums up. You see both sides, how likely it finds a higher price, and how often that happened in the past without any AI. The price of the question stands there before you start. Once the time is over, each answer is checked against what the market did.
- **Your own AI models.** Connect LM Studio, llama.cpp, vLLM, Jan or any other server that speaks the OpenAI format, on your computer or in your network, next to Ollama.
- **More providers.** Kimi, Qwen, MiniMax, Cerebras and Together are new. Pick the model for each provider, from its own list if you like.
- **AI programs (MCP).** The lists of markets and strategies are less than half as long and need fewer tokens. An AI program can look at up to ten markets in one call, ask for the biggest rises and falls, and read daily candles of about two years. The entry for its settings can be copied for most programs, VS Code and Codex.

## Fixed

- Some of the AI models suggested in 0.9.0 no longer exist, among them ones for Groq, Gemini and OpenRouter. All suggestions are current now.
- Models that write down their thinking before the answer made AI signals and the connection test fail.

## Good to know

- An AI only gives an opinion, and it can be wrong. It never sends an order. The button under an answer opens the order window with practice money, and only you can send it.
- The four roles are in the desktop app only. They were tested with a stand-in server so far, not with a real model. How good the opinions are is not known yet, the page keeps count.
- With a key of your own the provider charges you. The AI budget in Settings limits Claude only.
- An address without https works only on your own computer or in your own network.

The full list is in `CHANGELOG.md`.

No strategy in Chartaurus is known to make money. Nothing in this release trades real money unless you switch it on. See SAFETY.md.
