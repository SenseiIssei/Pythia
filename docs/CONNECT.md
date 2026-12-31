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
| Kraken | yes, no key | yes | none for spot | yes | yes, sells at the market | yes | per order; lookup after a timeout since this round | 12 |
| Coinbase Advanced | yes, no key | yes | none (its sandbox returns fixed answers) | yes | yes, with a limit 5 % below | yes | per order; lookup through the list of the last two days since this round | 21 |
| Binance | yes, no key | yes | yes, Spot Demo Mode | yes | yes, sells at the market | yes | per order, lookup by our id | 8 |
| Bybit | yes, no key | yes | yes, Demo Trading | yes | yes, sells at the market | yes | per order, lookup by our id | 9 |
| OKX | yes, no key | yes | yes, own demo book | yes | yes, sells at the market | yes | per order, lookup by our id | 11 |
| Bitvavo | through the others; its own prices only for checks | yes | none (section 2.7) | yes, in euros; dollars only for about ten coins, as USDC | yes, sells at the market | yes | per order, lookup by our id | 8 |
| Alpaca (US shares, crypto) | with key; crypto without | yes | yes, paper account | yes | shares: at the market, regular hours only; crypto: with a limit 5 % below | yes | positions every 2 minutes, lookup by our id | 46 |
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
  Chartaurus only knew `www.okx.com`, so these users could not connect.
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
   until the user confirms it in Chartaurus.
3. **MCP server** (after that). The user's own AI program can read markets,
   analyses, backtests, use the practice account and hand in drafts.

### 2.2 Connect an account

Page `Connect`: pick the exchange, read how to make the key, paste it, let
Chartaurus check it, start with the demo account. Chartaurus saves the key in the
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
| Alpaca | no endpoint; Chartaurus says that it cannot check |

A key that may withdraw is refused for hand trading with real money. "Could
not check" is shown as exactly that and needs an extra tick by the user.

### 2.2.1 Money in and out

The Connect page lists for each account how money gets in and out, the fee, the time and
what goes wrong most often ([`src/funding.ts`](../src/funding.ts)). It is information only:
Chartaurus moves no money, holds no payment data and needs no key with the right to
withdraw. Every row links to the page of the exchange it was read from, with the day it
was read. What those pages did not confirm is no row; it is named as something that may
be offered. For Bybit's European site no fee could be confirmed, so none is shown.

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
  stop. On demo and real money the highest stop below a position rests at the
  exchange (2.5.1). Targets, stop buys, lower stops and all of practice money
  are watched by Chartaurus, and the window says which.
- **Own books.** Orders by hand get their own books (`hand`, `hand-demo`,
  `hand-paper`), so they never mix with a strategy's or an autopilot's
  position. Selling is limited to what that book holds.

### 2.3.1 Paying in euros

Coins can be bought and sold in euros, at the exchange's own euro pair
(`BTC/EUR`), so euros in an account do not have to be changed into dollars
first. The window asks for "Dollars" or "Euros"; everything typed and shown is
in that money.

- **The engine keeps counting in dollars**: books, risk limits, P&L, the
  user's own limits. What the user types and the exchange sees (amount, limit,
  stop, target, average price paid) stays in euros and is never converted
  back and forth. A fill is booked at the rate of that moment, and one order
  keeps one rate from its first fill to its last.
- **Three more books** (`hand-eur`, `hand-demo-eur`, `hand-paper-eur`). The
  same coin bought with dollars and with euros is two positions with two
  stops, and each is sold for the money it was bought with.
- **The rate** is Kraken's public EUR/USD price. It is read for each check of
  an order in euros, once a minute while something in euros is open, and every
  five minutes while the order window is set to euros. A buy needs one that is at most 10 minutes old. A sale works with
  the last known one.
- **The pair itself is asked for too**, at demo and real accounts: a buy is
  refused if the exchange has no such pair, if its price cannot be read, or if
  it is more than 2 % away from the dollar price. The preview counts with the
  worse of the two prices, since euro pairs are often thinner.
