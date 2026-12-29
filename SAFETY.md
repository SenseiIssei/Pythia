# SAFETY — read this before going live

Chartaurus can place **real orders with real money**. That power is gated for good reason. This document
is the standing disclaimer and the operating rules. If you disagree with any of it, keep the app in
paper mode.

## 1. Not financial advice

Chartaurus is software, not an advisor. Nothing it displays is a recommendation to buy, sell, or bet.
Automated trading and prediction-market betting carry a **real and serious risk of losing all the
money you commit** — quickly, and while you are asleep. Only ever commit money you can afford to
lose entirely.

## 2. Legal / jurisdiction

- **Polymarket is geoblocked for US persons** and its use is restricted in several jurisdictions.
  Automated access must comply with Polymarket's Terms of Service and the laws where you live.
  Circumventing geoblocks (e.g. via VPN) can violate ToS and applicable regulations. **You are
  responsible for confirming that your use is legal where you are.** Chartaurus does not do this for you.
- **Automated equities trading** (Alpaca) is subject to Pattern Day Trader rules, market hours,
  and the broker's API terms. Chartaurus enforces some of these but you remain responsible.
- **Crypto** regulation varies by country; some venues restrict automated or API access.

## 3. How money actually gets committed (the gates)

1. **Real trading is off** in a fresh install and after every restart. No connector can move money without keys.
2. **You** enter API keys into the app; they go to the OS keychain, never into code or logs.
3. You switch real trading on **per venue** with a typed confirmation: `TRADE BY HAND` for orders you place
   yourself (section 3h), `ARM LIVE` on the Live page for strategies and autopilots. Both run a
   read-only credential check first and refuses if a venue does not answer — so a wrong key surfaces
   before an order exists, not after.
4. A strategy still has to be set to **Live** individually before it sends anything.
5. The **risk manager** sits above every live order (kill switch, daily-loss cap, size caps), and the
   venue connector refuses orders that cannot fill (market closed, no buying power, would open a
   short) *before* submitting them.

Nobody but you enters your credentials, funds an account, or decides to trade. The software
places orders under your control, with your keys.

## 3a. Real positions are not simulated positions

A position opened with a real venue fill is tagged **REAL** and behaves differently from a paper one:

- The simulator will **never** close it. If a stop-loss fires while live routing is disarmed, Chartaurus
  refuses to book a fake exit and says so in the journal — because telling you that you are flat
  while real shares sit at a broker is the worst thing this software could do.
- **Disarming does not flatten anything.** New orders stop; existing real positions stay open at the
  venue, unmanaged, until you re-arm or close them there. The Live and Positions pages both say so
  while any real position is open.
- The flag survives restarts, and the daemon reconciles against the venue's own position list on
  boot and every couple of minutes. If the two disagree, **the venue wins** and the correction is
  journaled.

## 3b. Keys, wallets, and the line between them

Chartaurus only ever trades against **revocable, permission-scoped API keys**. Grant them *trade*
permission and **not** withdrawal: then the worst case from a compromised machine is unwanted trades,
not a drained account.

One exchange key looks like an exception and is not: a **Coinbase** API key comes as a key name plus
an EC private key in PEM form. That private key is the API key's secret, not a wallet key. It is
issued by Coinbase, scoped to the permissions you picked, revocable in the CDP portal at any time,
and it signs API requests only; it controls no funds on any blockchain. Create it with **View** and
**Trade** and never **Transfer**, and give it an **IP allowlist**, so a leaked copy can neither move
money off Coinbase nor be used from another machine. It is stored in the OS keychain like every
other exchange secret and never appears in logs or error messages.

It has **no field that accepts a wallet private key or a seed phrase**, and this is deliberate. On-chain
wallets are watched by *public address* only — Chartaurus can read the balance and cannot move it. That
is why Polymarket order routing is not implemented: its CLOB is signed with a Polygon private key
rather than a revocable credential, which is a different risk category and needs its own gates. See
`PROFIT-PLAN.md` §7.3. The app has no such field; the few signing keys that exist live on the lab
server, made there by the owner himself (§3b-1 and §3g).

