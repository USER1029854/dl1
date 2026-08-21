"""Orchestrator: assess a watchlist protocol into a dossier, and rank the queue.

Order of operations mirrors the task: economic gate first (cheapest), then hard
exclusions, then the mechanical selectors, then duplicate-risk pricing, then EV.
A target enters the queue only if the gate passes, no hard exclusion fires, and
at least one selector fired (a selector MUST fire mechanically — nothing is
promoted on vibes). Everything considered-and-rejected is logged too.
"""
from __future__ import annotations
import json
import os
from typing import Optional

from . import chains
from .reader import ChainReader
from .prices import Prices
from .economic_gate import apply_gate, find_program
from .exclusions import check_exclusions
from .duplicate_risk import estimate as estimate_dup
from .ev import compute_ev
from .dossier import (Dossier, ContractRef, SelectorSignal, DuplicateRisk)
from . import bytecode as bc
from .selectors import config_drift, freshness, funded_unaudited


def estimate_cost_usd(n_contracts: int, verified_ratio: float, n_chains: int) -> float:
    """Rough audit cost so the queue is worked by EV. Base engagement + per
    contract + a decompilation surcharge for unverified code + cross-chain fan-out."""
    base = 400.0
    per_contract = 120.0 * n_contracts
    decompile = 900.0 * (1.0 - verified_ratio) * max(1, n_contracts)
    fanout = 80.0 * max(0, n_chains - 1)
    return round(base + per_contract + decompile + fanout, 2)


def _contract_refs(reader: ChainReader, deployments: list) -> list:
    refs = []
    verified_hits = 0
    for d in deployments:
        cid = int(d["chain"]); addr = d["address"]
        try:
            impl, method = reader.resolve_impl(cid, addr)
        except Exception:
            impl, method = None, "unresolved"
        target = impl or addr
        try:
            code = reader.get_code(cid, target)
        except Exception:
            code = "0x"
        try:
            verified = reader.is_verified(cid, target)
        except Exception:
            verified = False
        verified_hits += 1 if verified else 0
        fp = bc.fingerprint(code)
        refs.append(ContractRef(
            chain_id=cid, chain=chains.by_id(cid).name, address=addr,
            role=d.get("role", ""), is_proxy=bool(impl), implementation=impl,
            impl_resolution_method=method, verified=verified,
            decompilable=not fp.is_empty, code_fingerprint=fp.to_dict()))
    ratio = verified_hits / max(1, len(deployments))
    return refs, ratio


