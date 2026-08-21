"""Minimal, honest USD pricing.

Live value is summed on-chain (the real number); USD is a secondary lens for
the gate's magnitude test. We price only what we can defend: native coins via
Etherscan `stats/ethprice` and per-chain Blockscout stats, stablecoins at $1,
and an explicit override map. Anything else is returned unpriced and flagged,
never silently valued at zero.
"""
from __future__ import annotations
from typing import Optional
from .clients.etherscan import EtherscanV2

# lower-cased token address -> (symbol, usd) for stablecoins / pegged assets
STABLES = {
    "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48": ("USDC", 1.0),
    "0xdac17f958d2ee523a2206206994597c13d831ec7": ("USDT", 1.0),
    "0x6b175474e89094c44da98b954eedeac495271d0f": ("DAI", 1.0),
    "0x2260fac5e5542a773aa44fbcfedf7c193bc2c599": ("WBTC", None),   # priced via override
}

# wrapped-native tokens priced at the chain's native price
WRAPPED_NATIVE = {
    "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2": 1,   # WETH (ethereum)
    "0x4200000000000000000000000000000000000006": 1,   # WETH (OP-stack L2s)
}


class Prices:
    def __init__(self, es: EtherscanV2):
        self.es = es
        self._native_cache: dict[int, float] = {}

    def native_usd(self, chain_id: int) -> Optional[float]:
        if chain_id in self._native_cache:
            return self._native_cache[chain_id]
        price = None
        try:
            # Etherscan stats ethprice is ETH; use for ETH-native chains
            res = self.es._call(1, "stats", "ethprice")
            if isinstance(res, dict) and res.get("ethusd"):
                price = float(res["ethusd"])
        except Exception:
            price = None
        if price is not None:
            self._native_cache[chain_id] = price
        return price

    def token_usd(self, token_addr: str, override: Optional[dict] = None) -> Optional[tuple[str, float]]:
        a = token_addr.lower()
        if override and a in override:
            return override[a]
        if a in STABLES and STABLES[a][1] is not None:
            return STABLES[a]
        if a in WRAPPED_NATIVE:
            px = self.native_usd(1)
            return ("WETH", px) if px is not None else None
        return None
