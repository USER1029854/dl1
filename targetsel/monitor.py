"""Standing monitor — the primary instrument.

Snapshot the implementation behind every `watch_proxy` contract on the
watchlist; on the next run, diff. A change is an upgrade event — a fresh,
unreviewed value path on live money — and it feeds the freshness selector as a
promotion trigger. The finding opportunities that pay are mostly events, not
properties, and their windows are hours-to-days: a monitor optimizes the latency
that determines the 'nobody-else-first' term.
"""
from __future__ import annotations
import json
import os
from typing import Optional


def _snap_path(out_dir: str) -> str:
    os.makedirs(os.path.join(out_dir, "state"), exist_ok=True)
    return os.path.join(out_dir, "state", "impl_snapshot.json")


def load_snapshot(out_dir: str) -> dict:
    p = _snap_path(out_dir)
    return json.load(open(p)) if os.path.exists(p) else {}


def save_snapshot(out_dir: str, snap: dict) -> str:
    p = _snap_path(out_dir)
    json.dump(snap, open(p, "w"), indent=2)
    return p


def take_snapshot(reader, watchlist: dict, now_ts: int, ts_iso: str = "") -> dict:
    impls = {}
    for prot in watchlist.get("protocols", []):
        for d in prot.get("deployments", []):
            if not d.get("watch_proxy"):
                continue
            cid, addr = int(d["chain"]), d["address"]
            key = f"{cid}:{addr.lower()}"
            try:
                impl, method = reader.resolve_impl(cid, addr)
                impls[key] = {"protocol": prot["name"], "impl": impl, "method": method}
            except Exception as e:
                impls[key] = {"protocol": prot["name"], "impl": None, "error": str(e)[:80]}
    return {"ts": now_ts, "ts_iso": ts_iso, "impls": impls}


def flatten_impls(snap: dict) -> dict:
    """{key: impl_address} for the pipeline's prev_snapshot lookup."""
    return {k: (v.get("impl") or "").lower() for k, v in snap.get("impls", {}).items()
            if v.get("impl")}


def diff_snapshots(prev: dict, curr: dict) -> list:
    changes = []
    pimpls, cimpls = prev.get("impls", {}), curr.get("impls", {})
    for key, c in cimpls.items():
        p = pimpls.get(key)
        if not p:
            changes.append({"key": key, "protocol": c.get("protocol"),
                            "change": "new-watch", "impl": c.get("impl")})
            continue
        if p.get("impl") and c.get("impl") and p["impl"].lower() != c["impl"].lower():
            changes.append({"key": key, "protocol": c.get("protocol"),
                            "change": "UPGRADED",
                            "from": p["impl"], "to": c["impl"]})
    return changes