- **Free money** is counted per currency. If only the other one would be
  enough, the refusal says so. Chartaurus never changes money itself.
- **What Chartaurus watches itself** (targets, a stop the exchange refused) goes by
  the euro pair's own price, read every five seconds near a level and once a
  minute far away. If it cannot be read, the converted dollar price stands in.
  Chartaurus only steps in for a stop that rests at the exchange when the pair
  itself is 0.3 % through it, never on a converted price. Practice money goes by
  the converted price.
- **A stop must be below what the pair pays**, not only below the converted
  price.
- **The risk manager adds both currencies up**, so euros open no second budget.
  A resting order in one currency stays when the other one trades.
- **Kraken's lot and price steps** of its 35 euro pairs were read from
  `AssetPairs` on 2026-12-23. The other exchanges are asked per pair.
- **Not in euros**: shares and Alpaca, strategies, autopilots, perps, and
  drafts from an AI program.
- **Tax record**: a trade in euros is kept in euros, with its rate beside it.

### 2.4 What real money needs

All of these, checked at preview and again at confirm:

1. Live routing armed for this exchange, on the real endpoint.
2. Orders by hand switched on for this exchange with its own typed phrase
   (`TRADE BY HAND`). Off after every start and whenever live is disarmed.
   Arming alone never switches it on.

   The app does 1 and 2 in one window (`src/realTrading.ts`): it arms this
   exchange in addition to what is armed, then switches orders by hand on, and
   goes back to the state before if the second step fails. The window names
   strategies and autopilots that were set to real money there, because they
   start with it. The engine still knows two locks.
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
else in Chartaurus.

### 2.5 An order whose fate is unknown

Every order has a unique id of ours (`client_order_id`). If the answer to a
submission is lost, the order is *unknown*, not rejected: its market stays
blocked, Chartaurus asks the exchange for that id, and takes "no such order" for an
answer only 15 seconds after the submission. It is never sent again. If the
exchange cannot be asked, the order is closed as *unknown* with a loud note and
the id to look for. Coinbase has no lookup by our id, so Chartaurus reads the list
of the last two days there and takes "not in it" for an answer only when the
list came back complete. This holds for every order, not only those by hand.

An exchange can also answer that it does not know (Binance -1006 and -1007,
Bybit 10000 and 10016, OKX 50004 and 50026, HTTP 408). That counts as a lost
answer, not as a refusal. A hand order is asked for as long as an outage lasts,
and "no such order" about one older than two days proves nothing.

### 2.5.1 Stops at the exchange

A stop that only Chartaurus watches does nothing while the computer is off. So for
positions bought by hand, in a demo account or for real, the highest stop (the
stop-loss or a waiting stop sell) is sent to the exchange as soon as the buy
has filled. A switch on the Orders page keeps stops in Chartaurus instead. The code
is `engine/stops.rs`.

The danger is selling twice: once by the stop, once by Chartaurus. The rules
against it:

1. **One order per market and book.** The stop is that one order, also when the
   target is in it (below). Everything
   else that wants to sell or buy there (an order of the user's, the target, a
   moved stop) first has it cancelled and goes out only when the exchange said
   it is gone and what it sold until then is booked. A confirmed order waits at
   most 30 seconds for that, then it is dropped and says so.
2. **Chartaurus does not act on the same price.** Only if the price has been
   through the stop for ten seconds and the exchange has not sold does Chartaurus
   take the stop back and sell at the market. The same for a target that rests
   there, once the price is 0.1 % past it.
3. **Unknown is not gone.** A stop the exchange says nothing about is kept, and
   nothing is sold over it. If its fate will never be known, stop and target are
   removed with a loud note and the user decides.

