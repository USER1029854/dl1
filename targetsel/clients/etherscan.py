"""Etherscan V2 client (read-only).

One authenticated endpoint reaches every supported chain via `chainid`. Two
response shapes are handled: the `proxy` module returns JSON-RPC envelopes
(`{jsonrpc, result|error}`), while `contract`/`account`/`stats` return
`{status, message, result}`. The key is read from the environment by the
caller and passed in; it is never logged (URLs are redacted before any print).
"""
from __future__ import annotations
import time
from dataclasses import dataclass
from typing import Any, Optional

import requests

from ..config import Config, redact

API_BASE = "https://api.etherscan.io/v2/api"

# EIP-1967 / common proxy storage slots.
SLOT_EIP1967_IMPL = "0x360894a13ba1a3210667c828492db98dca3e2076cc3735a920a3ca505d382bbc"
SLOT_EIP1967_ADMIN = "0xb53127684a568b3173ae13b9f8a6016e243e63b6e8ee1178d6a717850b5d6103"
SLOT_EIP1967_BEACON = "0xa3f0ad74e5423aebfd80d3ef4346578335a9a72aeaee59ff6cb3582b35133d50"
# OpenZeppelin legacy (zeppelinos) implementation slot, used by USDC's FiatTokenProxy.
SLOT_OZ_LEGACY_IMPL = "0x7050c9e0f4ca769c69bd3a8ef740bc37934f8e2c036e5a723fd8ee048ed3f8c3"


class EtherscanError(RuntimeError):
    pass


@dataclass
class _Throttle:
    min_interval: float
    _last: float = 0.0

    def wait(self) -> None:
        now = time.monotonic()
        gap = self.min_interval - (now - self._last)
        if gap > 0:
            time.sleep(gap)
        self._last = time.monotonic()


