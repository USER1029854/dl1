"""Blockscout v2 client (read-only) — fallback for chains the Etherscan free
tier does not cover for RPC-style calls. The v2 REST endpoints return
verification status, proxy implementations, and the deployed bytecode directly,
which is all the drift/divergence selectors need.
"""
from __future__ import annotations
from typing import Optional
import requests

from ..config import Config, redact
from .. import chains


class BlockscoutError(RuntimeError):
    pass


class Blockscout:
    def __init__(self, cfg: Optional[Config] = None):
        self.cfg = cfg or Config.from_env()
        self._key = self.cfg.blockscout_key
        self._s = requests.Session()
        self._s.headers["User-Agent"] = "targetsel/0.1 (+read-only)"
        self.request_count = 0

    def _host(self, chain_id: int) -> str:
        host = chains.by_id(chain_id).blockscout
        if not host:
            raise BlockscoutError(f"no blockscout host for chain {chain_id}")
        return host

    def _get(self, chain_id: int, path: str) -> dict:
        host = self._host(chain_id)
        params = {"apikey": self._key} if self._key else {}
        self.request_count += 1
        r = self._s.get(f"{host}{path}", params=params,
                        timeout=self.cfg.request_timeout_s)
        if r.status_code == 404:
            return {}
        try:
            return r.json()
        except Exception:
            raise BlockscoutError(redact(f"blockscout {path}: non-json ({r.status_code})"))

    def smart_contract(self, chain_id: int, address: str) -> dict:
        return self._get(chain_id, f"/api/v2/smart-contracts/{address}") or {}

    def address_info(self, chain_id: int, address: str) -> dict:
        return self._get(chain_id, f"/api/v2/addresses/{address}") or {}

    # --- unified-shape helpers ---
    def get_code(self, chain_id: int, address: str) -> str:
        sc = self.smart_contract(chain_id, address)
        return sc.get("deployed_bytecode") or "0x"

    def is_verified(self, chain_id: int, address: str) -> bool:
        return bool(self.smart_contract(chain_id, address).get("is_verified"))

    def resolve_impl(self, chain_id: int, address: str) -> tuple[Optional[str], str]:
        sc = self.smart_contract(chain_id, address)
        impls = sc.get("implementations") or []
        if impls:
            a = impls[0].get("address_hash") or impls[0].get("address")
            if a and int(a, 16) != 0:
                return "0x" + a.lower().replace("0x", ""), "blockscout-impl"
        return None, "not-a-proxy"

    def native_balance(self, chain_id: int, address: str) -> int:
        info = self.address_info(chain_id, address)
        return int(info.get("coin_balance") or 0)
