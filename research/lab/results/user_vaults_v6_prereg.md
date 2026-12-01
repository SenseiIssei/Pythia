# V6: Hyperliquid user vaults picked by their record, against HLP (pre-registration)

Pre-registered 2026-12-01, before the study's code and before any vault's return was computed. Idea 6 of
`proposals/2026-12-01-new-edge-ideas.md`: deposit in other traders' vaults (10 % profit share to the leader, 1 day
lock-up), picking the best by their recent record. The literature expects little: hardly any persistence among
winning funds (Carhart 1997), a small persistent top among day traders (Barber, Lee, Liu, Odean 2014). The danger is
survivorship: closed vaults vanishing from the data.

What was looked at before writing: the stats vault list (`stats-data.hyperliquid.xyz/Mainnet/vaults`): 9,481 vaults,
6,438 of them closed and still listed, with address, leader, current TVL, `isClosed`, `createTimeMillis` (from
2023-02-26); `vaultDetails` of six vaults drawn at random (four closed, two open): every one still serves its allTime
account value and P&L history up to today, 56 to 91 points, about 7 to 13 days apart, leader commission 0.1. No
return, Sharpe or ranking was computed.

## The data

One `vaultDetails` call per listed vault (about 2.6 hours at one call a second), stored raw with the fetch time in
`results/user_vaults_v6_raw.json.gz` (allTime account value and P&L history, create time, closed, leader commission,
relationship). HLP (`0xdfc24b077bc1425ad1dea75bcb6f8158e10df303`) and its child vaults are the benchmark, never a
pick. A vault whose details cannot be read after the client's retries is counted and left out.

## Returns

Per vault, the step return between two history points is (P&L - P&L before) / account value before, flows do not
count (as H1); a step from a value at or below 0 is 0 (the vault is empty or closed: nothing held earns). The index is
the product of 1 + step return, linearly interpolated in time between points to a 28-day grid of month ends starting
2023-06-01 00:00 UTC. The depositor's month return = the vault's month return minus 10 % of it when positive (the
leader's profit share, charged every month without a high water mark: conservative).

## The rule (one rule, nothing fitted)

At each grid point t, eligible: not HLP or its children, created at least 180 days before t, account value at t of at
least 100,000 USD (interpolated from its own history), not closed before t (its history has points after t or its
value at t is above 0). Score: the Sharpe of its 28-day returns over the last 90 days (the 3 grid steps before t;
mean over standard deviation, a vault with a standard deviation of 0 is left out). Hold the 5 highest scores, equal
weight, for the next 28 days; fewer than 5 eligible: hold those, none: hold HLP. A pick that closes inside the month
earns its index up to its last value and 0 after.

## Periods

From the first grid point with at least 10 eligible vaults to the last full step before 2026-12-01. Validation, judged:
the last 24 months of that span. Before: reported, not judged.

## The pass (all must hold, validation)

1. the picks' mean annual excess over HLP (each 28-day step: picks' net return minus HLP's, mean times 13) above
   5 percentage points;
2. the 5th percentile of a block bootstrap of that mean excess (block 3 steps, 2,000 draws, seed 1) above 0;
3. survivorship: of the vaults that were eligible at some grid point, the share whose details could not be read
   below 10 %.

Reported, not judged: the picks' and HLP's annual return, the worst 28 days, the last 12 months, how often a pick
closed within its month, the number eligible over time, the before period.

## What follows from it

Pass: a pre-registration for a forward paper book of the same rule on the live record, still no money; the deposit
path is the same open question as HLP's (the owner's decision). Fail: the idea ends; the result stays as a record.

## Trials

One trial, `hand:user_vaults_v6:top5`, family hand, registered in R5 before the numbers (the run's registry copy)
and declared in trial_audit.

No number.
