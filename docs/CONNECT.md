# Connect an account and trade by hand

Written 2026-12-23. What exists per exchange, how the account connection, the
order window and MCP are built, what can go wrong, and the legal questions
that are open. `SAFETY.md` §3h holds the rules a user has to know; this page
is the engineering side.

## 1. What exists per exchange

Spot only, long only. "yes" means implemented and unit tested against recorded
answers, not that a real order was sent with this version.

| Exchange | Market data | Balance | Demo account | Order (market, limit) | Stop order at the exchange | Cancel | Check against the exchange | Unit tests |
|---|---|---|---|---|---|---|---|---|
| Kraken | yes, no key | yes | none for spot | yes | no | yes | per order; lookup after a timeout since this round | 9 |
| Coinbase Advanced | yes, no key | yes | none (its sandbox returns fixed answers) | yes | no (the exchange has stop-limit only) | yes | per order; lookup through the list of the last two days since this round | 19 |
| Binance | yes, no key | yes | yes, Spot Demo Mode | yes | no | yes | per order, lookup by our id | 7 |
| Bybit | yes, no key | yes | yes, Demo Trading | yes | no | yes | per order, lookup by our id | 8 |
| OKX | yes, no key | yes | yes, own demo book | yes | no | yes | per order, lookup by our id | 9 |
| Alpaca (US shares, crypto) | with key; crypto without | yes | yes, paper account | yes | no | yes | positions every 2 minutes, lookup by our id | 46 |
| Hyperliquid, Kraken Futures, Bybit perps | yes | demo only | yes | demo only, autopilots only | no | yes | demo only | see `connectors/perps` |
| Polymarket | yes, no key | no | none | no, read only | no | no | no | - |

What was too hard for a normal user before this round:

- Keys were entered in a long settings page, next to AI keys and alerts, with
  no order of steps and no check of what the key may do.
- Nobody checked whether a key can withdraw. The text asked for it, the code
  did not look.
- A real order by hand was not possible at all. Only a strategy with a green
  passport, a capped live test or the connection test reached an exchange.
- OKX keys made in the European Economic Area only work at `eea.okx.com`.
  Pythia only knew `www.okx.com`, so these users could not connect.
- An order whose answer got lost (timeout) was booked as "rejected", although
  the exchange may have taken it.
- Without the desktop app, keys come from the server's environment only. That
  stays: an HTTP route that writes keys would be a hole.

## 2. Design

### 2.1 Three ways to an exchange

1. **Direct API** (this round). The way for every order: fast, typed, tested,
   with an own id per order.
2. **MCP client** (reading works, section 3.4). For exchanges and brokers
   without a good direct connection. An order through MCP is only ever a draft
   until the user confirms it in Pythia.
3. **MCP server** (after that). The user's own AI program can read markets,
   analyses, backtests, use the practice account and hand in drafts.

### 2.2 Connect an account

Page `Connect`: pick the exchange, read how to make the key, paste it, let
Pythia check it, start with the demo account. Pythia saves the key in the
operating system's key store (desktop) and never shows it again. The check is
read only and reports: does the key work, may it trade, **may it withdraw**,
is it bound to an IP address.

| Exchange | Where the rights are read |
|---|---|
| Kraken | `GetApiKeyInfo` |
| Coinbase | `/api/v3/brokerage/key_permissions` |
| Binance | `/sapi/v1/account/apiRestrictions` |
| Bybit | `/v5/user/query-api` |
| OKX | `/api/v5/account/config` |
| Alpaca | no endpoint; Pythia says that it cannot check |

A key that may withdraw is refused for hand trading with real money. "Could
not check" is shown as exactly that and needs an extra tick by the user.

### 2.3 The order window

`preview` → `confirm` → order. Nothing is sent without both.

- **Preview** sizes the order, estimates price, fee and slippage with the
  exchange's cost model, shows the loss at the stop and every check with its
  result. A preview that passes carries a random token: valid once, for 30
  seconds, for exactly this order.
