import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from targetsel import instrument
OUT = "examples/output/_instrument_demo"
os.makedirs(OUT, exist_ok=True)
open(os.path.join(OUT, "instrument.jsonl"), "w").close()  # reset

# Simulate 4 promotions across two selectors, then record their downstream outcomes.
class D:  # minimal dossier-shape stand-in for logging
    class S: pass
    def __init__(self, tid, prot, sel, strength, dup, cost, ev):
        self.target_id=tid; self.protocol=prot
        self.primary_selector=self.S(); self.primary_selector.selector=sel; self.primary_selector.strength=strength
        self.duplicate_risk=self.S(); self.duplicate_risk.probability=dup
        self.estimated_cost_usd=cost
        self.ev=self.S(); self.ev.expected_value_usd=ev; self.ev.rank_score=ev

rows=[("t1","protoA","freshness",0.9,0.3,600,50000),
      ("t2","protoB","freshness",0.8,0.35,700,30000),
      ("t3","protoC","config-drift",0.4,0.8,1500,-600),
      ("t4","protoD","config-drift",0.45,0.75,1400,-200)]
for tid,prot,sel,st,dup,cost,ev in rows:
    instrument.log_promotion(OUT, D(tid,prot,sel,st,dup,cost,ev), "2026-08-21T00:00:00+00:00")

# downstream truth comes back: freshness paid twice; drift produced nothing.
instrument.record_outcome(OUT,"t1",actual_cost_usd=620,anomaly_found=True,cleared_gate=True,submitted=True,paid=True,paid_usd=45000,was_duplicate=False)
instrument.record_outcome(OUT,"t2",actual_cost_usd=710,anomaly_found=True,cleared_gate=True,submitted=True,paid=True,paid_usd=18000,was_duplicate=False)
instrument.record_outcome(OUT,"t3",actual_cost_usd=1490,anomaly_found=False)
instrument.record_outcome(OUT,"t4",actual_cost_usd=1380,anomaly_found=False)

import json
print("## instrument base-rates after 4 promotions + recorded outcomes")
for s,a in instrument.base_rates(OUT).items():
    print(f"  {s:14s} promoted={a['promoted']} hit_rate={a['hit_rate']} pay_rate={a['pay_rate']} roi={a['roi']} paid=${a['paid_usd']:,.0f}")
print("=> freshness carries the yield; config-drift is (so far) ceremony -> candidate to retire.")
