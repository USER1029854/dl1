"""Selector #3 — freshness windows (new deploys / just-upgraded proxies).

An upgrade is a fresh, unreviewed value path landing on top of live money — the
exact conjunction we want, and time-boxed by construction. Three ways to fire,
strongest first:

  A. proxy impl slot CHANGED vs the last monitor snapshot (a live upgrade event)
  B. current impl != the audited reference impl (drifted from what was reviewed)
  C. current impl was DEPLOYED within `fresh_window_days` (first-run-capable:
     reads the impl's own creation time; a recently-deployed impl is fresh code)

Moves term 1 (fresh code is likelier to hold a live bug) and term 3 (the window
is hours-to-days, before competition coverage arrives).
"""
from __future__ import annotations
from typing import Optional


def _impl_age_days(reader, chain_id: int, impl: str, now_ts: int) -> Optional[float]:
    try:
        cc = reader.get_contract_creation(chain_id, impl)
        if cc and cc.get("timestamp"):
            return (now_ts - int(cc["timestamp"])) / 86400.0
    except Exception:
        return None
    return None


def run(reader, chain_id: int, proxy: str, now_ts: int,
        prev_impl: Optional[str] = None,
        reference_impl: Optional[str] = None,
        fresh_window_days: float = 30.0):
    from ..dossier import SelectorSignal
    curr_impl, method = reader.resolve_impl(chain_id, proxy)
    target = curr_impl or proxy
    age = _impl_age_days(reader, chain_id, target, now_ts)
    computed = {"chain_id": chain_id, "proxy": proxy, "current_impl": curr_impl,
                "resolution": method, "impl_age_days": None if age is None else round(age, 2)}
    fired, strength, basis = False, 0.0, "no baseline, no reference, impl not fresh"

    if prev_impl and curr_impl and prev_impl.lower() != curr_impl.lower():
        fired, strength = True, 0.9
        computed["previous_impl"] = prev_impl
        basis = f"proxy impl CHANGED {prev_impl} -> {curr_impl} since last snapshot (live upgrade)"
    elif reference_impl and curr_impl and reference_impl.lower() != curr_impl.lower():
        fired, strength = True, 0.7
        computed["audited_reference_impl"] = reference_impl
        basis = f"current impl {curr_impl} != audited reference {reference_impl}"
    elif age is not None and age <= fresh_window_days:
        fired = True
        # fresher => stronger, up to 0.8 for something deployed today
        strength = round(min(0.8, 0.8 - 0.5 * (age / fresh_window_days)), 3)
        basis = f"impl deployed {age:.1f}d ago (<= {fresh_window_days:.0f}d window) — fresh, thin coverage"

    return SelectorSignal(selector="freshness", fired=fired, computed=computed,
                          strength=strength, rank_basis=basis)
