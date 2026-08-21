"""Configuration and secrets handling.

Rule, from the task and enforced here: credentials come from the *environment*
only. A key is never read from a file in the repo and never written to one.
`redact()` is applied to anything that could end up in a log, dossier, or commit.
"""
from __future__ import annotations
import os
import re
from dataclasses import dataclass, field

# Environment variable names. Values live only in the process environment.
ENV_ETHERSCAN = "ETHERSCAN_API_KEY"
ENV_BLOCKSCOUT = "BLOCKSCOUT_API_KEY"

# Patterns that look like the keys we are handed, so we can scrub them from any
# text that might be persisted. These match shapes, not specific secrets.
_SECRET_PATTERNS = [
    re.compile(r"proapi_[A-Za-z0-9_\-]{20,}"),          # Blockscout pro keys
    re.compile(r"\bapikey=[A-Za-z0-9_\-]+", re.I),      # querystring keys
    re.compile(r"\b[A-Z0-9]{34}\b"),                     # Etherscan-style 34-char keys
]


@dataclass
class Config:
    etherscan_key: str = ""
    blockscout_key: str = ""
    # Politeness / rate-limit controls (free tiers are ~5 req/s).
    min_request_interval_s: float = 0.22
    max_retries: int = 4
    request_timeout_s: float = 30.0
    # Where run artifacts land. Snapshots and logs are gitignored; examples are not.
    out_dir: str = field(default_factory=lambda: os.environ.get("TARGETSEL_OUT", "out"))

    @classmethod
    def from_env(cls) -> "Config":
        return cls(
            etherscan_key=os.environ.get(ENV_ETHERSCAN, ""),
            blockscout_key=os.environ.get(ENV_BLOCKSCOUT, ""),
        )

    def require_etherscan(self) -> str:
        if not self.etherscan_key:
            raise RuntimeError(
                f"{ENV_ETHERSCAN} is not set. Export it in the environment; "
                "never write it into a file, script, or commit."
            )
        return self.etherscan_key


def redact(text: str) -> str:
    """Best-effort scrub of anything key-shaped. Applied before any persistence."""
    if not text:
        return text
    out = text
    for pat in _SECRET_PATTERNS:
        out = pat.sub("<redacted>", out)
    return out
