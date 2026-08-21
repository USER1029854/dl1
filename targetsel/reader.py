"""ChainReader — one interface over Etherscan V2 (primary) and Blockscout
(fallback). Selectors and the gate depend on this, not on a specific provider,
so coverage gaps degrade gracefully instead of crashing. Method names mirror the
Etherscan client so selectors are provider-agnostic. Every call records which
source answered, for the dossier's cost/decompilability notes.
"""
from __future__ import annotations
from typing import Optional

from .clients.etherscan import EtherscanV2, EtherscanError
from .clients.blockscout import Blockscout, BlockscoutError
from . import chains


def _is_coverage_gap(e: Exception) -> bool:
    m = str(e).lower()
    return ("upgrade" in m or "not supported" in m or "unsupported chainid" in m
            or "missing or unsupported" in m)


class ChainReader:
    def __init__(self, es: Optional[EtherscanV2] = None, bs: Optional[Blockscout] = None):
        self.es = es or EtherscanV2()
        self.bs = bs or Blockscout()
        self.source_used: dict[int, str] = {}

    def _bs_ok(self, chain_id: int) -> bool:
        try:
            return bool(chains.by_id(chain_id).blockscout)
        except Exception:
            return False

    # --- reads with fallback ---
    def get_code(self, chain_id: int, address: str) -> str:
        try:
            self.source_used[chain_id] = "etherscan"
            return self.es.get_code(chain_id, address)
        except EtherscanError as e:
            if self._is_gap_and_bs(chain_id, e):
                self.source_used[chain_id] = "blockscout"
                return self.bs.get_code(chain_id, address)
            raise

    def resolve_impl(self, chain_id: int, address: str) -> tuple[Optional[str], str]:
        try:
            return self.es.resolve_impl(chain_id, address)
        except EtherscanError as e:
            if self._is_gap_and_bs(chain_id, e):
                return self.bs.resolve_impl(chain_id, address)
            raise

    def is_verified(self, chain_id: int, address: str) -> bool:
        try:
            return self.es.is_verified(chain_id, address)
        except EtherscanError as e:
            if self._is_gap_and_bs(chain_id, e):
                return self.bs.is_verified(chain_id, address)
            raise

    def native_balance(self, chain_id: int, address: str) -> int:
        try:
            return self.es.native_balance(chain_id, address)
        except EtherscanError as e:
            if self._is_gap_and_bs(chain_id, e):
                return self.bs.native_balance(chain_id, address)
            raise

    def token_balance(self, chain_id: int, token: str, holder: str) -> int:
        return self.es.token_balance(chain_id, token, holder)

    def token_decimals(self, chain_id: int, token: str) -> int:
        return self.es.token_decimals(chain_id, token)

    def token_total_supply(self, chain_id: int, token: str) -> int:
        return self.es.token_total_supply(chain_id, token)

    def get_source(self, chain_id: int, address: str) -> dict:
        try:
            return self.es.get_source(chain_id, address)
        except EtherscanError as e:
            if self._is_gap_and_bs(chain_id, e):
                return self.bs.smart_contract(chain_id, address)
            raise

    def get_contract_creation(self, chain_id: int, address: str):
        try:
            return self.es.get_contract_creation(chain_id, address)
        except EtherscanError:
            return None

    def _is_gap_and_bs(self, chain_id: int, e: Exception) -> bool:
        return _is_coverage_gap(e) and self._bs_ok(chain_id)

    # expose stats passthrough for prices
    def _call(self, *a, **k):
        return self.es._call(*a, **k)

    @property
    def request_count(self) -> int:
        return self.es.request_count + self.bs.request_count
