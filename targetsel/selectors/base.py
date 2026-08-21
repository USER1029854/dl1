"""Selector contract.

Every selector is MECHANICAL: it computes, it does not form an impression from
reading code (that is an audit step and belongs downstream). Each returns a
SelectorSignal that names the term it moves and shows what it computed.
"""
from __future__ import annotations
from ..dossier import SelectorSignal  # re-export

__all__ = ["SelectorSignal"]
