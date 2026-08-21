"""The two feedback loops — the only part of this pipeline that compounds in a
way competitors can't copy, because it is derived from data only you hold.

Rebuttal register: candidates that repeatedly ALMOST worked — a shape that keeps
coming close and dying to one specific guard. When the same near-miss appears
across several UNRELATED targets, that is a vulnerability class nobody has named.
`recurring_shapes()` surfaces it so you can turn it into a selector.

Dormant-path register: paths that are live code behind a switch. When a monitored
protocol flips one of those switches, that is a promotion trigger with a
pre-written audit already attached. `check_dormant()` reads the switch live and
fires the instant it flips — you know before anyone else because you were watching.
"""
from __future__ import annotations
import json
import os
from typing import Optional


class Register:
    def __init__(self, path: str):
        self.path = path
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)

    def _load(self) -> list:
        if not os.path.exists(self.path):
            return []
        return [json.loads(l) for l in open(self.path) if l.strip()]

    def _append(self, rec: dict) -> None:
        with open(self.path, "a") as f:
            f.write(json.dumps(rec) + "\n")


class RebuttalRegister(Register):
    def add(self, shape: str, guard: str, target_id: str, ts: str, note: str = "") -> None:
        """A near-miss: `shape` died to `guard` on `target_id`."""
        self._append({"shape": shape, "guard": guard, "target_id": target_id,
                      "ts": ts, "note": note})

    def recurring_shapes(self, min_count: int = 3) -> list:
        """(shape, guard) pairs seen across >= min_count UNRELATED targets =>
        an un-named vulnerability class; promote to a selector."""
        from collections import defaultdict
        seen = defaultdict(set)
        for r in self._load():
            seen[(r["shape"], r["guard"])].add(r["target_id"])
        out = []
        for (shape, guard), targets in seen.items():
            if len(targets) >= min_count:
                out.append({"shape": shape, "guard": guard,
                            "distinct_targets": len(targets),
                            "targets": sorted(targets),
                            "action": "derive a selector for this class"})
        return sorted(out, key=lambda x: -x["distinct_targets"])


class DormantPathRegister(Register):
    def add(self, protocol: str, chain: int, address: str, path_name: str,
            switch_type: str, switch: str, active_when: str,
            audit_ready_ref: str = "", note: str = "") -> None:
        """switch_type in {storage_slot, view_selector}. `active_when` is the
        value/condition that means the dormant path is now LIVE."""
        self._append({"protocol": protocol, "chain": chain, "address": address,
                      "path_name": path_name, "switch_type": switch_type,
                      "switch": switch, "active_when": active_when,
                      "audit_ready_ref": audit_ready_ref, "note": note})

    def check(self, reader) -> list:
        """Read each switch LIVE; return the entries whose dormant path is now
        active — each is a promotion trigger with an audit already attached."""
        triggered = []
        for r in self._load():
            cid, addr = int(r["chain"]), r["address"]
            try:
                if r["switch_type"] == "storage_slot":
                    raw = reader.es.get_storage_at(cid, addr, r["switch"])
                    val = int(raw, 16)
                    active = _matches(val, r["active_when"])
                    observed = hex(val)
                elif r["switch_type"] == "view_selector":
                    res = reader.es.eth_call(cid, addr, r["switch"])
                    val = int(res, 16) if res and res != "0x" else 0
                    active = _matches(val, r["active_when"])
                    observed = hex(val)
                else:
                    continue
            except Exception as e:
                triggered.append({**r, "error": str(e)[:80]})
                continue
            if active:
                triggered.append({**r, "observed": observed, "status": "DORMANT PATH NOW LIVE"})
        return triggered


def _matches(val: int, active_when: str) -> bool:
    aw = active_when.strip()
    if aw in ("nonzero", "!=0", "true"):
        return val != 0
    if aw in ("zero", "==0", "false"):
        return val == 0
    if aw.startswith("=="):
        return val == int(aw[2:], 0)
    if aw.startswith(">"):
        return val > int(aw[1:], 0)
    return val != 0