def assess_protocol(reader: ChainReader, prices: Prices, prot: dict, ctx: dict,
                    now_ts: int) -> dict:
    """Returns {promote: bool, dossier|reason, signals}."""
    name = prot["name"]
    program_key = prot.get("program", name)   # watchlist maps protocol -> program venue
    programs = ctx["programs"]
    known_good = ctx["known_good"]
    prog = find_program(programs, program_key)
    prior_art = ctx["prior_art"].get(name, {})

    deployments = prot.get("deployments", [])
    value_addresses = prot.get("value_addresses", [])

    refs, verified_ratio = _contract_refs(reader, deployments)
    n_chains = len({d["chain"] for d in deployments})
    est_cost = estimate_cost_usd(len(deployments), verified_ratio, n_chains)

    # 1) economic gate
    gate = apply_gate(reader, prices, program_key, programs, value_addresses, est_cost,
                      in_scope=prot.get("scope_status", "unknown"))

    # 2) hard exclusions (check the primary/mainnet impl code)
    primary_code = "0x"
    if refs:
        p = refs[0]
        try:
            primary_code = reader.get_code(p.chain_id, p.implementation or p.address)
        except Exception:
            primary_code = "0x"
    excl = check_exclusions(
        primary_code, known_good,
        open_competition=prot.get("open_competition", False),
        competition_name=prot.get("competition_name", ""),
        ceiling_usd=gate.ceiling_usd, est_cost_usd=est_cost,
        has_program=bool(prog), live_value_usd=gate.live_value_usd,
        has_live_approvals=prot.get("has_live_approvals", False))

    if not gate.passed:
        return {"promote": False, "reason": "gate failed: " + "; ".join(gate.failures),
                "selector": "economic-gate", "gate": gate, "est_cost": est_cost}
    if excl:
        return {"promote": False, "reason": "excluded: " + "; ".join(e.reason for e in excl),
                "selector": excl[0].code, "gate": gate, "est_cost": est_cost}

    # 3) selectors
    signals = []
    if len(deployments) > 1:
        signals.append(config_drift.run(reader, deployments))
    for d in deployments:
        if d.get("watch_proxy"):
            prev = ctx.get("prev_snapshot", {}).get(f"{d['chain']}:{d['address'].lower()}")
            sig = freshness.run(reader, int(d["chain"]), d["address"], now_ts,
                                prev_impl=prev, reference_impl=d.get("reference_impl"),
                                fresh_window_days=ctx.get("fresh_window_days", 30.0))
            signals.append(sig)
    signals.append(funded_unaudited.run(gate.live_value_usd, gate.severity_floor_usd,
                                        prior_art, verified=verified_ratio > 0.5))

    fired = [s for s in signals if s.fired]
    if not fired:
        return {"promote": False, "reason": "no selector fired (mechanical)",
                "selector": "none", "gate": gate, "est_cost": est_cost,
                "signals": signals}

    primary = max(fired, key=lambda s: s.strength)
    others = [s for s in fired if s is not primary]

    # 4) duplicate risk
    age_days = 3650.0
    if refs:
        try:
            cc = reader.get_contract_creation(refs[0].chain_id, refs[0].address)
            if cc and cc.get("timestamp"):
                age_days = (now_ts - int(cc["timestamp"])) / 86400.0
        except Exception:
            pass
    days_since_change = None
    for s in fired:
        if s.selector == "freshness" and s.computed.get("impl_age_days") is not None:
            days_since_change = s.computed["impl_age_days"]
    dup = estimate_dup(prior_art, deployment_age_days=age_days,
                       days_since_change=days_since_change,
                       open_competition=prot.get("open_competition", False))

    # 5) EV
    p_bug = round(0.04 + 0.45 * primary.strength, 4)
    code_readable = verified_ratio > 0.5 or any(r.decompilable for r in refs)
    ev = compute_ev(p_bug=p_bug, p_nobody_first=1 - dup.probability,
                    ceiling_usd=gate.ceiling_usd, floor_usd=gate.severity_floor_usd,
                    selector_strength=primary.strength, cost_usd=est_cost,
                    code_readable=code_readable)

    min_ev = ctx.get("min_ev", 0.0)
    if ev.expected_value_usd <= min_ev:
        return {"promote": False,
                "reason": (f"sub-threshold EV ${ev.expected_value_usd:,.0f} "
                           f"(dup-risk {dup.probability:.2f}, payout≈${ev.payout_usd:,.0f}, "
                           f"cost≈${est_cost:,.0f}) — correct to skip a crowded/low-yield target"),
                "selector": primary.selector, "gate": gate, "est_cost": est_cost,
                "signals": signals, "ev": ev, "dup": dup}

    ranking_basis = f"{primary.selector} fired (strength {primary.strength:.2f}); " \
                    f"dup-risk {dup.probability:.2f}; EV ${ev.expected_value_usd:,.0f}"

    dossier = Dossier(
        target_id=f"{name}",
        protocol=name,
        contracts=refs,
        economic=gate,
        primary_selector=primary,
        other_signals=others,
        duplicate_risk=DuplicateRisk(probability=dup.probability, factors=dup.factors, line=dup.line),
        value_model_hypothesis=" ".join(prot.get("value_model", "").split()),
        estimated_cost_usd=est_cost,
        ev=ev,
        ranking_basis=ranking_basis,
        prior_art=prior_art,
        incidents=prot.get("incidents", []),
        created_at=ctx.get("ts_iso", ""),
    )
    return {"promote": True, "dossier": dossier, "gate": gate, "est_cost": est_cost,
            "signals": signals}


def rank_queue(dossiers: list) -> list:
    return sorted(dossiers, key=lambda d: d.ev.rank_score, reverse=True)
