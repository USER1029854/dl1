"""Consolidated candidates report.

One clear file listing every watchlist candidate with its full address pool
(entry-point proxies resolved to implementations, per chain), the value-holding
addresses and their live balances, the economic-gate numbers, every selector
signal (fired or not), duplicate risk, EV, prior art, and the promote/reject
decision. Emitted as Markdown (review) and JSON (machine). Read-only.
"""
from __future__ import annotations
import json
from typing import Optional

from . import chains
from .economic_gate import apply_gate, find_program
from .duplicate_risk import estimate as estimate_dup
from .ev import compute_ev
from .selectors import config_drift, freshness, funded_unaudited
from .pipeline import _contract_refs, estimate_cost_usd


def collect(reader, prices, prot: dict, ctx: dict, now_ts: int) -> dict:
    name = prot["name"]
    program_key = prot.get("program", name)
    prog = find_program(ctx["programs"], program_key)
    prior_art = ctx["prior_art"].get(name, {})
    deployments = prot.get("deployments", [])
    value_addresses = prot.get("value_addresses", [])

    refs, verified_ratio = _contract_refs(reader, deployments)
    n_chains = len({int(d["chain"]) for d in deployments})
    est_cost = estimate_cost_usd(len(deployments), verified_ratio, n_chains)

    gate = apply_gate(reader, prices, program_key, ctx["programs"], value_addresses,
                      est_cost, in_scope=prot.get("scope_status", "unknown"))

    # merge watchlist value-address notes with the gate's live-read amounts
    notes = {(int(v["chain"]), v["address"].lower(), v.get("symbol", "")): v.get("note", "")
             for v in value_addresses}
    value_pool = []
    for src in gate.live_value_sources:
        if "note" in src and "address" not in src:
            value_pool.append({"unpriced_note": src.get("detail", src.get("note"))})
            continue
        key = (int(src["chain"]), str(src["address"]).lower(), src.get("asset", ""))
        value_pool.append({**src, "note": notes.get(key, "")})

    # every selector, fired or not
    signals = []
    if len(deployments) > 1:
        signals.append(config_drift.run(reader, deployments))
    for d in deployments:
        if d.get("watch_proxy"):
            prev = ctx.get("prev_snapshot", {}).get(f"{int(d['chain'])}:{d['address'].lower()}")
            signals.append(freshness.run(reader, int(d["chain"]), d["address"], now_ts,
                                         prev_impl=prev, reference_impl=d.get("reference_impl"),
                                         fresh_window_days=ctx.get("fresh_window_days", 30.0)))
    signals.append(funded_unaudited.run(gate.live_value_usd, gate.severity_floor_usd,
                                        prior_art, verified=verified_ratio > 0.5))
    fired = [s for s in signals if s.fired]
    primary = max(fired, key=lambda s: s.strength) if fired else None

    # duplicate risk + EV (EV only where a selector fired)
    age_days = None
    if refs:
        try:
            cc = reader.get_contract_creation(refs[0].chain_id, refs[0].address)
            if cc and cc.get("timestamp"):
                age_days = (now_ts - int(cc["timestamp"])) / 86400.0
        except Exception:
            age_days = None
    dsc = next((s.computed.get("impl_age_days") for s in fired if s.selector == "freshness"
                and s.computed.get("impl_age_days") is not None), None)
    dup = estimate_dup(prior_art, deployment_age_days=age_days if age_days is not None else 3650.0,
                       days_since_change=dsc, open_competition=prot.get("open_competition", False))
    ev = None
    if primary:
        code_readable = verified_ratio > 0.5 or any(r.decompilable for r in refs)
        ev = compute_ev(p_bug=0.04 + 0.45 * primary.strength, p_nobody_first=1 - dup.probability,
                        ceiling_usd=gate.ceiling_usd, floor_usd=gate.severity_floor_usd,
                        selector_strength=primary.strength, cost_usd=est_cost,
                        code_readable=code_readable)

    # decision
    if not gate.passed:
        decision = "REJECTED — gate: " + "; ".join(gate.failures)
    elif not primary:
        decision = "HOLD — passes gate, no selector fired (monitor; promote on event)"
    elif ev and ev.expected_value_usd <= ctx.get("min_ev", 0.0):
        decision = f"REJECTED — sub-threshold EV ${ev.expected_value_usd:,.0f} (crowded/low-yield)"
    else:
        decision = f"PROMOTE — EV ${ev.expected_value_usd:,.0f}"

    return {
        "protocol": name,
        "category": prot.get("category", ""),
        "value_model": " ".join(prot.get("value_model", "").split()),
        "program": {"key": program_key, "venue": gate.payment_venue, "url": gate.payment_url,
                    "ceiling_usd": gate.ceiling_usd, "severity_floor_usd": gate.severity_floor_usd,
                    "scope_status": gate.in_scope,
                    "verify_at_promotion": bool(prog and prog.get("verify_at_promotion"))},
        "chains": sorted({chains.by_id(int(d["chain"])).name for d in deployments}),
        "contracts": [r.__dict__ if hasattr(r, "__dict__") else r for r in _refs_to_dicts(refs)],
        "value_pool": value_pool,
        "live_value_usd": gate.live_value_usd,
        "estimated_cost_usd": est_cost,
        "signals": [{"selector": s.selector, "fired": s.fired, "strength": s.strength,
                     "basis": s.rank_basis, "computed": s.computed} for s in signals],
        "primary_selector": primary.selector if primary else None,
        "duplicate_risk": {"probability": dup.probability, "line": dup.line, "factors": dup.factors},
        "ev": ev.to_dict() if ev else None,
        "prior_art": prior_art,
        "incidents": prot.get("incidents", []),
        "decision": decision,
    }


