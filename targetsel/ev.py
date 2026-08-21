"""Expected-value model.

    EV = P(bug) x P(find) x P(nobody-first) x payout  -  cost

This stage moves the 1st, 3rd, and 4th terms (the audit moves the 2nd). Every
selector, gate, and duplicate-risk estimate feeds exactly one term, and we say
which. Numbers are deliberately coarse — the point is a *consistent ordering*
of the queue, not false precision.
"""
from __future__ import annotations
from dataclasses import dataclass, asdict


@dataclass
class EVBreakdown:
    p_bug: float            # P(a live, unfound bug exists here) — moved by selectors (term 1)
    p_find: float           # P(the audit finds it) — moved downstream; upstream we only
                            #   discount it when code is unverified+undecompilable (term 2)
    p_nobody_first: float   # 1 - duplicate_risk — moved by program/coverage selection (term 3)
    payout_usd: float       # expected payout given ceiling x severity realization (term 4)
    cost_usd: float         # estimated audit cost to subtract
    expected_value_usd: float
    rank_score: float       # EV, floored at a small epsilon so ties break on p_bug

    def to_dict(self) -> dict:
        return asdict(self)


def severity_realized_payout(ceiling_usd: float, floor_usd: float,
                             selector_strength: float) -> float:
    """Expected payout. A hard mechanical hit (unreviewed delta in a value path,
    a missing fix from a known incident) skews the severity distribution toward
    the ceiling; a soft signal skews toward the floor. Linear interpolation in
    log-space between floor and ceiling, weighted by selector strength, times a
    conservative realization factor (not every valid finding pays the max)."""
    if ceiling_usd <= 0:
        return 0.0
    floor = max(floor_usd, 1.0)
    ceiling = max(ceiling_usd, floor)
    # geometric interpolation floor->ceiling by strength
    import math
    frac = max(0.0, min(1.0, selector_strength))
    payout = math.exp(math.log(floor) + frac * (math.log(ceiling) - math.log(floor)))
    realization = 0.45  # awards land below the headline max far more often than at it
    return payout * realization


def compute_ev(p_bug: float, p_nobody_first: float, ceiling_usd: float,
               floor_usd: float, selector_strength: float, cost_usd: float,
               code_readable: bool = True) -> EVBreakdown:
    p_find = 0.6 if code_readable else 0.2  # upstream discount only; audit owns this term
    payout = severity_realized_payout(ceiling_usd, floor_usd, selector_strength)
    ev = p_bug * p_find * p_nobody_first * payout - cost_usd
    return EVBreakdown(
        p_bug=round(p_bug, 4),
        p_find=round(p_find, 4),
        p_nobody_first=round(p_nobody_first, 4),
        payout_usd=round(payout, 2),
        cost_usd=round(cost_usd, 2),
        expected_value_usd=round(ev, 2),
        rank_score=round(ev, 2),
    )
