# Runbook — operating the selection stage

## 1. Run the standing monitor (the primary instrument)

The monitor's value is latency on *events*. Run it on a short cadence.

```bash
# once, to establish the baseline
python -m targetsel snapshot

# every cycle (cron / CI): detect upgrades and advance the baseline
python -m targetsel diff --save
```

`diff` prints any `UPGRADED` proxy as a **PROMOTION TRIGGER**. Feed that back
into a queue run — `python -m targetsel queue` reads the saved snapshot as the
previous state, so the freshness selector fires on exactly those changes and
promotes them with a collapsed duplicate term.

A cron entry (every 15 min):

```
*/15 * * * * cd /path/to/repo && ETHERSCAN_API_KEY=… BLOCKSCOUT_API_KEY=… \
  python -m targetsel diff --save >> monitor.log 2>&1
```

Keys come from the environment. Never bake them into the crontab file on disk
in plaintext if you can inject them from a secret store instead.

## 2. Grow the watchlist from a cold sweep

`watchlist/watchlist.yaml` is curated for *comprehensibility* — a protocol whose
value model you hold in your head is one where an anomaly reads as an anomaly.
Add entries with: the program key (into `data/programs.json`), the deployments
(mark `watch_proxy: true` to monitor the impl slot), the `value_addresses`
(where value actually sits — often NOT the entry-point), a `value_model`
hypothesis, and a `prior_art_file`. Keep the list narrow; a monitor over forty
protocols you understand beats a scanner over four thousand you don't.

## 3. Fire fork-propagation on an incident

When an exploit lands, build the incident descriptor and a candidate list
(bytecode/source-similar deployments — the feed's job) and check each:

```python
from targetsel.reader import ChainReader
from targetsel.selectors import fork_propagation
reader = ChainReader()
incident = {"name": "acme-2026", "ref_url": "https://…",
            "vulnerable_code": "0x60…",      # or vulnerable_skeleton_hash
            "fix_selector": "abcd1234"}       # or fixed_skeleton_hash
for cand in candidates:                       # [{chain, address}, …]
    sig = fork_propagation.run(reader, incident, cand)
    if sig.fired:  # similar AND fix absent
        promote(cand, sig)
```

The window is hours-to-days. Wire this to an incident feed, not a schedule.

## 4. Maintain the registers

```python
from targetsel.registers import RebuttalRegister, DormantPathRegister
RebuttalRegister("data/rebuttal.jsonl").add(
    shape="deposit rounds shares UP when totalSupply==0",
    guard="MIN_SHARES dead-shares check", target_id="vault-X", ts=ISO)
DormantPathRegister("data/dormant_paths.jsonl").add(
    protocol="acme", chain=1, address="0x…", path_name="fee-on transfer branch",
    switch_type="view_selector", switch="0x…feeBps", active_when=">0",
    audit_ready_ref="pre-written audit link")
```

Check dormant paths live each cycle: `python -m targetsel dormant`.
Surface recurring near-misses: `RebuttalRegister(...).recurring_shapes(min_count=3)`.

## 5. Close the loop — record outcomes

After the audit stage works a promoted target, write the truth back so the base
rates mean something:

```python
from targetsel import instrument
instrument.record_outcome("out", "aave-v3",
    actual_cost_usd=1490, anomaly_found=False, cleared_gate=False,
    submitted=False, paid=False, was_duplicate=False)
```

Then `python -m targetsel rates` shows which selectors carry the yield and which
are ceremony. Retire the ceremony. Record the misses with equal care — they are
invisible otherwise, and they are the point.
