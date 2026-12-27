# The Upbit fade on the 53 unread markets: R6's one look (pre-registration)

Registered 2026-12-27 and committed alone, before the study's code, its event table and any price of these events. **The
look itself is not made here and needs the owner's yes.** Context: `results/upbit_listing_fade.md` (passed: 95 events,
+631 bps of N, t 3.10), `results/upbit_fade_control.md` (passed: +712 bps more than perps of the same size, t 3.40),
`results/bithumb_listing_fade.md` (**failed**: 109 independent events on Korea's second exchange, -57 bps, clustered t
-0.26), `results/upbit_fade_prereg.md` (reserves these markets for a registration of their own with the study's rule
unchanged), `results/review_2026-10-27.md` (sections 2 and 3), R5's registry (`metrics.trial_pool`), R6's windows
(lockbox from 2026-07-01), the readiness ladder (`lab.ops.ladder`). Code: `lab.experiments.upbit_fade_unread` (written
after this file). Event table: `results/upbit_fade_unread_events.csv`. Power and the note for the owner:
`results/upbit_fade_unread.md`. Nothing here may change once a return of these events exists. Paper only: no download,
account, key, order or book; nothing a live bot, a wallet, the engine or the paper book `upbit_fade` reads changes.

## Question

Does the fade hold on the won markets Upbit opened after the study's window, which nobody has read?

**What it uses up.** This is the lockbox's one look for this idea. After it the 53 markets are read, whatever comes out,
and no second look, subset or variant of them is a test any more.

**What speaks against it.** Coinbase's listings failed and Bithumb's failed clearly; the fade rests on the 95 Upbit
events alone, over a registry of more than 8,000 trials. That is why fresh Upbit events are the test that can separate
a real effect from a lucky one, and why the bar is not lowered for their small number.

**What was looked at before writing.** The stored returns of the 95 events and of the Bithumb and Coinbase studies; of
the 53 markets the listing days (in the committed table), Upbit's English names (its public market list) and which
tickers exist among the stored Binance perps: 31 have a perp of their own name, two more a perp under another ticker
(below). No perp's age, bar, price, volume or funding of any of them was read. The bar and the floor of 20 below were
chosen before those names were counted.

## Events

The 53 rows with status `unread` in `results/upbit_listing_fade_events.csv`, 2026-06-30 (KRW-AI) to 2026-12-17
(KRW-NOT), with the days d written there. No market is added. KRW-DIA opened on 2026-12-23, after that table's last
row and before the paper book's collector was seeded: it belongs to neither. **Later events are the paper book's
(`upbit_fade`) and stay separate**: its events are not added here, these are not added there, and its rule, its
judgement at 40 events and its dates do not change.

**The exclusions are the study's, in its order, by its own code** (`upbit_listing_fade.judge`): pegged; renamed or
migrated; no perp; perp under 30 days old at d; perp dead or reused from d - 30 to d; ticker clash on day d. They look at
d and the 30 days before, never after. Of prices only the study's two checks are made (an open more than 1.5 times from
the close before it, Upbit's close more than 1.5 times from the perp's), and the table says pass or fail, no ratio.

**By hand, as the study did it, from names and tickers only:**
- **pegged**: RLUSD (Ripple USD), USDG (Global Dollar), EURC, PYUSD (PayPal USD), JPYC (JPY Coin). The study's rule is "a
  stablecoin or gold token"; its list held those of its own window. STABLE (the token of a chain) and CAP (a protocol's
  token) are not pegged and stay in.
