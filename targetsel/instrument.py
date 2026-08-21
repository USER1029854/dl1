"""Instrumentation — settle the two competing hypotheses with data, not argument.

Log every promoted target with which selector fired, the duplicate-risk and cost
estimates, then the downstream outcomes as they come back. After ~30 targets you
have a base rate; after ~60 you can retire the selectors that are ceremony.
Record the MISSES with equal care — a selector that promotes nothing is the most
valuable thing this log will tell you, and it is invisible unless negatives are
written down.

Append-only JSONL. Downstream fields start null and are filled by `record_outcome`.
"""
from __future__ import annotations
import json
import os
from typing import Optional

PROMOTION_FIELDS = ["target_id", "ts", "protocol", "selector", "selector_strength",
                    "duplicate_risk", "cost_estimate_usd", "ev_usd", "rank_score"]
OUTCOME_FIELDS = ["actual_cost_usd", "anomaly_found", "cleared_gate", "submitted",
                  "paid", "paid_usd", "was_duplicate"]


def _path(out_dir: str) -> str:
    os.makedirs(out_dir, exist_ok=True)
    return os.path.join(out_dir, "instrument.jsonl")


def log_promotion(out_dir: str, dossier, ts: str) -> None:
    rec = {
        "kind": "promotion",
        "target_id": dossier.target_id,
        "ts": ts,
        "protocol": dossier.protocol,
        "selector": dossier.primary_selector.selector,
        "selector_strength": dossier.primary_selector.strength,
        "duplicate_risk": dossier.duplicate_risk.probability,
        "cost_estimate_usd": dossier.estimated_cost_usd,
        "ev_usd": dossier.ev.expected_value_usd,
        "rank_score": dossier.ev.rank_score,
        **{f: None for f in OUTCOME_FIELDS},
    }
    with open(_path(out_dir), "a") as f:
        f.write(json.dumps(rec) + "\n")


def log_rejection(out_dir: str, target_id: str, protocol: str, selector: str,
                  reason: str, ts: str) -> None:
    """A target considered and NOT promoted. Negatives are the point."""
    with open(_path(out_dir), "a") as f:
        f.write(json.dumps({"kind": "rejection", "target_id": target_id,
                            "protocol": protocol, "selector": selector,
                            "reason": reason, "ts": ts}) + "\n")


def record_outcome(out_dir: str, target_id: str, **outcome) -> bool:
    """Fill downstream fields for a promoted target. Rewrites the JSONL in place."""
    p = _path(out_dir)
    if not os.path.exists(p):
        return False
    rows = [json.loads(l) for l in open(p) if l.strip()]
    hit = False
    for r in rows:
        if r.get("kind") == "promotion" and r.get("target_id") == target_id:
            for k, v in outcome.items():
                if k in OUTCOME_FIELDS:
                    r[k] = v
            hit = True
    if hit:
        with open(p, "w") as f:
            for r in rows:
                f.write(json.dumps(r) + "\n")
    return hit


def base_rates(out_dir: str) -> dict:
    """Yield per selector: promotions, how many found anomalies / cleared gate /
    paid / duplicated. This is worth more than any prior."""
    p = _path(out_dir)
    if not os.path.exists(p):
        return {}
    agg: dict[str, dict] = {}
    for l in open(p):
        if not l.strip():
            continue
        r = json.loads(l)
        if r.get("kind") != "promotion":
            continue
        s = r["selector"]
        a = agg.setdefault(s, {"promoted": 0, "anomaly": 0, "cleared_gate": 0,
                               "paid": 0, "paid_usd": 0.0, "duplicate": 0,
                               "cost_usd": 0.0})
        a["promoted"] += 1
        a["anomaly"] += 1 if r.get("anomaly_found") else 0
        a["cleared_gate"] += 1 if r.get("cleared_gate") else 0
        a["paid"] += 1 if r.get("paid") else 0
        a["paid_usd"] += float(r.get("paid_usd") or 0)
        a["duplicate"] += 1 if r.get("was_duplicate") else 0
        a["cost_usd"] += float(r.get("actual_cost_usd") or 0)
    for s, a in agg.items():
        n = max(1, a["promoted"])
        a["hit_rate"] = round(a["anomaly"] / n, 3)
        a["pay_rate"] = round(a["paid"] / n, 3)
        a["roi"] = round((a["paid_usd"] - a["cost_usd"]) / max(1.0, a["cost_usd"]), 3)
    return agg


def rejection_summary(out_dir: str) -> dict:
    """Per-selector count of considered-and-rejected targets. A selector that only
    ever rejects is telling you something; a target class that never survives the
    gate is telling you something else. Negatives are the point."""
    p = _path(out_dir)
    if not os.path.exists(p):
        return {}
    agg: dict[str, int] = {}
    for l in open(p):
        if not l.strip():
            continue
        r = json.loads(l)
        if r.get("kind") == "rejection":
            agg[r.get("selector", "?")] = agg.get(r.get("selector", "?"), 0) + 1
    return agg
