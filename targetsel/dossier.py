"""The dossier — one per promoted target.

Shaped to make the downstream audit's pre-flight cheap: it hands the audit a
premise that already holds. Serializes to JSON (machine queue) and Markdown
(human review). All text is redacted before persistence so no key can leak.
"""
from __future__ import annotations
from dataclasses import dataclass, field, asdict
from typing import Optional
import json

from .config import redact
from .ev import EVBreakdown


@dataclass
class ContractRef:
    chain_id: int
    chain: str
    address: str
    role: str
    is_proxy: bool = False
    implementation: Optional[str] = None
    impl_resolution_method: str = ""
    verified: bool = False
    decompilable: bool = True           # bytecode present -> a decompiler can run
    code_fingerprint: dict = field(default_factory=dict)


@dataclass
class EconomicGate:
    payment_venue: str
    payment_url: str
    ceiling_usd: float
    severity_floor_usd: float
    live_value_usd: float
    live_value_sources: list = field(default_factory=list)  # [{chain,address,asset,amount,amount_usd}]
    in_scope: str = "unknown"           # "in" | "out" | "unknown"
    passed: bool = False
    failures: list = field(default_factory=list)


@dataclass
class DuplicateRisk:
    probability: float                  # P(someone already found it)
    factors: dict = field(default_factory=dict)
    line: str = ""


@dataclass
class SelectorSignal:
    selector: str
    fired: bool
    computed: dict = field(default_factory=dict)   # the diff / missing fix / drifted param
    strength: float = 0.0               # 0..1 (feeds p_bug)
    rank_basis: str = ""


@dataclass
class Dossier:
    target_id: str
    protocol: str
    contracts: list                     # list[ContractRef]
    economic: EconomicGate
    primary_selector: SelectorSignal
    duplicate_risk: DuplicateRisk
    value_model_hypothesis: str
    estimated_cost_usd: float
    ev: EVBreakdown
    ranking_basis: str
    other_signals: list = field(default_factory=list)   # list[SelectorSignal]
    prior_art: dict = field(default_factory=dict)
    incidents: list = field(default_factory=list)
    created_at: str = ""

    def to_dict(self) -> dict:
        d = asdict(self)
        return d

    def to_json(self) -> str:
        return redact(json.dumps(self.to_dict(), indent=2, sort_keys=False))

    def to_markdown(self) -> str:
        e, dr, ps, ev = self.economic, self.duplicate_risk, self.primary_selector, self.ev
        L = []
        L.append(f"## {self.target_id} — {self.protocol}")
        L.append(f"*rank_score* **${ev.rank_score:,.0f}** · *ranking basis*: {self.ranking_basis}\n")
        L.append(f"**Value model (hypothesis for the audit to confirm):** {self.value_model_hypothesis}\n")

        L.append("**Contracts**")
        for c in self.contracts:
            impl = f" → impl `{c.implementation}` ({c.impl_resolution_method})" if c.is_proxy else ""
            ver = "verified" if c.verified else ("unverified, decompilable" if c.decompilable else "unverified+opaque")
            L.append(f"- [{c.chain}] `{c.address}` — {c.role}{impl}; {ver}"
                      + (f"; {c.code_fingerprint.get('length','?')}B code" if c.code_fingerprint else ""))

        L.append("\n**Economic gate**")
        L.append(f"- payment venue: **{e.payment_venue}** ({e.payment_url})")
        L.append(f"- ceiling: **${e.ceiling_usd:,.0f}**  ·  severity floor: ${e.severity_floor_usd:,.0f}")
        L.append(f"- live value now: **${e.live_value_usd:,.0f}**")
        for s in e.live_value_sources[:8]:
            L.append(f"    - [{s.get('chain')}] `{s.get('address')}` {s.get('asset','')}: "
                      f"{s.get('amount','?')} (~${s.get('amount_usd',0):,.0f})")
        L.append(f"- scope status: **{e.in_scope}**")
        L.append(f"- gate: {'PASS' if e.passed else 'FAIL — ' + '; '.join(e.failures)}")

        L.append("\n**Selector that fired**")
        L.append(f"- **{ps.selector}** (strength {ps.strength:.2f}) — {ps.rank_basis}")
        for k, v in ps.computed.items():
            L.append(f"    - {k}: {v}")
        if self.other_signals:
            L.append(f"- other signals: " + ", ".join(f"{s.selector}({s.strength:.2f})" for s in self.other_signals))

        L.append(f"\n**Duplicate risk:** P≈{dr.probability:.2f} — {dr.line}")
        if dr.factors:
            L.append("    - " + "; ".join(f"{k}={v}" for k, v in dr.factors.items()))

        L.append("\n**EV**")
        L.append(f"- P(bug)={ev.p_bug} · P(find)={ev.p_find} · P(nobody-first)={ev.p_nobody_first} "
                  f"· payout≈${ev.payout_usd:,.0f} · cost≈${ev.cost_usd:,.0f}")
        L.append(f"- **expected value ≈ ${ev.expected_value_usd:,.0f}**")

        if self.prior_art:
            audits = self.prior_art.get("published_audits", [])
            L.append(f"\n**Prior art:** {len(audits)} audit(s)"
                      + (f", competitions: {len(self.prior_art.get('competitions', []))}" if self.prior_art.get('competitions') else ""))
            for a in audits[:6]:
                L.append(f"    - {a.get('auditor')} ({a.get('year')}) {a.get('url','')}")
        if self.incidents:
            L.append("**Incidents touching this codebase:**")
            for i in self.incidents[:6]:
                L.append(f"    - {i}")

        L.append(f"\n**Estimated audit cost:** ${self.estimated_cost_usd:,.0f}")
        return redact("\n".join(L))
