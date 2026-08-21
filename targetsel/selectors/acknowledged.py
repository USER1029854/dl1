"""Selector #4 — acknowledged-but-unfixed findings.

Audit/competition reports contain issues judged valid then declined, disputed,
or acknowledged. Documented, public, still live. Most hunters skip them BECAUSE
they are disclosed. The question is never 'does the bug exist' (it does) but
whether the deployment has since DRIFTED to raise its severity, or now COMPOSES
with something newer.

Runnable core: for each register entry, confirm the marker is still live on-chain
(a selector still present, a storage slot / param still set the flagged way) and
whether the implementation changed since the finding (drift = re-price upward).
Moves term 1 (a known-live bug) with a low duplicate discount already priced.
"""
from __future__ import annotations
from typing import Optional

from .. import bytecode as bc
from ..dossier import SelectorSignal


def run(reader, entry: dict) -> SelectorSignal:
    """entry: {id, description, chain, address, marker_type, marker, severity,
               status, since_impl?}
       marker_type in {selector, storage_slot, impl_changed}."""
    cid = int(entry["chain"])
    addr = entry["address"]
    impl, method = reader.resolve_impl(cid, addr)
    target = impl or addr
    still_live, detail = None, ""

    mt = entry.get("marker_type")
    if mt == "selector":
        code = reader.get_code(cid, target)
        still_live = bc.contains_selector(code, entry["marker"])
        detail = f"selector {entry['marker']} {'present' if still_live else 'absent'}"
    elif mt == "storage_slot":
        raw = reader.es.get_storage_at(cid, addr, entry["marker"]) if hasattr(reader, "es") \
              else None
        still_live = raw is not None and int(raw, 16) == int(entry.get("expected", "0x0"), 16)
        detail = f"slot {entry['marker']} = {raw}"
    else:
        still_live = None
        detail = "no on-chain marker to re-check; relies on report validity"

    drifted = False
    since = entry.get("since_impl")
    if since and impl and since.lower() != impl.lower():
        drifted = True

    fired = (still_live is not False)  # fire unless we proved it's gone
    strength = 0.7 if drifted else 0.55
    basis = (f"acknowledged finding {entry.get('id')} ({entry.get('severity','?')}) still live: "
             f"{detail}" + ("; IMPL DRIFTED since disclosure -> re-price severity" if drifted else ""))
    return SelectorSignal(
        selector="acknowledged-unfixed",
        fired=fired,
        computed={"finding_id": entry.get("id"), "description": entry.get("description"),
                  "status": entry.get("status"), "chain_id": cid, "impl": target,
                  "still_live": still_live, "impl_drifted_since": drifted, "detail": detail},
        strength=round(strength, 3),
        rank_basis=basis,
    )