| What can go wrong | What happens |
|---|---|
| The exchange refuses the stop | Chartaurus watches it, says why, tries again after 1, 5, 15 and then every 60 minutes. The refusal does not pause sales in that market |
| The answer to the stop is lost | looked up by our id, never sent again |
| It sells while it is being cancelled | what sold is booked, only the rest is sold |
| It ends at the exchange by itself (90 days at Alpaca, end of the day for a part of a share) | said in the journal, Chartaurus watches and puts up a new one |
| Live trading is disarmed, or Chartaurus is connected to another exchange | the stop stays and works. A changed stop waits, the old one is better than none |
| The share market is closed | the stop stays; Alpaca's stops only go off in regular hours |
| The user sells on the Positions page ("Flatten") | same order: the stop comes back, then it is sold. If nothing can be sold there right now, the stop stays |
| Another book trades the same coin or share | the stop stays; only a buy at Alpaca moves it aside, see below. A buy waits while the price is within 0.5 % of a target that rests |
| Kill switch | the stop stays, it only sells |
| The computer crashes | the state is saved right after an order by hand goes out, fills or ends, so Chartaurus knows position and stop again |
| Chartaurus is closed before the buy has filled | no stop is there yet. The window says to keep Chartaurus running until then |
| The price falls through the 5 % limit (Coinbase, Alpaca crypto) | after ten seconds Chartaurus sells at the market, if it runs |

**The target.** Where the exchange itself keeps a stop and a target for the same
coins, both go there as one order (OCO, "one cancels the other"). To the engine
it is still one order with one id, so every rule above holds for it, the lost
answer included. What the two legs sold is added up in `connectors::pair_view`,
and the pair counts as over only when both legs are.