- **another ticker on Binance** (the study's MET2 is MET): MEME2 is Memecoin, its perp MEMEUSDT. AI is Gensyn, its perp
  AIGENSYNUSDT; AIUSDT was Sleepless AI's.
- **META2** is MetaDAO. METAUSDT follows the stock of Meta Platforms, so MetaDAO has no perp.
- **renamed before Upbit listed it, as RENDER**: KAIA (was KLAY) stays in when its own perp is old enough.

## The trade (the study's, unchanged)

Short the coin's Binance perp and long BTC's, equal notional N, at the daily close of d (24:00 UTC); both out at the
close of d + 7, no stop; a perp that stops trading inside leaves at its last close with volume. Funding of both legs,
40 bps of N for the round trip of the pair, stress 80. `upbit_listing_fade.trade`, imported. The last exit is
2026-12-24; nothing after that day is read.

## Reading

- **Primary number**: the mean net return per eligible event in bps of N at 40 bps, over all eligible events.
- **Pass**: its t, with the events of one day as one cluster (`korea_volume_fade.clustered_t`), is **above 2**. The same
  bar as the study and Bithumb. Nothing else decides.
- **Fail**: any other result. Not shown on fresh events; it is not proof that nothing is there, and
  `results/upbit_fade_unread.md` says how often a real effect fails.
- **Not judged, too few**: fewer than **20** eligible events in the committed table. Then the run stops before it loads a
  bar for returns, the trial is not counted and the lockbox is not used. Reason for 20: below it one squeeze of the size
  of F (-9,591 bps) moves the mean by more than 480 bps, three quarters of the whole effect. The floor is no promise of
  power; the power is worked out separately and goes to the owner first.
- The run also stops, before any number, when the 95 events do not give their stored returns within 1e-9, when an
  event has no funding, or when the store does not reach 2026-12-24.

**What follows.** A pass proposes to the owner a small live test under its own registration, nothing more; one t above 2
does not undo Bithumb. A fail means no proposal from these events and no variant. The paper book runs on unchanged in
either case and is judged by its own rule.

**Beside it, judging nothing**: `upbit_fade_control`'s control A (the 5 perps closest in 30-day median volume, its
candidates' rules unchanged, no won listing within 30 days by the table's days and KRW-DIA's): the controls' mean and
event minus control with its clustered t; the mean at 80 bps; median, share won; the subset live on Hyperliquid on day d;
both halves; without the three best; the month bootstrap's 5 % bound; the split into coin, BTC, funding and costs; the
worst event and the highest price against a short. By hand, as in that study, the perps that follow a price outside crypto
are kept out of the controls; its list names those old enough by 2026-06-16, and those that came later are added in the
code from their tickers before the look.

## Power (worked out before the look, from published numbers only)

For the real number of eligible events and days: the chance of a clustered t above 2 when the true mean is the published
one, half of it, and zero (the false pass). Two sets: all eligible events (mean 631, sd 1,988 bps, the 95) and those live on
Hyperliquid (mean 660, sd 1,456, the 49). Events of one day count as one draw, the careful end; independent events stand
beside. The noncentral t distribution, checked by a simulation of the same clustered t, and once with draws from the
95 published returns instead of a normal, because they have a long tail of losses.

## The guard

The code loads no bar or settlement after 2026-06-30 for returns unless the switch `--look` is given; a test proves the
refusal. The study's cut constant, its results and its 95 events stay as they are.

## Trials

One trial, `hand:upbit_fade_unread:look`, family hand, declared now in `lab.ops.trial_audit` and **not registered**: it
counts in R5 when the look is made, before its first number. The event table and the power compute no performance.

No number.

## Addendum (2026-12-27, before any return): two days the store lacks

Found while the event table was built, from the days of the stored bars alone. The store has no daily bar of 2026-10-28
(886 perps) and 2026-10-31 (869), BTC's among them; the gate 7 reports know both days as data holes. Binance's public
archive answers for both (asked for six perps by their headers only, nothing downloaded). Two consequences, fixed blind:

- **Waiting events.** The study's check asks for a traded bar on each day from d - 30 to d. A perp that fails it only on
  days BTC's perp lacks too is not dead. The table gives it the status `waits` instead of `out`: HYPE, ON and HAEDAL. Once
  the days are in the store, `--events` puts them through the same unchanged checks, and the new table is committed
  before the look.
- **No look over a hole.** BMT's exit day is 2026-10-31. The look stops, before any trial or number, while BTC's perp
  lacks a day from the first event's d - 30 to 2026-12-24, while an event's perp lacks a day inside its hold and has bars
  after it, while an event waits, or when the committed table is not the one the store gives.

The rule, the bar of 2, the floor of 20 and the exclusions stay as registered. The power is given for the eligible events
and for these with the three waiting ones.
