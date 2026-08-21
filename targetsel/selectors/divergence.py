"""Selector #1 — divergence from the audited commit.

The strongest available signal, almost nobody runs it at population scale. Where
they differ, the delta is code reviewed by nobody. Exact reproduction (compile
the audited commit with stated settings, diff runtime bytecode) is often
impossible here — metadata hashes, optimizer settings, library linking — so we
implement the task's stated fallbacks and RECORD WHICH METHOD was used:

  method A "deployed-vs-audited-deployment": compare current impl runtime code
           against the runtime code at the audited commit's own deployment
           (a reference_impl address).
  method B "reference-hash": compare against a supplied audited skeleton/nometa
           hash.
  method C "verification-degraded": no reference; if the deployed impl is not
           verified, the code was reviewed by nobody in public -> flag and raise
           cost; if verified, we cannot compute a delta and say so.

Rank by size and LOCATION of the delta: a change that alters the code length /
skeleton (logic) outranks one that only moves metadata. Moves term 1.
"""
from __future__ import annotations
from typing import Optional

from .. import bytecode as bc
from ..dossier import SelectorSignal


def run(reader, chain_id: int, proxy_or_impl: str,
        reference_impl: Optional[str] = None,
        reference_nometa_hash: Optional[str] = None,
        reference_skeleton_hash: Optional[str] = None) -> SelectorSignal:
    impl, method = reader.resolve_impl(chain_id, proxy_or_impl)
    target = impl or proxy_or_impl
    code = reader.get_code(chain_id, target)
    fp = bc.fingerprint(code)
    verified = False
    try:
        verified = reader.is_verified(chain_id, target)
    except Exception:
        pass

    computed = {"chain_id": chain_id, "impl": target, "impl_resolution": method,
                "verified": verified, "current": fp.to_dict()}
    fired, strength, basis, used = False, 0.0, "", ""

    if reference_impl:
        used = "deployed-vs-audited-deployment"
        ref_code = reader.get_code(chain_id, reference_impl)
        rfp = bc.fingerprint(ref_code)
        computed["reference_impl"] = reference_impl
        computed["reference"] = rfp.to_dict()
        logic_changed = fp.skeleton_hash != rfp.skeleton_hash
        exact_changed = fp.nometa_hash != rfp.nometa_hash
        if logic_changed or exact_changed:
            fired = True
            dlen = fp.length - rfp.length
            # a skeleton (logic) change outranks a metadata-only change
            strength = 0.85 if logic_changed else 0.45
            basis = (f"deployed impl differs from audited reference "
                     f"({'LOGIC changed, ' if logic_changed else 'metadata-only, '}"
                     f"len delta {dlen:+d}B) via {used}")
        else:
            basis = f"deployed impl == audited reference (no delta) via {used}"
    elif reference_nometa_hash or reference_skeleton_hash:
        used = "reference-hash"
        logic_changed = bool(reference_skeleton_hash) and fp.skeleton_hash != reference_skeleton_hash
        exact_changed = bool(reference_nometa_hash) and fp.nometa_hash != reference_nometa_hash
        if logic_changed or exact_changed:
            fired = True
            strength = 0.8 if logic_changed else 0.4
            basis = f"deployed impl hash != audited hash via {used}"
        else:
            basis = f"deployed impl hash == audited hash via {used}"
    else:
        used = "verification-degraded"
        if not verified:
            fired = True
            strength = 0.5
            basis = ("no audited reference supplied AND deployed impl is UNVERIFIED "
                     "-> reviewed by nobody in public; raises cost (needs decompilation)")
        else:
            basis = ("no audited reference supplied; impl is verified but delta "
                     "cannot be computed without the audited commit -> supply reference_impl")
    computed["method"] = used
    return SelectorSignal(selector="divergence", fired=fired, computed=computed,
                          strength=round(strength, 3), rank_basis=basis)