| Exchange | What is sent | A part sold at the target |
|---|---|---|
| Kraken | [`AddGroup`](https://docs.kraken.com/api-reference/trading/add-group) `oco`, `stop-loss` and `take-profit`, both at the market. New since 2026-12-17 | the stop shrinks by it |
| Binance | [`orderList/oco`](https://developers.binance.com/docs/binance-spot-api-docs/rest-api/trading-endpoints), `STOP_LOSS` and `TAKE_PROFIT`, both at the market | the stop is gone; at the market this lasts moments |
| OKX | [`oco` algo order](https://www.okx.com/docs-v5/en/#order-book-trading-algo-trading-post-place-algo-order), both at the market | the same |
| Coinbase | [`trigger_bracket_gtc`](https://docs.cdp.coinbase.com/api-reference/advanced-trade-api/rest-api/orders/create-order): the target is a limit, the stop sells down to 5 % below | the stop is off for the rest |
| Alpaca, whole shares | [`oco`](https://docs.alpaca.markets/docs/orders-at-alpaca): the target is a limit, the stop sells at the market | the stop shrinks by it |
| Alpaca coins and parts of a share, Bybit, Bitvavo | not offered over the API: the stop goes there alone | Chartaurus watches the target |

- Once a part was sold and ten seconds passed, Chartaurus takes the pair back and
  places a new one for the rest. While Chartaurus is closed nobody does that.
- If the exchange refuses the pair, the stop goes there alone at once, and the
  page says why. The user's next change of stop or target tries both again.
- Alpaca says that in a very fast market both legs could fill before one is
  cancelled. What was sold is booked either way.

**Several targets** (`engine/parts.rs`). Up to three, each with a price and a share.
What the exchanges document for coins and shares one holds, read on 2026-12-29:

| Exchange | Several targets for one stop | Several stop and target pairs side by side |
|---|---|---|
| Kraken, OKX | not offered or not found | their pages do not say |
| Binance | not offered | five triggers per pair at most (`MAX_NUM_ALGO_ORDERS`), three pairs need six |
| Coinbase | not offered | described for derivatives only |
| Alpaca | not offered | its page does not say; sales are held against what is free |
| Bybit, Bitvavo | not offered | they keep no pair over the API at all |

So rule 1 stays as it is: one stop there for everything held, and Chartaurus sells
the parts. Stop back, confirmed and booked; part sold and booked; new stop for
the rest. Each step wakes the next, so the position is without a stop there for
two rounds with the exchange. The last target, once it sells all that is left, is
an ordinary one and goes there with the stop.

| What can go wrong | What happens |
|---|---|
| The part is refused or only half of it sells | what sold is booked, the stop goes back for the rest at once, the next try after 1, 5, 15 and then every 60 minutes |
| The answer to the part is lost | looked up by our id, never sent again. Never found: stop and targets are removed with a loud note |
| The price falls through the stop while a part is out | nothing goes out beside it; once it has ended, the rest is sold |
| The stop sells some while it is taken back | booked; the part is its share of what is left |
| Chartaurus restarts in between | targets still open and orders on their way are saved; none is sold twice |
| The user sells or buys some | a share is always one of what is held now |
| A part has become too small since | it stays with the rest, and the journal says so |

The smallest order and its step are read from the exchange for the preview
(`MarketConnector::size_rules`, once a day per pair). Not read is a refusal, not a guess.

What each exchange offers for a stop alone, read on 2026-12-23:

- Kraken [`stop-loss`](https://docs.kraken.com/api/docs/rest-api/add-order),
  Binance [`STOP_LOSS`](https://developers.binance.com/docs/binance-spot-api-docs/rest-api/trading-endpoints),
  Bybit [spot TP/SL order](https://bybit-exchange.github.io/docs/v5/order/create-order),
  OKX [conditional algo order](https://www.okx.com/docs-v5/en/#order-book-trading-algo-trading-post-place-algo-order):
  sell at the market once the price is there.
- Bitvavo [`stopLoss`](https://docs.bitvavo.com/docs/rest-api/create-order/):
  the same, once a trade at that price happened. The order keeps its id.
- Coinbase has [stop-limit only](https://docs.cdp.coinbase.com/api-reference/advanced-trade-api/rest-api/orders/create-order),
  Alpaca the same [for crypto](https://docs.alpaca.markets/docs/orders-at-alpaca).
- Alpaca refuses every buy of a share while a stop sell of it rests. If an
  autopilot wants to buy there, the stop makes way for some seconds.
- Not said by the documents, so to be tried in a demo account: whether a Bybit
  stop keeps its id once it goes off, and which code OKX answers for a stop it
  never got. In both cases Chartaurus ends up at "unknown" and sells nothing twice.
- OKX does not hold the coins for a stop. If the user sells them there by hand,
  the stop fails when it goes off, and Chartaurus says so.

Prices and amounts at Binance, Bybit, OKX and Bitvavo are now put on the exchange's own
steps, read once a day from the public instrument list. Before, a sale after a
fee taken in coins could be refused for too many decimals.

### 2.5.2 Other stops, other holdings, another exchange

- A stop sell stays on until its order filled. If the exchange refuses it, or
  fills only a part, the stop waits on with the rest.
- A limit of the user's own that rests in the way is cancelled first.
- Positions and orders remember their exchange. Connected to another one,
  Chartaurus sends nothing for them and does not ask the wrong exchange about them.
- The comparison with the account never raises a hand position above what was
  bought by hand, and never touches practice positions. Shares the user already
  had stay out of reach of "sell all".

### 2.6 Trying it without an account

`scripts/mock-bybit.mjs` stands in for Bybit's demo account on this computer:
virtual money, real public prices, stops, signature check, and on request a lost
answer or a price of your choice. Only a debug build with the feature `mock-venue` can talk to it, only
on 127.0.0.1 and only on the demo route; a release build with that feature does
not compile. The start command is at the top of the script.

`scripts/mock-bitvavo.mjs` does the same for Bitvavo. That one stands in for the
live route, because Bitvavo has no other: in a build with the feature, once
`PYTHIA_MOCK_BITVAVO` is set, every Bitvavo request goes to this computer and
none to Bitvavo. A wrong address leads nowhere. A build without the feature
does not know the variable.

### 2.7 Bitvavo

Read on 2026-12-23 at [docs.bitvavo.com](https://docs.bitvavo.com/docs/get-started/)
and from its public market list.

- **Euros.** 421 of its 432 pairs are in euros, 11 in USDC, none in dollars.
  Orders by hand in euros fit as they are. An order in dollars goes to the USDC
  pair; for a coin without one, or with one more than 2 % off the usual price, the
  order window says "pay in euros". Autopilots
  trade in dollars, so there they reach those few coins only.
- **No demo account.** The first real order there is the first test. It belongs
  to the owner of the account and should be very small.
- **The key's rights cannot be read.** The order window asks the user to look
  and to tick that they did, as at Alpaca. Withdrawals over the API need no second code,
  so that right must stay off.
- **Our id** must be a UUID there. It is made from Chartaurus's own id, so the same
  order always has the same one. Bitvavo only keeps it unique among open orders:
  that an order is never sent twice rests on Chartaurus looking it up.
- **The fee comes later than the fill.** A fill counts once it is settled, at
  most a minute later. If Bitvavo has named no fee by then, the fill is booked
  without one and the log says so.
- **Own orders that would meet**: a new buy gives way, a new sale cancels the
  older order. A stop keeps the default, which shrinks both: the documents do
  not say how old a stop counts once it goes off.
- **To be looked at with the first real order:** whether a finished order is
  still found by our id. The documents say so; the lookup after a lost answer
  rests on it.
- `operatorId` is required and always 1.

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

Coinbase first, through its **local** program: its documents say the remote
server admits approved clients only, so an own app cannot count on it. What its
sign-in service publishes (24.12.2026) would fit 3.6. Whether it lets Chartaurus in
has to be tried by someone with an account.

### 3.2 Client rules

- A server is added by hand. For a local one the whole command is shown before
  it runs for the first time. No shell, no autostart, closed when unused.
- Each tool is released one by one. Released is the hash of name, description
  and input schema: any change locks the tool until it is released again.
- Tools for withdrawal, transfer, sending, payment, conversion or staking are
  locked by name and by description and are not shown. When in doubt, locked.
- Answers and descriptions are data. They are shown as plain text, cut to a
  size limit, and never start an action.
- A tool that creates an order is never called. Chartaurus's own assistant can
  only draft with Chartaurus's own tool (3.7).
- Tokens live in the key store, are sent to the server they were issued for
  and to no other.

### 3.3 Server rules

- Off by default, read tools first, drafts as their own switch.
- There is no tool that confirms, arms, changes limits, releases the kill
  switch or shows a key. Confirming exists only in the window.

### 3.4 What is built

`crates/pythia-core/src/mcp/`: `wire.rs` (the protocol, both revisions),
`policy.rs` (which tool may be used and which right may be asked for),
`tree.rs` (ends a program with all it started), `http.rs` and `oauth.rs`
(servers on the web, 3.6), `mod.rs` (servers, releases, processes).
No MCP library: JSON lines over two pipes, or one POST per message.

- Releases and commands are in `mcp.json` in the app's data folder. It holds no
  secret. The page is `Connect`, advanced view.
- A backend reads the file named by `PYTHIA_MCP_FILE` and offers
  `GET /api/mcp`, `POST /api/mcp/{tools,release,call}`. It has no call that
  adds a program.
- **Coinbase**: `npm install -g @coinbase/coinbase-cli`, then
  `coinbase env live --login` in a terminal (Node.js 22 or newer). The program
  keeps its own sign-in; Chartaurus never gets a token.
- Try it without an account: `scripts/mock-mcp.mjs`, and for a server on the
  web with a sign-in `scripts/mock-mcp-web.mjs`. How is at the top of each.

### 3.5 Chartaurus as a server

An AI program starts Chartaurus's own program with the argument `mcp`
(`chartaurus.exe mcp`, on a backend `pythia-server mcp`). That second process has
no window, no engine and no key. It speaks MCP on its pipes and carries each
call to the running Chartaurus, which decides:

    AI program  --pipes-->  chartaurus mcp  --local channel-->  running Chartaurus

- `serve.rs`: the protocol, revision 2026-07-28 and the handshake of
  2025-11-25 and 2025-06-18, and the tool list. No library.
- `channel.rs`: a named pipe on Windows, a socket in `~/.pythia` (only for this
  user) elsewhere. No network port. It exists only while the switch is on.
- `desk.rs` and `engine/assistant.rs`: the switches and what each tool gives.
  One question per connection, 120 calls and 6 tests a minute, one test at a
  time.

Measured on Windows (31.12.2026, release build): the second process starts in
12 ms and holds 2 MB. A read takes under 1 ms, daily candles about 40 ms
because Kraken is asked. A list of 30 markets is about 1,600 characters long,
the list of strategies 1,100, 100 candles 6,000. Before this version it was
3,400, 3,700 and 6,700.

| Tool | Gives |
|---|---|
| `markets` | prices and the change over 24 hours; whether a price is real or simulated. `sort` puts the biggest rise or fall first |
| `analysis` | indicators of up to ten markets in one call |
| `candles` | the candles Chartaurus works with, or with `every: day` daily ones of about two years, read from Kraken when asked for (crypto only, 30 a minute) |
| `account` | practice and demo positions and autopilots. Real ones never; once real money moved in this Chartaurus the totals are left out too, because all books share one pot |
| `strategies` | how many validation gates are passed; with `strategy` also the settings and markets of that one |
| `backtest`, `compare_settings` | two years of daily candles with costs, next to holding; the whole grid with a hold-out. Each answer says how many configurations were tried so far. Crypto only |
| `draft_order` | puts a draft on the Orders page. Own switch |

A draft names no account. It waits in memory for 30 minutes, at most five at a
time, reserves nothing and is gone after a restart. Opening it fills the order
window with practice money selected; preview, limits and confirmation are the
ones of every order by hand. The AI program is not told what became of it.

The switches are on the `Connect` page, advanced view, in the desktop app. A
backend reads `{"assistant": {"read": true}}` from the file `PYTHIA_MCP_FILE`
names and never takes drafts: it has no login, so a program that can hand in a
draft there could also confirm it (section 5).

### 3.6 Servers on the web

Rules of revision 2026-07-28 for
[HTTP](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/streamable-http)
and [signing in](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization),
with the handshake and sessions of older servers. The two-way transport of
2024-11-05 is not spoken.

**The address.** Typed by the user, shown whole and in its real letters, and
allowed once before anything is sent. Only `https`, or this computer. Nothing in it may
look like a key. No redirect is followed.

**Signing in**, desktop app only:

1. The server says it wants a sign-in and where it describes itself. Chartaurus
   reads that only at the server's own address.
2. The page shows where the browser will go and which rights Chartaurus asks for.
   It asks only for rights whose name says that they read, whatever the server
   suggests: Coinbase's server suggests creating orders and transfers too. A
   server that names rights, but none of these, gets no sign-in. One that names none at all
   gets it, and the page says that the rights are unknown.
   Other places that take part (the service that hands out the token) are shown
   too. If they belong to another site than the page, Chartaurus goes on only when the
   service promises to name itself in its answer: otherwise a bad server could show the
   page of an honest exchange and collect the token.
3. The user signs in in their own browser. The answer comes back to a door on
   127.0.0.1 that is open for this one sign-in, five minutes at most, and takes only the
   answer that knows its secret number. If it names a service, that has to be
   the right one; a service that promised to name itself has to. PKCE (S256) is a
   must.
4. The token goes to the key store, for exactly this address. It is in no file,
   log or answer to the page. It is renewed before it ends; if the service
   refuses, Chartaurus shows itself as signed out.

"Sign out" and "Remove" delete it and ask the service to forget it. If the
service gave more rights than asked for, the page says so.

**Being known there.** Chartaurus registers itself for each sign-in (dynamic client
registration) or takes a client id the user got there. The newer way, a public
document that describes the program, is not built: it needs an address on the
web that belongs to Chartaurus. The old one is allowed at least until July 2027.

Measured on Windows (24.12.2026, debug build, stand-in without a sign-in and
without encryption): a backend holds 17 to 19 MB with or without such a
session, and a call takes 3 to 4 ms. Nothing is asked in the background, and the connection
is closed when it is idle.

**A backend** may name such a server in its file (`"url"` instead of
`"command"`), but only one that needs no sign-in: it has no login of its own,
and whoever reaches it could read the account.

Not supported: servers that take an API key in a header instead (Bitpanda's
documents name one).

### 3.7 Chartaurus's own assistant

"Ask Chartaurus" on the AI Signals page, desktop app only: a model of the user's
choice, with the user's key, answers a question and may look things up first.
The code is `mcp/own.rs`, the two dialects of the providers are in
`llm_talk.rs`.

- **Its tools** are those of 3.5 and, if the user picks one, the released tools
  of one server of 3.2. They run through the same two gates as before
  (`Desk`, `McpHub::call`), so a changed tool is locked for it too. A name that is not on
  the list does nothing.
- **At most a draft.** The draft tool is only on the list if the user allows it
  with the question, and for this one only. A draft is text on the Orders page, as
  in 3.5. No other tool changes anything.
- **One server per conversation.** With another server it starts over and
  remembers nothing. So nothing one exchange said can be carried to another in the
  words of a lookup. The practice account can.
- **Limits per question:** 8 answers of the model, 16 lookups, 20,000
  characters of each result, 200,000 in all, five minutes (twenty for a model at
  home). It remembers six
  questions, in memory only, and nothing is written to a file.
- **What it costs** stands under each answer where the AI budget counts it, and
  the budget can refuse: so far only for Anthropic. For other providers only the
  limits above hold, and the page says so. A question that is stopped is counted too.
- Every lookup is listed under the answer, with what was asked and what came
  back. The answer is shown as plain text, without links or pictures.

## 4. Threat model

| What can go wrong | What stands against it | What is left |
|---|---|---|
| A stolen key drains the account | key store; withdrawal right checked and refused; IP binding recommended | the thief can still trade badly with the key |
| Malware on the PC | out of reach for any app of this kind | trades within the key's rights |
| A website sends orders to the local server | only loopback, Origin and Host checks, keys never over HTTP | another program on the same PC can call the server; the desktop app has no such port |
| A confirm is replayed or changed | random token, once, 30 seconds, bound to the order | - |
| Double click, double order | token used up; one order per market and book | - |
| Answer lost, order sent twice | own id, lookup, never resent; a refused key counts as no answer | an exchange that does not answer for long: the market stays blocked for hand orders |
| The user changes the exchange with orders open | position and order remember their exchange; nothing is sent or asked elsewhere | the user has to go back to it or sell there |
| A stop does not fire because Chartaurus is off | the highest stop rests at the exchange (2.5.1); every position says where its stop is | targets, lower stops, and a stop the exchange refused |
| Stop at the exchange and Chartaurus both sell | one order per market and book; cancel, wait for the answer, book, then sell; nothing is sold over an unknown one | proven against stand-ins and with random runs, not yet in a demo account |
| Stale or wrong price | risk check refuses stale prices; drift check at confirm | fast markets slip |
| Hand order collides with an autopilot | own books; exits cancel a resting hand order that is in the way | entries wait for each other |
| An MCP server's text gives orders (prompt injection) | text is data; an order is a draft; confirm only in the window | the user confirms a bad draft |
| An AI program that was tricked reads Chartaurus | off by default; no real account, no key, no order in any answer | it sees markets and the practice account, and sends them to its maker |
| It floods the user with drafts, or words one so that it gets confirmed | own switch, five at a time, no doubles; its words are marked as its own; opens with practice money | the user confirms a bad draft |
| Another program uses the channel | only programs of this user (and administrators) reach it; it can do what an AI program can and no more | malware of the same user reads the practice account |
| Another user takes the name of the channel first | Chartaurus refuses to share it and says so; on Windows `chartaurus mcp` only talks to a process of the same program file and user | nobody can connect until that ends |
| A server swaps a tool after release | hash per tool | the behaviour behind an unchanged text |
| A server on the web sends the sign-in to a trap | the place is shown before the browser opens; only secure addresses, never one in the user's own network, not even behind a public name; page and token service have to belong together or name themselves | the user signs in at a bad server they added themselves |
| A stolen sign-in | only rights that read are asked for; key store; sent to one address only; no redirects | the thief reads the account until the user signs out |
| Another program on this PC answers the open door | secret number, PKCE, one answer | - |
| An added program is malicious | whole command shown first; presets only from the exchange; no keys in its environment | it runs with the user's rights, like any program |
| A website or local program makes the backend run a command | commands come from its own file only | - |
| An assistant with shell access calls the local server | no login exists there; real money needs arming and a typed phrase first | open: section 5 |
| A tool's answer talks the own assistant into something | no tool of its sends anything; drafts only if allowed with the question; one server per conversation; every lookup is listed | a wrong answer, a bad draft the user has to refuse, or words of the practice account in a lookup at the picked server |
| Secrets in logs or exports | connectors never print keys; tests check the messages | - |

## 5. Open

- **Stops in a real demo account.** The stops of 2.5.1 were tested against
  stand-ins only. Bybit does not say whether its demo takes them. Someone with
  demo keys has to try each exchange once: set a stop, look for it there, move
  it, sell with it on, let it go off.
- **Stop and target together** (2.5.1) were tested against stand-ins and the
  published examples only. Kraken's way is days old. To be tried: a pair in the
  demo accounts of Binance, OKX and Alpaca; at Kraken and Coinbase, which have
  none, by the owner of the account with a small amount.
- **Several targets** were tested against stand-ins only. Whether an exchange takes
  several pairs side by side, so that every target works without Chartaurus, has
  to be tried in a demo account.
- **Euros at the exchanges**: tested against a stand-in and recorded answers.
  Whether the demo accounts have euros and euro pairs has to be tried.
- **Selling coins Chartaurus did not buy.** Refused for now.
- **A login for the server** before it takes drafts from an AI program.
- **Kraken, Coinbase and Bitvavo have no spot demo.** Their hand orders were tested
  against mocks only. The first real one belongs to the owner of the account.

## 6. Law: notes, not legal advice

Read on 2026-12-23. Chartaurus is free software that runs on the user's own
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
  before offering it to users in the EU. Bitvavo has a MiCA licence from the
  Dutch AFM ([Bitvavo, 2025](https://bitvavo.com/en/blog/bitvavo-obtains-mica-licence));
  what its terms say about third-party apps was not read yet.

- **Trading 212 is left out for that reason.** Its API terms (section 6.3, read on
  2026-12-31) forbid programs for other users and automated trading without its
  written consent.

**Delicate, not built:** copy trading or following signals, managing other
people's money or keys, recommendations for a named coin or share, a hosted
version, affiliate links and paid tiers.

**Questions for a lawyer:**

1. Is publishing local software with built-in strategies a service that needs
   a licence, and does updating the strategies change that?
2. Do affiliate income or donations make the publisher commercial?
3. Are the signals and scores Chartaurus shows recommendations?
4. Do the terms of Kraken, OKX, Alpaca, Bitvavo and Bybit EU bind the publisher, the
   user or both, and is consent needed before Chartaurus offers them?
5. Does an AI program that hands in drafts change any of this?