class EtherscanV2:
    def __init__(self, cfg: Optional[Config] = None):
        self.cfg = cfg or Config.from_env()
        self._key = self.cfg.require_etherscan()
        self._session = requests.Session()
        self._session.headers["User-Agent"] = "targetsel/0.1 (+read-only)"
        self._throttle = _Throttle(self.cfg.min_request_interval_s)
        self.request_count = 0

    # ---- core request ----------------------------------------------------
    def _call(self, chainid: int, module: str, action: str, **params: Any) -> Any:
        q = {"chainid": chainid, "module": module, "action": action,
             "apikey": self._key, **params}
        last_err = None
        for attempt in range(self.cfg.max_retries):
            self._throttle.wait()
            try:
                self.request_count += 1
                resp = self._session.get(API_BASE, params=q,
                                         timeout=self.cfg.request_timeout_s)
                data = resp.json()
            except Exception as e:  # network / decode
                last_err = e
                time.sleep(min(2 ** attempt, 8))
                continue

            # proxy module: JSON-RPC envelope
            if "jsonrpc" in data:
                if data.get("error"):
                    msg = str(data["error"])
                    if "rate limit" in msg.lower():
                        time.sleep(min(2 ** attempt, 8)); last_err = EtherscanError(msg); continue
                    raise EtherscanError(redact(f"{module}.{action}: {msg}"))
                return data.get("result")

            # standard envelope
            status, message, result = data.get("status"), data.get("message", ""), data.get("result")
            if status == "1":
                return result
            blob = f"{message} {result}".lower()
            if "rate limit" in blob or "max calls" in blob:
                time.sleep(min(2 ** attempt, 8)); last_err = EtherscanError(blob); continue
            # status 0 with a benign 'no records' message = empty, not an error
            if isinstance(message, str) and ("no " in message.lower() and "found" in message.lower()):
                return result if result not in (None, "") else []
            raise EtherscanError(redact(f"{module}.{action}: {message} :: {result}"))
        raise EtherscanError(redact(f"{module}.{action}: retries exhausted: {last_err}"))

    # ---- RPC-style reads (proxy module) ----------------------------------
    def block_number(self, chainid: int) -> int:
        return int(self._call(chainid, "proxy", "eth_blockNumber"), 16)

    def get_code(self, chainid: int, address: str) -> str:
        """Return runtime bytecode as a 0x-prefixed hex string ('0x' if none)."""
        return self._call(chainid, "proxy", "eth_getCode", address=address, tag="latest") or "0x"

    def get_storage_at(self, chainid: int, address: str, slot: str) -> str:
        return self._call(chainid, "proxy", "eth_getStorageAt",
                          address=address, position=slot, tag="latest") or ("0x" + "0" * 64)

    def eth_call(self, chainid: int, to: str, data: str) -> str:
        return self._call(chainid, "proxy", "eth_call", to=to, data=data, tag="latest") or "0x"

    # ---- value reads -----------------------------------------------------
    def native_balance(self, chainid: int, address: str) -> int:
        return int(self._call(chainid, "account", "balance", address=address, tag="latest"))

    def token_balance(self, chainid: int, token: str, holder: str) -> int:
        data = "0x70a08231" + "0" * 24 + holder.lower().replace("0x", "")
        res = self.eth_call(chainid, token, data)
        return int(res, 16) if res and res != "0x" else 0

    def token_decimals(self, chainid: int, token: str) -> int:
        res = self.eth_call(chainid, token, "0x313ce567")  # decimals()
        return int(res, 16) if res and res != "0x" else 18

    def token_total_supply(self, chainid: int, token: str) -> int:
        res = self.eth_call(chainid, token, "0x18160ddd")  # totalSupply()
        return int(res, 16) if res and res != "0x" else 0

    # ---- metadata --------------------------------------------------------
    def get_source(self, chainid: int, address: str) -> dict:
        res = self._call(chainid, "contract", "getsourcecode", address=address)
        if isinstance(res, list) and res:
            return res[0]
        return {}

    def get_contract_creation(self, chainid: int, address: str) -> Optional[dict]:
        res = self._call(chainid, "contract", "getcontractcreation",
                         contractaddresses=address)
        if isinstance(res, list) and res:
            return res[0]
        return None

    def is_verified(self, chainid: int, address: str) -> bool:
        src = self.get_source(chainid, address)
        return bool(src.get("SourceCode"))

    # ---- proxy resolution ------------------------------------------------
    def resolve_impl(self, chainid: int, address: str) -> tuple[Optional[str], str]:
        """Return (implementation_address, method). Prefer Etherscan's resolved
        Implementation field (handles custom proxies); fall back to reading the
        EIP-1967 and legacy slots directly."""
        src = self.get_source(chainid, address)
        impl = (src.get("Implementation") or "").strip()
        if impl and int(impl, 16) != 0:
            return _norm(impl), "etherscan-getsourcecode"
        for slot, name in ((SLOT_EIP1967_IMPL, "eip1967-slot"),
                           (SLOT_OZ_LEGACY_IMPL, "oz-legacy-slot")):
            raw = self.get_storage_at(chainid, address, slot)
            addr = _slot_to_addr(raw)
            if addr:
                return addr, name
        beacon = _slot_to_addr(self.get_storage_at(chainid, address, SLOT_EIP1967_BEACON))
        if beacon:
            # beacon holds implementation() -> address
            res = self.eth_call(chainid, beacon, "0x5c60da1b")
            addr = _slot_to_addr(res)
            if addr:
                return addr, "eip1967-beacon"
        return None, "not-a-proxy"


def _norm(addr: str) -> str:
    return "0x" + addr.lower().replace("0x", "").rjust(40, "0")[-40:]


def _slot_to_addr(raw: str) -> Optional[str]:
    if not raw:
        return None
    h = raw.lower().replace("0x", "").rjust(64, "0")
    addr = h[-40:]
    if int(addr, 16) == 0:
        return None
    return "0x" + addr
