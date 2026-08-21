"""Bytecode utilities for the divergence / fork / drift selectors.

Solidity appends a CBOR metadata trailer (typically `a2 64 69 70 66 73 ...`)
whose IPFS/bzzr hash changes with source paths and comments even when the
*logic* is identical. Comparing raw runtime code therefore produces false
divergence. We strip the trailer before hashing, and separately expose the
raw hash. We also mask PUSH-immediates so we can measure *structural* similarity
(same opcode skeleton, different embedded addresses/constants) — the signal a
fork or a cross-chain redeploy needs.
"""
from __future__ import annotations
import hashlib
import re
from dataclasses import dataclass


def _clean(code: str) -> bytes:
    h = (code or "").lower().replace("0x", "")
    if len(h) % 2:
        h = h[:-1]
    try:
        return bytes.fromhex(h)
    except ValueError:
        return b""


def strip_metadata(code: str) -> bytes:
    """Remove the trailing CBOR metadata section if present.

    The last two bytes encode the metadata length; validate that the region
    at that offset begins with a CBOR map marker (0xa1..0xa3) before trimming,
    so we never truncate legitimate code.
    """
    b = _clean(code)
    if len(b) < 4:
        return b
    meta_len = int.from_bytes(b[-2:], "big")
    start = len(b) - 2 - meta_len
    if 0 <= start < len(b) - 2 and 0xa1 <= b[start] <= 0xa3:
        return b[:start]
    return b


# PUSH1(0x60)..PUSH32(0x7f): opcode byte followed by N immediate bytes.
def mask_pushes(b: bytes) -> bytes:
    out = bytearray()
    i, n = 0, len(b)
    while i < n:
        op = b[i]
        out.append(op)
        if 0x60 <= op <= 0x7f:
            imm = op - 0x5f
            out.extend(b"\x00" * imm)  # blank the immediate
            i += 1 + imm
        else:
            i += 1
    return bytes(out)


@dataclass
class CodeFingerprint:
    raw_hash: str          # keccak-ish (sha256) of raw runtime code
    nometa_hash: str       # sha256 after stripping metadata trailer
    skeleton_hash: str     # sha256 of push-masked, metadata-stripped code
    length: int            # bytes, metadata stripped
    is_empty: bool

    def to_dict(self) -> dict:
        return {
            "raw_hash": self.raw_hash,
            "nometa_hash": self.nometa_hash,
            "skeleton_hash": self.skeleton_hash,
            "length": self.length,
            "is_empty": self.is_empty,
        }


def _sha(b: bytes) -> str:
    return "sha256:" + hashlib.sha256(b).hexdigest()


def fingerprint(code: str) -> CodeFingerprint:
    raw = _clean(code)
    nometa = strip_metadata(code)
    skeleton = mask_pushes(nometa)
    return CodeFingerprint(
        raw_hash=_sha(raw),
        nometa_hash=_sha(nometa),
        skeleton_hash=_sha(skeleton),
        length=len(nometa),
        is_empty=len(raw) == 0,
    )


def jaccard_opcode(a: bytes, b: bytes, k: int = 4) -> float:
    """Similarity of two code blobs by shared k-gram set (structural)."""
    def grams(x: bytes):
        return {x[i:i + k] for i in range(0, max(0, len(x) - k + 1))}
    ga, gb = grams(a), grams(b)
    if not ga and not gb:
        return 1.0
    if not ga or not gb:
        return 0.0
    inter = len(ga & gb)
    union = len(ga | gb)
    return inter / union if union else 0.0


def contains_selector(code: str, selector: str) -> bool:
    """True if a 4-byte function selector appears in the code (as a PUSH4).

    Used by fork-propagation and acknowledged-fix checks: a fix that adds a
    guard function leaves its selector in the dispatcher. Cheap, and a strong
    negative signal when absent.
    """
    sel = selector.lower().replace("0x", "")
    if len(sel) != 8:
        raise ValueError("selector must be 4 bytes / 8 hex chars")
    hay = (code or "").lower().replace("0x", "")
    return ("63" + sel) in hay or sel in hay
