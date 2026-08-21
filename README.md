# targetsel — upstream target selection for a two-stage audit pipeline

This is the **discovery stage**. Its only job is to decide *what gets audited*.
It does not look for bugs. It selects addresses where a bug, if it exists, would
be **worth finding** and would still be **unclaimed** when found — then hands each
one downstream as a ranked dossier.

Everything here is **read-only**: query state, read code, read events, read
history. No transaction is ever sent; no state-changing call is ever made
against live state. All execution belongs downstream and on a fork.

## The question this stage actually answers

For any candidate, the expected value of auditing it is roughly

```
EV = P(a live, unfound bug exists) × P(the audit finds it) × P(nobody reports it first) × payout − cost
```

The downstream audit moves only the **second** term. This stage moves the
**first**, the **third**, and — through program selection — the **fourth**. The
third term (*nobody first*) is the one most discovery work ignores and the one
that most often turns a correct finding into unpaid work. Every filter below is
framed as a claim about one of those terms. A filter that moves none of them is
a habit, not a filter — and is left out.

`targetsel/ev.py` implements the equation literally. The queue is ordered by it.

## The economic gate (applied before anything else)

A target must clear all four checks, cheapest first
(`targetsel/economic_gate.py`). The dossier states the four answers as
**numbers, not adjectives**:

1. **There is a way to get paid** — a live program, competition, or a protocol
   with a demonstrated history of paying on disclosure (`data/programs.json`).
2. **The ceiling exceeds your cost** — many small programs cap criticals below
   the cost of finding one.
3. **There is live value now** — funds/approvals summed from **specific
   addresses, re-read live**. A TVL figure from an aggregator is a lead, not a
   number.
4. **It is in program scope** — read the scope and exclusions first.

## Two modes — and the primary one is not a sweep

- **Standing monitor** (primary, `targetsel/monitor.py`): a narrow, curated
  watchlist (`watchlist/watchlist.yaml`) run continuously, **alerting on state
  changes** — an upgrade lands, a parameter moves, a new market opens. The
  finding opportunities that pay are mostly *events*, not properties; their
  windows are hours-to-days and are closed by the time any periodic sweep
  reaches them. Latency is the lever on the third term, and a monitor optimizes
  latency.
- **Cold sweep** (secondary): population-scale passes to *refresh the
  watchlist*, not to feed the audit queue directly.

## Selectors (descending expected value)

Each selector is **mechanical** — it computes; it does not form an impression
from reading code (that is an audit step, kept downstream so this stage stays
cheap). Each names the EV term it moves.

| # | selector | file | moves | fires on |
|---|----------|------|-------|----------|
| 1 | **Divergence from the audited commit** | `selectors/divergence.py` | P(bug) | deployed impl ≠ audited reference (delta = code reviewed by nobody) |
| 2 | **Fork propagation after an incident** | `selectors/fork_propagation.py` | P(bug), P(nobody-first) | a fork of just-exploited code that is **missing the specific fix** |
| 3 | **Freshness windows** | `selectors/freshness.py` | P(bug), P(nobody-first) | proxy impl **changed** since last snapshot / impl deployed within a fresh window |
| 4 | **Acknowledged-but-unfixed** | `selectors/acknowledged.py` | P(bug) | a disclosed-and-declined finding still live on-chain, re-priced if the deployment drifted |
| 5 | **Funded but unaudited** | `selectors/funded_unaudited.py` | P(bug), P(nobody-first) | value above the floor with **no published audit** |
| 6 | **Configuration drift across deployments** | `selectors/config_drift.py` | P(bug), P(nobody-first) | one chain's implementation logic differs from its siblings (a lone lag ⟶ possible missing fix) |

Selectors 1/3/6 and the exclusion check are **fully live** through the clients
below. Selectors 2/4 have a runnable mechanical core and take their candidate
list / finding register from a feed (an incident tracker, a report harvest) —
the feed is the documented input, the fix-presence and drift checks are computed
here. See `docs/DESIGN.md` for the term-by-term rationale.

## Hard exclusions (`targetsel/exclusions.py`)

Kill a candidate in seconds: **byte/skeleton-identical to a known-good
template** (`data/known_good_hashes.json` — unmodified Uniswap V2 pair, EIP-1167
clone, …), **inside an open competition** (revisit after it closes and fixes
land), **ceiling below cost / no program**, **no live value and no live
approvals**. *Recently-and-thoroughly-covered* is **not** a hard kill — it is
**priced**.

## Pricing the duplicate risk — the third term (`targetsel/duplicate_risk.py`)

For every candidate we estimate **P(someone already found it)** from mechanical
inputs — number and recency of audits, whether a competition ran and how many
entered, bounty engagement, fork-of-reviewed lineage, and how long the current
bytecode has sat unchanged — and write **one line**. A **fresh change** is the
strongest downward force (nobody has reviewed code that landed yesterday). This
is what stops the queue from filling with the same famous protocols everyone
else audits: a high-value target with high duplicate probability can rank
**below** a modest one nobody is watching. It does exactly that in the live run
below.

## The dossier (`targetsel/dossier.py`)

Each promoted target is handed downstream with: addresses + chains (proxies
resolved to implementations), the four economic-gate numbers, which selector
fired and **what it computed**, the duplicate-risk line, verification /
decompilability per contract, prior art (audits, competitions, incidents with
links), a one-line **value-model hypothesis** for the audit to confirm, an
estimated cost, and the EV breakdown with the ranking basis. JSON (machine
queue) + Markdown (human review); all output is scrubbed of anything key-shaped.

## Instrument it from the first run (`targetsel/instrument.py`)

