"""Selector #2 — fork propagation after an incident.

When an exploit lands, the same defect exists in every fork of that codebase,
and most forks never learn. The window is short (hours-to-days), so this runs as
an ALERTING job on incident feeds, not a periodic sweep.

Runnable core (this function): given an incident descriptor and a candidate list
(the feed's job to produce, via bytecode/source similarity search), check EACH
candidate for the SPECIFIC fix rather than the general class:
  - similarity to the vulnerable code (skeleton match or opcode k-gram Jaccard)
  - presence of the fix (a fix function selector, or the patched skeleton hash)
Rank by: fix ABSENT and deployment holds value. Moves terms 1 and 3 (latency).
"""
from __future__ import annotations
from typing import Optional

from .. import bytecode as bc
from ..dossier import SelectorSignal


def run(reader, incident: dict, candidate: dict,
        sim_threshold: float = 0.6) -> SelectorSignal:
    """incident: {name, vulnerable_code?|vulnerable_skeleton_hash?, fix_selector?,
                  fixed_skeleton_hash?, ref_url?}
       candidate: {chain, address}"""
    cid = int(candidate["chain"])
    addr = candidate["address"]
    impl, method = reader.resolve_impl(cid, addr)
    target = impl or addr
    code = reader.get_code(cid, target)
    fp = bc.fingerprint(code)

    sim = None
    if incident.get("vulnerable_code"):
        vb = bc.strip_metadata(incident["vulnerable_code"])
        sim = bc.jaccard_opcode(bc.strip_metadata(code), vb)
        similar = sim >= sim_threshold
    elif incident.get("vulnerable_skeleton_hash"):
        similar = fp.skeleton_hash == incident["vulnerable_skeleton_hash"]
    else:
        similar = False

    fix_present = None
    if incident.get("fix_selector"):
        fix_present = bc.contains_selector(code, incident["fix_selector"])
    elif incident.get("fixed_skeleton_hash"):
        fix_present = fp.skeleton_hash == incident["fixed_skeleton_hash"]

    fired = bool(similar and fix_present is False)
    strength = 0.9 if fired else (0.4 if similar and fix_present is None else 0.0)
    if fired:
        basis = (f"fork of {incident.get('name','incident')} codebase, similarity "
                 f"{'exact-skeleton' if sim is None else f'{sim:.2f}'}, and the fix is ABSENT")
    elif similar and fix_present is None:
        basis = f"similar to {incident.get('name','incident')} but fix state UNKNOWN (no fix marker supplied)"
    elif similar:
        basis = f"similar to {incident.get('name','incident')} but fix is PRESENT (patched) -> skip"
    else:
        basis = f"not similar to {incident.get('name','incident')} codebase"
    return SelectorSignal(
        selector="fork-propagation",
        fired=fired,
        computed={"incident": incident.get("name"), "ref": incident.get("ref_url"),
                  "chain_id": cid, "impl": target, "similarity": sim,
                  "similar": similar, "fix_present": fix_present,
                  "current_skeleton": fp.skeleton_hash},
        strength=round(strength, 3),
        rank_basis=basis,
    )
