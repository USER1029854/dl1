"""The economic gate — applied before any selector runs.

A target must clear all four checks, in this order (each cheaper than the next):
  1. There is a way to get paid.
  2. The ceiling exceeds your cost.
  3. There is live value now (summed from specific addresses, re-read live).
  4. It is in program scope.

State the four answers as NUMBERS, not adjectives. A vulnerable contract with
no program is a disclosure obligation, not income.
"""
from __future__ import annotations
import json
import os
from dataclasses import dataclass
from typing import Optional

from .clients.etherscan import EtherscanV2
from .prices import Prices
from .dossier import EconomicGate
from . import chains


def load_programs(path: str = "data/programs.json") -> dict:
    with open(path) as f:
        return json.load(f)


def find_program(programs: dict, protocol: str) -> Optional[dict]:
    for p in programs.get("programs", []):
        if p["protocol"] == protocol:
            return p
    return None


def sum_live_value(es: EtherscanV2, prices: Prices, value_addresses: list,
                   price_override: Optional[dict] = None) -> tuple[float, list, list]:
    """value_addresses: list of dicts describing WHERE value actually sits.
      {"chain":1,"address":"0x..","kind":"native"}
      {"chain":1,"address":"0x..holder","kind":"token","token":"0x..","symbol":"USDC"}
    Returns (usd_total_priced, sources, unpriced_notes). Balances are read LIVE.
    """
    total = 0.0
    sources, unpriced = [], []
    for v in value_addresses:
        cid = int(v["chain"])
        if v["kind"] == "native":
            wei = es.native_balance(cid, v["address"])
            amt = wei / 1e18
            px = prices.native_usd(cid)
            usd = amt * px if px else 0.0
            if px is None:
                unpriced.append(f"native on chain {cid} unpriced")
            total += usd
            sources.append({"chain": cid, "address": v["address"],
                            "asset": chains.by_id(cid).symbol, "amount": round(amt, 4),
                            "amount_usd": round(usd, 2)})
        elif v["kind"] == "supply_as_native":
            # value = token.totalSupply() priced as the chain's native coin.
            # For a 1:1-backed rebasing claim (e.g. stETH), totalSupply IS the
            # pooled native under protocol control — the real number, read live.
            token = v["token"]
            supply = es.token_total_supply(cid, token)
            dec = es.token_decimals(cid, token)
            amt = supply / (10 ** dec)
            px = prices.native_usd(cid)
            usd = amt * px if px else 0.0
            if px is None:
                unpriced.append(f"{v.get('symbol','token')} supply on chain {cid} unpriced")
            total += usd
            sources.append({"chain": cid, "address": v.get("address", token),
                            "asset": v.get("symbol", "supply"), "amount": round(amt, 4),
                            "amount_usd": round(usd, 2)})
        elif v["kind"] == "token":
            token = v["token"]
            bal = es.token_balance(cid, token, v["address"])
            dec = es.token_decimals(cid, token)
            amt = bal / (10 ** dec)
            pr = prices.token_usd(token, price_override)
            if pr:
                sym, px = pr
                usd = amt * px
                total += usd
            else:
                sym, usd = v.get("symbol", "?"), 0.0
                unpriced.append(f"{sym} @ {v['address']} on chain {cid} unpriced ({amt:.2f} tokens)")
            sources.append({"chain": cid, "address": v["address"], "asset": sym,
                            "amount": round(amt, 4), "amount_usd": round(usd, 2)})
    return total, sources, unpriced


def apply_gate(es: EtherscanV2, prices: Prices, protocol: str, programs: dict,
               value_addresses: list, est_cost_usd: float,
               in_scope: str = "unknown",
               price_override: Optional[dict] = None) -> EconomicGate:
    failures = []
    prog = find_program(programs, protocol)

    # 1) way to get paid
    if not prog or not (prog.get("venue") or prog.get("pays_on_disclosure")):
        failures.append("no payment venue / no history of paying on disclosure")
        return EconomicGate(payment_venue="none", payment_url="", ceiling_usd=0,
                            severity_floor_usd=0, live_value_usd=0, in_scope=in_scope,
                            passed=False, failures=failures)
    venue = prog.get("venue", "disclosure-history")
    url = prog.get("url", "")
    ceiling = float(prog.get("max_critical_usd", 0))
    floor = float(prog.get("severity_floor_usd", 0))

    # 2) ceiling exceeds cost
    if ceiling <= est_cost_usd:
        failures.append(f"ceiling ${ceiling:,.0f} <= est cost ${est_cost_usd:,.0f}")

    # 3) live value now
    live_usd, sources, unpriced = sum_live_value(es, prices, value_addresses, price_override)
    if live_usd <= 0 and not unpriced:
        failures.append("no live value found at the specified addresses")

    # 4) scope
    if in_scope == "out":
        failures.append("relevant contracts are OUT of program scope")

    gate = EconomicGate(
        payment_venue=venue, payment_url=url, ceiling_usd=ceiling,
        severity_floor_usd=floor, live_value_usd=round(live_usd, 2),
        live_value_sources=sources, in_scope=in_scope,
        passed=(len(failures) == 0), failures=failures,
    )
    if unpriced:
        gate.live_value_sources.append({"note": "unpriced holdings present",
                                        "detail": "; ".join(unpriced[:6])})
    return gate
