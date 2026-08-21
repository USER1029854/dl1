<!-- SEEDED EVENT: the stETH prior impl is synthetic (0x…dead) to represent an
     upgrade detected since the last monitor cycle. All other numbers are live. -->

## lido — lido
*rank_score* **$23,954** · *ranking basis*: freshness fired (strength 0.90); dup-risk 0.83; EV $23,954

**Value model (hypothesis for the audit to confirm):** stETH is a rebasing claim on ETH staked via the node-operator registry. Live value here sums the buffered ETH held by the stETH contract (a lower bound; total pooled ETH ~ stETH.totalSupply, ~9.5M ETH). Audit value = share/ETH accounting, the withdrawal queue, and the oracle report path.

**Contracts**
- [ethereum] `0xae7ab96520DE3A18E5e111B5EaAb095312D7fE84` — stETH → impl `0x028271e30a695c0527a0c50ca30603fed004cdb0` (etherscan-getsourcecode); verified; 23812B code

**Economic gate**
- payment venue: **immunefi** (https://immunefi.com/bug-bounty/lido/)
- ceiling: **$2,000,000**  ·  severity floor: $10,000
- live value now: **$25,997,802**
    - [1] `0xae7ab96520DE3A18E5e111B5EaAb095312D7fE84` ETH: 10904.7979 (~$25,997,802)
- scope status: **unknown**
- gate: PASS

**Selector that fired**
- **freshness** (strength 0.90) — proxy impl CHANGED 0x000000000000000000000000000000000000dead -> 0x028271e30a695c0527a0c50ca30603fed004cdb0 since last snapshot (live upgrade)
    - chain_id: 1
    - proxy: 0xae7ab96520DE3A18E5e111B5EaAb095312D7fE84
    - current_impl: 0x028271e30a695c0527a0c50ca30603fed004cdb0
    - resolution: etherscan-getsourcecode
    - impl_age_days: 50.95
    - previous_impl: 0x000000000000000000000000000000000000dead

**Duplicate risk:** P≈0.83 — crowded — a correct finding here likely duplicates someone (P≈0.83)
    - published_audits=3; competition_entrants=100; bounty_engagement=high; deployment_age_days=2072.6; days_since_change=50.95

**EV**
- P(bug)=0.445 · P(find)=0.6 · P(nobody-first)=0.173 · payout≈$529,834 · cost≈$520
- **expected value ≈ $23,954**

**Prior art:** 3 audit(s), competitions: 1
    - MixBytes (2023) https://github.com/lidofinance/audits
    - Statemind (2023) https://github.com/lidofinance/audits
    - Certora (formal) (2023) https://github.com/lidofinance/audits

**Estimated audit cost:** $520