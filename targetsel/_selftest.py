"""Offline self-test — pure logic, no network, no key required.

Validates the parts that must be correct regardless of live data: bytecode
fingerprinting, template exclusions, duplicate-risk direction, EV monotonicity,
gate ordering, and the fix-presence checks the fork/acknowledged selectors use.
"""
from __future__ import annotations

from . import bytecode as bc
from .exclusions import match_known_good, check_exclusions
from .duplicate_risk import estimate as dup
from .ev import compute_ev
from .selectors import fork_propagation, funded_unaudited


class _MockReader:
    """Deterministic in-memory reader for selector tests."""
    def __init__(self, impls=None, codes=None, verified=None):
        self.impls = impls or {}
        self.codes = codes or {}
        self.verified = verified or {}
    def resolve_impl(self, cid, addr):
        return self.impls.get((cid, addr.lower()), (None, "not-a-proxy"))
    def get_code(self, cid, addr):
        return self.codes.get((cid, addr.lower()), "0x")
    def is_verified(self, cid, addr):
        return self.verified.get((cid, addr.lower()), False)


def _check(name, cond):
    print(f"  [{'PASS' if cond else 'FAIL'}] {name}")
    assert cond, name


def run():
    print("## targetsel selftest (offline)")

    # bytecode: metadata stripping + skeleton invariance
    addr_a = "0x363d3d373d3d3d363d73" + "aa"*20 + "5af43d82803e903d91602b57fd5bf3"
    addr_b = "0x363d3d373d3d3d363d73" + "11"*20 + "5af43d82803e903d91602b57fd5bf3"
    _check("1167 skeleton is address-invariant",
           bc.fingerprint(addr_a).skeleton_hash == bc.fingerprint(addr_b).skeleton_hash)
    _check("1167 raw differs by address",
           bc.fingerprint(addr_a).raw_hash != bc.fingerprint(addr_b).raw_hash)
    body = "60"*10
    meta = "a2646970667358221220" + "cd"*32 + "64736f6c6343000812" + "0033"
    full = "0x" + body + meta
    _check("metadata trailer is stripped",
           len(bc.strip_metadata(full)) == len(body) // 2)
    _check("contains_selector finds PUSH4 selector",
           bc.contains_selector("0x63aabbccdd00", "aabbccdd"))
    _check("contains_selector negative", not bc.contains_selector("0x6300000000", "deadbeef"))

    # exclusions: known-good template match
    kg = [{"name": "X", "match": "skeleton_hash", "value": bc.fingerprint(addr_a).skeleton_hash}]
    _check("known-good skeleton match fires", match_known_good(addr_b, kg) is not None)
    _check("known-good miss", match_known_good("0x6001600101", kg) is None)
    ex = check_exclusions("0x6001", [], has_program=False, live_value_usd=0)
    _check("no-program + no-value => 2 exclusions", len(ex) == 2)

    # duplicate risk: fresh change lowers P; many audits raise it
    heavy = {"published_audits": [1,2,3,4,5], "bounty_engagement": "high"}
    thin = {"published_audits": [], "bounty_engagement": "low"}
    _check("heavy coverage => higher dup than thin",
           dup(heavy, deployment_age_days=800).probability > dup(thin, deployment_age_days=800).probability)
    _check("fresh change lowers dup",
           dup(heavy, deployment_age_days=800, days_since_change=1).probability <
           dup(heavy, deployment_age_days=800).probability)

    # EV monotonicity
    lo = compute_ev(0.2, 0.5, 1_000_000, 10_000, 0.4, 1500)
    hi = compute_ev(0.5, 0.9, 1_000_000, 10_000, 0.8, 1500)
    _check("EV rises with p_bug, p_nobody_first, strength", hi.rank_score > lo.rank_score)
    _check("unreadable code lowers p_find",
           compute_ev(0.3,0.6,1e6,1e4,0.5,1500, code_readable=False).p_find <
           compute_ev(0.3,0.6,1e6,1e4,0.5,1500, code_readable=True).p_find)

    # fork-propagation: fix ABSENT on similar code fires; PRESENT does not
    vuln = "0x" + "60"*40
    mr = _MockReader(codes={(1, "0xaaa"): vuln, (1, "0xbbb"): vuln + "63deadbeef"})
    inc = {"name": "demo", "vulnerable_code": vuln, "fix_selector": "deadbeef"}
    s_abs = fork_propagation.run(mr, inc, {"chain": 1, "address": "0xaaa"})
    s_pre = fork_propagation.run(mr, inc, {"chain": 1, "address": "0xbbb"})
    _check("fork: fix absent + similar => fired", s_abs.fired and s_abs.strength > 0.8)
    _check("fork: fix present => not fired", not s_pre.fired)

    # funded-unaudited
    _check("funded+unaudited fires",
           funded_unaudited.run(5_000_000, 10_000, {"published_audits": []}).fired)
    _check("funded+audited does not fire",
           not funded_unaudited.run(5_000_000, 10_000, {"published_audits": [1]}).fired)

    print("## all selftest checks passed")
