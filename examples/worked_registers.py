"""Worked example: the rebuttal register discovering a vulnerability class.

A near-miss is a shape that keeps coming close and dying to one specific guard.
When the SAME (shape, guard) pair recurs across several UNRELATED targets, that
is a vulnerability class nobody has named — derived from data only you hold.
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from targetsel.registers import RebuttalRegister
import json

path = "examples/output/_rebuttal_demo.jsonl"
open(path, "w").close()
reg = RebuttalRegister(path)

# audits keep surfacing the same near-miss: a rounding-direction bug that keeps
# dying to a specific min-shares guard, across four unrelated protocols.
for tid in ["vault-A", "vault-B", "lrt-C", "market-D"]:
    reg.add(shape="deposit rounds shares UP when totalSupply==0",
            guard="require(shares >= MIN_SHARES) dead-shares check",
            target_id=tid, ts="2026-08-21T00:00:00+00:00")
# plus some unrelated one-offs that should NOT surface
reg.add("reentrancy on claim", "nonReentrant", "misc-E", "2026-08-21T00:00:00+00:00")

print("## rebuttal register — recurring shapes (>=3 unrelated targets)")
for r in reg.recurring_shapes(min_count=3):
    print(json.dumps(r, indent=2))