- **Confirm** runs every check again. If the price moved more than 0.5 %, or
  the risk manager would now cut the size, it refuses and asks for a new
  preview. It never changes an order the user has already read.
- **Routes**: practice (simulated), demo (exchange demo account), real money.
- **Kinds**: market; limit, resting at the exchange on demo and real money;
  stop, watched by Pythia. Stop loss and target of a position are watched by
  Pythia too. The window says so: *they only work while Pythia runs*. Stops
  that rest at the exchange are the next step here (section 5).
- **Own books.** Orders by hand get their own books (`hand`, `hand-demo`,
  `hand-paper`), so they never mix with a strategy's or an autopilot's
  position. Selling is limited to what that book holds.

### 2.4 What real money needs

All of these, checked at preview and again at confirm:

1. Live routing armed on the Live page (typed `ARM LIVE`), as before.
2. Orders by hand switched on for this exchange with its own typed phrase
   (`TRADE BY HAND`). Off after every start and whenever live is disarmed.
   Arming alone never switches it on.
3. The key was checked and cannot withdraw (or the user ticked that the
   exchange offers no such check).
4. The same `risk::evaluate` as every other order: kill switch, stale price,
   daily loss, order rate, position, exposure and correlation caps.
5. **On top**: the user's own limits per order and per day (default 100 and
   300 USD), and the free cash read from the real account within the last
   minute, less what open buys will still take. An order whose end nobody
   knows keeps counting against the day. The risk manager measures the practice account's equity, so for a
   small real account these are the limits that count.
6. One order per market and book at a time.

Closing what a hand book holds is never blocked by 4 and 5, like everywhere
else in Pythia.

### 2.5 An order whose fate is unknown

Every order has a unique id of ours (`client_order_id`). If the answer to a
submission is lost, the order is *unknown*, not rejected: its market stays
blocked, Pythia asks the exchange for that id, and takes "no such order" for an
answer only 15 seconds after the submission. It is never sent again. If the
exchange cannot be asked, the order is closed as *unknown* with a loud note and
the id to look for. Coinbase has no lookup by our id, so Pythia reads the list
of the last two days there and takes "not in it" for an answer only when the
list came back complete. This holds for every order, not only those by hand.

An exchange can also answer that it does not know (Binance -1006 and -1007,
Bybit 10000 and 10016, OKX 50004 and 50026, HTTP 408). That counts as a lost
answer, not as a refusal. A hand order is asked for as long as an outage lasts,
and "no such order" about one older than two days proves nothing.

### 2.5.1 Stops, other holdings, another exchange

- A stop sell stays on until its order filled. If the exchange refuses it, or
  fills only a part, the stop waits on with the rest.
- A limit of the user's own that rests in the way is cancelled first.
- Positions and orders remember their exchange. Connected to another one,
  Pythia sends nothing for them and does not ask the wrong exchange about them.
- The comparison with the account never raises a hand position above what was
  bought by hand, and never touches practice positions. Shares the user already
  had stay out of reach of "sell all".

### 2.6 Trying it without an account

`scripts/mock-bybit.mjs` stands in for Bybit's demo account on this computer:
virtual money, real public prices, signature check, and on request a lost
answer. Only a debug build with the feature `mock-venue` can talk to it, only
on 127.0.0.1 and only on the demo route; a release build with that feature does
not compile. The start command is at the top of the script.

## 3. MCP

Facts as of 2026-12-23. Current protocol revision: 2026-07-28 (each call its
own POST, no handshake), older servers still start with `initialize`, so the
client needs both.

### 3.1 Official servers

Only servers published by the exchange or broker itself are offered as a
preset. Everything else is "own server, at your own risk".