Every promoted target is logged with selector, duplicate-risk, cost, and EV;
downstream fills in actual cost, whether an anomaly was found, whether it cleared
the gate, whether it paid, whether it duplicated. **Misses are recorded with
equal care** — a selector that promotes nothing is the most valuable thing the
log will tell you. `targetsel rates` prints per-selector base rates and ROI so
you can **retire the selectors that are ceremony**.

## The two feedback loops (`targetsel/registers.py`)

The only part of the pipeline that compounds in a way competitors can't copy,
because it is derived from data only you hold:

- **Rebuttal register** — near-misses that keep dying to one specific guard.
  When the same (shape, guard) recurs across unrelated targets, that is a
  vulnerability class nobody has named ⟶ turn it into a selector.
- **Dormant-path register** — live code behind a switch. When a monitored
  protocol flips the switch, that is a promotion trigger with a pre-written
  audit attached, and you know first because you were watching the parameter.

## Clients (`targetsel/clients/`, `targetsel/reader.py`)

- **Etherscan V2** (primary): one authenticated endpoint reaches every supported
  chain via `chainid` — `eth_getCode`, `eth_getStorageAt`, `eth_call`, native
  balance, `getsourcecode` (resolves proxies + compiler settings),
  `getcontractcreation`.
- **Blockscout v2** (fallback): verification, proxy implementations, and deployed
  bytecode on chains the Etherscan free tier does not cover for RPC calls.
- **`ChainReader`** unifies the two so coverage gaps **degrade gracefully**
  instead of crashing, and records which source answered.

## Secrets

Credentials come from the **environment only**: `ETHERSCAN_API_KEY`,
`BLOCKSCOUT_API_KEY`. They are **never** read from a file in the repo and
**never** written to one — not a config, not a log, not a dossier, not a commit.
`config.redact()` scrubs anything key-shaped from any text before it is
persisted, and `.gitignore` blocks `.env`/secret files.

## Install & run

```bash
pip install -r requirements.txt          # requests, PyYAML
export ETHERSCAN_API_KEY=...             # from your environment/secret store
export BLOCKSCOUT_API_KEY=...            # optional, widens chain coverage

python -m targetsel queue                # rank the whole watchlist into a queue
python -m targetsel dossier aave-v3      # full dossier for one protocol
python -m targetsel gate lido            # just the economic gate (four numbers)
python -m targetsel drift aave-v3        # just the config-drift selector
python -m targetsel snapshot             # take a monitor implementation snapshot
python -m targetsel diff --save          # detect upgrades since the last snapshot
python -m targetsel dormant              # check the dormant-path register live
python -m targetsel rates                # selector base-rates + the misses
python -m targetsel selftest             # offline logic checks (no network/key)
```

Operating the monitor on a schedule, feeding incidents to fork-propagation, and
recording downstream outcomes are covered in `docs/RUNBOOK.md`.

## Live-verified results (2026-08-21, mainnet)

Run against the seed watchlist (Aave v3, Lido, Morpho Blue). Every number below
was read live; see `examples/output/`.

- **Economic gate, Aave v3** — venue Immunefi, ceiling **$1,000,000**, live value
  **$987M** summed from the real reserve holders (177.9M USDC in `aEthUSDC`,
  340,127 WETH in `aEthWETH`) — **PASS**.
- **Config-drift, Aave v3** — the Pool implementation splits into two families
  across chains: `Pool` on Ethereum/Polygon (21,134 B) vs `L2Pool` on
  Arbitrum/Optimism/Base (22,430 B). Correctly flagged as a **balanced split ⟶
  likely intended L1/L2 variant**, strength capped at 0.40 (not treated as a bug).
- **The cold-run queue promoted 0 of 3** — and that is the correct result. Aave's
  $987M is skipped at **EV −$611** (duplicate-risk 0.84 against 5 audits + high
  engagement, on an intended-variant drift); Lido and Morpho fire no selector
  while quiet. A discovery stage that promotes everything has made no decision.
- **Event path** (`examples/output/freshness_promotion_lido.md`) — when the
  monitor detects an implementation upgrade on Lido's stETH proxy, the same
  quiet $26M target flips to **EV +$23,954**: freshness fires (0.90) and the
  fresh window collapses the duplicate term. High value ≠ high priority; a fresh
  event on a watched surface outranks a crowded static giant.
- **Feedback** (`examples/output/instrument_baserates.txt`,
  `rebuttal_register.txt`) — after recorded outcomes, freshness shows ROI 46× and
  config-drift ROI −1.0 (retire candidate); the rebuttal register surfaces a
  recurring first-deposit rounding class across four unrelated targets.

## Honest limitations & assumptions

- **Bounty ceilings/scope move.** `data/programs.json` entries carry
  `verify_at_promotion: true` and an `as_of` date; the dossier records the number
  read at promotion, not the seed.
- **Divergence (#1) in its strongest form** needs the audited commit compiled
  with exact settings — often impossible (metadata hashes, optimizer, linking).
  The implemented fallbacks (deployed-vs-audited-deployment, reference-hash,
  verification-degraded) are labeled by method, per the task.
- **Free-tier chain coverage.** The Etherscan free tier serves RPC calls on a
  subset of chains; Blockscout covers several others; a few (e.g. Avalanche) have
  neither here and are surfaced as **unreadable**, never silently dropped.
- **USD pricing** is deliberately narrow (native, stablecoins, wrapped-native,
  explicit overrides). On-chain amounts are the real number; unpriced holdings
  are flagged, never valued at zero.
- **The EV constants are coarse** and chosen for a *consistent ordering*, not
  false precision. They live in `ev.py`/`duplicate_risk.py` and are meant to be
  recalibrated from the instrument log — that measured base rate is worth more
  than any prior.