## 3b-1. The exceptions on the server: wallet keys the owner makes himself

The pump.fun bot cannot trade with an API key: on Solana every trade is signed by a wallet key.
At the owner's explicit request there are two Solana wallets on the server, each with its own key,
confirmation file and kill switch: the pump.fun test wallet below (`docs/PUMPFUN-LIVE.md`) and the
on-chain trader's wallet (`docs/ONCHAIN-STAGE2.md`; hard in code at most 500 USD in all, 100 USD a
trade and 100 USD of loss a day in test mode, lower in alpha mode). Hyperliquid's API wallet is the
third key on the server (§3g). For the pump.fun wallet these lines hold:

- **The owner makes it himself**, interactively on the server, with the lab's wallet tool. It is
  the only code in Chartaurus that makes a key. The app has no field for it; the key never leaves the
  server, is read only by the live executor's signer at runtime, and is never logged, shown or sent
  (the backup is shown once, on the owner's terminal, after he types YES).
- **Money only comes in from the owner.** He funds it by sending SOL to its address from his own
  wallet or exchange. Nothing in Chartaurus withdraws or transfers; before signing, the executor refuses
  any instruction that is not a plain pump.fun buy or sale for the wallet itself. He withdraws by
  importing his backup into his own wallet.
- **It is a small, capped test.** At most 2 SOL in all, 0.5 SOL a day, 0.25 SOL a trade, 0.6 SOL
  open and 5 positions (hard in code; `limits=wallet` in the confirmation only sizes the stake from
  the wallet under them, and no file, app setting or environment variable lifts them), the owner's
  written confirmation, a passed mainnet simulation, a kill switch in the app
  that only the server can undo, and a service he starts by hand. Expect to lose all of it.
- **One faster path, the owner's switch.** With `PYTHIA_PUMPFUN_SENDER` set, our own single
  transaction goes out through Helius Sender's stake-weighted path (`swqos_only=true`, never a
  bundle) and carries one tip of at most 0.0001 SOL to one of Sender's ten published tip accounts.
  The executor refuses any other tip, any other Sender route, and a second tip; when Sender does not
  answer, the plain RPC sends the same transaction.

## 3c. Crypto spot is long-only

Spot exchanges cannot short. A strategy emitting a sell signal on an asset you do not hold is
refused at preflight, not sent and rejected. Equity shorts are off by default for the same reason —
they need a margin account, cannot be fractional at Alpaca, and quietly turn a sell signal into a
wall of broker errors.

## 3d. Demo is virtual money, and kept apart

A strategy set to **Demo** sends orders to a venue's demo environment (Bybit Demo
Trading, Binance Spot Demo Mode, OKX demo, Alpaca paper) with **demo keys** stored
in their own slot. It needs no live arm, still passes the risk manager, and its
fills are marked demo everywhere and never written to the tax record. Live keys
are never used for demo orders and demo keys never for live ones. A good demo
record is better evidence than paper, and still not a promise: some demo books are
not the real market (`docs/DEMO.md`).

## 3e. The Autopilot trades an amount, it never moves one

An Autopilot is given an amount and trades it with its strategies until you stop it or one of its
stop rules fires (max loss, take profit, trailing floor, end time). It is an order-placing feature
and nothing more:

- **The money is already at the venue.** The amount lives in an exchange or broker account that
  **you** funded. The app and the engine have no deposit, withdrawal or transfer function, and a test
  checks that none appears. The one movement of money in Chartaurus runs on the server and never leaves
  the owner's accounts: the HLP job moves USDC between his Hyperliquid account and Hyperliquid's HLP
  vault (§3g). Your Exodus wallet (or any other wallet) stays a **watched treasury**: Chartaurus
  reads its balance by public address and cannot move a coin out of it. Moving money from the wallet
  to an exchange is something you do yourself, deliberately, outside Chartaurus.
