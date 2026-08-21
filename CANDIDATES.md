# Target candidates — 2026-08-21T12:40:45+00:00
_Live snapshot; 3 candidates; 104 read-only API calls. Balances and implementations move — re-run `python -m targetsel candidates` to refresh._

| candidate | chains | live value | gate | selector | dup P | EV | decision |
|-----------|--------|-----------:|------|----------|------:|---:|----------|
| **lido** | ethereum | $22,824,756,450 | PASS | — | 0.83 | — | HOLD |
| **morpho-blue** | base, ethereum | $128,777,007 | PASS | — | 0.97 | — | HOLD |
| **aave-v3** | arbitrum, avalanche, base, ethereum, optimism, polygon | $992,877,472 | PASS | config-drift | 0.84 | $-611 | REJECTED |


---

## lido  ·  lst
**Decision:** HOLD — passes gate, no selector fired (monitor; promote on event)

**Value model (hypothesis):** stETH is a rebasing claim on ETH staked via the node-operator registry. Live value here sums the buffered ETH held by the stETH contract (a lower bound; total pooled ETH ~ stETH.totalSupply, ~9.5M ETH). Audit value = share/ETH accounting, the withdrawal queue, and the oracle report path.

**Program:** immunefi — https://immunefi.com/bug-bounty/lido/  ·  ceiling **$2,000,000** · floor $10,000 · scope unknown  _(verify at promotion)_
**Live value now:** $22,824,756,450  ·  **est. audit cost:** $520

### Contract address pool
| chain | entry / proxy | role | → implementation | resolution | verified | code |
|-------|---------------|------|------------------|-----------|:--------:|-----:|
| ethereum | `0xae7ab96520DE3A18E5e111B5EaAb095312D7fE84` | stETH | `0x028271e30a695c0527a0c50ca30603fed004cdb0` | etherscan-getsourcecode | yes | 23812B |

### Value-holding addresses (funds live HERE, re-read live)
| chain | holder | asset | amount | ~USD | note |
|-------|--------|-------|-------:|-----:|------|
| 1 | `0xae7ab96520DE3A18E5e111B5EaAb095312D7fE84` | stETH | 9577396.8716 | $22,824,756,450 | stETH totalSupply = total pooled ETH under Lido, priced 1:1 as ETH (the real live value) |

### Selector signals
- **freshness** [quiet] — no baseline, no reference, impl not fresh
- **funded-unaudited** [quiet] — not funded-and-unaudited (value $22,824,756,450, 3 audits)

### Duplicate risk: P≈0.83 — crowded — a correct finding here likely duplicates someone (P≈0.83)
  - published_audits=3; competition_entrants=100; bounty_engagement=high; deployment_age_days=2072.6

### Prior art: 3 audit(s), 1 competition(s)
  - MixBytes (2023) https://github.com/lidofinance/audits
  - Statemind (2023) https://github.com/lidofinance/audits
  - Certora (formal) (2023) https://github.com/lidofinance/audits

---

## morpho-blue  ·  lending
**Decision:** HOLD — passes gate, no selector fired (monitor; promote on event)

**Value model (hypothesis):** Morpho Blue is an immutable singleton; markets are isolated. Live value = sum of loan+collateral token balances held by the singleton. Audit value = the singleton's accounting (immutable, heavily reviewed -> price duplicate risk high) OR any newly-deployed vault/adapter on top (fresher, thinner coverage -> the interesting surface).

**Program:** immunefi — https://immunefi.com/bug-bounty/morpho/  ·  ceiling **$2,500,000** · floor $1,000 · scope unknown  _(verify at promotion)_
**Live value now:** $128,777,007  ·  **est. audit cost:** $720

### Contract address pool
| chain | entry / proxy | role | → implementation | resolution | verified | code |
|-------|---------------|------|------------------|-----------|:--------:|-----:|
| ethereum | `0xBBBBBbbBBb9cC5e90e3b3Af64bdAF62C37EEFFCb` | MorphoBlue (immutable) | `—` | not-a-proxy | yes | 15570B |
| base | `0xBBBBBbbBBb9cC5e90e3b3Af64bdAF62C37EEFFCb` | MorphoBlue (immutable) | `—` | not-a-proxy | yes | 15570B |

### Value-holding addresses (funds live HERE, re-read live)
| chain | holder | asset | amount | ~USD | note |
|-------|--------|-------|-------:|-----:|------|
| 1 | `0xBBBBBbbBBb9cC5e90e3b3Af64bdAF62C37EEFFCb` | USDC | 93794443.7238 | $93,794,444 | loan/collateral USDC held by the singleton |
| 1 | `0xBBBBBbbBBb9cC5e90e3b3Af64bdAF62C37EEFFCb` | WETH | 14678.8813 | $34,982,563 | WETH held by the singleton |

