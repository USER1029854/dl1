"""Selector #5 — funded but unaudited.

Value above the program's severity floor with no published audit. Rarer than it
was, still present on newer chains/categories. Cheap where you can join a value
source against a coverage source. Moves term 1 (unreviewed) and term 3 (thin
coverage = few competitors).
"""
from __future__ import annotations
from ..dossier import SelectorSignal


def run(live_value_usd: float, floor_usd: float, prior_art: dict,
        verified: bool = True) -> SelectorSignal:
    n_audits = len(prior_art.get("published_audits", [])) if prior_art else 0
    funded = live_value_usd >= max(floor_usd, 1.0)
    unaudited = n_audits == 0
    fired = funded and unaudited
    # more value with zero coverage = stronger; unverified adds risk but also cost
    strength = 0.0
    if fired:
        import math
        strength = min(0.8, 0.4 + math.log10(max(10.0, live_value_usd)) * 0.06)
    basis = (f"holds ${live_value_usd:,.0f} (>= floor ${floor_usd:,.0f}) with {n_audits} published audits"
             if fired else
             f"not funded-and-unaudited (value ${live_value_usd:,.0f}, {n_audits} audits)")
    return SelectorSignal(
        selector="funded-unaudited",
        fired=fired,
        computed={"live_value_usd": round(live_value_usd, 2), "published_audits": n_audits,
                  "verified": verified},
        strength=round(strength, 3),
        rank_basis=basis,
    )