- **Live is gated harder than anything else.** A live autopilot starts only when live routing is
  armed for its venue, every strategy in it has a green Strategy Passport, it has a max-loss rule,
  you typed the confirmation, and its amount fits in the free cash the venue reports (minus what
  other live autopilots there already committed). It never arms anything itself. The one exception
  to the passport is the capped live test below (§3f).
- **It stops safely.** A paused autopilot opens nothing new, but its stop rules still apply. On a
  stop it closes its positions (unless you said not to) and pauses its strategies. If live routing
  is disarmed while it runs, or after a restart, it pauses and says why; real positions it could not
  close stay with it and are closed as soon as routing is back. Its peak and floor are saved, so a
  restart can never reset a stop rule.
- **Demo** mode trades the venue's demo account with demo keys, exactly as a strategy set to Demo
  does (§3d): virtual money through the real API, never in the tax record.

## 3f. Capped live test

A capped live test lets you trade a small amount of real money with a strategy you name (for
example the best lab book) before it has a green Strategy Passport. It is the only way real money
reaches a strategy without one, and it is narrow on purpose:

- **It drops one gate, the passport.** Everything else about live stays: your typed confirmation,
  live routing armed on the Live page, the venue enabled for live, a max-loss rule, the free cash
  read from the venue, the kill switch, reconciliation, the order lifecycle and the maker settings.
  The daily loss breakers of the risk limits still run on its orders, but they measure the paper
  account's equity, not the test's, so they do not protect it: what bounds its loss is its own
  max-loss rule (its floor) and its cap.
- **It always ends in cash.** When a stop rule or its floor stops it, it closes every position it
  holds at the venue, whatever "sell everything when it stops" says: the setting is forced on at
  the start and an edit cannot turn it off, so no real coin is left without anything managing it.
  Only the Stop button lets you choose to keep what it holds.
- **It never holds more than its money.** On a live route the lab's weights are scaled to add up to
  at most 100 %, and every buy is cut so the autopilot's holdings (with its orders still at the
  venue) never exceed its own equity; a buy with no room left is refused and journaled.