### Selector signals
- **config-drift** [quiet] — impl skeleton identical across 2 readable deployments (in sync — no drift)
- **funded-unaudited** [quiet] — not funded-and-unaudited (value $128,777,007, 4 audits)

### Duplicate risk: P≈0.97 — crowded — a correct finding here likely duplicates someone (P≈0.97)
  - published_audits=4; competition_entrants=200; bounty_engagement=high; deployment_age_days=967.1

### Prior art: 4 audit(s), 1 competition(s)
  - Spearbit (2023) https://github.com/morpho-org/morpho-blue/tree/main/audits
  - Cantina (2023) https://github.com/morpho-org/morpho-blue/tree/main/audits
  - OpenZeppelin (2023) https://github.com/morpho-org/morpho-blue/tree/main/audits
  - Certora (formal) (2023) https://github.com/morpho-org/morpho-blue/tree/main/audits

---

## aave-v3  ·  lending
**Decision:** REJECTED — sub-threshold EV $-611 (crowded/low-yield)

**Value model (hypothesis):** Reserves live in the aToken contracts, not the Pool — the Pool itself holds dust. Live value = sum of each reserve's underlying held by its aToken. Audit value = any path that mints/burns aTokens or moves reserves without matching debt, or that corrupts the interest-rate/health accounting.

**Program:** immunefi — https://immunefi.com/bug-bounty/aave/  ·  ceiling **$1,000,000** · floor $20,000 · scope unknown  _(verify at promotion)_
**Live value now:** $992,877,472  ·  **est. audit cost:** $1,520

### Contract address pool
| chain | entry / proxy | role | → implementation | resolution | verified | code |
|-------|---------------|------|------------------|-----------|:--------:|-----:|
| ethereum | `0x87870Bca3F3fD6335C3F4ce8392D69350B4fa4E2` | Pool | `0x728a138a4823392c2efa55e028d434f526fe03cf` | etherscan-getsourcecode | yes | 21134B |
| polygon | `0x794a61358D6845594F94dc1DB02A252b5b4814aD` | Pool | `0x6030db989d47cd74fc17bb6f4fcd3a8b29fee57e` | etherscan-getsourcecode | yes | 21134B |
| arbitrum | `0x794a61358D6845594F94dc1DB02A252b5b4814aD` | Pool | `0xf05fd3cc911b4c5e36e53c00354f645e22922c9a` | etherscan-getsourcecode | yes | 22430B |
| optimism | `0x794a61358D6845594F94dc1DB02A252b5b4814aD` | Pool | `0x66185e53343336d4faea5317d1fcca103dd4088d` | etherscan-getsourcecode | yes | 22430B |
| base | `0xA238Dd80C259a72e81d7e4664a9801593F98d1c5` | Pool | `0xa4abc5fcba6d0d7e3d144d6dbf6cb6128599dfdb` | etherscan-getsourcecode | yes | 22430B |
| avalanche | `0x794a61358D6845594F94dc1DB02A252b5b4814aD` | Pool | `0x6cddff90124ba51afac5715314db7c9546b32204` | etherscan-getsourcecode | yes | — |

### Value-holding addresses (funds live HERE, re-read live)
| chain | holder | asset | amount | ~USD | note |
|-------|--------|-------|-------:|-----:|------|
| 1 | `0x98C23E9d8f34FEFb1B7BD6a91B7FF122F4e16F5c` | USDC | 182245600.7597 | $182,245,601 | aEthUSDC holds the USDC reserve |
| 1 | `0x4d5F47FA6A74757f35C14fD3a6Ef8E3C9BC514E8` | WETH | 340145.7169 | $810,631,871 | aEthWETH holds the WETH reserve |

### Selector signals
- **config-drift** [FIRED, strength 0.40] — impl skeleton differs across 5 readable deployments: 2 distinct logic groups; minority = ['ethereum', 'polygon']  [balanced split -> likely INTENDED variant, price low]
- **freshness** [quiet ×6] — no baseline, no reference, impl not fresh
- **funded-unaudited** [quiet] — not funded-and-unaudited (value $992,877,472, 5 audits)

### Duplicate risk: P≈0.84 — crowded — a correct finding here likely duplicates someone (P≈0.84)
  - published_audits=5; bounty_engagement=high; deployment_age_days=1330.9

### EV: **$-611**  (P_bug 0.22 × P_find 0.6 × P_nobody 0.16 × payout $43,036 − cost $1,520)

### Prior art: 5 audit(s)
  - OpenZeppelin (2022) https://github.com/aave/aave-v3-core/tree/master/audits
  - Trail of Bits (2022) https://github.com/aave/aave-v3-core/tree/master/audits
  - SigmaPrime (2022) https://github.com/aave/aave-v3-core/tree/master/audits
  - PeckShield (2022) https://github.com/aave/aave-v3-core/tree/master/audits
  - Certora (formal) (2022) https://github.com/aave/aave-v3-core/tree/master/certora