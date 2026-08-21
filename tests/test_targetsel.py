"""Offline unit tests (no network, no API key) — safe for CI.

The bulk of the logic is exercised by targetsel._selftest.run(); we wrap it and
add a few focused assertions on the pieces most likely to regress.
"""
import math
import pytest

from targetsel import bytecode as bc
from targetsel._selftest import run as selftest_run
from targetsel.duplicate_risk import estimate
from targetsel.ev import compute_ev, severity_realized_payout
from targetsel.exclusions import match_known_good


def test_selftest_suite():
    selftest_run()  # asserts internally


def test_skeleton_address_invariant():
    a = "0x363d3d373d3d3d363d73" + "aa" * 20 + "5af43d82803e903d91602b57fd5bf3"
    b = "0x363d3d373d3d3d363d73" + "42" * 20 + "5af43d82803e903d91602b57fd5bf3"
    assert bc.fingerprint(a).skeleton_hash == bc.fingerprint(b).skeleton_hash
    assert bc.fingerprint(a).raw_hash != bc.fingerprint(b).raw_hash


def test_metadata_strip_only_when_valid():
    body = "60" * 8                       # 8 bytes of code
    cbor = "a2646970667358221220" + "cd" * 32   # 42-byte CBOR section
    meta = cbor + "002a"                  # 2-byte length field encodes 0x2a = 42
    assert len(bc.strip_metadata("0x" + body + meta)) == 8
    # a length field that does not validate against a CBOR marker -> unchanged
    assert len(bc.strip_metadata("0x" + body)) == 8


def test_duplicate_risk_direction():
    heavy = {"published_audits": [1, 2, 3, 4, 5], "bounty_engagement": "high"}
    thin = {"published_audits": [], "bounty_engagement": "low"}
    assert estimate(heavy, deployment_age_days=900).probability > \
           estimate(thin, deployment_age_days=900).probability
    assert estimate(heavy, deployment_age_days=900, days_since_change=1).probability < \
           estimate(heavy, deployment_age_days=900).probability


def test_ev_monotonic_and_payout_bounds():
    lo = compute_ev(0.1, 0.4, 1_000_000, 10_000, 0.3, 1500)
    hi = compute_ev(0.5, 0.9, 1_000_000, 10_000, 0.9, 1500)
    assert hi.rank_score > lo.rank_score
    p_floor = severity_realized_payout(1_000_000, 10_000, 0.0)
    p_ceil = severity_realized_payout(1_000_000, 10_000, 1.0)
    assert p_floor < p_ceil <= 1_000_000


def test_known_good_requires_exact_match():
    a = "0x363d3d373d3d3d363d73" + "aa" * 20 + "5af43d82803e903d91602b57fd5bf3"
    kg = [{"name": "x", "match": "skeleton_hash", "value": bc.fingerprint(a).skeleton_hash}]
    assert match_known_good(a, kg) is not None
    assert match_known_good("0x6001600155", kg) is None