def _refs_to_dicts(refs):
    out = []
    for r in refs:
        out.append({"chain_id": r.chain_id, "chain": r.chain, "address": r.address,
                    "role": r.role, "is_proxy": r.is_proxy, "implementation": r.implementation,
                    "impl_resolution_method": r.impl_resolution_method, "verified": r.verified,
                    "decompilable": r.decompilable,
                    "code_len": r.code_fingerprint.get("length"),
                    "skeleton_hash": r.code_fingerprint.get("skeleton_hash")})
    return out


def render_markdown(records: list, ts_iso: str, request_count: int) -> str:
    L = []
    L.append(f"# Target candidates — {ts_iso}")
    L.append(f"_Live snapshot; {len(records)} candidates; {request_count} read-only API calls. "
             "Balances and implementations move — re-run `python -m targetsel candidates` to refresh._\n")

    # summary table
    L.append("| candidate | chains | live value | gate | selector | dup P | EV | decision |")
    L.append("|-----------|--------|-----------:|------|----------|------:|---:|----------|")
    for r in records:
        ev = r["ev"]["rank_score"] if r["ev"] else None
        sel = r["primary_selector"] or "—"
        gate_ok = "PASS" if not r["decision"].startswith("REJECTED — gate") else "FAIL"
        L.append(f"| **{r['protocol']}** | {', '.join(r['chains'])} | "
                 f"${r['live_value_usd']:,.0f} | {gate_ok} | {sel} | "
                 f"{r['duplicate_risk']['probability']:.2f} | "
                 f"{('$'+format(ev, ',.0f')) if ev is not None else '—'} | "
                 f"{r['decision'].split(' — ')[0]} |")
    L.append("")

    for r in records:
        L.append("\n---\n")
        L.append(f"## {r['protocol']}  ·  {r['category']}")
        L.append(f"**Decision:** {r['decision']}\n")
        L.append(f"**Value model (hypothesis):** {r['value_model']}\n")
        p = r["program"]
        L.append(f"**Program:** {p['venue']} — {p['url']}  ·  ceiling **${p['ceiling_usd']:,.0f}** "
                 f"· floor ${p['severity_floor_usd']:,.0f} · scope {p['scope_status']}"
                 + ("  _(verify at promotion)_" if p["verify_at_promotion"] else ""))
        L.append(f"**Live value now:** ${r['live_value_usd']:,.0f}  ·  **est. audit cost:** ${r['estimated_cost_usd']:,.0f}\n")

        L.append("### Contract address pool")
        L.append("| chain | entry / proxy | role | → implementation | resolution | verified | code |")
        L.append("|-------|---------------|------|------------------|-----------|:--------:|-----:|")
        for c in r["contracts"]:
            impl = c["implementation"] or "—"
            ver = "yes" if c["verified"] else ("no/opaque" if not c["decompilable"] else "no")
            clen = f"{c['code_len']}B" if c.get("code_len") else "—"
            L.append(f"| {c['chain']} | `{c['address']}` | {c['role']} | "
                     f"`{impl}` | {c['impl_resolution_method']} | {ver} | {clen} |")

        if r["value_pool"]:
            L.append("\n### Value-holding addresses (funds live HERE, re-read live)")
            L.append("| chain | holder | asset | amount | ~USD | note |")
            L.append("|-------|--------|-------|-------:|-----:|------|")
            for v in r["value_pool"]:
                if "unpriced_note" in v:
                    L.append(f"| — | — | — | — | — | unpriced: {v['unpriced_note']} |")
                    continue
                L.append(f"| {v.get('chain')} | `{v.get('address')}` | {v.get('asset','')} | "
                         f"{v.get('amount','?')} | ${v.get('amount_usd',0):,.0f} | {v.get('note','')} |")

        L.append("\n### Selector signals")
        from collections import OrderedDict
        groups = OrderedDict()
        for s in r["signals"]:
            groups.setdefault(s["selector"], []).append(s)
        for sel, sigs in groups.items():
            fired = [s for s in sigs if s["fired"]]
            quiet = [s for s in sigs if not s["fired"]]
            for s in fired:  # always show fired signals in full
                L.append(f"- **{sel}** [FIRED, strength {s['strength']:.2f}] — {s['basis']}")
            if quiet:
                suffix = f" [quiet ×{len(quiet)}]" if len(quiet) > 1 else " [quiet]"
                L.append(f"- **{sel}**{suffix} — {quiet[0]['basis']}")

        dr = r["duplicate_risk"]
        L.append(f"\n### Duplicate risk: P≈{dr['probability']:.2f} — {dr['line']}")
        if dr["factors"]:
            L.append("  - " + "; ".join(f"{k}={v}" for k, v in dr["factors"].items()))

        if r["ev"]:
            e = r["ev"]
            L.append(f"\n### EV: **${e['rank_score']:,.0f}**  "
                     f"(P_bug {e['p_bug']} × P_find {e['p_find']} × P_nobody {e['p_nobody_first']} "
                     f"× payout ${e['payout_usd']:,.0f} − cost ${e['cost_usd']:,.0f})")

        audits = r["prior_art"].get("published_audits", []) if r["prior_art"] else []
        if audits:
            L.append(f"\n### Prior art: {len(audits)} audit(s)"
                     + (f", {len(r['prior_art'].get('competitions', []))} competition(s)"
                        if r["prior_art"].get("competitions") else ""))
            for a in audits:
                L.append(f"  - {a.get('auditor')} ({a.get('year')}) {a.get('url','')}")
        if r["incidents"]:
            L.append("### Incidents touching this codebase:")
            for i in r["incidents"]:
                L.append(f"  - {i}")
    return "\n".join(L)
