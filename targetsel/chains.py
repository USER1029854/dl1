"""Chain registry.

Etherscan V2 addresses every supported chain through one endpoint with a
`chainid` parameter, so a single authenticated client reaches all of them.
`forkable` records whether our downstream audit tooling can fork the chain;
the task's pre-flight requires this, so we carry it upstream.
"""
from __future__ import annotations
from dataclasses import dataclass


@dataclass(frozen=True)
class Chain:
    chain_id: int
    name: str
    symbol: str          # native token symbol
    forkable: bool       # can the downstream audit fork this chain?
    blockscout: str = "" # Blockscout base URL, when one exists (fallback source)


CHAINS = {
    1:      Chain(1,      "ethereum",   "ETH",   True,  "https://eth.blockscout.com"),
    10:     Chain(10,     "optimism",   "ETH",   True,  "https://optimism.blockscout.com"),
    56:     Chain(56,     "bsc",        "BNB",   True,  ""),
    100:    Chain(100,    "gnosis",     "xDAI",  True,  "https://gnosis.blockscout.com"),
    137:    Chain(137,    "polygon",    "POL",   True,  "https://polygon.blockscout.com"),
    250:    Chain(250,    "fantom",     "FTM",   True,  ""),
    324:    Chain(324,    "zksync",     "ETH",   True,  "https://zksync.blockscout.com"),
    8453:   Chain(8453,   "base",       "ETH",   True,  "https://base.blockscout.com"),
    42161:  Chain(42161,  "arbitrum",   "ETH",   True,  "https://arbitrum.blockscout.com"),
    43114:  Chain(43114,  "avalanche",  "AVAX",  True,  ""),
    59144:  Chain(59144,  "linea",      "ETH",   True,  "https://explorer.linea.build"),
    534352: Chain(534352, "scroll",     "ETH",   True,  "https://scroll.blockscout.com"),
    81457:  Chain(81457,  "blast",      "ETH",   True,  "https://blast.blockscout.com"),
    5000:   Chain(5000,   "mantle",     "MNT",   True,  ""),
    34443:  Chain(34443,  "mode",       "ETH",   True,  "https://explorer.mode.network"),
    1101:   Chain(1101,   "polygon-zkevm","ETH", True,  ""),
}

_BY_NAME = {c.name: c for c in CHAINS.values()}


def by_id(chain_id: int) -> Chain:
    if chain_id not in CHAINS:
        raise KeyError(f"unknown chain_id {chain_id}; add it to targetsel/chains.py")
    return CHAINS[chain_id]


def by_name(name: str) -> Chain:
    key = name.strip().lower()
    if key not in _BY_NAME:
        raise KeyError(f"unknown chain name {name!r}")
    return _BY_NAME[key]


def resolve(chain: "int | str") -> Chain:
    return by_id(int(chain)) if str(chain).isdigit() else by_name(str(chain))
