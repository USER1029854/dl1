"""Selector #6 — configuration / implementation drift across deployments.

When one system is deployed on several chains, its implementation *logic* should
be identical everywhere. Compute the address-invariant skeleton hash of each
chain's implementation and group. More than one group => drift: the minority
group is either un-upgraded (missing a fix applied elsewhere) or a chain-specific
variant nobody reconciled. Source review cannot see this by construction.

Moves term 1 (P a bug exists in the odd-one-out) and term 3 (cross-chain gaps
are under-watched vs the mainnet deployment everyone audits).

Resilient by design: a deployment that cannot be read from any source is
recorded as 'unreadable' and excluded from the comparison, never crashing the
selector — but it is surfaced, because an unreadable value path raises cost.
"""
from __future__ import annotations
from collections import defaultdict

from .. import bytecode as bc, chains
from ..dossier import SelectorSignal


def run(reader, deployments: list) -> SelectorSignal:
    per, unreadable = [], []
    groups = defaultdict(list)
    for d in deployments:
        cid = int(d["chain"])
        addr = d["address"]
        try:
            impl, method = reader.resolve_impl(cid, addr)
            target = impl or addr
            code = reader.get_code(cid, target)
            fp = bc.fingerprint(code)
            if fp.is_empty:
                unreadable.append({"chain": chains.by_id(cid).name, "proxy": addr,
                                   "reason": "no bytecode returned"})
                continue
            rec = {"chain": chains.by_id(cid).name, "chain_id": cid, "proxy": addr,
                   "impl": target, "resolution": method,
                   "skeleton": fp.skeleton_hash, "nometa": fp.nometa_hash, "len": fp.length}
            per.append(rec)
            groups[fp.skeleton_hash].append(rec)
        except Exception as e:
            unreadable.append({"chain": chains.by_id(cid).name, "proxy": addr,
                               "reason": type(e).__name__ + ": " + str(e)[:80]})

    n_groups = len(groups)
    fired = n_groups > 1
    ordered = sorted(groups.values(), key=len, reverse=True)
    majority = ordered[0] if ordered else []
    minority = [r for g in ordered[1:] for r in g]
    # Strength peaks when there is a LONE odd-one-out (a version lag / missing
    # fix) and decays toward a balanced split (which usually means an intended
    # architectural variant, e.g. an L1 vs L2 implementation family).
    strength = 0.0
    likely_intended_variant = False
    if fired and per:
        isolation = (len(majority) - len(minority)) / max(1, len(per))  # 1.0 = lone laggard
        strength = max(0.25, min(0.85, 0.30 + 0.55 * max(0.0, isolation)))
        # balanced split across >=2 sizeable groups -> smells like intended variants
        sizes = sorted((len(g) for g in ordered), reverse=True)
        if len(sizes) >= 2 and sizes[1] >= 2 and (sizes[0] - sizes[1]) <= 1:
            likely_intended_variant = True
            strength = min(strength, 0.4)
    if fired:
        cav = "  [balanced split -> likely INTENDED variant, price low]" if likely_intended_variant else \
              "  [lone odd-one-out -> possible version lag / missing fix]"
        basis = (f"impl skeleton differs across {len(per)} readable deployments: "
                 f"{n_groups} distinct logic groups; minority = {[r['chain'] for r in minority]}" + cav)
    else:
        basis = f"impl skeleton identical across {len(per)} readable deployments (in sync — no drift)"
    return SelectorSignal(
        selector="config-drift",
        fired=fired,
        computed={
            "readable_deployments": per,
            "unreadable_deployments": unreadable,
            "distinct_logic_groups": n_groups,
            "majority_chains": [r["chain"] for r in majority],
            "minority_deployments": minority,
            "likely_intended_variant": likely_intended_variant,
        },
        strength=round(strength, 3),
        rank_basis=basis,
    )
