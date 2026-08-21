"""Hard exclusions — seconds to apply, whole engagements saved.

  - byte/skeleton-identical to a known-good template (unmodified clone)
  - currently inside an open competition scope (duplicate-splitting the pool)
  - ceiling below cost / no program (also caught by the gate; repeated here)
  - no live value and no live approvals (fails the downstream reachability gate)

Returns a list of triggered exclusions; empty means the candidate survives.
'Recently and thoroughly covered' is NOT a hard kill — it is priced by
duplicate_risk instead.
"""
from __future__ import annotations
import json
from dataclasses import dataclass
from typing import Optional

from . import bytecode as bc


@dataclass
class Exclusion:
    code: str
    reason: str


def load_known_good(path: str = "data/known_good_hashes.json") -> list:
    with open(path) as f:
        return json.load(f).get("entries", [])


def match_known_good(code: str, known_good: list) -> Optional[dict]:
    """True match if the implementation's exact-logic hash (metadata stripped)
    or its address-invariant skeleton matches a known-good template."""
    fp = bc.fingerprint(code)
    for e in known_good:
        field = e["match"]
        val = getattr(fp, field, None)
        if val and val == e["value"]:
            return e
    return None


def check_exclusions(impl_code: str, known_good: list, *,
                     open_competition: bool = False,
                     competition_name: str = "",
                     ceiling_usd: float = 0.0, est_cost_usd: float = 0.0,
                     has_program: bool = True,
                     live_value_usd: float = 0.0,
                     has_live_approvals: bool = False) -> list:
    out = []
    t=match_known_good(impl_code, known_good)
    if t:
        out.append(Exclusion("known-good-template",
                             f"impl matches {t['name']} ({t['match']}); unmodified clone"))
    if open_competition:
        out.append(Exclusion("open-competition",
                             f"inside open competition scope ({competition_name}); "
                             "revisit after it closes and fixes land"))
    if not has_program:
        out.append(Exclusion("no-program", "no payment venue"))
    elif ceiling_usd <= est_cost_usd:
        out.append(Exclusion("ceiling-below-cost",
                             f"ceiling ${ceiling_usd:,.0f} <= cost ${est_cost_usd:,.0f}"))
    if live_value_usd <= 0 and not has_live_approvals:
        out.append(Exclusion("no-live-value", "no funds held and no live approvals"))
    return out
