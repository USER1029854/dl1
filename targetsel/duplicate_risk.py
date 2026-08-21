"""Duplicate-risk pricing — the third term, P(someone already found it).

This quietly determines whether correct findings pay. Award size falls as the
number of finders rises, so a small target nobody watches can outrank a large
one everyone audits. We estimate from mechanical inputs and write one line.

Factors (each pushes P up):
  - number and recency of published audits
  - whether a competition ran, and how many entered
  - visible bounty engagement
  - whether the code is a fork of something heavily reviewed
  - how long the current bytecode has been deployed unchanged (longer = more
    eyes have passed; remaining bugs are genuinely hard -> higher duplicate P
    for the *easy* residue, so we cap the downside but keep it honest)

A FRESH change (recent upgrade / new deployment) is the strongest DOWNWARD
force on P: nobody has reviewed code that landed yesterday.
"""
from __future__ import annotations
from dataclasses import dataclass


@dataclass
class DupResult:
    probability: float
    factors: dict
    line: str


def _clamp(x: float) -> float:
    return max(0.03, min(0.97, x))


def estimate(prior_art: dict, *, deployment_age_days: float,
             days_since_change: float | None = None,
             open_competition: bool = False) -> DupResult:
    p = 0.15  # base: an unremarkable target nobody is specifically watching
    factors = {}

    audits = prior_art.get("published_audits", []) if prior_art else []
    n_aud = len(audits)
    p += min(n_aud, 5) * 0.09
    factors["published_audits"] = n_aud

    comps = prior_art.get("competitions", []) if prior_art else []
    if comps or open_competition:
        entrants = max([c.get("entrants_estimate", 50) for c in comps] + ([300] if open_competition else [50]))
        p += min(0.35, 0.10 + entrants / 1500.0)
        factors["competition_entrants"] = entrants
    if open_competition:
        factors["open_competition_now"] = True

    eng = (prior_art or {}).get("bounty_engagement", "unknown")
    p += {"high": 0.12, "medium": 0.06, "low": 0.0, "unknown": 0.03}.get(eng, 0.03)
    factors["bounty_engagement"] = eng

    if (prior_art or {}).get("fork_of_heavily_reviewed"):
        p += 0.10
        factors["fork_of_heavily_reviewed"] = True

    # deployment age: the longer unchanged, the more the easy residue is gone
    factors["deployment_age_days"] = round(deployment_age_days, 1)
    p += min(0.12, deployment_age_days / 365.0 * 0.06)

    # FRESHNESS discount — the whole point of the freshness/divergence selectors
    if days_since_change is not None:
        factors["days_since_change"] = round(days_since_change, 2)
        if days_since_change <= 2:
            p -= 0.45
        elif days_since_change <= 14:
            p -= 0.28
        elif days_since_change <= 45:
            p -= 0.12

    p = _clamp(p)
    if p < 0.25:
        verdict = "few others are likely on this — fresh/unreviewed surface"
    elif p < 0.55:
        verdict = "moderate overlap risk — price it in"
    else:
        verdict = "crowded — a correct finding here likely duplicates someone"
    line = f"{verdict} (P≈{p:.2f})"
    return DupResult(probability=round(p, 3), factors=factors, line=line)