- **A sale that empties a holding always goes out.** A coin the lab drops is sold whatever its
  size, down to the smallest order the exchange itself takes (on Kraken the pair's minimum volume);
  a trim too small to send that would leave too little to trade sells the whole holding. A holding
  under the exchange's own minimum cannot be sold at all: it is named once as stuck dust and never
  retried.
- **It is capped.** At most `PYTHIA_LIVE_TEST_MAX_USD` dollars (default 120). The code never allows
  more than 300, whatever the variable says. Its max-loss rule must allow at most 25 % of the
  amount, in % or in dollars. Only one live test runs at a time, and a change to it keeps the same
  caps.
- **You name the strategy.** Chartaurus never picks one for a test, a test is never a portfolio, and an
  experimental lab book (one that failed the lab's deflation test) stays refused for real money,
  test or not. A book the lab marks as an experiment while it runs pauses the live autopilot (a
  test or not) with the reason on its card and in an alert; it cannot be resumed.
- **It says so everywhere.** You confirm it with its own phrase, `START LIVE TEST`. The journal,
  the autopilot's last action, the alerts and every view of it in the app say LIVE TEST or TEST.
- **It is not evidence.** Its trades never count toward a strategy's passport (the live trade
  count), and the readiness check never judges it. A good test result does not make a strategy
  ready; only the passport and the readiness rule do.
- **It is unproven.** Expect to lose the whole amount.

After a restart a live test comes back paused, like every live autopilot, until you arm live again.
Its strategy stays set to live for it. If you change one of the strategy's parameters, the strategy
goes back to paper and the test pauses; stop it and start a new one.

## 3g. Server books with real money: Hyperliquid and Coinbase

Some lab books trade real money from the lab server, outside the app. The app cannot see, arm or
stop them; they post their cards to Telegram and Discord. Each needs the owner's own files on the
server: an env file, a key file and a written confirmation with a date. Without them a run sends
nothing.

- **Hyperliquid pilot** (`lab.paper.hl_live`, the jobs `hl-live-send` daily and `hl-live-watch`
  hourly). It follows its paper book on the owner's Hyperliquid account and signs with an **API
  wallet** he made on Hyperliquid: it can place and cancel orders and cannot withdraw. It sends only
  while every gate holds: the account at most 250 USD, held and target positions at most twice the
  account, the account above 20 % below its value at the first armed send (once below, stopped for
  good until the owner clears it), a capital allocation above zero, no `GO_FLAT`, the account in
  Manual mode, and a paper book from today. A UTC day's loss of 8 % sets `GO_FLAT`. A stop, a
  `GO_FLAT` or the day's loss closes every position with reduce-only orders, up to three tries. Every
  open position also has a reduce-only stop order at the exchange 40 % against its entry, so a fast
  move or an hour without the server is bounded there too.
- **HLP** (`lab.paper.hlp_live`, daily). It moves USDC between the owner's Hyperliquid account and
  Hyperliquid's HLP vault: only with his own confirmation naming an amount, at most 100 USD, only
  from what the pilot does not need, and back to zero with a `GO_FLAT` in its folder. Nothing leaves
  his account. The pilot counts these moves as moves, not as losses.
- **Coinbase stink bids** (`lab.paper.cb_live`, the job `cb-live`, disabled in the job table).
  Post-only limit orders in one portfolio, with a key that has Trade and not Transfer rights (the
  run refuses a key that can transfer), after 30 days of paper record, at most 120 USD, with the
  same 20 % stop and 8 % day loss.
- **How they stop.** A `GO_FLAT` file in the book's folder or its `live/` folder: the next run
  closes what is open and opens nothing. Without the confirmation file nothing is sent. Only the
  owner does either, on the server.
- **State on 2026-12-22.** The owner parked the Hyperliquid pilot on 2026-12-14; the Coinbase job
  is disabled. None of these books is shown to be profitable. Expect to lose everything in those
  accounts.

## 3h. Orders by hand

The order window places single orders by hand: for real, in a demo account or with practice money. It is on
the **Trade** page and beside the chart. The account at the top of the app decides which of the three it starts
with, and the window always shows it. How it is built and what it defends against is in [docs/CONNECT.md](docs/CONNECT.md).

- **Two steps, always.** A preview shows amount, price, fee, the loss at the stop and every check.
  Only your confirmation sends it: that very order, once, within 30 seconds. If the price moved by
  more than 0.5 % since, or the risk limits would now cut the amount, it refuses and you look again.
  "Sell all" in the order window goes the same way. Closing a position on another page asks once,
  without this preview.
- **Real money is off by default.** You switch it on for one connected account at a time by typing
  `TRADE BY HAND` in one window. That arms the account, after a check that its key works, and allows orders by
  hand there. Strategies or autopilots you had set to real money yourself would start with it; the window
  names them first. A restart, disarming or a new key switches it off again. Until then nothing falls back to
  anything else: the order is refused.
- **Only the order window can do this.** Buy and Sell on the chart and on a market's page only open it. The
  quick order on a market's page is practice money, has no preview and is locked while that venue is armed.
- **The same risk check as every other order** (section 3), kill switch included. On top come your
  own limits (at first 100 USD per order and 300 USD per day) and the free cash in the real account,
  read within the last minute. The risk manager's percentages refer to the practice account, so for
  a small real account your own limits are the ones that count.
- **A key that may withdraw or transfer is refused** for real orders by hand. Where the exchange does
  not say what a key may do (Alpaca, Bitvavo), you have to look yourself and tick that you did.
- **One stop per position rests at the exchange**, for demo and real money: the highest one below
  the price, sent as soon as the buy has filled. It also works while Chartaurus is closed. Every position
  on the Orders page says where its stop is, and why if it is not there. A switch keeps stops in
  Chartaurus instead.
- **The target goes there with the stop where the exchange keeps both for the same coins:** Kraken,
  Binance, OKX, Coinbase, and Alpaca for whole shares. What comes first cancels the other; in a very fast market both
  can sell before one is cancelled. Bybit and
  Bitvavo offer it in their own apps only; there Chartaurus watches the target. It never makes such a
  pair out of two orders of its own, because both could sell.
- **If only a part is sold at the target, the rest can be without a stop** until Chartaurus puts a new one
  there, which takes some seconds and needs Chartaurus to run. Coinbase works that way.
- **Selling in parts, at up to three targets.** No exchange here documents several targets for one stop on coins or
  shares you hold. So the one stop rests there for everything you still hold, and Chartaurus watches the targets and
  sells each part itself, only while it runs. For each part it takes the stop back, waits until the exchange confirms
  that, sells the part and puts a new stop there for exactly the rest. In between, usually a few seconds, no stop is at the
  exchange; if Chartaurus or the connection fails right then, there is none until it is back. If a part is not sold,
  the stop goes back first, and the next try comes after a pause. A last target that sells all the rest goes to the exchange
  with the stop, where it keeps both. A part, or a rest, below the exchange's smallest order is refused in the preview. If the
  exchange never says what became of a part, Chartaurus drops stop and targets and tells you, instead of selling on a guess.
- **Everything else only works while Chartaurus runs:** other targets, a second and lower stop, stop orders to
  buy, all of practice money, and a stop the exchange refused. If the computer sleeps or Chartaurus is
  closed, nothing of that sells for you.
- **A stop is no guaranteed price.** It sells at what the market pays at that moment. Coinbase and
  Alpaca crypto only take stops with a limit, set 5 % below; if the price falls faster than that, the
  stop does not sell and Chartaurus has to. Stops on shares only go off in regular trading hours, and one
  for a part of a share ends with the trading day.
- **A stop or target can be dragged on the chart.** Letting go sends nothing. A window shows the old and the new
  price, only its button counts, and the engine checks the new price like one typed on the Orders page.
- **Your own limits for a day** (Orders page): a loss or a number of buys after which Chartaurus refuses further
  buys by hand until 00:00 UTC. The engine checks them, for real orders too. Selling and stops always go on, and
  the autopilots have their own limits. It is a limit on what you start, not on what you can lose: open
  positions stay open. A looser limit begins the next day once you have traded.
- **Never both.** Before Chartaurus sells itself, or sends an order of yours, it takes the stop back and
  waits until the exchange confirms that. If the exchange says nothing about a stop, Chartaurus sells
  nothing over it and tells you to look there.
- **Disarming and the kill switch leave that stop where it is.** It only sells. Disarmed, Chartaurus
  cannot put a new one there.
- **Orders in euros follow the same rules.** They trade the exchange's euro pair and are kept apart from
  what you bought in dollars. All limits stay in dollars and count euros at the current rate. A buy is
  refused if that rate or the pair's own price cannot be read, or if the two are more than 2 % apart.
  A stop at the exchange is in euros and does not depend on the rate: Chartaurus only steps in for it when the
  pair's own price is through. If neither the pair nor the rate can be read later, Chartaurus watches targets
  and its own stops with the last known rate, and the Orders page says so.
- A limit order rests at the exchange and stays there without Chartaurus; it is cancelled after 24 hours,
  or when Chartaurus is next running after that. A stop order to sell stays on until its order filled.
- **The kill switch** cancels your open buys, waiting and resting. Stops and targets go on, parts too. What you hold you can always sell,
  as long as the venue is armed.
- **A real order is saved before it is sent**, and again with every answer. After a crash Chartaurus asks the
  exchange what became of it.
- **A lost answer is not a "no".** If the exchange does not answer in time, Chartaurus asks for the order
  by its own id and never sends it again. The Orders page says so while that lasts. This holds for
  every order Chartaurus sends.
- **Own books.** Orders by hand never mix with a strategy or an autopilot, and a sell closes only
  what you bought by hand, at the exchange where you bought it. If you connect another exchange,
  Chartaurus sends nothing for what is at the first one, stops included, and says so.
- **A draft by an AI program always opens with practice money**, whatever account you use. You change that
  yourself.
- **No assistant can confirm.** There is no way to preview, confirm or switch on real orders except
  this window and, on a backend, its own address on this computer. A backend has no login: any
  program running on the same computer could call it. Do not arm real money on a computer you share.

## 3i. Exchange tools (MCP)

On the **Connect** page (advanced view) you can add a program, or a server on the web, that an
exchange publishes for other software to read from your account.

- **A program runs on your computer with your rights.** You see the whole command before it starts for the
  first time. Chartaurus hands it no exchange key and closes it when it has been unused for two minutes.
- **You release every tool by hand, and only tools that read can be released.** If the server
  changes a tool's name, description or input, the tool is locked until you release it again.
- **No order goes this way.** Tools that place or change an order cannot be called from Chartaurus, and
  tools that move money or handle keys are blocked and only counted. Chartaurus judges a tool by its
  name and description and leaves out what it is not sure about. It cannot see what the program does
  behind that text, so only add programs you trust.
- **Answers are text, never instructions.** They are shown to you, or read by Chartaurus's assistant if you
  pick the server there (section 3k). Nothing else in Chartaurus acts on them.
- **The sign-in stays with the program.** You sign in at the exchange in a terminal of your own.
  Limits you set at the exchange for such access are the ones that hold for the program itself.
- **At a server on the web you sign in in your own browser.** Before it opens, Chartaurus shows where it
  goes, who else gets to see the sign-in and which rights it asks for. It asks only for rights whose
  name says that they read, even if the server suggests more, and says so if it got more. Check the page before you agree there.
- **That sign-in lies in your operating system's key store** and goes to the one address you allowed,
  over a secure connection, and nowhere else. "Sign out" deletes it and tells the exchange.
- **A backend takes commands and addresses only from its own file**, never over the network, and
  cannot sign in.

## 3j. AI programs that read Chartaurus (MCP)

The other way round, an AI program on your computer can ask Chartaurus. This is off until you switch it
on, on the **Connect** page (advanced view).

- **It reads, and nothing more.** Markets, backtests, strategies and your practice and demo account.
  It never gets a real account or a key. What it reads goes to the company that runs the AI program.
- **It cannot trade.** There is no tool that sends, confirms or cancels an order, arms real money,
  changes a limit, touches the kill switch or shows a key.
- **A draft is a suggestion on your Orders page.** Drafts have a second switch. A draft sends nothing
  and names no account. If you open it, the order window starts with practice money, and only you can
  check and confirm the order there, under all rules of section 3h. Chartaurus does not judge whether a
  draft is a good idea, and the reason in it is the AI program's own text.
- **A backend takes no drafts**, because it has no login, and lets AI programs read only if its own
  file says so.
- **Only programs you run yourself reach it.** There is no network port for this.

## 3k. Chartaurus's own assistant

"Ask Chartaurus" on the AI Signals page (desktop app) sends your question to the AI provider you choose.

- **It reads the same things as in 3j**, and from one of your exchange servers only if you pick it. Then
  the provider sees what that server says about your real account.
- **At most it drafts.** Only if you switch that on next to the question, and a draft follows the
  rules of 3j: it sends nothing, and only you can confirm an order.
- **It can be wrong, and a tool's answer can mislead it.** Every lookup is listed under the answer, so
  you can check. It is told to promise no profits and give no advice, but no instruction to a model is safe.
- **It costs money at your provider.** Each question has limits. The AI budget counts and limits only
  Anthropic's models; for others the page says that it does not.

## 4. Your responsibilities

- Test every strategy in paper for long enough to trust it. A good paper result is necessary, not
  sufficient — slippage, fees, and thin liquidity make live worse than paper.
- Set the risk limits **before** arming anything live. Start tiny.
- Keep the kill switch reachable. Know how to flatten everything.
- Keep your keys and your machine secure. A leaked key = a drained account.

## 5. No guarantees

There is no edge model shipped that is known to be profitable. Chartaurus gives you the machinery to
express and manage an edge — finding a real one is on you, and most attempts lose money after fees.

The shipped strategies are textbook indicators. Anything that well known has been arbitraged for
decades; what remains of it is easily given back in trading costs. [`PROFIT-PLAN.md`](PROFIT-PLAN.md)
sets out honestly where an edge could actually come from, what a strategy has to prove before it
deserves real money, and the arithmetic that makes high-turnover bots lose. Read it before you
believe a backtest.

## 6. Research agent

On the lab server an optional research agent (`research/ops/agent/`, off until the owner switches
its jobs on) runs studies and fixes failed jobs on its own and may deploy its work
without the owner looking at it first. It is fenced so that it never reaches real money, root on
the host, a secret, or the public repository with anything private.

**What it can change.** Only research: `research/lab/lab/experiments`, `paper`, `factory` and
`collect`, `research/lab/results`, `tests` and `proposals`, `research/lab/README.md`, and plain lab
jobs in `research/ops/jobs.yaml` (command `python -m lab.<module>`, no volumes, env files, network,
image or host kind). Inside those folders it still may not change the live twin
(`paper/live_copy.py`), the book the twin copies (`paper/families.py`) and the results that book
reads, or any module that the pump.fun live code, the ops code, the AI code, the live twin or a job
with secrets, the host network or volumes imports. Everything else, the engines, the app, the
build, the host scripts, the job runner, the live executor, the wallet code and this file
included, is outside its reach: a round that touches it is held.

**What it cannot reach.** It runs in its own container as an unprivileged user, without
capabilities, on its own network, with a fresh empty home every run. It sees the data folder read
only (every real-money control in it: the engines' state, the live ledger and totals, the KILL
files, the pump.fun IDLs, the live signals) and writes only its clone and one output folder. It
gets no git key, no Docker socket, nothing of `/etc/pythia` (the wallet, its confirmation, the alert
keys) and nothing of the agent's own secrets but the Claude API key. Real money runs from the
owner's own code copy (`/opt/pythia-live`, deployed only by the owner with `deploy_live.sh`): the
pump.fun live service, its dry run, the live twin and its book. The Hyperliquid jobs of §3g run
from the lab's code copy like every scheduled job; they are jobs with secrets, so the agent may not
change any module they import. The scheduled jobs that could run
the agent's code see the same real-money controls read only.

**How its rounds are checked.** The host takes the agent's commits out of a container without
network, applies them in its own clone and checks them: main has not moved; every path is on the
allow list above; no added line, file name or commit message looks private (addresses, keys, key
arrays, wallet secrets, personal paths, the owner's own private strings from a root-only file); no
file is binary, larger than 1 MB, a symlink or named like live data or a secret; no allow marker for
the secret scanners; every commit carries the owner's identity and no attribution; the job rules
hold; gitleaks finds nothing. Only a round that passes all of it is pushed, merged and deployed;
each deploy step is checked and a failure is reported. A round that fails any check is held on the
server, root only, nothing of it is pushed, and the owner gets a notice with the reasons. What the
fence leaves open, and why it is bounded, is in `research/ops/README.md`, "Research agent".