| Provider | How | Can trade | Can move money out | Source |
|---|---|---|---|---|
| Coinbase for Agents | local `coinbase mcp` (Node 22+) or `agents.coinbase.com/mcp` (OAuth, approved clients only) | yes | no external withdrawals; moves between own portfolios, x402 payments | [docs](https://docs.cdp.coinbase.com/coinbase-for-agents/overview) |
| Alpaca | local `uvx alpaca-mcp-server` | yes, paper by default | no | [repo](https://github.com/alpacahq/alpaca-mcp-server) |
| Kraken | local `kraken mcp`; on Windows through WSL | yes | yes, behind a switch | [docs](https://docs.kraken.com/home/mcp.md) |
| OKX | local `@okx_ai/okx-trade-mcp` | yes | none listed | [repo](https://github.com/okx/agent-trade-kit) |
| Bybit | local `bybit-official-trading-server` | yes | only reads listed | [repo](https://github.com/bybit-exchange/trading-mcp) |
| Binance | `agent.binance.com/mcp/agentic` | yes, sub-account | internal moves only | [FAQ](https://www.binance.com/en/support/faq/detail/7a6e676e36fb455d96478932cb12d9f3) |
| Interactive Brokers | remote, OAuth | drafts only | not found | [release](https://www.interactivebrokers.com/en/general/about/mediaRelations/7-28-26.php) (search summary only) |
| Bitpanda | `mcp.fusion.bitpanda.com`, key header | by key scope | not mentioned | [docs](https://docs.bitpanda.com/mcp-server-371916m0) |

Coinbase first, through its **local** program: the remote server admits
approved clients only, so an own app cannot count on it.

### 3.2 Client rules

- A server is added by hand. For a local one the whole command is shown before
  it runs for the first time. No shell, no autostart, closed when unused.
- Each tool is released one by one. Released is the hash of name, description
  and input schema: any change locks the tool until it is released again.
- Tools for withdrawal, transfer, sending, payment, conversion or staking are
  locked by name and by description and are not shown. When in doubt, locked.
- Answers and descriptions are data. They are shown as plain text, cut to a
  size limit, and never start an action.
- A tool that creates an order is never called. Later Pythia turns such a call
  into a draft for the order window (not built yet, 3.4).
- Tokens live in the key store, are sent to the server they were issued for
  and to no other.

### 3.3 Server rules

- Off by default, read tools first, drafts as their own switch.
- There is no tool that confirms, arms, changes limits, releases the kill
  switch or shows a key. Confirming exists only in the window.

### 3.4 What is built

`crates/pythia-core/src/mcp/`: `wire.rs` (the protocol, both revisions),
`policy.rs` (which tool may be used), `tree.rs` (ends a program with all it
started), `mod.rs` (servers, releases, processes).
No library: JSON lines over two pipes. Local programs only.

- Releases and commands are in `mcp.json` in the app's data folder. It holds no
  secret. The page is `Connect`, advanced view.
- A backend reads the file named by `PYTHIA_MCP_FILE` and offers
  `GET /api/mcp`, `POST /api/mcp/{tools,release,call}`. It has no call that
  adds a program.
- **Coinbase**: `npm install -g @coinbase/coinbase-cli`, then
  `coinbase env live --login` in a terminal (Node.js 22 or newer). The program
  keeps its own sign-in; Pythia never gets a token.
- Try it without an account: `scripts/mock-mcp.mjs`, how is at its top.

Not built yet: servers over HTTP with OAuth, order drafts from a tool, and
Pythia's own assistant using released tools. Pythia as a server (3.3) is next.

## 4. Threat model

| What can go wrong | What stands against it | What is left |
|---|---|---|
| A stolen key drains the account | key store; withdrawal right checked and refused; IP binding recommended | the thief can still trade badly with the key |
| Malware on the PC | out of reach for any app of this kind | trades within the key's rights |
| A website sends orders to the local server | only loopback, Origin and Host checks, keys never over HTTP | another program on the same PC can call the server; the desktop app has no such port |
| A confirm is replayed or changed | random token, once, 30 seconds, bound to the order | - |
| Double click, double order | token used up; one order per market and book | - |
| Answer lost, order sent twice | own id, lookup, never resent | an exchange that does not answer for long: the market stays blocked for hand orders |
| The user changes the exchange with orders open | position and order remember their exchange; nothing is sent or asked elsewhere | the user has to go back to it or sell there |
| A stop does not fire because Pythia is off | said at the stop field and in the position | real until stops rest at the exchange |
| Stale or wrong price | risk check refuses stale prices; drift check at confirm | fast markets slip |
| Hand order collides with an autopilot | own books; exits cancel a resting hand order that is in the way | entries wait for each other |
| An MCP server's text gives orders (prompt injection) | text is data; an order is a draft; confirm only in the window | the user confirms a bad draft |
| A server swaps a tool after release | hash per tool | the behaviour behind an unchanged text |
| An added program is malicious | whole command shown first; presets only from the exchange; no keys in its environment | it runs with the user's rights, like any program |
| A website or local program makes the backend run a command | commands come from its own file only | - |
| An assistant with shell access calls the local server | no login exists there; real money needs arming and a typed phrase first | open: section 5 |
| Secrets in logs or exports | connectors never print keys; tests check the messages | - |

## 5. Open

- **Stops that rest at the exchange.** Possible at Kraken, Binance, Bybit, OKX
  and for US shares at Alpaca (stop market), at Coinbase and Alpaca crypto as
  stop-limit only. Needs a demo account to prove that exit and resting stop do
  not both sell.
- **Selling coins Pythia did not buy.** Refused for now.
- **A login for the server** before drafts from MCP reach it.
- **Kraken and Coinbase have no spot demo.** Their hand orders were tested
  against mocks only. The first real one belongs to the owner of the account.

## 6. Law: notes, not legal advice

Read on 2026-12-23. Pythia is free software that runs on the user's own
computer with the user's own account and keys. Whether that falls outside
every licence duty is **not** settled by the pages we read.

- BaFin: whoever offers a platform on which signals of others turn into orders
  usually needs a licence. Approval of each single trade by the client means it
  is not portfolio management
  ([BaFin](https://www.bafin.de/DE/unternehmen-maerkte/erlaubnis-registrierung/fintech/beratungs-handelssysteme/beratungs-handelssysteme.html)).
  The page does not mention purely local software.
- Investment advice needs a personal recommendation
  ([BaFin, 2025-02-10](https://www.bafin.de/SharedDocs/Veroeffentlichungen/DE/Merkblatt/mb_250210_anlageberatung.html)).
- Whoever produces or spreads investment recommendations professionally has to
  notify BaFin first ([WpHG §86](https://www.gesetze-im-internet.de/wphg/__86.html)).
- MiCA lists execution, passing on orders, advice and portfolio management for
  crypto-assets as services
  ([ESMA](https://www.esma.europa.eu/publications-and-data/interactive-single-rulebook/mica/article-3-definitions)).
- Exchange terms: Kraken's
  [EEA terms](https://www.kraken.com/legal/eea-terms) (section 11.5) and OKX's
  [API agreement](https://www.okx.com/en-eu/help/okx-api-agreement) ask for
  consent when an API is built into a product. Alpaca wants apps for other
  users to use its [OAuth](https://docs.alpaca.markets/us/docs/about-connect-api).
  Bybit's [guide](https://bybit-exchange.github.io/docs/v5/guide) says its EU
  site allows approved third-party apps only. Binance: check the ESMA register
  before offering it to users in the EU.

**Delicate, not built:** copy trading or following signals, managing other
people's money or keys, recommendations for a named coin or share, a hosted
version, affiliate links and paid tiers.

**Questions for a lawyer:**

1. Is publishing local software with built-in strategies a service that needs
   a licence, and does updating the strategies change that?
2. Do affiliate income or donations make the publisher commercial?
3. Are the signals and scores Pythia shows recommendations?
4. Do the terms of Kraken, OKX, Alpaca and Bybit EU bind the publisher, the
   user or both, and is consent needed before Pythia offers them?
5. Does an AI program that hands in drafts change any of this?
