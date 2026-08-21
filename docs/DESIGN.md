# Design notes

## The EV equation is the spine

`EV = P(bug) × P(find) × P(nobody-first) × payout − cost`

Everything in the pipeline is wired to exactly one term, and the code says which.

| component | term it moves | how |
|-----------|---------------|-----|
| divergence, fork, freshness, acknowledged, funded-unaudited, config-drift | **P(bug)** | a mechanical signal that unreviewed / known-buggy / fresh code is present; mapped to `p_bug = 0.04 + 0.45·strength` |
| verification / decompilability | **P(find)** (upstream discount only) | unverified + undecompilable code drops `p_find` from 0.6 to 0.2; the audit owns this term otherwise |
| duplicate-risk pricing, program & competition selection | **P(nobody-first)** | `p_nobody_first = 1 − P(duplicate)`; freshness/latency is the strongest lever |
| program ceiling + severity realization | **payout** | geometric interpolation floor→ceiling by selector strength × a 0.45 realization factor |
| cost estimate | **− cost** | base engagement + per-contract + decompilation surcharge + cross-chain fan-out |

The audit stage moves `P(find)`. This stage moves the other three. That division
is why the selectors are mechanical: anything that requires *reading* the code to
judge `P(find)` has leaked downstream and is pushed back.

## Why the selectors are ranked the way they are

1. **Divergence** is first because the delta between deployed and audited code is
   the exact gap the audit exploits, lifted to a population — it selects for
   "reviewed by nobody" directly.
2. **Fork propagation** is second because after an incident the bug is *known*;
   `P(bug)=~1` for an unpatched fork, and the only questions are similarity and
   fix-presence, both computable. Its value decays in hours, so it must run as an
   alert, not a sweep.
3. **Freshness** is third: an upgrade is a fresh unreviewed value path on live
   money, time-boxed by construction, and it collapses the duplicate term.
4. **Acknowledged-but-unfixed** is a known-live bug with a low duplicate discount
   already priced (most hunters skip disclosed issues).
5. **Funded-but-unaudited** is rarer now but cheap to compute where a value source
   joins a coverage source.
6. **Config-drift** is last of the six but fully mechanical and sees a defect
   class source review cannot (cross-instance divergence).

## Calibration constants and where to tune them

All coarse, all chosen for a consistent *ordering*, not precision. Recalibrate
from `instrument.jsonl` once you have ~30–60 outcomes — that measured base rate
beats every prior here.

- `ev.compute_ev`: `p_find` 0.6 / 0.2, `p_bug` slope 0.45, base 0.04.
- `ev.severity_realized_payout`: realization factor 0.45; geometric floor→ceiling.
- `duplicate_risk.estimate`: audit weight 0.09 each (cap 5), competition
  0.10 + entrants/1500, engagement high/med/low, age term, and the freshness
  discounts (−0.45 ≤2d, −0.28 ≤14d, −0.12 ≤45d) — the single most important
  knob, because it drives the third term.
- `config_drift`: isolation-based strength; a **balanced split** (two sizeable
  groups) is treated as a **likely intended variant** and capped at 0.40, so
  architecture splits (L1 vs L2) don't masquerade as bugs.
- `pipeline.estimate_cost_usd`: base 400, per-contract 120, decompile surcharge
  900·(1−verified), fan-out 80/extra-chain.
- `pipeline` promotion gate: `min_ev` (default 0) — a sub-threshold EV is logged
  as a negative, not promoted.

## Bytecode comparison (`targetsel/bytecode.py`)

Three hashes per contract:
- `raw_hash` — exact runtime code.
- `nometa_hash` — after stripping the CBOR metadata trailer (validated against a
  0xa1..0xa3 marker so real code is never truncated). Comparing raw code produces
  false divergence because the IPFS/bzzr metadata hash changes with source paths
  and comments even when logic is identical.
- `skeleton_hash` — `nometa` with all PUSH immediates masked. Address- and
  constant-invariant, so it matches a template across all its clones and detects
  *structural* equality/inequality across chains. This is what config-drift,
  fork-similarity, and the EIP-1167 exclusion key on.

`jaccard_opcode` gives a graded structural similarity for fork triage;
`contains_selector` checks whether a fix function's 4-byte selector survives in
the dispatcher (a cheap, strong negative signal when a fix is absent).

## Proxy resolution

`resolve_impl` prefers Etherscan's resolved `Implementation` (it cracks custom
proxies like USDC's FiatTokenProxy and Aragon apps), then falls back to reading
the EIP-1967 impl slot, the OZ-legacy slot, and the EIP-1967 beacon. Blockscout's
`implementations[]` is the cross-chain fallback. A proxy that resolves to nothing
is recorded as `not-a-proxy`, never guessed.
